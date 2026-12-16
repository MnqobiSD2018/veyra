from datetime import datetime, timedelta
from decimal import Decimal

from rest_framework import serializers

from apps.payments import providers

from .. import services
from ..models import Order, OrderEvent, OrderLine, SellerOrder


def money(**kw):
    return serializers.DecimalField(max_digits=12, decimal_places=2, coerce_to_string=False, **kw)


def working_days_after(start, days: int):
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() != 6:  # Sundays don't count
            days -= 1
    return d


# ------------------------------------------------------------------ checkout

class CheckoutSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=120)
    phone = serializers.CharField(max_length=20)
    address_line1 = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    suburb = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=80)
    instructions = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    delivery_method = serializers.CharField(max_length=30)
    payment_method = serializers.CharField(max_length=20)
    expected_total = serializers.DecimalField(max_digits=12, decimal_places=2,
                                              help_text="The total the shopper was shown. The order is refused if it differs.")


class CheckoutQuoteRequestSerializer(serializers.Serializer):
    city = serializers.CharField(max_length=80)
    delivery_method = serializers.CharField(max_length=30)


class QuotePartSerializer(serializers.Serializer):
    seller_name = serializers.CharField()
    items = serializers.IntegerField()
    subtotal = money()
    delivery_fee = money()
    free_delivery = serializers.BooleanField(source="free_by_threshold")


class CheckoutQuoteSerializer(serializers.Serializer):
    parts = QuotePartSerializer(many=True)
    subtotal = money()
    delivery_total = money()
    total = money()
    notices = serializers.ListField(child=serializers.CharField())


# ------------------------------------------------------------------ customer view

class CustomerLineSerializer(serializers.ModelSerializer):
    product_id = serializers.SerializerMethodField()
    unit_price = money(source="unit_retail_price")
    line_total = money()

    class Meta:
        model = OrderLine
        fields = ["product_id", "product_slug", "product_name", "colour", "size", "quantity", "unit_price", "line_total", "photo_id"]

    def get_product_id(self, line) -> str | None:
        return str(line.product_id) if line.product_id else None


class ShipmentSerializer(serializers.ModelSerializer):
    stage = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display")
    subtotal = money()
    delivery_fee = money()
    estimated = serializers.SerializerMethodField()
    lines = CustomerLineSerializer(many=True)

    class Meta:
        model = SellerOrder
        fields = ["number", "seller_name", "status", "status_label", "stage", "subtotal", "delivery_fee", "estimated", "courier",
                  "tracking_reference", "accepted_at", "dispatched_at", "delivered_at", "lines"]

    def get_stage(self, sub) -> str:
        return services.SUB_STAGE[sub.status]

    def get_estimated(self, sub) -> datetime | None:
        if sub.delivered_at or sub.status == SellerOrder.Status.CANCELLED:
            return None
        start = sub.order.paid_at or sub.order.created_at
        return working_days_after(start, sub.max_days).replace(hour=17, minute=0, second=0, microsecond=0)


class EventSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_kind_display")
    shipment = serializers.CharField(source="suborder.number", default=None)

    class Meta:
        model = OrderEvent
        fields = ["kind", "label", "message", "shipment", "created_at"]


class CustomerOrderSerializer(serializers.ModelSerializer):
    """An order as its customer sees it: never supplier prices or VEYRA's markup."""

    placed_at = serializers.DateTimeField(source="created_at")
    status_label = serializers.CharField(source="get_status_display")
    stage = serializers.SerializerMethodField()
    subtotal = money()
    delivery_total = money()
    discount_total = money()
    total = money()
    payment = serializers.SerializerMethodField()
    shipments = ShipmentSerializer(source="suborders", many=True)
    timeline = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["number", "placed_at", "status", "status_label", "stage", "email", "full_name", "phone", "address_line1", "suburb",
                  "city", "instructions", "delivery_method_name", "is_collection", "currency", "subtotal", "delivery_total",
                  "discount_total", "total", "payment_due_at", "paid_at", "payment", "shipments", "timeline", "can_cancel"]

    def get_stage(self, order) -> str:
        return services.stage_of(order)

    def get_payment(self, order) -> dict | None:
        p = order.payments.order_by("-created_at").first()
        if not p:
            return None
        provider = providers.REGISTRY.get(p.provider)
        return {"reference": p.reference, "status": p.status, "method": provider.name if provider else p.provider,
                "instructions": p.instructions if p.status == "pending" else None}

    def get_timeline(self, order) -> list[dict]:
        return EventSerializer([e for e in order.events.all() if not e.internal], many=True).data

    def get_can_cancel(self, order) -> bool:
        return order.status == "awaiting_payment"


