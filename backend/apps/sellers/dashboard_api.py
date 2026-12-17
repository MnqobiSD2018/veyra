"""The seller dashboard's API, under /api/v1/seller/. Every query is limited to the signed-in person's own store."""

from decimal import Decimal

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalogue import listing
from apps.catalogue import services as catalogue
from apps.catalogue.models import Product, ProductStatus
from apps.imaging.models import PhotoStatus
from apps.payments.models import Refund
from apps.pricing.models import PriceRequest
from apps.promotions.models import CampaignItem, CampaignStatus
from apps.stores.permissions import HasStoreCapability
from apps.stores.roles import StoreCapability as C

from . import dashboard
from .models import SellerProfile

ANY = HasStoreCapability()
Dict = serializers.DictField
S = ProductStatus


class OverviewView(APIView):
    """The dashboard's first page. Sections the person's role doesn't allow are left out."""

    permission_classes = [ANY]

    @extend_schema(responses=inline_serializer("SellerOverview", {
        "store": serializers.CharField(), "role": serializers.CharField(), "products": Dict(required=False),
        "stock": Dict(required=False), "online": Dict(required=False), "in_store": Dict(required=False),
        "money": Dict(required=False), "rating": Dict(required=False),
        "recent_orders": serializers.ListField(child=Dict(), required=False),
        "low_stock": serializers.ListField(child=Dict(), required=False),
    }))
    def get(self, request):
        access = request.store
        out = dashboard.overview(access)
        if access.can(C.ORDERS_FULFIL):
            out["recent_orders"] = [{"id": s.pk, "number": s.number, "status": s.status, "status_label": s.get_status_display(),
                                     "paid_at": s.order.paid_at, "units": sum(line.quantity for line in s.lines.all()),
                                     **({"seller_payable": s.seller_payable} if access.can(C.FINANCE_VIEW) else {})}
                                    for s in dashboard.recent_orders(access.store).prefetch_related("lines")]
        if "stock" in out:
            from django.db.models import F

            from apps.inventory.models import InventoryRecord

            low = (InventoryRecord.objects.filter(location__owner=access.store, variant__product__seller=access.store,
                                                  on_hand__lte=F("reserved") + F("reorder_threshold"))
                   .exclude(variant__product__status=S.ARCHIVED)
                   .select_related("variant__product", "variant__colour").order_by("on_hand")[:6])
            out["low_stock"] = [{"id": r.pk, "product": r.variant.product.name, "colour": r.variant.colour.name, "size": r.variant.size,
                                 "available": r.on_hand - r.reserved, "threshold": r.reorder_threshold} for r in low]
        return Response(out)


class AnalyticsView(APIView):
    permission_classes = [HasStoreCapability(C.FINANCE_VIEW)]

    @extend_schema(parameters=[OpenApiParameter("period", str, enum=list(dashboard.PERIODS))],
                   responses=inline_serializer("SellerAnalytics", {
                       "period": serializers.CharField(), "start": serializers.DateField(), "end": serializers.DateField(),
                       "online": Dict(), "in_store": Dict(), "series": serializers.ListField(child=Dict()),
                       "top_products": serializers.ListField(child=Dict())}))
    def get(self, request):
        return Response(dashboard.analytics(request.store.store, request.query_params.get("period", "30d")))


class EarningsView(APIView):
    permission_classes = [HasStoreCapability(C.FINANCE_VIEW)]

    @extend_schema(responses=inline_serializer("SellerEarnings", {
        "online_units": serializers.IntegerField(), "pos_units": serializers.IntegerField(),
        "online_supplier_earnings": serializers.DecimalField(12, 2), "pos_turnover": serializers.DecimalField(12, 2),
        "awaiting_settlement": serializers.DecimalField(12, 2), "available": serializers.DecimalField(12, 2),
        "in_payout": serializers.DecimalField(12, 2), "paid": serializers.DecimalField(12, 2), "refunds": Dict(),
        "owed_to_veyra": serializers.DecimalField(12, 2),
        "refund_list": serializers.ListField(child=Dict())}))
    def get(self, request):
        out = dashboard.earnings(request.store.store)
        out["refund_list"] = [{"number": r.number, "order": r.suborder.number, "amount": r.amount, "reason": r.reason,
                               "status": r.status, "status_label": r.get_status_display(), "created_at": r.created_at}
                              for r in Refund.objects.filter(suborder__seller=request.store.store).select_related("suborder")
                              .order_by("-created_at")[:50]]
        return Response(out)


class SellerReviewSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    product = serializers.CharField(source="product.name")
    product_slug = serializers.CharField(source="product.slug")
    rating = serializers.IntegerField()
    title = serializers.CharField()
    body = serializers.CharField()
    display_name = serializers.CharField()
    colour = serializers.CharField()
    size = serializers.CharField()
    published_at = serializers.DateTimeField()


class ReviewsView(APIView):
    """Published reviews of the store's products. Customers' names are shown as they are on the site."""

    permission_classes = [HasStoreCapability(C.PRODUCTS_MANAGE)]

    @extend_schema(parameters=[OpenApiParameter("stars", int, enum=[1, 2, 3, 4, 5])],
                   responses=inline_serializer("SellerReviews", {"rating": Dict(), "results": SellerReviewSerializer(many=True)}))
    def get(self, request):
        from apps.reviews.services import seller_rating

        qs = dashboard.reviews(request.store.store, request.query_params.get("stars"))[:100]
        return Response({"rating": seller_rating(request.store.store), "results": SellerReviewSerializer(qs, many=True).data})


class StoreSettingsInputSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=1000, allow_blank=True)
    phone = serializers.RegexField(r"^\+?[0-9 ()-]{7,20}$", error_messages={"invalid": "Enter a phone number, e.g. 0771 234 567."})
    city = serializers.CharField(max_length=60)
    address = serializers.CharField(max_length=200)


class StoreSettingsView(APIView):
    """What customers see about the store, and how VEYRA reaches it. The name and business details change through support,
    because they were checked when the store was approved."""

    permission_classes = [HasStoreCapability(C.STORE_SETTINGS)]

    def _out(self, p: SellerProfile) -> dict:
        return {"store_name": p.store_name, "slug": p.slug, "description": p.description, "phone": p.phone, "city": p.city,
                "address": p.address, "business_type": p.get_business_type_display(), "business_name": p.business_name,
                "approved_at": p.approved_at, "email": p.user.email}

    @extend_schema(responses=inline_serializer("StoreSettings", {
        "store_name": serializers.CharField(), "slug": serializers.CharField(), "description": serializers.CharField(),
        "phone": serializers.CharField(), "city": serializers.CharField(), "address": serializers.CharField(),
        "business_type": serializers.CharField(), "business_name": serializers.CharField(),
        "approved_at": serializers.DateTimeField(allow_null=True), "email": serializers.CharField()}))
    def get(self, request):
        return Response(self._out(request.store.store.seller_profile))

    @extend_schema(request=StoreSettingsInputSerializer, responses=inline_serializer("StoreSettingsSaved", {"store_name": serializers.CharField()}))
    def put(self, request):
        body = StoreSettingsInputSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        p = request.store.store.seller_profile
        for k, v in body.validated_data.items():
            setattr(p, k, v.strip())
        p.save(update_fields=[*body.validated_data, "updated_at"])
        return Response(self._out(p))


class PromotionsView(APIView):
    """VEYRA's sales that include the store's pieces. VEYRA pays for the discount, so the seller is paid in full."""

    permission_classes = [HasStoreCapability(C.PRODUCTS_MANAGE)]

    @extend_schema(responses=inline_serializer("SellerPromotions", {"campaigns": serializers.ListField(child=Dict())}))
    def get(self, request):
        items = (CampaignItem.objects.filter(product__seller=request.store.store)
                 .exclude(campaign__status__in=[CampaignStatus.DRAFT]).select_related("campaign", "product")
                 .order_by("-campaign__starts_at"))
        by: dict[int, dict] = {}
        for it in items:
            c = it.campaign
            row = by.setdefault(c.pk, {"id": c.pk, "name": c.name, "kind": c.get_kind_display(), "status": c.status,
                                       "status_label": c.get_status_display(), "starts_at": c.starts_at, "ends_at": c.ends_at,
                                       "products": []})
            row["products"].append({"id": it.product_id, "name": it.product.name,
                                    "sale_price": it.sale_price, "regular_price": it.regular_price})
        return Response({"campaigns": list(by.values())[:50]})


# ------------------------------------------------------------------ listings

