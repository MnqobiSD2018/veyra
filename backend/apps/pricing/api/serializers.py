from decimal import Decimal

from rest_framework import serializers

from ..models import Currency, MarkupRule, MarkupType, PriceHistory, PriceRequest, ProductPricing


def money(**kw):
    return serializers.DecimalField(max_digits=10, decimal_places=2, coerce_to_string=False, **kw)


class PriceRequestSerializer(serializers.ModelSerializer):
    """A request as staff see it, with the markup VEYRA would propose."""

    product_id = serializers.IntegerField(source="product.pk", read_only=True)
    product = serializers.CharField(source="product.name", read_only=True)
    style_code = serializers.CharField(source="product.style_code", read_only=True)
    seller = serializers.CharField(source="product.seller.email", default=None, read_only=True)
    submitted_by = serializers.CharField(source="submitted_by.email", default=None, read_only=True)
    reviewed_by = serializers.CharField(source="reviewed_by.email", default=None, read_only=True)
    supplier_price = money(read_only=True)
    calculated_retail = money(read_only=True)
    final_retail = money(read_only=True)
    compare_at_price = money(read_only=True)
    markup_value = money(read_only=True)
    current_retail = money(source="product.price", read_only=True, allow_null=True)
    proposed = serializers.SerializerMethodField()

    class Meta:
        model = PriceRequest
        fields = ["id", "product_id", "product", "style_code", "seller", "status", "currency", "supplier_price", "supplier_note",
                  "submitted_by", "created_at", "current_retail", "proposed", "markup_type", "markup_value", "calculated_retail",
                  "final_retail", "compare_at_price", "override_reason", "review_note", "effective_at", "reviewed_by", "reviewed_at"]

    def get_proposed(self, req) -> dict | None:
        if req.status != PriceRequest.Status.PENDING:
            return None
        from ..services import calculate, proposed_markup

        kind, value = proposed_markup(req.product.category)
        q = calculate(req.supplier_price, kind, value)
        return {"markup_type": kind, "markup_value": q.markup_value, "retail_price": q.retail_price,
                "markup_amount": q.markup_amount, "margin_percent": q.margin_percent}


class ApproveSerializer(serializers.Serializer):
    markup_type = serializers.ChoiceField(choices=MarkupType.choices)
    markup_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))
    final_retail = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True,
                                            help_text="Only to override the calculated price; needs override_reason.")
    override_reason = serializers.CharField(required=False, allow_blank=True, max_length=300)
    compare_at_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    effective_at = serializers.DateTimeField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class NoteSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=500)


class ReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class QuoteRequestSerializer(serializers.Serializer):
    supplier_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    markup_type = serializers.ChoiceField(choices=MarkupType.choices)
    markup_value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"))


class QuoteSerializer(serializers.Serializer):
    supplier_price = money()
    markup_type = serializers.CharField()
    markup_value = money()
    retail_price = money()
    markup_amount = money()
    margin_percent = serializers.DecimalField(max_digits=6, decimal_places=1, coerce_to_string=False)


class SupplierPriceSerializer(serializers.Serializer):
    """What a seller (or staff, for VEYRA's own stock) may submit. There is no retail price or markup field."""

    supplier_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("100000"))
    currency = serializers.ChoiceField(choices=Currency.choices, default=Currency.USD)
    note = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ProductPricingSerializer(serializers.ModelSerializer):
    product_id = serializers.IntegerField(source="product.pk", read_only=True)
    product = serializers.CharField(source="product.name", read_only=True)
    style_code = serializers.CharField(source="product.style_code", read_only=True)
    product_status = serializers.CharField(source="product.status", read_only=True)
    seller = serializers.CharField(source="product.seller.email", default=None, read_only=True)
    approved_by = serializers.CharField(source="approved_by.email", default=None, read_only=True)
    supplier_price = money(allow_null=True)
    markup_value = money(allow_null=True)
    markup_amount = money(allow_null=True)
    retail_price = money(allow_null=True)
    compare_at_price = money(allow_null=True)
    margin_percent = serializers.DecimalField(max_digits=6, decimal_places=1, coerce_to_string=False, allow_null=True)
    pending_request = serializers.SerializerMethodField()

    class Meta:
        model = ProductPricing
        fields = ["product_id", "product", "style_code", "product_status", "seller", "status", "currency", "supplier_price",
                  "markup_type", "markup_value", "markup_amount", "retail_price", "compare_at_price", "margin_percent",
                  "effective_from", "approved_at", "approved_by", "suspended_reason", "pending_request"]

    def get_pending_request(self, p) -> int | None:
        return next((r.pk for r in p.product.price_requests.all() if r.status == PriceRequest.Status.PENDING), None)


class HistorySerializer(serializers.ModelSerializer):
    user = serializers.CharField(source="user.email", default=None)
    supplier_price = money(allow_null=True)
    markup_value = money(allow_null=True)
    markup_amount = money(allow_null=True)
    retail_price = money(allow_null=True)
    compare_at_price = money(allow_null=True)

    class Meta:
        model = PriceHistory
        fields = ["id", "event", "currency", "supplier_price", "markup_type", "markup_value", "markup_amount", "retail_price",
                  "compare_at_price", "effective_from", "reason", "request", "user", "created_at"]


class MarkupRuleSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", default=None, read_only=True)
    value = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0"), coerce_to_string=False)

    class Meta:
        model = MarkupRule
        fields = ["id", "name", "category", "category_name", "markup_type", "value", "is_active"]

    def validate(self, data):
        kind = data.get("markup_type", getattr(self.instance, "markup_type", MarkupType.PERCENT))
        if kind == MarkupType.PERCENT and data.get("value", Decimal("0")) > 1000:
            raise serializers.ValidationError({"value": "A percentage markup must be between 0 and 1000."})
        category = data.get("category", getattr(self.instance, "category", None))
        clash = MarkupRule.objects.filter(category=category)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError({"category": "There is already a rule for this category." if category
                                               else "There is already a default rule."})
        return data


class SellerPricingSerializer(serializers.Serializer):
    """What a seller sees about their own product: their price, its status and what they are paid. No markup settings or margins."""

    status = serializers.CharField()
    currency = serializers.CharField()
    supplier_price = money(allow_null=True, help_text="The approved supplier price: what you receive per unit sold.")
    payable_per_unit = money(allow_null=True)
    retail_price = money(allow_null=True, help_text="VEYRA's retail price, for reference. Set by VEYRA.")
    pending_supplier_price = money(allow_null=True)
    last_request = serializers.DictField(allow_null=True)
