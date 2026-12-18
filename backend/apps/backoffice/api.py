"""VEYRA's admin dashboard API, under /api/v1/manage/ (Parts 4, 11, 12 and 31). Each view asks for a capability; the
dashboard shows each person only the sections their roles allow."""

from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.permissions import HasCapability, IsStaff
from apps.accounts.roles import ROLE_CAPABILITIES, AccountType, Capability, StaffRole
from apps.audit import services as audit
from apps.audit.models import AuditEntry, Category
from apps.catalogue.models import Category as ProductCategory
from apps.catalogue.models import ListingRules, LowRiskChange, Product
from apps.orders.models import Order, OrderStatus
from apps.payments.models import Payment
from apps.reviews.models import Review
from apps.sellers.models import SellerProfile
from apps.support.models import Ticket

from . import analytics, figures, reports, services

C = Capability
Dict = serializers.DictField
List = serializers.ListField


def _period(request) -> str:
    p = request.query_params.get("period", "30d")
    return p if p in figures.PERIODS else "30d"


PERIOD = OpenApiParameter("period", str, enum=[*figures.PERIODS])


class OverviewView(APIView):
    permission_classes = [HasCapability(C.DASHBOARD_VIEW)]

    @extend_schema(responses=inline_serializer("AdminOverview", {
        "people": Dict(), "products": Dict(), "orders": Dict(), "support": Dict(), "money": Dict(required=False),
        "attention": List(child=Dict())}))
    def get(self, request):
        return Response(figures.overview(request.user))


class FulfilmentView(APIView):
    permission_classes = [HasCapability(C.ORDERS_VIEW)]

    @extend_schema(responses=inline_serializer("AdminFulfilment", {
        "counts": Dict(), "late": List(child=Dict()), "disputes": List(child=Dict()), "sellers": List(child=Dict()), "alerts": List(child=Dict())}))
    def get(self, request):
        return Response(figures.fulfilment())


class PosOverviewView(APIView):
    permission_classes = [HasCapability(C.POS_OVERVIEW)]

    @extend_schema(parameters=[PERIOD], responses=inline_serializer("AdminPos", {
        "period": serializers.CharField(), "active_tills": serializers.IntegerField(), "transactions": serializers.IntegerField(),
        "units": serializers.IntegerField(), "turnover": serializers.DecimalField(12, 2), "reversals": serializers.IntegerField(),
        "by_store": List(child=Dict()), "by_method": List(child=Dict()), "series": List(child=Dict()), "best_sellers": List(child=Dict()),
        "recent_reversals": List(child=Dict()), "alerts": List(child=Dict())}))
    def get(self, request):
        return Response(figures.pos(_period(request)))


class InventoryOverviewView(APIView):
    permission_classes = [HasCapability(C.INVENTORY_VIEW)]

    @extend_schema(responses=inline_serializer("AdminInventory", {
        "totals": Dict(), "by_seller": List(child=Dict()), "restocks": List(child=Dict()), "adjustments": List(child=Dict()),
        "suspicious": List(child=Dict())}))
    def get(self, request):
        return Response(figures.inventory())


class FinanceView(APIView):
    permission_classes = [HasCapability(C.FINANCE_VIEW)]

    @extend_schema(responses=inline_serializer("AdminFinance", {k: Dict() for k in (
        "customer_payments", "unallocated", "awaiting_settlement", "ready_for_approval", "approved_not_paid", "on_hold", "payouts_paid",
        "payouts_failed", "payouts_waiting", "refunds_owed", "refunds_paid", "recoveries", "ledger")}))
    def get(self, request):
        return Response(figures.finance())


class SellerSummaryView(APIView):
    permission_classes = [HasCapability(C.SELLERS_MANAGE)]

    @extend_schema(responses=inline_serializer("AdminSellerSummary", {k: Dict(required=False, allow_null=True) for k in (
        "products", "stock", "online", "in_store", "money", "rating", "performance", "complaints")} | {
        "recent_orders": List(child=Dict()), "recent_tickets": List(child=Dict())}))
    def get(self, request, pk):
        profile = get_object_or_404(SellerProfile.objects.select_related("user"), pk=pk)
        return Response(figures.seller(profile))


# ------------------------------------------------------------------ customers

class CustomerSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="full_name")
    orders = serializers.SerializerMethodField()
    spent = serializers.SerializerMethodField()
    last_order_at = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "name", "phone", "date_joined", "last_login", "email_verified_at", "orders", "spent", "last_order_at",
                  "status", "suspended_at", "suspension_reason"]

    def get_status(self, u) -> str:
        return "restricted" if not u.is_active else "active"

    def get_orders(self, u) -> int | None:
        return getattr(u, "orders_count", None)

    @extend_schema_field(serializers.DecimalField(12, 2, allow_null=True))
    def get_spent(self, u):
        return getattr(u, "spent", None)

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_last_order_at(self, u):
        return getattr(u, "last_order_at", None)


class AdminReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class CustomerViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Customer accounts: search, profile, orders, support history and sign-in problems; restrict and restore."""

    permission_classes = [HasCapability(C.CUSTOMERS_VIEW)]
    serializer_class = CustomerSerializer
    filter_backends = []

    def get_permissions(self):
        if self.action in ("restrict", "restore"):
            return [HasCapability(C.CUSTOMERS_VIEW, C.CUSTOMERS_RESTRICT)()]
        return super().get_permissions()

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("status", str, enum=["active", "restricted"])])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        paid = Q(orders__paid_at__isnull=False)
        qs = User.objects.filter(account_type=AccountType.CUSTOMER).annotate(
            orders_count=Count("orders", filter=paid, distinct=True), spent=Sum("orders__total", filter=paid),
            last_order_at=Max("orders__created_at"))
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q)
                           | Q(orders__number__iexact=q)).distinct()
        if p.get("status") == "restricted":
            qs = qs.filter(is_active=False)
        elif p.get("status") == "active":
            qs = qs.filter(is_active=True)
        return qs.order_by("-date_joined")

    @extend_schema(responses=inline_serializer("AdminCustomerDetail", {
        "customer": CustomerSerializer(), "addresses": List(child=Dict()), "recent_orders": List(child=Dict()),
        "tickets": List(child=Dict()), "reviews": serializers.IntegerField(), "security": List(child=Dict())}))
    def retrieve(self, request, *args, **kwargs):
        u = self.get_object()
        orders = Order.objects.filter(user=u).order_by("-created_at")[:20]
        security = AuditEntry.objects.filter(Q(target_type="user", target_id=str(u.pk)) | Q(target_type="email", target_id=u.email[:60])
                                             | Q(target_type="customer", target_id=str(u.pk)))[:20]
        return Response({
            "customer": CustomerSerializer(u).data,
            "addresses": [{"id": a.id, "label": a.label, "suburb": a.suburb, "city": a.city, "is_default": a.is_default} for a in u.addresses.all()],
            "recent_orders": [{"number": o.number, "status": o.status, "status_label": o.get_status_display(), "total": o.total,
                               "created_at": o.created_at} for o in orders],
            "tickets": [{"number": t.number, "subject": t.subject, "kind": t.kind, "status": t.status, "created_at": t.created_at}
                        for t in Ticket.objects.filter(requester=u).order_by("-created_at")[:20]],
            "reviews": Review.objects.filter(user=u).count(),
            "security": [{"at": e.created_at, "action": e.action, "summary": e.summary, "by": e.actor_email, "ip": e.ip} for e in security],
        })

    @extend_schema(request=AdminReasonSerializer, responses=CustomerSerializer)
    @action(detail=True, methods=["post"])
    def restrict(self, request, pk=None):
        body = AdminReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        u = services.restrict_customer(self.get_object(), body.validated_data["reason"])
        audit.note(request, f"Restricted customer {u.email}")
        return Response(CustomerSerializer(u).data)

    @extend_schema(request=None, responses=CustomerSerializer)
    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        u = services.restore_customer(self.get_object())
        audit.note(request, f"Lifted the restriction on customer {u.email}")
        return Response(CustomerSerializer(u).data)


# ------------------------------------------------------------------ staff

class StaffSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="full_name", read_only=True)
    role_labels = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "name", "first_name", "last_name", "staff_roles", "role_labels", "is_superuser", "status",
                  "suspended_at", "suspension_reason", "last_login", "date_joined"]
        read_only_fields = fields

    def get_role_labels(self, u) -> list[str]:
        labels = [StaffRole(r).label for r in u.staff_roles if r in StaffRole.values]
        return (["Super Admin (owner account)"] if u.is_superuser else []) + labels

    def get_status(self, u) -> str:
        if not u.is_active:
            return "suspended"
        return "invited" if not u.has_usable_password() and u.last_login is None else "active"


class StaffInviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    roles = serializers.ListField(child=serializers.CharField(), allow_empty=False)


class StaffRolesSerializer(serializers.Serializer):
    roles = serializers.ListField(child=serializers.CharField(), allow_empty=False)


class StaffViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Staff accounts (Part 12): invite, assign roles, suspend and reactivate, and see what each person has done."""

    permission_classes = [HasCapability(C.STAFF_MANAGE)]
    serializer_class = StaffSerializer
    filter_backends = []

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("role", str), OpenApiParameter("status", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = User.objects.filter(account_type=AccountType.STAFF).order_by("first_name", "email")
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        if role := p.get("role"):
            qs = qs.filter(Q(staff_roles__contains=[role]) | (Q(is_superuser=True) if role == StaffRole.SUPER_ADMIN else Q(pk__in=[])))
        if p.get("status") == "suspended":
            qs = qs.filter(is_active=False)
        return qs

    @extend_schema(responses=inline_serializer("AdminStaffDetail", {"member": StaffSerializer(), "activity": List(child=Dict()),
                                                                     "capabilities": List(child=serializers.CharField())}))
    def retrieve(self, request, *args, **kwargs):
        u = self.get_object()
        activity = AuditEntry.objects.filter(actor=u)[:50]
        return Response({"member": StaffSerializer(u).data, "capabilities": sorted(u.capabilities) if u.is_active else [],
                         "activity": [{"at": e.created_at, "category": e.category, "action": e.action, "summary": e.summary, "ip": e.ip}
                                      for e in activity]})

    @extend_schema(request=StaffInviteSerializer, responses=StaffSerializer)
    def create(self, request):
        body = StaffInviteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        u = services.invite(request.user, **body.validated_data)
        audit.note(request, f"Invited {u.email} as {', '.join(StaffRole(r).label for r in u.staff_roles)}", member=u.pk)
        return Response(StaffSerializer(u).data, status=201)

    @extend_schema(request=StaffRolesSerializer, responses=StaffSerializer)
    @action(detail=True, methods=["post"])
    def roles(self, request, pk=None):
        body = StaffRolesSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        member = self.get_object()
        before = list(member.staff_roles)
        u = services.set_roles(request.user, member, body.validated_data["roles"])
        audit.note(request, f"Changed the roles of {u.email}", before=before, after=u.staff_roles)
        return Response(StaffSerializer(u).data)

    @extend_schema(request=AdminReasonSerializer, responses=StaffSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        body = AdminReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        u = services.suspend(request.user, self.get_object(), body.validated_data["reason"])
        audit.note(request, f"Suspended staff account {u.email}")
        return Response(StaffSerializer(u).data)

    @extend_schema(request=None, responses=StaffSerializer)
    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        u = services.reactivate(self.get_object())
        audit.note(request, f"Reactivated staff account {u.email}")
        return Response(StaffSerializer(u).data)

    @extend_schema(request=None, responses=StaffSerializer)
    @action(detail=True, methods=["post"])
    def resend(self, request, pk=None):
        u = self.get_object()
        if u.has_usable_password() or not u.is_active:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"detail": "This person has already chosen a password."})
        services.send_invitation(u, request.user)
        audit.note(request, f"Sent a new invitation to {u.email}")
        return Response(StaffSerializer(u).data)


