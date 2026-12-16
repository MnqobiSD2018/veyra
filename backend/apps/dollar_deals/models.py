"""
The $2 Edit: pieces sold for exactly USD 2.00 for a limited number of units and, where set, a limited time.

A seller offers one of their products, sees what they will earn per unit at $2 (under the funding VEYRA has set), and
confirms. Staff approve or refuse it. The price, the units and what the seller is owed per unit are fixed when it is
submitted, so the seller is never paid less than they agreed to.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel
from apps.promotions.models import Funding, money

#: The one price in the $2 Edit. Never taken from a request.
DEAL_PRICE = Decimal("2.00")


class DealSettings(models.Model):
    """How $2 deals are paid for. One row, changed only by Super Admins; each deal keeps the terms it was agreed on."""

    funding = models.CharField(max_length=8, choices=Funding.choices, default=Funding.VEYRA)
    seller_share_percent = models.PositiveSmallIntegerField(
        default=50, validators=[MaxValueValidator(100)], help_text="With shared funding: the seller's part of the discount.")
    per_order_limit = models.PositiveSmallIntegerField(default=2, validators=[MinValueValidator(1), MaxValueValidator(10)],
                                                       help_text="Units of one $2 piece a shopper can buy in one order.")
    max_days = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(1), MaxValueValidator(365)])
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "deal settings"

    @classmethod
    def current(cls) -> "DealSettings":
        return cls.objects.get_or_create(pk=1)[0]


class DealStatus(models.TextChoices):
    SUBMITTED = "submitted", "Waiting for review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Not accepted"
    WITHDRAWN = "withdrawn", "Withdrawn by the seller"
    REMOVED = "removed", "Removed by VEYRA"
    ENDED = "ended", "Ended"


OPEN = (DealStatus.SUBMITTED, DealStatus.APPROVED)


class Deal(TimeStampedModel):
    product = models.ForeignKey("catalogue.Product", on_delete=models.PROTECT, related_name="deals")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="deals",
                               help_text="Empty for VEYRA's own stock.")
    status = models.CharField(max_length=10, choices=DealStatus.choices, default=DealStatus.SUBMITTED, db_index=True)
    price = money(default=DEAL_PRICE, editable=False)
    units_offered = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    units_claimed = models.PositiveIntegerField(default=0, help_text="Units on orders that are paid or waiting for payment.")
    per_order_limit = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True, help_text="Empty: runs until the units are sold.")
    # The terms, fixed when submitted.
    funding = models.CharField(max_length=8, choices=Funding.choices)
    seller_share_percent = models.PositiveSmallIntegerField(default=0)
    regular_price = money(help_text="The approved retail price when it was submitted.")
    supplier_price = money(help_text="What the seller is normally owed per unit.")
    seller_unit_payable = money(help_text="What the seller agreed to be owed per unit sold at $2.")
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    submitted_at = models.DateTimeField()
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=300, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["product"], condition=Q(status__in=["submitted", "approved"]), name="one_open_deal_per_product"),
            models.CheckConstraint(condition=Q(units_claimed__lte=F("units_offered")), name="deal_claims_within_units"),
            models.CheckConstraint(condition=Q(price=DEAL_PRICE), name="deal_price_is_two_dollars"),
        ]

    def __str__(self):
        return f"$2: {self.product}"

    @property
    def units_left(self) -> int:
        return max(0, self.units_offered - self.units_claimed)


class DealEvent(models.Model):
    class Kind(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Not accepted"
        WITHDRAWN = "withdrawn", "Withdrawn"
        REMOVED = "removed", "Removed"
        ENDED = "ended", "Ended"
        ADDED = "added", "Added by VEYRA"

    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=300, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
