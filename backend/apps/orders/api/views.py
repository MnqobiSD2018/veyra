from django.db.models import Exists, OuterRef, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.payments.models import Refund
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability
from apps.accounts.roles import Capability
from apps.cart import services as cart_service
from apps.payments import providers
from apps.shipping import services as shipping
from apps.shipping.models import DeliveryMethod

from .. import services
from ..services import ZERO
from ..models import Order, OrderEvent, OrderLine, OrderStatus, SellerOrder, ShipmentIssue
from .serializers import (AdvanceSerializer, CancelSerializer, CheckoutSerializer, CustomerOrderSerializer, OrderListSerializer,
                          CheckoutQuoteRequestSerializer, CheckoutQuoteSerializer, PayRefundSerializer, RefundPaymentSerializer,
                          RefundRequestSerializer, RefundSerializer, ReportSerializer, ResolveSerializer, SellerOrderSerializer,
                          StaffIssueSerializer, StaffOrderSerializer, TrackReportSerializer, TrackSerializer)

csrf = method_decorator(csrf_protect, name="dispatch")  # guests check out too, so CSRF is checked for everyone
STEPS = list(services.STEPS)
STEP_PATTERN = "|".join(STEPS)


def orders_with_details(qs):
    return qs.prefetch_related(
        Prefetch("suborders", queryset=SellerOrder.objects.select_related("seller", "order").prefetch_related(
            Prefetch("lines", queryset=OrderLine.objects.all()), "issues")),
        Prefetch("events", queryset=OrderEvent.objects.select_related("suborder")), "payments",
        Prefetch("refunds", queryset=Refund.objects.select_related("suborder"))).select_related("user")


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


OptionsSerializer = inline_serializer("CheckoutOptions", {
    "cities": serializers.ListField(child=serializers.CharField()),
    "delivery_methods": serializers.ListField(child=serializers.DictField()),
    "payment_methods": serializers.ListField(child=serializers.DictField()),
})


class CheckoutOptionsView(APIView):
    """Where VEYRA delivers, how, and how customers can pay: only methods that actually work are listed."""

    permission_classes = [AllowAny]

    @extend_schema(responses=OptionsSerializer)
    def get(self, request):
        methods = DeliveryMethod.objects.filter(is_active=True).select_related("zone")
        return Response({
            "cities": shipping.served_cities(),
            "delivery_methods": [{"code": m.code, "name": m.name, "detail": m.detail, "collection": m.kind == DeliveryMethod.Kind.COLLECTION,
                                  "cities": m.zone.cities if m.zone else None, "fee": m.fee, "free_from": m.free_from,
                                  "min_days": m.min_days, "max_days": m.max_days} for m in methods],
            "payment_methods": [{"code": p.code, "name": p.name, "detail": p.detail} for p in providers.available()],
        })


@csrf
class CheckoutQuoteView(APIView):
    """The order's totals for a city and delivery method, per seller, worked out on the server from the bag."""

    permission_classes = [AllowAny]

    @extend_schema(request=CheckoutQuoteRequestSerializer, responses=CheckoutQuoteSerializer)
    def post(self, request):
        d = _body(CheckoutQuoteRequestSerializer, request)
        method = services.delivery_method(d["delivery_method"], d["city"])
        summary = cart_service.check(cart_service.cart_for(request))
        applied, coupon_error = None, ""
        if d["coupon_code"].strip():
            user = request.user if request.user.is_authenticated else None
            try:
                applied = services.apply_coupon(summary, d["coupon_code"], user=user)
                services.quote(summary, method, d["city"], applied)  # refuses a code that would pay for everything
            except ValidationError as e:  # a code that doesn't work leaves the rest of the quote as it was
                applied, coupon_error = None, str((e.detail.get("coupon_code") or ["That code isn’t valid."])[0])
        q = services.quote(summary, method, d["city"], applied)
        parts = [{"seller_name": p.seller_name, "items": sum(l.item.quantity for l in p.lines), "subtotal": p.subtotal,
                  "delivery_fee": p.delivery_fee, "free_by_threshold": p.free_by_threshold, "discount": p.coupon_discount}
                 for p in q.parts]
        savings = sum(((l.offer.regular_price - l.unit_price) * l.item.quantity for l in summary.lines if l.offer), ZERO)
        coupon = {"code": applied.coupon.code, "description": applied.coupon.description} if applied else None
        return Response(CheckoutQuoteSerializer({"parts": parts, "subtotal": q.subtotal, "delivery_total": q.delivery_total,
                                                 "discount_total": q.discount_total, "total": q.total, "coupon": coupon,
                                                 "coupon_error": coupon_error, "promotion_savings": savings,
                                                 "notices": summary.notices}).data)


