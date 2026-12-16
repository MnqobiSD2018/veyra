"""
Promotional prices and discounts.

Whoever pays for a discount is always recorded. A VEYRA-funded discount is posted to the "Discounts given" account
when the order is paid, so it is never hidden inside a smaller markup. A seller-funded discount lowers what the seller
is owed, and only with the seller's agreement (the $2 Edit asks for it when the seller submits a deal).
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.core.models import TimeStampedModel


def money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, **kw)


class Funding(models.TextChoices):
    VEYRA = "veyra", "Paid for by VEYRA"
    SELLER = "seller", "Paid for by the seller"
    SHARED = "shared", "Shared between VEYRA and the seller"


class CampaignKind(models.TextChoices):
    FLASH_SALE = "flash_sale", "Flash sale"
    CAMPAIGN = "campaign", "Campaign"


class CampaignStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SCHEDULED = "scheduled", "Scheduled"
    ENDED = "ended", "Ended"
    CANCELLED = "cancelled", "Cancelled"


class Campaign(TimeStampedModel):
    """
    A promotion with a start and an end. A flash sale lowers the price of chosen pieces while it runs (VEYRA pays the
    difference; the seller is paid in full). Any campaign can carry a banner and group coupon codes for reporting.
    """

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    kind = models.CharField(max_length=12, choices=CampaignKind.choices, default=CampaignKind.FLASH_SALE)
    status = models.CharField(max_length=10, choices=CampaignStatus.choices, default=CampaignStatus.DRAFT, db_index=True)
    headline = models.CharField(max_length=120, blank=True, help_text="Banner text shown while it runs. Empty for no banner.")
    subheading = models.CharField(max_length=200, blank=True)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    scheduled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-starts_at", "-id"]

    def __str__(self):
        return self.name

    @property
    def is_running(self) -> bool:
        now = timezone.now()
        return self.status == CampaignStatus.SCHEDULED and self.starts_at <= now < self.ends_at


class CampaignItem(models.Model):
    """A piece in a flash sale, at a price staff chose and confirmed (never worked out behind their back)."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalogue.Product", on_delete=models.CASCADE, related_name="campaign_items")
    sale_price = money(validators=[MinValueValidator(Decimal("0.01"))])
    regular_price = money(help_text="The product's price when it was added, for reference.")
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["campaign", "product"], name="campaign_item_once")]


class CouponKind(models.TextChoices):
    PERCENT = "percent", "Percentage off"
    FIXED = "fixed", "Amount off"


class Coupon(TimeStampedModel):
    """
    A code a shopper types at checkout. VEYRA pays for coupon discounts (sellers are paid in full). Coupons never apply
    to pieces already on a promotional price ($2 Edit or flash sale).
    """

    code = models.CharField(max_length=30, help_text="Letters, numbers and dashes. Not case-sensitive.")
    description = models.CharField(max_length=200, blank=True, help_text="Shown to the shopper, e.g. “10% off your first order”.")
    kind = models.CharField(max_length=8, choices=CouponKind.choices)
    value = money(validators=[MinValueValidator(Decimal("0.01"))], help_text="Percent (1 to 90) or a dollar amount.")
    max_discount = money(null=True, blank=True, help_text="For percentage coupons: the most it can take off one order.")
    min_subtotal = money(default=Decimal("0"), help_text="The pieces it applies to must come to at least this.")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Orders in total. Empty for no limit.")
    per_customer_limit = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1), MaxValueValidator(100)])
    first_order_only = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name="coupons")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(Lower("code"), name="coupon_code_unique_ci")]

    def __str__(self):
        return self.code