CAPABILITY_LABELS = {
    C.DASHBOARD_VIEW: "See the admin overview", C.SELLERS_MANAGE: "Review and manage sellers", C.PRODUCTS_MODERATE: "Review products",
    C.IMAGES_MODERATE: "Review photos", C.PRICING_MANAGE: "Approve prices", C.CATEGORIES_MANAGE: "Edit categories and size charts",
    C.INVENTORY_VIEW: "See stock", C.INVENTORY_MANAGE: "Change VEYRA’s own stock", C.ORDERS_VIEW: "See orders",
    C.ORDERS_MANAGE: "Manage orders and deliveries", C.REFUNDS_PROCESS: "Refund customers", C.PAYMENTS_VERIFY: "Verify payments",
    C.DELIVERY_MANAGE: "Edit delivery zones and fees", C.FINANCE_VIEW: "See financial records", C.PAYOUTS_MANAGE: "Settle and pay sellers",
    C.CUSTOMERS_VIEW: "See customers", C.CUSTOMERS_RESTRICT: "Restrict customer accounts", C.PROMOTIONS_MANAGE: "Run campaigns and coupons",
    C.DEALS_MANAGE: "Manage the $2 Edit", C.REVIEWS_MODERATE: "Moderate customer reviews", C.CONTENT_MANAGE: "Edit website content",
    C.SUPPORT_HANDLE: "Answer support tickets", C.REPORTS_VIEW: "See reports", C.POS_OVERVIEW: "See in-store (POS) sales",
    C.STAFF_MANAGE: "Manage staff and roles", C.SETTINGS_MANAGE: "Change system settings", C.AUDIT_VIEW: "Read the audit log",
}


