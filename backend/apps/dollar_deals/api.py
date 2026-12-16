"""The $2 Edit: sellers offer pieces and see their earnings; staff decide, schedule, remove and watch sales."""

from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.catalogue.models import Product, ProductImage
from apps.catalogue.services import storefront_products
from apps.promotions.models import Funding
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability

from . import services
from .models import DEAL_PRICE, Deal, DealEvent, DealSettings, DealStatus


def money(**kw):
    return serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, **kw)


def _body(cls, request):
    body = cls(data=request.data)
    body.is_valid(raise_exception=True)
    return body.validated_data


def cover(product) -> str:
    img = (ProductImage.objects.filter(colour__product=product).order_by("colour__position", "position", "id")
           .values_list("photo_id", flat=True).first())
    return img or ""


class DealProductSerializer(serializers.ModelSerializer):
    photo_id = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "name", "slug", "style_code", "photo_id"]

    def get_photo_id(self, p) -> str:
        return cover(p)


class TermsSerializer(serializers.Serializer):
    deal_price = money()
    regular_price = money()
    supplier_price = money(help_text="What the seller is normally owed per unit.")
    usual_markup = money(help_text="VEYRA's usual commission per unit.")
    discount = money()
    funding = serializers.ChoiceField(choices=Funding.choices)
    seller_share_percent = serializers.IntegerField()
    seller_contribution = money()
    veyra_contribution = money()
    seller_unit_payable = money(help_text="What the seller is owed per unit sold at $2.")
    veyra_unit_keeps = money(help_text="$2 less the seller's amount. Below zero, VEYRA pays to sell it.")


class SalesSerializer(serializers.Serializer):
    units_sold = serializers.IntegerField()
    orders = serializers.IntegerField()
    revenue = money()
    seller_earned = money()
    seller_funded = money()


class StaffSalesSerializer(SalesSerializer):
    veyra_funded = money()


class EventSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_kind_display")
    by = serializers.SerializerMethodField()

    class Meta:
        model = DealEvent
        fields = ["kind", "label", "note", "by", "at"]

    def get_by(self, e) -> str:
        return e.by.get_full_name() or e.by.email if e.by else ""


class DealSerializer(serializers.ModelSerializer):
    product = DealProductSerializer()
    status_label = serializers.CharField(source="get_status_display")
    state = serializers.SerializerMethodField(help_text="live, scheduled, sold_out, or the status.")
    funding_label = serializers.CharField(source="get_funding_display")
    units_left = serializers.IntegerField()
    price = money()
    regular_price = money()
    supplier_price = money()
    seller_unit_payable = money()
    sales = serializers.SerializerMethodField()

    class Meta:
        model = Deal
        fields = ["id", "product", "status", "status_label", "state", "price", "units_offered", "units_claimed", "units_left",
                  "per_order_limit", "starts_at", "ends_at", "funding", "funding_label", "seller_share_percent", "regular_price",
                  "supplier_price", "seller_unit_payable", "decision_note", "submitted_at", "reviewed_at", "ended_at", "sales"]

    def get_state(self, d) -> str:
        return services.live_state(d)

    @extend_schema_field(SalesSerializer)
    def get_sales(self, d) -> dict:
        keys = ["units_sold", "orders", "revenue", "seller_earned", "seller_funded"]
        return {k: getattr(d, k, 0) for k in keys}


class StaffDealSerializer(DealSerializer):
    seller = serializers.SerializerMethodField()
    events = EventSerializer(many=True)

    class Meta(DealSerializer.Meta):
        fields = [*DealSerializer.Meta.fields, "seller", "events"]

    def get_seller(self, d) -> str:
        from apps.sellers.services import store_name

        return store_name(d.seller) if d.seller_id else "VEYRA"

    @extend_schema_field(StaffSalesSerializer)
    def get_sales(self, d) -> dict:
        return {**super().get_sales(d), "veyra_funded": getattr(d, "veyra_funded", 0)}


# ------------------------------------------------------------------ sellers

class SubmitSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    units = serializers.IntegerField(min_value=1, max_value=services.MAX_UNITS)
    starts_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    ends_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    price = serializers.DecimalField(max_digits=6, decimal_places=2, help_text="Must be 2.00: the seller confirms the price.")
    agree = serializers.BooleanField(help_text="The seller confirms the price and the earnings shown.")


class EligibleSerializer(serializers.Serializer):
    product = DealProductSerializer()
    stock = serializers.IntegerField()
    terms = TermsSerializer(allow_null=True)
    reason = serializers.CharField(allow_blank=True, help_text="Why it can't join, when it can't.")


def _deals():
    return services.with_sales(Deal.objects.select_related("product", "seller")).prefetch_related(
        Prefetch("events", queryset=DealEvent.objects.select_related("by")))


class SellerDealViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The store's $2 Edit deals. Only the store owner: deals change what the store earns."""

    serializer_class = DealSerializer
    permission_classes = [HasStoreCapability(StoreCapability.DEALS_SUBMIT)]
    pagination_class = None

    queryset = Deal.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Deal.objects.none()
        return _deals().filter(seller=self.request.store.store)

    @extend_schema(request=SubmitSerializer, responses={201: DealSerializer})
    def create(self, request):
        d = _body(SubmitSerializer, request)
        seller = request.store.store
        product = get_object_or_404(Product, pk=d["product"], seller=seller)
        deal = services.submit(product, seller, request.user, units=d["units"], starts_at=d["starts_at"], ends_at=d["ends_at"],
                               price=d["price"], agree=d["agree"])
        return Response(DealSerializer(self.get_queryset().get(pk=deal.pk)).data, status=201)

    @extend_schema(request=None, responses=DealSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        services.withdraw(self.get_object(), request.store.store, request.user)
        return Response(DealSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(responses=inline_serializer("DealOptions", {
        "products": EligibleSerializer(many=True), "per_order_limit": serializers.IntegerField(),
        "max_days": serializers.IntegerField(), "funding": serializers.CharField(), "funding_label": serializers.CharField()}))
    @action(detail=False, methods=["get"])
    def options(self, request):
        """The store's pieces on sale, each with what it would earn at $2 or why it can't join."""
        seller = request.store.store
        s = DealSettings.current()
        busy = set(Deal.objects.filter(seller=seller, status__in=["submitted", "approved"]).values_list("product_id", flat=True))
        rows = []
        for p in storefront_products().filter(seller=seller).order_by("name"):
            terms, reason = None, ""
            if p.pk in busy:
                reason = "Already in the $2 Edit or waiting for review."
            elif p.stock_total <= 0:
                reason = "Out of stock."
            else:
                try:
                    terms = services.terms_for(p).as_dict()
                except services.DealRuleBroken as e:
                    reason = str(e.detail)
            rows.append({"product": p, "stock": p.stock_total, "terms": terms, "reason": reason})
        return Response({"products": EligibleSerializer(rows, many=True).data, "per_order_limit": s.per_order_limit,
                         "max_days": s.max_days, "funding": s.funding, "funding_label": s.get_funding_display()})


# ------------------------------------------------------------------ staff

class AddDealSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    units = serializers.IntegerField(min_value=1, max_value=services.MAX_UNITS)
    starts_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    ends_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    per_order_limit = serializers.IntegerField(min_value=1, max_value=10, required=False, allow_null=True, default=None)


class DecisionSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ManageDealViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Every $2 deal. `?status=` filters (submitted, approved, live, ...), `?q=` searches the piece and store."""

    serializer_class = StaffDealSerializer
    permission_classes = [HasCapability(Capability.DEALS_MANAGE)]

    def get_queryset(self):
        qs = _deals()
        if self.action == "list":
            status = self.request.query_params.get("status", "")
            if status in DealStatus.values:
                qs = qs.filter(status=status)
            if q := self.request.query_params.get("q", "").strip():
                qs = qs.filter(Q(product__name__icontains=q) | Q(product__style_code__icontains=q)
                               | Q(seller__seller_profile__store_name__icontains=q))
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str), OpenApiParameter("q", str)])
    def list(self, request, *args, **kwargs):
        res = super().list(request, *args, **kwargs)
        res.data["counts"] = dict(Deal.objects.values_list("status").annotate(n=Count("id")))
        return res

    @extend_schema(request=AddDealSerializer, responses={201: StaffDealSerializer})
    def create(self, request):
        """Put a piece in the $2 Edit straight away. VEYRA pays the whole discount; the seller is paid in full."""
        d = _body(AddDealSerializer, request)
        deal = services.add(get_object_or_404(Product, pk=d["product"]), request.user, units=d["units"], starts_at=d["starts_at"],
                            ends_at=d["ends_at"], per_order_limit=d["per_order_limit"])
        return Response(StaffDealSerializer(_deals().get(pk=deal.pk)).data, status=201)

    def _decide(self, request, pk, fn, reason=True):
        d = _body(DecisionSerializer, request)
        fn(self.get_object(), request.user, d["reason"])
        return Response(StaffDealSerializer(_deals().get(pk=pk)).data)

    @extend_schema(request=DecisionSerializer, responses=StaffDealSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, pk, services.approve)

    @extend_schema(request=DecisionSerializer, responses=StaffDealSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, pk, services.reject)

    @extend_schema(request=DecisionSerializer, responses=StaffDealSerializer)
    @action(detail=True, methods=["post"])
    def remove(self, request, pk=None):
        return self._decide(request, pk, services.remove)

    @extend_schema(responses=inline_serializer("DealPerformance", {
        "live": serializers.IntegerField(), "waiting": serializers.IntegerField(), "units_sold": serializers.IntegerField(),
        "revenue": money(), "seller_earned": money(), "veyra_funded": money(), "seller_funded": money()}))
    @action(detail=False, methods=["get"])
    def performance(self, request):
        """Sales across the whole $2 Edit (paid orders), and who paid for the discounts."""
        from apps.promotions.offers import live_deals

        rows = services.with_sales(Deal.objects.all())
        keys = ["units_sold", "revenue", "seller_earned", "veyra_funded", "seller_funded"]
        totals = {k: sum((getattr(r, k) for r in rows), 0) for k in keys}
        return Response({"live": live_deals().count(), "waiting": Deal.objects.filter(status=DealStatus.SUBMITTED).count(), **totals})


class DealSettingsSerializer(serializers.ModelSerializer):
    funding_label = serializers.CharField(source="get_funding_display", read_only=True)

    class Meta:
        model = DealSettings
        fields = ["funding", "funding_label", "seller_share_percent", "per_order_limit", "max_days", "updated_at"]
        read_only_fields = ["updated_at"]


class DealSettingsView(APIView):
    """How new $2 deals are paid for. Staff who manage deals can read it; only Super Admins change it.
    Deals already submitted keep the terms they were agreed on."""

    def get_permissions(self):
        caps = [Capability.DEALS_MANAGE] if self.request.method == "GET" else [Capability.DEALS_MANAGE, Capability.SETTINGS_MANAGE]
        return [HasCapability(*caps)()]

    @extend_schema(responses=DealSettingsSerializer)
    def get(self, request):
        return Response(DealSettingsSerializer(DealSettings.current()).data)

    @extend_schema(request=DealSettingsSerializer, responses=DealSettingsSerializer)
    def put(self, request):
        body = DealSettingsSerializer(DealSettings.current(), data=request.data)
        body.is_valid(raise_exception=True)
        body.save(updated_by=request.user)
        return Response(body.data)