class OrderListSerializer(serializers.ModelSerializer):
    placed_at = serializers.DateTimeField(source="created_at")
    status_label = serializers.CharField(source="get_status_display")
    stage = serializers.SerializerMethodField()
    total = money()
    items = serializers.SerializerMethodField()
    photo_ids = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["number", "placed_at", "status", "status_label", "stage", "total", "items", "photo_ids"]

    def get_stage(self, order) -> str:
        return services.stage_of(order)

    def _lines(self, order):
        return [l for s in order.suborders.all() for l in s.lines.all()]

    def get_items(self, order) -> int:
        return sum(l.quantity for l in self._lines(order))

    def get_photo_ids(self, order) -> list[str]:
        return [l.photo_id for l in self._lines(order)][:4]


class TrackSerializer(serializers.Serializer):
    number = serializers.CharField(max_length=12)
    email = serializers.EmailField()


# ------------------------------------------------------------------ staff and seller views

class StaffLineSerializer(CustomerLineSerializer):
    unit_supplier_price = money()
    unit_markup = money()
    seller_payable = money()
    markup_total = money()

    class Meta(CustomerLineSerializer.Meta):
        fields = CustomerLineSerializer.Meta.fields + ["sku", "unit_supplier_price", "unit_markup", "seller_payable", "markup_total"]


class StaffShipmentSerializer(ShipmentSerializer):
    seller = serializers.CharField(source="seller.email", default=None)
    seller_payable = money()
    markup_total = money()
    lines = StaffLineSerializer(many=True)

    class Meta(ShipmentSerializer.Meta):
        fields = ShipmentSerializer.Meta.fields + ["seller", "seller_payable", "markup_total"]


class StaffOrderSerializer(CustomerOrderSerializer):
    shipments = StaffShipmentSerializer(source="suborders", many=True)
    customer = serializers.CharField(source="user.email", default=None)
    payments = serializers.SerializerMethodField()

    class Meta(CustomerOrderSerializer.Meta):
        fields = CustomerOrderSerializer.Meta.fields + ["customer", "payments", "cancel_reason"]

    def get_timeline(self, order) -> list[dict]:
        return EventSerializer(order.events.all(), many=True).data

    def get_payments(self, order) -> list[dict]:
        return [{"id": p.pk, "reference": p.reference, "provider": p.provider, "status": p.status, "amount": p.amount,
                 "provider_reference": p.provider_reference, "verified_at": p.verified_at} for p in order.payments.all()]


class SellerLineSerializer(CustomerLineSerializer):
    unit_supplier_price = money()
    seller_payable = money()

    class Meta(CustomerLineSerializer.Meta):
        fields = ["product_name", "sku", "colour", "size", "quantity", "unit_supplier_price", "seller_payable", "photo_id"]


class SellerOrderSerializer(serializers.ModelSerializer):
    """A seller's own part of an order: what to send, where, and what they are owed. No other seller's lines."""

    order_number = serializers.CharField(source="order.number")
    placed_at = serializers.DateTimeField(source="order.created_at")
    paid = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display")
    customer_name = serializers.CharField(source="order.full_name")
    city = serializers.CharField(source="order.city")
    delivery_method = serializers.CharField(source="order.delivery_method_name")
    seller_payable = money()
    lines = SellerLineSerializer(many=True)

    class Meta:
        model = SellerOrder
        fields = ["number", "order_number", "placed_at", "paid", "status", "status_label", "customer_name", "city",
                  "delivery_method", "seller_payable", "courier", "tracking_reference", "lines"]

    def get_paid(self, sub) -> bool:
        return sub.order.paid_at is not None


class AdvanceSerializer(serializers.Serializer):
    courier = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    tracking_reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


ZERO = Decimal("0")