def _pricing(p: Product) -> dict:
    pr = getattr(p, "pricing", None)
    pending = next((r for r in p.price_requests.all() if r.status == PriceRequest.Status.PENDING), None)
    requests = sorted(p.price_requests.all(), key=lambda r: (r.created_at, r.pk), reverse=True)
    last = requests[0] if requests else None
    return {
        "submitted_supplier_price": pending.supplier_price if pending else (p.draft_supplier_price if p.draft_supplier_price is not None
                                                                            else (last.supplier_price if last else None)),
        "status": ("pending" if pending else (pr.status if pr else ("draft" if p.draft_supplier_price is not None else "none"))),
        "status_label": ("Price under review" if pending else (pr.get_status_display() if pr else
                                                               ("Sent for review when you submit" if p.draft_supplier_price is not None else "No price yet"))),
        "retail_price": pr.retail_price if pr and pr.status != "awaiting" else None,
        "payable_per_unit": pr.supplier_price if pr and pr.status != "awaiting" else None,
        "rejected_note": last.review_note if last and last.status == PriceRequest.Status.REJECTED else "",
    }


def _cover(p: Product):
    for c in p.colours.all():
        for img in c.images.all():
            return img.photo_id
    return None


def _actions(p: Product) -> list[str]:
    out = []
    if p.status in {S.DRAFT, S.REJECTED}:
        out.append("submit")
    if p.status in {S.APPROVED, S.PUBLISHED}:
        out.append("archive")
    if p.status == S.ARCHIVED:
        out.append("return_to_draft")
        if p.published_at:
            out.append("publish")
    return out


def _row(p: Product, figures: dict, stock: dict) -> dict:
    photos = [x for x in p.photos.all() if x.status != PhotoStatus.REMOVED]
    return {
        "id": p.pk, "name": p.name, "style_code": p.style_code, "slug": p.slug, "status": p.status,
        "status_label": p.get_status_display(), "review_note": p.review_note, "category": p.category.name,
        "cover": _cover(p), "colours": len(p.colours.all()), "updated_at": p.updated_at,
        "pricing": _pricing(p), **figures.get(p.pk, {}), "stock": stock.get(p.pk, {}),
        "photos_waiting": sum(x.status in {PhotoStatus.PENDING_PROCESSING, PhotoStatus.PROCESSING, PhotoStatus.PROCESSED,
                                           PhotoStatus.PENDING_MODERATION, PhotoStatus.FAILED} for x in photos),
        "photos_rejected": sum(x.status == PhotoStatus.REJECTED for x in photos),
        "actions": _actions(p),
    }


def _detail(p: Product) -> dict:
    from apps.inventory.models import InventoryRecord

    on_hand = {r["variant_id"]: r for r in InventoryRecord.objects.filter(variant__product=p, location__owner=p.seller)
               .values("variant_id", "on_hand", "reserved", "damaged")}
    unit = p.measurement_unit
    chart = p.size_chart
    if chart is None:
        mode = "default"
    elif chart.owner_id == p.seller_id and chart.products.exclude(pk=p.pk).count() == 0:
        mode = "custom"
    else:
        mode = "existing"
    fresh = p.status == S.DRAFT and p.submitted_at is None
    return {
        "id": p.pk, "name": p.name, "style_code": p.style_code, "slug": p.slug, "status": p.status,
        "status_label": p.get_status_display(), "review_note": p.review_note, "fresh": fresh,
        "category": p.category_id, "group": p.category.group, "brand": p.brand.name, "department": p.department,
        "product_type": p.product_type, "description": p.description, "material": p.material, "tags": p.tags or [],
        "cost_price": p.cost_price, "pricing": _pricing(p),
        "colours": [{"id": c.pk, "name": c.name, "hex": c.hex, "photos": len(c.images.all()),
                     "sizes": [{"id": v.pk, "size": v.size, "sku": v.sku,
                                "stock": v.planned_stock if fresh else on_hand.get(v.pk, {}).get("on_hand", 0),
                                "reserved": on_hand.get(v.pk, {}).get("reserved", 0)}
                               for v in c.variants.all()]} for c in p.colours.all()],
        "measurement_unit": unit,
        "measurements": [{"size": m.size, "name": m.name,
                          "value": (m.value_cm / listing.CM_PER_INCH).quantize(Decimal("0.1")) if unit == "in" else m.value_cm}
                         for m in p.measurements.all()],
        "size_chart": {"mode": mode, "id": chart.pk if chart else None, "columns": chart.columns if chart else [],
                       "rows": chart.rows if chart else [], "note": chart.note if chart else ""},
        "weight_g": p.weight_g, "package_length_cm": p.package_length_cm, "package_width_cm": p.package_width_cm,
        "package_height_cm": p.package_height_cm, "dispatch_days": p.dispatch_days, "fulfilment_note": p.fulfilment_note,
        "actions": _actions(p), "missing": catalogue.missing_for_review(p, waiting_photos_count=True),
    }