PlacedSerializer = inline_serializer("PlacedOrder", {"order": CustomerOrderSerializer()})


@csrf
class CheckoutView(APIView):
    """Place the order. Stock is held until the payment window closes; it is sold only once payment is verified."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "checkout"

    @extend_schema(request=CheckoutSerializer, responses={201: PlacedSerializer})
    def post(self, request):
        d = _body(CheckoutSerializer, request)
        contact = services.Contact(d["email"], d["full_name"], d["phone"], d["address_line1"], d["suburb"], d["city"], d["instructions"])
        order, _ = services.place_order(request, contact, d["delivery_method"], d["payment_method"], d["expected_total"],
                                        d["coupon_code"])
        order = orders_with_details(Order.objects.filter(pk=order.pk)).get()
        return Response({"order": CustomerOrderSerializer(order).data}, status=201)


@csrf
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The shopper's orders: their account's, or a guest's placed in this browser session."""

    permission_classes = [AllowAny]
    queryset = Order.objects.none()  # for the schema; get_queryset decides what each shopper sees
    lookup_field = "number"
    filter_backends = []

    def get_queryset(self):
        return orders_with_details(services.visible_to(self.request))

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else CustomerOrderSerializer

    @extend_schema(request=CancelSerializer, responses=CustomerOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, number=None):
        services.cancel(self.get_object(), request.user if request.user.is_authenticated else None)
        return Response(CustomerOrderSerializer(self.get_queryset().get(number=number)).data)

    @extend_schema(request=ReportSerializer, responses=CustomerOrderSerializer,
                   parameters=[OpenApiParameter("shipment", str, OpenApiParameter.PATH)])
    @action(detail=True, methods=["post"], url_path=r"shipments/(?P<shipment>[A-Z0-9-]+)/report")
    def report(self, request, number=None, shipment=None):
        """Tell VEYRA a parcel is missing, late or not right."""
        order = self.get_object()
        sub = get_object_or_404(SellerOrder, order=order, number=shipment)
        d = _body(ReportSerializer, request)
        services.report_issue(sub, request.user if request.user.is_authenticated else None, d["kind"], d["message"],
                              ShipmentIssue.By.CUSTOMER)
        return Response(CustomerOrderSerializer(self.get_queryset().get(pk=order.pk)).data)


