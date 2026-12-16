"""Campaigns, flash sales and coupons for staff, and what's running for the shop's banners."""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_field, inline_serializer
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import HasCapability
from apps.accounts.roles import Capability
from apps.catalogue.models import Product

from . import coupons as services_codes
from . import offers, services
from .models import Campaign, CampaignItem, CampaignKind, CampaignStatus, Coupon


def money(**kw):
    return serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, **kw)


def _body(cls, request, **kw):
    body = cls(data=request.data, **kw)
    body.is_valid(raise_exception=True)
    return body.validated_data


# ------------------------------------------------------------------ what's on (public)

class LiveCampaignSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campaign
        fields = ["slug", "name", "kind", "headline", "subheading", "starts_at", "ends_at"]


class LivePromotionsView(APIView):
    """Running campaigns with a banner, and how many pieces are in the $2 Edit now."""

    permission_classes = [AllowAny]

    @extend_schema(responses=inline_serializer("LivePromotions", {
        "campaigns": LiveCampaignSerializer(many=True), "two_dollar_edit": serializers.IntegerField()}))
    def get(self, request):
        from apps.catalogue.services import storefront_products

        now = timezone.now()
        running = Campaign.objects.filter(status=CampaignStatus.SCHEDULED, starts_at__lte=now, ends_at__gt=now).exclude(headline="")
        deals = offers.annotate(storefront_products()).filter(deal_price__isnull=False, stock_total__gt=0).count()
        return Response({"campaigns": LiveCampaignSerializer(running.order_by("ends_at"), many=True).data, "two_dollar_edit": deals})


# ------------------------------------------------------------------ campaigns (staff)

class CampaignItemSerializer(serializers.ModelSerializer):
    product = serializers.SerializerMethodField()
    sale_price = money()
    regular_price = money()
    supplier_price = serializers.SerializerMethodField(help_text="What the seller is owed per unit: below it, VEYRA sells at a loss.")

    class Meta:
        model = CampaignItem
        fields = ["id", "product", "sale_price", "regular_price", "supplier_price", "added_at"]

    def get_product(self, i) -> dict:
        return {"id": i.product_id, "name": i.product.name, "style_code": i.product.style_code, "slug": i.product.slug}

    def get_supplier_price(self, i) -> float | None:
        pricing = getattr(i.product, "pricing", None)
        return float(pricing.supplier_price) if pricing and pricing.supplier_price is not None else None


class CampaignResultsSerializer(serializers.Serializer):
    units_sold = serializers.IntegerField()
    revenue = money()
    discounts_paid_by_veyra = money()
    coupon_orders = serializers.IntegerField()
    coupon_discounts = money()


class CampaignSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    running = serializers.BooleanField(source="is_running", read_only=True)
    items = CampaignItemSerializer(many=True, read_only=True)
    results = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = ["id", "name", "slug", "kind", "status", "status_label", "running", "headline", "subheading", "starts_at",
                  "ends_at", "items", "results", "created_at"]
        read_only_fields = ["slug", "status"]

    @extend_schema_field(CampaignResultsSerializer)
    def get_results(self, c) -> dict:
        return services.campaign_results(c)


class ItemSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    sale_price = serializers.DecimalField(max_digits=10, decimal_places=2)


class ManageCampaignViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
                            viewsets.GenericViewSet):
    """Campaigns and flash sales. Created as drafts; scheduled to run between their start and end, then end by themselves."""

    serializer_class = CampaignSerializer
    permission_classes = [HasCapability(Capability.PROMOTIONS_MANAGE)]
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        qs = Campaign.objects.prefetch_related("items__product__pricing")
        if (status := self.request.query_params.get("status")) in CampaignStatus.values:
            qs = qs.filter(status=status)
        return qs

    @extend_schema(parameters=[OpenApiParameter("status", str)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.instance = services.create_campaign(self.request.user, **serializer.validated_data)

    def perform_update(self, serializer):
        serializer.instance = services.update_campaign(serializer.instance, **serializer.validated_data)

    def _fresh(self, pk):
        return Response(CampaignSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(request=ItemSerializer, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def items(self, request, pk=None):
        """Add a piece at a sale price. VEYRA pays the difference: the seller is paid in full."""
        d = _body(ItemSerializer, request)
        services.add_item(self.get_object(), get_object_or_404(Product, pk=d["product"]), d["sale_price"], request.user)
        return self._fresh(pk)

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"], url_path=r"items/(?P<item>\d+)/remove")
    def remove_item(self, request, pk=None, item=None):
        services.remove_item(self.get_object(), int(item))
        return self._fresh(pk)

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def schedule(self, request, pk=None):
        services.schedule(self.get_object(), request.user)
        return self._fresh(pk)

    @extend_schema(request=None, responses=CampaignSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        services.cancel(self.get_object(), request.user)
        return self._fresh(pk)


# ------------------------------------------------------------------ coupons (staff)

class CouponSerializer(serializers.ModelSerializer):
    value = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False)
    max_discount = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False, required=False, allow_null=True)
    min_subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False, required=False)
    times_used = serializers.IntegerField(read_only=True, default=0)
    discount_given = money(read_only=True, default=0)

    class Meta:
        model = Coupon
        fields = ["id", "code", "description", "kind", "value", "max_discount", "min_subtotal", "starts_at", "ends_at",
                  "usage_limit", "per_customer_limit", "first_order_only", "is_active", "campaign", "times_used",
                  "discount_given", "created_at"]

    def validate_code(self, v):
        v = v.strip().upper()
        if not services_codes.CODE.match(v):
            raise serializers.ValidationError("Use 3 to 30 letters, numbers or dashes.")
        if Coupon.objects.filter(code__iexact=v).exclude(pk=getattr(self.instance, "pk", None)).exists():
            raise serializers.ValidationError("That code is already in use.")
        return v

    def validate(self, attrs):
        services.check_coupon(attrs, self.instance)
        if self.instance is not None and "code" in attrs and attrs["code"] != self.instance.code \
                and self.instance.orders.exists():
            raise serializers.ValidationError({"code": ["This code has been used, so it can’t be renamed."]})
        return attrs


class ManageCouponViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
                          viewsets.GenericViewSet):
    """Coupon codes. VEYRA pays for them and they never apply to $2 Edit or flash-sale pieces. Switch one off with
    `is_active: false`; a used code is never deleted, so its orders still show it."""

    serializer_class = CouponSerializer
    permission_classes = [HasCapability(Capability.PROMOTIONS_MANAGE)]
    http_method_names = ["get", "post", "patch"]

    def get_queryset(self):
        return services.coupon_usage(Coupon.objects.all())

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
