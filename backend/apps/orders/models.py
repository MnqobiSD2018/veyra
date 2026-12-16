"""Customer orders. One parent order per checkout, one suborder per seller, and lines that keep a permanent copy of
the prices that applied, so later price changes never rewrite a placed order.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


def money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, **kw)


class OrderStatus(models.TextChoices):
    AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
    PAID = "paid", "Paid"
    CANCELLED = "cancelled", "Cancelled"
    EXPIRED = "expired", "Payment window expired"
    NEEDS_ATTENTION = "needs_attention", "Paid, needs staff attention"
    REFUNDED = "refunded", "Refunded"


class Order(TimeStampedModel):
    number = models.CharField(max_length=12, unique=True, help_text="Shown to the customer, e.g. VY-482913.")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")
    status = models.CharField(max_length=16, choices=OrderStatus.choices, default=OrderStatus.AWAITING_PAYMENT, db_index=True)
    # Contact and address, as given at checkout.
    email = models.EmailField()
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    address_line1 = models.CharField(max_length=160, blank=True)
    suburb = models.CharField(max_length=80, blank=True)
    city = models.CharField(max_length=80)
    instructions = models.CharField(max_length=300, blank=True)
    delivery_method = models.ForeignKey("shipping.DeliveryMethod", null=True, on_delete=models.SET_NULL, related_name="+")
    delivery_method_name = models.CharField(max_length=80)
    is_collection = models.BooleanField(default=False)
    payment_method = models.CharField(max_length=20, help_text="The payment provider's code.")
    # Totals, worked out on the server when the order was placed.
    currency = models.CharField(max_length=3, default="USD")
    subtotal = money()
    delivery_total = money(default=Decimal("0"))
    discount_total = money(default=Decimal("0"), help_text="Coupon discount taken off the order. Paid for by VEYRA.")
    total = money()
    coupon = models.ForeignKey("promotions.Coupon", null=True, blank=True, on_delete=models.PROTECT, related_name="orders")
    coupon_code = models.CharField(max_length=30, blank=True)
    payment_due_at = models.DateTimeField(help_text="Unpaid after this, the order expires and its stock goes back on sale.")
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.number


class SellerOrder(TimeStampedModel):
    """One seller's part of an order: fulfilled, shipped and settled on its own."""

    class Status(models.TextChoices):
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
        AWAITING_STOCK = "awaiting_stock", "Paid, seller to confirm stock"
        AWAITING_ACCEPTANCE = "awaiting_acceptance", "Stock confirmed, awaiting acceptance"
        PROCESSING = "processing", "Being prepared"
        READY = "ready", "Ready for dispatch"
        DISPATCHED = "dispatched", "Dispatched"
        DELIVERED = "delivered", "Delivered"
        DELIVERY_FAILED = "delivery_failed", "Delivery failed"
        RETURNED = "returned", "Returned to seller"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="suborders")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="seller_orders",
                               help_text="Empty for VEYRA's own stock.")
    seller_name = models.CharField(max_length=120)
    number = models.CharField(max_length=16, unique=True, help_text="The order number with a letter, e.g. VY-482913-A.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AWAITING_PAYMENT, db_index=True)
    subtotal = money()
    delivery_fee = money(default=Decimal("0"))
    delivery_free_by_threshold = models.BooleanField(default=False)
    min_days = models.PositiveSmallIntegerField()
    max_days = models.PositiveSmallIntegerField()
    seller_payable = money(help_text="Owed to the seller for these lines: supplier price × quantity.")
    markup_total = money(help_text="VEYRA's usual markup on these lines.")
    promo_discount = money(default=Decimal("0"), help_text="Promotional discounts on these lines that VEYRA pays for.")
    coupon_discount = money(default=Decimal("0"), help_text="This shipment's part of the order's coupon discount.")
    courier = models.CharField(max_length=80, blank=True)
    tracking_reference = models.CharField(max_length=80, blank=True)
    stock_confirmed_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    ready_at = models.DateTimeField(null=True, blank=True)
    received_by = models.CharField(max_length=120, blank=True, help_text="Who signed for the parcel, as proof of delivery.")
    delivery_note = models.CharField(max_length=300, blank=True)
    refunded_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return self.number


class OrderLine(models.Model):
    """A permanent record of what was bought and at what prices. Never changed after the order is placed."""

    suborder = models.ForeignKey(SellerOrder, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey("catalogue.Product", null=True, on_delete=models.SET_NULL, related_name="+")
    variant = models.ForeignKey("catalogue.ProductVariant", null=True, on_delete=models.SET_NULL, related_name="+")
    reservation = models.ForeignKey("inventory.StockReservation", null=True, on_delete=models.PROTECT, related_name="+")
    product_name = models.CharField(max_length=160)
    product_slug = models.CharField(max_length=180)
    style_code = models.CharField(max_length=20)
    sku = models.CharField(max_length=40)
    colour = models.CharField(max_length=60)
    size = models.CharField(max_length=20)
    photo_id = models.CharField(max_length=120, blank=True)
    quantity = models.PositiveIntegerField()
    currency = models.CharField(max_length=3, default="USD")
    unit_supplier_price = money()
    unit_retail_price = money()
    unit_markup = money()
    line_total = money()
    seller_payable = money()
    markup_total = money()
    # Promotions. seller_payable + markup_total - veyra_funded == line_total; seller_funded + veyra_funded == discount_total.
    unit_regular_price = money(default=Decimal("0"), help_text="The approved price before any promotion.")
    offer_kind = models.CharField(max_length=8, blank=True, help_text="deal ($2 Edit), flash (flash sale) or empty.")
    deal = models.ForeignKey("dollar_deals.Deal", null=True, blank=True, on_delete=models.PROTECT, related_name="order_lines")
    campaign_item = models.ForeignKey("promotions.CampaignItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    discount_total = money(default=Decimal("0"))
    seller_funded = money(default=Decimal("0"))
    veyra_funded = money(default=Decimal("0"))
    coupon_discount = money(default=Decimal("0"))

    class Meta:
        ordering = ["id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Order lines are permanent; prices on a placed order never change.")
        super().save(*args, **kwargs)


class OrderEvent(models.Model):
    """The order's timeline, shown to the customer and to staff."""

    class Kind(models.TextChoices):
        PLACED = "placed", "Order placed"
        PAYMENT_CONFIRMED = "payment_confirmed", "Payment confirmed"
        PAYMENT_FAILED = "payment_failed", "Payment did not go through"
        ACCEPTED = "accepted", "Being prepared"
        DISPATCHED = "dispatched", "Dispatched"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"
        EXPIRED = "expired", "Payment window expired"
        ATTENTION = "attention", "Needs staff attention"
        STOCK_CONFIRMED = "stock_confirmed", "Stock confirmed"
        READY = "ready", "Ready for dispatch"
        DELIVERY_FAILED = "delivery_failed", "Delivery failed"
        RETURNED = "returned", "Returned to seller"
        ISSUE = "issue", "Problem reported"
        ISSUE_RESOLVED = "issue_resolved", "Problem resolved"
        REFUNDED = "refunded", "Refunded"
        REFUND_PAID = "refund_paid", "Refund paid"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    suborder = models.ForeignKey(SellerOrder, null=True, blank=True, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    message = models.CharField(max_length=300, blank=True)
    internal = models.BooleanField(default=False, help_text="Staff only; never shown to the customer.")
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class ShipmentIssue(TimeStampedModel):
    """A problem with one shipment, from the seller (can't fulfil) or the customer (missing, late, damaged).
    While one is open, the seller's settlement for that shipment is held."""

    class Kind(models.TextChoices):
        CANNOT_FULFIL = "cannot_fulfil", "Seller can’t fulfil"
        MISSING = "missing", "Not received"
        DELAYED = "delayed", "Late"
        DAMAGED = "damaged", "Arrived damaged or wrong"
        OTHER = "other", "Other"

    class By(models.TextChoices):
        SELLER = "seller", "Seller"
        CUSTOMER = "customer", "Customer"
        STAFF = "staff", "VEYRA"

    suborder = models.ForeignKey(SellerOrder, on_delete=models.CASCADE, related_name="issues")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    raised_by = models.CharField(max_length=10, choices=By.choices)
    message = models.CharField(max_length=500)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    resolution = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