@csrf
class TrackOrderView(APIView):
    """Find an order by its number and the email it was placed with. Rate-limited against guessing."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "order_track"

    @extend_schema(request=TrackSerializer, responses=CustomerOrderSerializer)
    def post(self, request):
        d = _body(TrackSerializer, request)
        number = d["number"].strip().upper()
        number = number if number.startswith("VY-") else f"VY-{number}"
        order = orders_with_details(Order.objects.filter(number=number, email__iexact=d["email"].strip())).first()
        if order is None:
            raise NotFound("We can’t find an order with that number and email. Check both and try again.")
        return Response(CustomerOrderSerializer(order).data)


@csrf
class TrackReportView(TrackOrderView):
    """Report a problem with a shipment found by order number and email (for guests and other devices)."""

    @extend_schema(request=TrackReportSerializer, responses=CustomerOrderSerializer)
    def post(self, request):
        d = _body(TrackReportSerializer, request)
        number = d["number"].strip().upper()
        number = number if number.startswith("VY-") else f"VY-{number}"
        order = Order.objects.filter(number=number, email__iexact=d["email"].strip()).first()
        sub = SellerOrder.objects.filter(order=order, number=d["shipment"]).first() if order else None
        if sub is None:
            raise NotFound("We can’t find that order. Check the number and email and try again.")
        services.report_issue(sub, request.user if request.user.is_authenticated else None, d["kind"], d["message"],
                              ShipmentIssue.By.CUSTOMER)
        return Response(CustomerOrderSerializer(orders_with_details(Order.objects.filter(pk=order.pk)).get()).data)


class ManageOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Every order, with every seller's part, prices, payments and the full timeline."""

    lookup_field = "number"
    serializer_class = StaffOrderSerializer
    filter_backends = []

    def get_permissions(self):
        cap = (Capability.ORDERS_VIEW if self.action in {"list", "retrieve"}
               else Capability.REFUNDS_PROCESS if self.action in {"refund", "refund_payment"} else Capability.ORDERS_MANAGE)
        return [HasCapability(cap)()]

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=OrderStatus.values), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        qs = orders_with_details(Order.objects.all())
        p = self.request.query_params
        if p.get("status") in OrderStatus.values:
            qs = qs.filter(status=p["status"])
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(number__icontains=q) | Q(email__iexact=q))
        return qs

    @extend_schema(request=AdvanceSerializer, responses=StaffOrderSerializer,
                   parameters=[OpenApiParameter("shipment", str, OpenApiParameter.PATH),
                               OpenApiParameter("step", str, OpenApiParameter.PATH, enum=STEPS)])
    @action(detail=True, methods=["post"], url_path=rf"shipments/(?P<shipment>[A-Z0-9-]+)/(?P<step>{STEP_PATTERN})")
    def advance(self, request, number=None, shipment=None, step=None):
        order = self.get_object()
        sub = get_object_or_404(SellerOrder, order=order, number=shipment)
        d = _body(AdvanceSerializer, request)
        services.advance(sub, step, request.user, d["courier"], d["tracking_reference"], received_by=d["received_by"], note=d["note"])
        return Response(StaffOrderSerializer(self.get_queryset().get(pk=order.pk)).data)

    @extend_schema(request=RefundRequestSerializer, responses=StaffOrderSerializer,
                   parameters=[OpenApiParameter("shipment", str, OpenApiParameter.PATH)])
    @action(detail=True, methods=["post"], url_path=r"shipments/(?P<shipment>[A-Z0-9-]+)/refund")
    def refund(self, request, number=None, shipment=None):
        """Refund one seller's shipment in full, saying what came back and in what condition."""
        order = self.get_object()
        sub = get_object_or_404(SellerOrder, order=order, number=shipment)
        d = _body(RefundRequestSerializer, request)
        try:
            returns = {int(k): v for k, v in d["returns"].items()}
        except ValueError:
            returns = {}
        services.refund_shipment(sub, request.user, d["reason"], returns)
        return Response(StaffOrderSerializer(self.get_queryset().get(pk=order.pk)).data)

    @extend_schema(request=RefundPaymentSerializer, responses=StaffOrderSerializer)
    @action(detail=True, methods=["post"], url_path="refund-payment")
    def refund_payment(self, request, number=None):
        """Return a payment that arrived after the order's stock was gone."""
        services.refund_late_payment(self.get_object(), request.user, _body(RefundPaymentSerializer, request)["reason"])
        return Response(StaffOrderSerializer(self.get_queryset().get(number=number)).data)

    @extend_schema(request=CancelSerializer, responses=StaffOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, number=None):
        reason = _body(CancelSerializer, request)["reason"] or "Cancelled by VEYRA"
        order = services.cancel(self.get_object(), request.user, reason)
        return Response(StaffOrderSerializer(self.get_queryset().get(pk=order.pk)).data)


SELLER_TABS = {
    "new": [SellerOrder.Status.AWAITING_STOCK, SellerOrder.Status.AWAITING_ACCEPTANCE],
    "preparing": [SellerOrder.Status.PROCESSING, SellerOrder.Status.READY],
    "dispatched": [SellerOrder.Status.DISPATCHED, SellerOrder.Status.DELIVERY_FAILED],
    "delivered": [SellerOrder.Status.DELIVERED],
    "closed": [SellerOrder.Status.CANCELLED, SellerOrder.Status.RETURNED],
    "unpaid": [SellerOrder.Status.AWAITING_PAYMENT],
}


def _has_problem():
    """Shipments with an unresolved problem, or a delivery that failed. (An Exists, so shipments without any problem
    reports don't match through the outer join.)"""
    return Q(Exists(ShipmentIssue.objects.filter(suborder=OuterRef("pk"), resolved_at__isnull=True))) | Q(status=SellerOrder.Status.DELIVERY_FAILED)


class SellerOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The store's own online orders (its suborders only): confirm stock, accept, prepare, dispatch, deliver, and
    report a problem. Sellers and their managers."""

    permission_classes = [HasStoreCapability(StoreCapability.ORDERS_FULFIL)]
    serializer_class = SellerOrderSerializer
    queryset = SellerOrder.objects.none()  # for the schema
    lookup_field = "number"
    filter_backends = []

    def get_queryset(self):
        qs = (SellerOrder.objects.filter(seller=self.request.store.store).exclude(order__status=OrderStatus.EXPIRED)
              .select_related("order").prefetch_related("lines", "issues", "settlements").order_by("-order__created_at", "number"))
        if self.action == "list":
            p = self.request.query_params
            if p.get("tab") == "problems":
                qs = qs.filter(_has_problem())
            elif p.get("tab") in SELLER_TABS:
                qs = qs.filter(status__in=SELLER_TABS[p["tab"]])
            if q := p.get("q", "").strip():
                qs = qs.filter(Q(number__icontains=q) | Q(order__full_name__icontains=q) | Q(lines__sku__icontains=q)).distinct()
        return qs

    @extend_schema(parameters=[OpenApiParameter("tab", str, enum=[*SELLER_TABS, "problems"]), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        res = super().list(request, *args, **kwargs)
        base = SellerOrder.objects.filter(seller=request.store.store).exclude(order__status=OrderStatus.EXPIRED)
        res.data["counts"] = {tab: base.filter(status__in=statuses).count() for tab, statuses in SELLER_TABS.items()}
        res.data["counts"]["problems"] = base.filter(_has_problem()).count()
        return res

    @extend_schema(request=AdvanceSerializer, responses=SellerOrderSerializer,
                   parameters=[OpenApiParameter("step", str, OpenApiParameter.PATH, enum=STEPS)])
    @action(detail=True, methods=["post"], url_path=rf"(?P<step>{STEP_PATTERN})")
    def advance(self, request, number=None, step=None):
        d = _body(AdvanceSerializer, request)
        sub = services.advance(self.get_object(), step, request.user, d["courier"], d["tracking_reference"],
                               received_by=d["received_by"], note=d["note"], by_seller=True)
        return Response(SellerOrderSerializer(self.get_queryset().get(pk=sub.pk)).data)

    @extend_schema(request=ReportSerializer, responses=SellerOrderSerializer)
    @action(detail=True, methods=["post"])
    def report(self, request, number=None):
        """Tell VEYRA the order can't be fulfilled (or another problem). VEYRA is alerted at once."""
        d = _body(ReportSerializer, request)
        sub = self.get_object()
        services.report_issue(sub, request.user, d["kind"], d["message"], ShipmentIssue.By.SELLER)
        return Response(SellerOrderSerializer(self.get_queryset().get(pk=sub.pk)).data)


class ManageIssueViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Problems reported on shipments, newest first."""

    serializer_class = StaffIssueSerializer
    queryset = ShipmentIssue.objects.none()
    filter_backends = []

    def get_permissions(self):
        return [HasCapability(Capability.ORDERS_VIEW if self.action == "list" else Capability.ORDERS_MANAGE)()]

    def get_queryset(self):
        qs = ShipmentIssue.objects.select_related("suborder__order")
        if self.request.query_params.get("open") in {"1", "true"}:
            qs = qs.filter(resolved_at__isnull=True)
        return qs

    @extend_schema(parameters=[OpenApiParameter("open", bool)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=ResolveSerializer, responses=StaffIssueSerializer)
    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        issue = services.resolve_issue(get_object_or_404(self.get_queryset(), pk=pk), request.user,
                                       _body(ResolveSerializer, request)["resolution"])
        return Response(StaffIssueSerializer(issue).data)


class ManageRefundViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Refunds owed to customers, and the record of each one paid."""

    serializer_class = RefundSerializer
    queryset = Refund.objects.none()
    filter_backends = []

    def get_permissions(self):
        return [HasCapability(Capability.FINANCE_VIEW if self.action in {"list", "retrieve"} else Capability.REFUNDS_PROCESS)()]

    def get_queryset(self):
        qs = Refund.objects.select_related("order", "suborder", "approved_by", "paid_by")
        if (status := self.request.query_params.get("status")) in Refund.Status.values:
            qs = qs.filter(status=status)
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str, enum=Refund.Status.values)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=PayRefundSerializer, responses=RefundSerializer)
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """Record the real transfer back to the customer."""
        d = _body(PayRefundSerializer, request)
        refund = services.pay_refund(self.get_object(), request.user, amount=d["amount"], method=d["method"],
                                     reference=d["reference"], paid_on=d["paid_on"])
        return Response(RefundSerializer(refund).data)
