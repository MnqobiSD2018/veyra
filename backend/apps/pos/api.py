"""The seller's till, at /api/v1/seller/pos/. Sellers and their store staff only, each to their own store."""

from datetime import date, timedelta

from django.db.models import Prefetch, Q
from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.catalogue.models import Category, Product, ProductColour, ProductStatus, ProductVariant
from apps.inventory.models import InventoryRecord
from apps.pricing.models import PricingStatus
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability as S

from . import receipt, services
from .models import PaymentMethod, Sale, SaleLine


def money(**kw):
    return serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, **kw)


# ------------------------------------------------------------------ products for the till

class TillVariantSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    size = serializers.CharField()
    sku = serializers.CharField()
    available = serializers.IntegerField()


class TillColourSerializer(serializers.Serializer):
    name = serializers.CharField()
    hex = serializers.CharField()
    photo_id = serializers.CharField(allow_blank=True)
    variants = TillVariantSerializer(many=True)


class TillProductSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    style_code = serializers.CharField()
    category = serializers.CharField()
    price = money()
    available = serializers.IntegerField()
    colours = TillColourSerializer(many=True)


def till_products(access, location, q: str = "", category: str = ""):
    """The store's products that have an approved price, with stock at this location. Not just published ones:
    a seller may sell in the shop what isn't listed online, but only at a price VEYRA approved."""
    qs = (Product.objects.filter(seller=access.store, pricing__status=PricingStatus.APPROVED, price__isnull=False)
          .exclude(status=ProductStatus.ARCHIVED).select_related("category").order_by("name"))
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(style_code__iexact=q) | Q(variants__sku__iexact=q)).distinct()
    if category:
        qs = qs.filter(Q(category__slug=category) | Q(category__parent__slug=category))
    return qs.prefetch_related(Prefetch("colours", queryset=ProductColour.objects.order_by("position").prefetch_related(
        "images", Prefetch("variants", queryset=ProductVariant.objects.order_by("size_position")))))


def shape(products, location) -> list[dict]:
    stock = {r.variant_id: r.available for r in InventoryRecord.objects.filter(
        location=location, variant__product__in=[p.pk for p in products])}
    out = []
    for p in products:
        colours = []
        for c in p.colours.all():
            image = next(iter(c.images.all()), None)
            colours.append({"name": c.name, "hex": c.hex, "photo_id": image.photo_id if image else "",
                            "variants": [{"id": v.pk, "size": v.size, "sku": v.sku, "available": max(stock.get(v.pk, 0), 0)}
                                         for v in c.variants.all()]})
        out.append({"id": p.pk, "name": p.name, "style_code": p.style_code, "category": p.category.name, "price": p.price,
                    "available": sum(v["available"] for c in colours for v in c["variants"]), "colours": colours})
    return out


class TillProductsView(APIView):
    """Products for the till, with live stock at the chosen location. Poll it to keep the till's stock fresh."""

    permission_classes = [HasStoreCapability(S.POS_SELL)]

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("category", str), OpenApiParameter("location", int),
                               OpenApiParameter("page", int)],
                   responses=inline_serializer("TillProducts", {"count": serializers.IntegerField(), "next": serializers.CharField(allow_null=True),
                                                                "results": TillProductSerializer(many=True)}))
    def get(self, request):
        p = request.query_params
        location = services.location_for(request.store, int(p["location"]) if p.get("location", "").isdigit() else None)
        qs = till_products(request.store, location, p.get("q", "").strip(), p.get("category", "").strip())
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(TillProductSerializer(shape(page, location), many=True).data)


SetupSerializer = inline_serializer("TillSetup", {
    "store": serializers.CharField(), "role": serializers.CharField(), "capabilities": serializers.ListField(child=serializers.CharField()),
    "locations": serializers.ListField(child=serializers.DictField()), "payment_methods": serializers.ListField(child=serializers.DictField()),
    "categories": serializers.ListField(child=serializers.DictField()),
})


