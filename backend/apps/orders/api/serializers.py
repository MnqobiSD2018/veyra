from datetime import datetime, timedelta
from decimal import Decimal

from rest_framework import serializers

from apps.payments import providers

from .. import services
from ..models import Order, OrderEvent, OrderLine, SellerOrder, ShipmentIssue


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
    coupon_code = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")


class CheckoutQuoteRequestSerializer(serializers.Serializer):
    city = serializers.CharField(max_length=80)
    delivery_method = serializers.CharField(max_length=30)
    coupon_code = serializers.CharField(max_length=30, required=False, allow_blank=True, default="")


class QuotePartSerializer(serializers.Serializer):
    seller_name = serializers.CharField()
    items = serializers.IntegerField()
    subtotal = money()
    delivery_fee = money()
    free_delivery = serializers.BooleanField(source="free_by_threshold")
    discount = money()


class AppliedCouponSerializer(serializers.Serializer):
    code = serializers.CharField()
    description = serializers.CharField()


class CheckoutQuoteSerializer(serializers.Serializer):
    parts = QuotePartSerializer(many=True)
    subtotal = money()
    delivery_total = money()
    discount_total = money(help_text="Coupon discount.")
    total = money()
    coupon = AppliedCouponSerializer(allow_null=True)
    coupon_error = serializers.CharField(allow_blank=True, help_text="Why the code given didn’t apply; the totals leave it out.")
    promotion_savings = money(help_text="What $2 Edit and sale prices save, compared with the regular prices.")
    notices = serializers.ListField(child=serializers.CharField())


# ------------------------------------------------------------------ customer view

class CustomerLineSerializer(serializers.ModelSerializer):
    product_id = serializers.SerializerMethodField()
    unit_price = money(source="unit_retail_price")
    regular_price = money(source="unit_regular_price")
    line_total = money()

    class Meta:
        model = OrderLine
        fields = ["product_id", "product_slug", "product_name", "colour", "size", "quantity", "unit_price", "regular_price",
                  "offer_kind", "line_total", "photo_id"]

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
                  "tracking_reference", "accepted_at", "dispatched_at", "delivered_at", "received_by", "refunded_at", "can_report",
                  "open_problem", "lines"]

    can_report = serializers.SerializerMethodField()
    open_problem = serializers.SerializerMethodField()

    def get_can_report(self, sub) -> bool:
        return (sub.order.status == "paid" and not sub.refunded_at and sub.status not in {"cancelled", "returned"}
                and not any(i.resolved_at is None and i.raised_by == "customer" for i in sub.issues.all()))

    def get_open_problem(self, sub) -> str | None:
        issue = next((i for i in sub.issues.all() if i.resolved_at is None and i.raised_by == "customer"), None)
        return issue.get_kind_display() if issue else None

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
    refunds = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = ["number", "placed_at", "status", "status_label", "stage", "email", "full_name", "phone", "address_line1", "suburb",
                  "city", "instructions", "delivery_method_name", "is_collection", "currency", "subtotal", "delivery_total",
                  "discount_total", "coupon_code", "total", "payment_due_at", "paid_at", "payment", "shipments", "timeline", "can_cancel", "refunds"]

    def get_refunds(self, order) -> list[dict]:
        return [{"number": r.number, "shipment": r.suborder.number if r.suborder_id else None, "amount": r.amount,
                 "status": r.status, "paid_on": r.paid_on} for r in order.refunds.all()]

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

class IssueSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")
    raised_by_label = serializers.CharField(source="get_raised_by_display")

    class Meta:
        model = ShipmentIssue
        fields = ["id", "kind", "kind_label", "raised_by", "raised_by_label", "message", "created_at", "resolved_at", "resolution"]


class StaffLineSerializer(CustomerLineSerializer):
    unit_supplier_price = money()
    unit_markup = money()
    seller_payable = money()
    markup_total = money()

    class Meta(CustomerLineSerializer.Meta):
        fields = CustomerLineSerializer.Meta.fields + ["id", "sku", "unit_supplier_price", "unit_markup", "seller_payable", "markup_total"]


class StaffShipmentSerializer(ShipmentSerializer):
    seller = serializers.CharField(source="seller.email", default=None)
    seller_payable = money()
    markup_total = money()
    lines = StaffLineSerializer(many=True)
    issues = IssueSerializer(many=True)
    actions = serializers.SerializerMethodField()

    class Meta(ShipmentSerializer.Meta):
        fields = ShipmentSerializer.Meta.fields + ["seller", "seller_payable", "markup_total", "stock_confirmed_at", "ready_at",
                                                   "delivery_note", "issues", "actions"]

    def get_actions(self, sub) -> list[str]:
        acts = services.allowed_steps(sub)
        if sub.order.status == "paid" and not sub.refunded_at:
            acts.append("refund")
        return acts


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
    id = serializers.IntegerField()
    unit_supplier_price = money()
    seller_payable = money()

    class Meta(CustomerLineSerializer.Meta):
        fields = ["id", "product_name", "style_code", "sku", "colour", "size", "quantity", "unit_supplier_price", "seller_payable", "photo_id"]