ListingInput = inline_serializer("ListingInput", {
    "name": serializers.CharField(), "category": serializers.IntegerField(), "brand": serializers.CharField(required=False),
    "department": serializers.CharField(), "product_type": serializers.CharField(required=False),
    "description": serializers.CharField(), "material": serializers.CharField(required=False),
    "tags": serializers.ListField(child=serializers.CharField(), required=False),
    "supplier_price": serializers.DecimalField(10, 2, required=False), "cost_price": serializers.DecimalField(10, 2, required=False),
    "colours": serializers.ListField(child=Dict()), "measurement_unit": serializers.CharField(required=False),
    "measurements": serializers.ListField(child=Dict(), required=False), "size_chart": Dict(required=False),
    "weight_g": serializers.IntegerField(required=False), "dispatch_days": serializers.IntegerField(required=False),
})
ListingDetail = inline_serializer("ListingDetail", {"id": serializers.IntegerField(), "name": serializers.CharField(),
                                                    "status": serializers.CharField(), "colours": serializers.ListField(child=Dict())})
_ID = extend_schema(parameters=[OpenApiParameter("id", int, OpenApiParameter.PATH, description="Product id")])


@_ID
class ListingViewSet(viewsets.ViewSet):
    """The store's products: list them with their prices, stock and sales; create and edit them; submit, archive or restore."""

    permission_classes = [HasStoreCapability(C.PRODUCTS_MANAGE)]

    def _qs(self):
        return Product.objects.filter(seller=self.request.store.store)

    def _get(self, pk) -> Product:
        return get_object_or_404(self._qs().select_related("category", "brand", "size_chart", "pricing")
                                 .prefetch_related("colours__images", "colours__variants", "measurements"), pk=pk)

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("status", str, enum=list(S.values))],
                   responses=inline_serializer("SellerListings", {"counts": Dict(), "results": serializers.ListField(child=Dict())}))
    def list(self, request):
        qs = (self._qs().select_related("category", "pricing")
              .prefetch_related("colours__images", "photos", "price_requests").order_by("-updated_at"))
        q = request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(style_code__icontains=q))
        status = request.query_params.get("status", "")
        counts = dashboard.products(request.store.store)
        if status in S.values:
            qs = qs.filter(status=status)
        rows = list(qs[:200])
        ids = [p.pk for p in rows]
        figures = dashboard.product_figures(request.store.store, ids)
        stock = dashboard.stock_for(request.store.store, ids)
        return Response({"counts": counts, "results": [_row(p, figures, stock) for p in rows]})

    @extend_schema(responses=inline_serializer("ListingOptions", {"categories": serializers.ListField(child=Dict()),
                                                                  "size_presets": Dict(), "measurements": Dict()}))
    @action(detail=False, methods=["get"])
    def options(self, request):
        return Response(listing.options(request.store.store))

    @extend_schema(responses=ListingDetail)
    def retrieve(self, request, pk=None):
        return Response(_detail(self._get(pk)))

    @extend_schema(request=ListingInput, responses={201: ListingDetail})
    def create(self, request):
        p = listing.save(request.store.store, request.user, request.data)
        return Response(_detail(self._get(p.pk)), status=201)

    @extend_schema(request=ListingInput, responses=ListingDetail)
    def update(self, request, pk=None):
        p = self._get(pk)
        p = listing.save(request.store.store, request.user, request.data, p)
        return Response(_detail(self._get(p.pk)))

    @extend_schema(request=None, responses=ListingDetail, operation_id="seller_listings_act",
                   parameters=[OpenApiParameter("verb", str, OpenApiParameter.PATH, enum=["submit", "archive", "publish", "return_to_draft"])])
    @action(detail=True, methods=["post"], url_path=r"(?P<verb>submit|archive|publish|return_to_draft)")
    def act(self, request, pk=None, verb=None):
        p = self._get(pk)
        if verb not in _actions(p):
            raise catalogue.TransitionNotAllowed(f"A product that is {p.get_status_display().lower()} can’t be changed that way.")
        catalogue.transition(p, verb, request.user)
        if verb == "publish":
            Product.objects.filter(pk=p.pk).update(updated_at=timezone.now())
        return Response(_detail(self._get(pk)))
