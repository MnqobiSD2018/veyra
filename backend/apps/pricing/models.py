"""VEYRA sets every customer-facing price.

A seller (or VEYRA staff, for VEYRA's own stock) submits a supplier price. Staff choose the markup, the system works
out the retail price, staff may override it with a reason, and approve it. Only then does the product's price change.
Pricing approval is tracked here, apart from the product review in the catalogue. Every price that has ever been in
force is kept in the append-only `PriceHistory`.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel

CENT = Decimal("0.01")


def money_field(**kw):
    return models.DecimalField(max_digits=10, decimal_places=2, **kw)


class Currency(models.TextChoices):
    # Other currencies need exchange-rate handling and are not supported yet.
    USD = "USD", "US dollar"


class MarkupType(models.TextChoices):
    PERCENT = "percent", "Percentage of the supplier price"
    FIXED = "fixed", "Fixed amount"


class MarkupRule(TimeStampedModel):
    """The markup VEYRA proposes by default. A category rule beats its parent's; the rule with no category is the fallback."""

    name = models.CharField(max_length=80)
    category = models.OneToOneField("catalogue.Category", null=True, blank=True, on_delete=models.CASCADE, related_name="markup_rule")
    markup_type = models.CharField(max_length=7, choices=MarkupType.choices, default=MarkupType.PERCENT)
    value = money_field(validators=[MinValueValidator(Decimal("0"))])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category__name", "name"]
        constraints = [models.UniqueConstraint(fields=["category"], condition=Q(category__isnull=True), name="one_default_markup_rule",
                                               nulls_distinct=False)]

    def __str__(self):
        return self.name


class PricingStatus(models.TextChoices):
    AWAITING = "awaiting", "Awaiting first approval"
    APPROVED = "approved", "Approved"
    SUSPENDED = "suspended", "Suspended"


class ProductPricing(TimeStampedModel):
    """The price in force for one product. Only `services.py` writes it, and it keeps `Product.price` in step."""

    product = models.OneToOneField("catalogue.Product", on_delete=models.CASCADE, related_name="pricing")
    status = models.CharField(max_length=10, choices=PricingStatus.choices, default=PricingStatus.AWAITING, db_index=True)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    supplier_price = money_field(null=True, blank=True)
    markup_type = models.CharField(max_length=7, choices=MarkupType.choices, blank=True)
    markup_value = money_field(null=True, blank=True)
    markup_amount = money_field(null=True, blank=True, help_text="Retail price minus supplier price, per unit.")
    retail_price = money_field(null=True, blank=True)
    compare_at_price = money_field(null=True, blank=True)
    effective_from = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    suspended_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["product__name"]

    def __str__(self):
        return f"{self.product} at {self.retail_price}"

    @property
    def margin_percent(self) -> Decimal | None:
        """VEYRA's share of the retail price."""
        if not self.retail_price or self.markup_amount is None:
            return None
        return (self.markup_amount / self.retail_price * 100).quantize(Decimal("0.1"))


class PriceRequest(TimeStampedModel):
    """One supplier price put forward for review: a product's first price, or a later change."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        SCHEDULED = "scheduled", "Approved, starts later"
        APPROVED = "approved", "Approved and in force"
        REJECTED = "rejected", "Rejected"
        SUPERSEDED = "superseded", "Replaced by a newer request"

    product = models.ForeignKey("catalogue.Product", on_delete=models.CASCADE, related_name="price_requests")
    supplier_price = money_field(validators=[MinValueValidator(CENT)])
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    supplier_note = models.CharField(max_length=500, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    # Filled in by the reviewer.
    markup_type = models.CharField(max_length=7, choices=MarkupType.choices, blank=True)
    markup_value = money_field(null=True, blank=True)
    calculated_retail = money_field(null=True, blank=True)
    final_retail = money_field(null=True, blank=True)
    compare_at_price = money_field(null=True, blank=True)
    override_reason = models.CharField(max_length=300, blank=True)
    review_note = models.CharField(max_length=500, blank=True)
    effective_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [models.UniqueConstraint(fields=["product"], condition=Q(status="pending"), name="one_pending_price_request")]

    def __str__(self):
        return f"{self.product}: supplier {self.supplier_price} ({self.status})"


class PriceHistory(models.Model):
    """Every price that has been in force, and every suspension. Never edited, never deleted."""

    class Event(models.TextChoices):
        APPROVED = "approved", "Price approved"
        SUSPENDED = "suspended", "Sales suspended"
        REINSTATED = "reinstated", "Sales reinstated"
        CARRIED_OVER = "carried_over", "Carried over from before central pricing"

    product = models.ForeignKey("catalogue.Product", on_delete=models.PROTECT, related_name="price_history")
    request = models.ForeignKey(PriceRequest, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    event = models.CharField(max_length=12, choices=Event.choices)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.USD)
    supplier_price = money_field(null=True)
    markup_type = models.CharField(max_length=7, choices=MarkupType.choices, blank=True)
    markup_value = money_field(null=True)
    markup_amount = money_field(null=True)
    retail_price = money_field(null=True)
    compare_at_price = money_field(null=True)
    effective_from = models.DateTimeField()
    reason = models.CharField(max_length=300, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "-id"]
        verbose_name_plural = "price history"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Price history is permanent. Approve a new price instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Price history is permanent.")