class TillSetupView(APIView):
    """What the till needs to start: the store, the person's role, locations, payment methods and categories."""

    permission_classes = [HasStoreCapability()]

    @extend_schema(responses=SetupSerializer)
    def get(self, request):
        access = request.store
        from apps.inventory import services as inventory

        inventory.default_location(access.store)  # make sure the store has one
        cats = (Category.objects.filter(products__seller=access.store, products__pricing__status=PricingStatus.APPROVED)
                .distinct().order_by("name"))
        return Response({
            "store": access.store_name, "role": access.role, "capabilities": sorted(access.capabilities),
            "locations": [{"id": l.pk, "name": l.name, "is_default": l.is_default}
                          for l in access.store.inventory_locations.filter(is_active=True).order_by("-is_default", "name")],
            "payment_methods": [{"code": m.code, "name": m.name, "is_cash": m.is_cash, "asks_reference": m.asks_reference}
                                for m in PaymentMethod.objects.filter(is_active=True)],
            "categories": [{"slug": c.slug, "name": c.name} for c in cats],
        })


# ------------------------------------------------------------------ sales

class SaleLineInSerializer(serializers.Serializer):
    variant_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=services.MAX_UNITS_PER_LINE)
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2,
                                          help_text="The price the till showed. The sale is refused if it is no longer the approved price.")


class SaleInSerializer(serializers.Serializer):
    idempotency_key = serializers.UUIDField(help_text="Make one per sale, and send the same one when retrying it.")
    location = serializers.IntegerField(required=False)
    payment_method = serializers.CharField(max_length=30)
    payment_reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    amount_tendered = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True, default=None)
    customer_name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    customer_phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    lines = SaleLineInSerializer(many=True, allow_empty=False)


class SaleLineSerializer(serializers.ModelSerializer):
    unit_price = money()
    line_total = money()

    class Meta:
        model = SaleLine
        fields = ["product_name", "style_code", "sku", "colour", "size", "photo_id", "quantity", "unit_price", "line_total"]


class SaleSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display")
    cashier = serializers.SerializerMethodField()
    location = serializers.CharField(source="location.name")
    payment_method = serializers.CharField(source="payment_method.code")
    subtotal = money()
    total = money()
    amount_tendered = money(allow_null=True)
    change_given = money(allow_null=True)
    reversed_by = serializers.SerializerMethodField()
    lines = SaleLineSerializer(many=True)

    class Meta:
        model = Sale
        fields = ["number", "created_at", "status", "status_label", "cashier", "location", "currency", "subtotal", "total", "units",
                  "payment_method", "payment_method_name", "payment_reference", "amount_tendered", "change_given", "customer_name",
                  "customer_phone", "reversed_at", "reversed_by", "reversal_reason", "stock_on_reversal", "lines"]

    def get_cashier(self, sale) -> str:
        return sale.cashier.get_full_name() or sale.cashier.email

    def get_reversed_by(self, sale) -> str | None:
        return (sale.reversed_by.get_full_name() or sale.reversed_by.email) if sale.reversed_by else None


class SaleListSerializer(SaleSerializer):
    class Meta(SaleSerializer.Meta):
        fields = ["number", "created_at", "status", "status_label", "cashier", "total", "units", "payment_method_name", "customer_name"]


class ReverseSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)
    stock = serializers.ChoiceField(choices=Sale.StockOnReversal.choices, help_text="What happened to the pieces.")
    confirm = serializers.BooleanField(help_text="Must be true: reversing a sale can't be undone.")


class SaleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Sales at the till. Cashiers see the sales they recorded; owners and managers see all of them."""

    lookup_field = "number"
    lookup_value_regex = r"R-[0-9A-Z-]+"
    filter_backends = []

    def get_permissions(self):
        if self.action == "reverse":
            return [HasStoreCapability(S.POS_REVERSE)()]
        return [HasStoreCapability(S.POS_SELL)()]

    def get_serializer_class(self):
        return SaleListSerializer if self.action == "list" else SaleSerializer

    def get_queryset(self):
        qs = services.visible_sales(self.request.store, self.request.user)
        if self.action != "list":
            return qs.prefetch_related("lines")
        p = self.request.query_params
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(number__icontains=q) | Q(customer_name__icontains=q) | Q(customer_phone__icontains=q)
                           | Q(payment_reference__iexact=q) | Q(lines__product_name__icontains=q) | Q(lines__sku__iexact=q)).distinct()
        for name, lookup in [("date_from", "created_at__date__gte"), ("date_to", "created_at__date__lte")]:
            try:
                qs = qs.filter(**{lookup: date.fromisoformat(p[name])}) if p.get(name) else qs
            except ValueError:
                pass
        if p.get("payment_method"):
            qs = qs.filter(payment_method__code=p["payment_method"])
        if p.get("status") in Sale.Status.values:
            qs = qs.filter(status=p["status"])
        return qs

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("date_from", OpenApiTypes.DATE),
                               OpenApiParameter("date_to", OpenApiTypes.DATE), OpenApiParameter("payment_method", str),
                               OpenApiParameter("status", str, enum=Sale.Status.values)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=SaleInSerializer, responses={201: SaleSerializer, 200: SaleSerializer})
    def create(self, request):
        """Record a sale. The stock leaves at once. Sending the same idempotency key again returns the first sale (200)."""
        body = SaleInSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        d = body.validated_data
        wanted = [services.Wanted(l["variant_id"], l["quantity"], l["unit_price"]) for l in d["lines"]]
        sale, created = services.record_sale(
            request.store, request.user, d["idempotency_key"], wanted, d["payment_method"], location_id=d.get("location"),
            payment_reference=d["payment_reference"], amount_tendered=d["amount_tendered"], customer_name=d["customer_name"],
            customer_phone=d["customer_phone"])
        sale = Sale.objects.prefetch_related("lines").select_related("cashier", "location", "payment_method", "reversed_by").get(pk=sale.pk)
        return Response(SaleSerializer(sale).data, status=201 if created else 200)

    @extend_schema(request=ReverseSerializer, responses=SaleSerializer)
    @action(detail=True, methods=["post"])
    def reverse(self, request, number=None):
        """Reverse a completed sale (a refund or a correction). It stays on record, marked reversed."""
        body = ReverseSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        if not body.validated_data["confirm"]:
            raise services.SaleRuleBroken("Confirm that you want to reverse this sale.")
        sale = services.reverse(request.store, self.get_object(), request.user, body.validated_data["reason"],
                                body.validated_data["stock"])
        return Response(SaleSerializer(self.get_queryset().get(pk=sale.pk)).data)

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def receipt(self, request, number=None):
        """The receipt as a PDF, to download or print."""
        sale = self.get_object()
        response = HttpResponse(receipt.pdf(sale), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="VEYRA-receipt-{sale.number}.pdf"'
        response["Cache-Control"] = "private, no-store"
        return response


class SummaryView(APIView):
    """Takings for a period, for end-of-day reconciliation. This is the store's money, not VEYRA's."""

    permission_classes = [HasStoreCapability(S.POS_REPORTS)]

    @extend_schema(parameters=[OpenApiParameter("date_from", OpenApiTypes.DATE), OpenApiParameter("date_to", OpenApiTypes.DATE)],
                   responses=inline_serializer("TillSummary", {"transactions": serializers.IntegerField(), "gross": money(),
                                                               "units": serializers.IntegerField()}))
    def get(self, request):
        today = timezone.localdate()
        try:
            start = date.fromisoformat(request.query_params.get("date_from") or today.isoformat())
            end = date.fromisoformat(request.query_params.get("date_to") or start.isoformat())
        except ValueError:
            start = end = today
        if end < start or (end - start) > timedelta(days=366):
            end = start
        return Response(services.summary(request.store, start, end))