# Customer details a seller needs to send the parcel, and only while there is something to send.
NEEDS_ADDRESS = {"awaiting_stock", "awaiting_acceptance", "processing", "ready", "dispatched", "delivery_failed"}


class SellerOrderSerializer(serializers.ModelSerializer):
    """A seller's own part of an order: what to send, where, and what they are owed. No other seller's lines, no
    VEYRA markup, and the customer's contact details only while the shipment is open."""

    order_number = serializers.CharField(source="order.number")
    placed_at = serializers.DateTimeField(source="order.created_at")
    paid = serializers.SerializerMethodField()
    paid_at = serializers.DateTimeField(source="order.paid_at")
    status_label = serializers.CharField(source="get_status_display")
    customer_name = serializers.CharField(source="order.full_name")
    city = serializers.CharField(source="order.city")
    delivery = serializers.SerializerMethodField()
    delivery_method = serializers.CharField(source="order.delivery_method_name")
    is_collection = serializers.BooleanField(source="order.is_collection")
    seller_payable = money()
    dispatch_by = serializers.SerializerMethodField()
    settlement = serializers.SerializerMethodField()
    actions = serializers.SerializerMethodField()
    issues = IssueSerializer(many=True)
    lines = SellerLineSerializer(many=True)

    class Meta:
        model = SellerOrder
        fields = ["number", "order_number", "placed_at", "paid", "paid_at", "status", "status_label", "customer_name", "city",
                  "delivery", "delivery_method", "is_collection", "seller_payable", "dispatch_by", "courier", "tracking_reference",
                  "stock_confirmed_at", "accepted_at", "ready_at", "dispatched_at", "delivered_at", "received_by", "delivery_note",
                  "refunded_at", "settlement", "actions", "issues", "lines"]

    def get_paid(self, sub) -> bool:
        return sub.order.paid_at is not None

    def get_delivery(self, sub) -> dict | None:
        if sub.status not in NEEDS_ADDRESS or sub.order.status != "paid":
            return None
        o = sub.order
        return {"name": o.full_name, "phone": o.phone, "address_line1": o.address_line1, "suburb": o.suburb, "city": o.city,
                "instructions": o.instructions}

    def get_dispatch_by(self, sub) -> str | None:
        if sub.status not in {"awaiting_stock", "awaiting_acceptance", "processing", "ready"}:
            return None
        d = services.dispatch_by(sub)
        return d.isoformat() if d else None

    def get_settlement(self, sub) -> dict | None:
        st = next((s for s in sub.settlements.all() if s.kind == "payable"), None)
        return {"status": st.status, "label": st.get_status_display(), "amount": st.amount} if st else None

    def get_actions(self, sub) -> list[str]:
        acts = services.allowed_steps(sub)
        if (sub.order.status == "paid" and not sub.refunded_at and sub.status not in {"cancelled", "returned"}
                and not any(i.resolved_at is None and i.raised_by == "seller" for i in sub.issues.all())):
            acts.append("report")
        return acts


class AdvanceSerializer(serializers.Serializer):
    courier = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    tracking_reference = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    received_by = serializers.CharField(max_length=120, required=False, allow_blank=True, default="",
                                        help_text="Who signed for or collected the parcel. Required from sellers when marking delivered.")
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="",
                                 help_text="What happened, for a failed delivery or a return.")


class ReportSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ShipmentIssue.Kind.choices)
    message = serializers.CharField(max_length=500)


class TrackReportSerializer(ReportSerializer):
    number = serializers.CharField(max_length=12)
    email = serializers.EmailField()
    shipment = serializers.CharField(max_length=16)


class ResolveSerializer(serializers.Serializer):
    resolution = serializers.CharField(max_length=500)


class RefundRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)
    returns = serializers.DictField(child=serializers.ChoiceField(choices=sorted(services.RETURN_CHOICES)),
                                    help_text="For each order line id: the condition it came back in, or not_returned.")


class RefundPaymentSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class PayRefundSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    method = serializers.CharField(max_length=40, help_text="How it was returned, e.g. Bank transfer, EcoCash.")
    reference = serializers.CharField(max_length=80)
    paid_on = serializers.DateField()


class RefundSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.CharField()
    order = serializers.CharField(source="order.number")
    shipment = serializers.CharField(source="suborder.number", default=None)
    amount = money()
    reason = serializers.CharField()
    status = serializers.CharField()
    approved_by = serializers.CharField(source="approved_by.email", default=None)
    created_at = serializers.DateTimeField()
    amount_paid = money(allow_null=True)
    method = serializers.CharField()
    reference = serializers.CharField()
    paid_on = serializers.DateField(allow_null=True)
    paid_by = serializers.CharField(source="paid_by.email", default=None)


class StaffIssueSerializer(IssueSerializer):
    order = serializers.CharField(source="suborder.order.number")
    shipment = serializers.CharField(source="suborder.number")
    seller = serializers.CharField(source="suborder.seller_name")

    class Meta(IssueSerializer.Meta):
        fields = IssueSerializer.Meta.fields + ["order", "shipment", "seller"]


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


ZERO = Decimal("0")