class RolesView(APIView):
    """What each role may do, for the staff screen's permissions table."""

    permission_classes = [IsStaff]

    @extend_schema(responses=inline_serializer("AdminRoles", {"roles": List(child=Dict()), "capabilities": List(child=Dict())}))
    def get(self, request):
        return Response({
            "roles": [{"value": r.value, "label": r.label, "capabilities": sorted(ROLE_CAPABILITIES.get(r, []))} for r in StaffRole],
            "capabilities": [{"value": k, "label": v} for k, v in CAPABILITY_LABELS.items()],
        })


# ------------------------------------------------------------------ audit log

class AuditEntrySerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display")

    class Meta:
        model = AuditEntry
        fields = ["id", "created_at", "category", "category_label", "actor_email", "actor_roles", "action", "area", "summary",
                  "target_type", "target_id", "method", "path", "status_code", "data", "ip", "user_agent"]


class AuditViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The audit log, newest first. Read-only here and in the database."""

    permission_classes = [HasCapability(C.AUDIT_VIEW)]
    serializer_class = AuditEntrySerializer
    filter_backends = []

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("category", str, enum=Category.values),
                               OpenApiParameter("area", str), OpenApiParameter("actor", str), OpenApiParameter("target_type", str),
                               OpenApiParameter("target_id", str), OpenApiParameter("from", str), OpenApiParameter("to", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = AuditEntry.objects.all()
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(summary__icontains=q) | Q(actor_email__icontains=q) | Q(action__icontains=q) | Q(target_id__iexact=q))
        for key, field in (("category", "category"), ("area", "area"), ("target_type", "target_type"), ("target_id", "target_id")):
            if p.get(key):
                qs = qs.filter(**{field: p[key]})
        if p.get("actor"):
            qs = qs.filter(actor_email__iexact=p["actor"])
        if d := parse_date(p.get("from", "") or ""):
            qs = qs.filter(created_at__date__gte=d)
        if d := parse_date(p.get("to", "") or ""):
            qs = qs.filter(created_at__date__lte=d)
        return qs

    @extend_schema(responses=inline_serializer("AuditAreas", {"areas": List(child=serializers.CharField())}))
    @action(detail=False, methods=["get"])
    def areas(self, request):
        return Response({"areas": list(AuditEntry.objects.order_by("area").values_list("area", flat=True).distinct())})


# ------------------------------------------------------------------ settings

class ListingRulesSerializer(serializers.Serializer):
    review_low_risk = serializers.ListField(child=serializers.ChoiceField(choices=LowRiskChange.choices))
    choices = serializers.SerializerMethodField()

    def get_choices(self, _) -> list[dict]:
        return [{"value": v, "label": label} for v, label in LowRiskChange.choices]


class ListingRulesView(APIView):
    """Which smaller edits to a live listing send it back for review (the name, brand, category and colours always do)."""

    permission_classes = [HasCapability(C.SETTINGS_MANAGE)]

    @extend_schema(responses=ListingRulesSerializer)
    def get(self, request):
        return Response(ListingRulesSerializer(ListingRules.current()).data)

    @extend_schema(request=ListingRulesSerializer, responses=ListingRulesSerializer)
    def put(self, request):
        body = ListingRulesSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        rules = ListingRules.current()
        rules.review_low_risk = sorted(set(body.validated_data["review_low_risk"]))
        rules.save()
        return Response(ListingRulesSerializer(rules).data)


class OrderStatusesView(APIView):
    permission_classes = [HasCapability(C.ORDERS_VIEW)]

    @extend_schema(responses=inline_serializer("AdminOrderStatuses", {"statuses": List(child=Dict())}))
    def get(self, request):
        return Response({"statuses": [{"value": v, "label": label} for v, label in OrderStatus.choices]})


# ------------------------------------------------------------------ analytics and reports (Step 15: Parts 4, 13 and 34)

RANGE_PARAMS = [OpenApiParameter("period", str, enum=[*analytics.PRESETS, "mtd", "ytd", "custom"]),
                OpenApiParameter("start", str, description="YYYY-MM-DD, with period=custom"),
                OpenApiParameter("end", str, description="YYYY-MM-DD, with period=custom"),
                OpenApiParameter("interval", str, enum=list(analytics.INTERVALS)),
                OpenApiParameter("seller", int), OpenApiParameter("category", int), OpenApiParameter("product", int),
                OpenApiParameter("order_status", str, enum=list(OrderStatus.values)),
                OpenApiParameter("payment_status", str, enum=list(Payment.Status.values))]


class AnalyticsView(APIView):
    """Charts for one section. Money is left out for staff without finance access."""

    permission_classes = [HasCapability(C.REPORTS_VIEW)]

    @extend_schema(parameters=RANGE_PARAMS, responses=inline_serializer("AdminAnalytics", {
        "section": serializers.CharField(), "finance": serializers.BooleanField(), "range": Dict(), "totals": Dict(required=False),
        "series": List(child=Dict(), required=False)}))
    def get(self, request, section):
        fn = analytics.SECTIONS.get(section)
        if not fn:
            raise NotFound(f"No section {section}. Use one of {', '.join(analytics.SECTIONS)}.")
        finance = request.user.has_capability(C.FINANCE_VIEW)
        data = fn(analytics.parse_range(request.query_params), analytics.Filters.parse(request.query_params), finance)
        return Response({"section": section, "finance": finance, **(data if finance else analytics.strip_money(data))})


class AnalyticsOptionsView(APIView):
    """What the filters can be set to, and which reports this person may open."""

    permission_classes = [HasCapability(C.REPORTS_VIEW)]

    @extend_schema(parameters=[OpenApiParameter("q", str, description="Find products by name or style code")],
                   responses=inline_serializer("AdminAnalyticsOptions", {
                       "sellers": List(child=Dict()), "categories": List(child=Dict()), "order_statuses": List(child=Dict()),
                       "payment_statuses": List(child=Dict()), "finance": serializers.BooleanField(), "reports": List(child=Dict()),
                       "products": List(child=Dict(), required=False)}))
    def get(self, request):
        q = request.query_params.get("q", "").strip()
        if q:
            found = Product.objects.filter(Q(name__icontains=q) | Q(style_code__icontains=q)).order_by("name")[:12]
            return Response({"products": [{"id": p.pk, "name": p.name, "style_code": p.style_code} for p in found]})
        cats = ProductCategory.objects.select_related("parent").order_by("group", "parent__name", "name")
        return Response({
            "sellers": [{"id": s.user_id, "name": s.store_name, "status": s.status}
                        for s in SellerProfile.objects.filter(approved_at__isnull=False).order_by("store_name")],
            "categories": [{"id": c.pk, "name": f"{c.parent.name} › {c.name}" if c.parent_id else c.name, "group": c.get_group_display()} for c in cats],
            "order_statuses": [{"value": v, "label": l} for v, l in OrderStatus.choices],
            "payment_statuses": [{"value": v, "label": l} for v, l in Payment.Status.choices],
            "finance": request.user.has_capability(C.FINANCE_VIEW),
            "reports": [{"key": r.key, "title": r.title, "description": r.description, "filters": list(r.filters)}
                        for r in reports.REPORTS.values() if reports.allowed(r, request.user)],
        })


class ReportView(APIView):
    """A report as a table (first 200 rows), or the whole of it as a file with ?file=csv|xlsx|pdf. Every file made is logged."""

    permission_classes = [HasCapability(C.REPORTS_VIEW)]
    PREVIEW_ROWS = 200

    @extend_schema(parameters=[*RANGE_PARAMS, OpenApiParameter("file", str, enum=list(reports.FORMATS))],
                   responses=inline_serializer("AdminReport", {
                       "key": serializers.CharField(), "title": serializers.CharField(), "description": serializers.CharField(),
                       "range": Dict(), "columns": List(child=Dict()), "count": serializers.IntegerField(), "rows": List(child=Dict()),
                       "totals": Dict(allow_null=True)}))
    def get(self, request, key):
        report = reports.REPORTS.get(key)
        if not report:
            raise NotFound("No such report.")
        if not reports.allowed(report, request.user):
            raise PermissionDenied("Your role can't open this report.")
        rng, f = analytics.parse_range(request.query_params), analytics.Filters.parse(request.query_params)
        kind = request.query_params.get("file")
        if not kind:
            return Response(reports.build(report, request.user, rng, f, limit=self.PREVIEW_ROWS))
        if kind not in reports.FORMATS:
            raise NotFound("Use file=csv, xlsx or pdf.")
        data = reports.build(report, request.user, rng, f)
        write, content_type = reports.FORMATS[kind]
        body = write(data)
        name = f"veyra-{report.key}-{rng.start}-to-{rng.end}.{kind}"
        used = {k: v for k, v in request.query_params.items() if k != "file" and v}
        audit.record(request.user, "report.export", f"Exported the {report.title.lower()} report ({kind.upper()}, {data['count']} rows)",
                     category=Category.ACCESS, area="reports", target_type="report", target_id=report.key,
                     data={"filters": used, "rows": data["count"], "format": kind}, request=request, status_code=200)
        response = HttpResponse(body, content_type=content_type)
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["Cache-Control"] = "no-store"
        return response
