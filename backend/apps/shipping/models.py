"""Where VEYRA delivers, how, and what it costs. Staff configure it; checkout reads it; orders keep a copy of what applied.

A fee is chosen per seller suborder, most specific first: a rate for this seller and zone, then this seller, then
this zone, then the method's own fee. A method can be free above a suborder subtotal (a free-delivery campaign).
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class DeliveryZone(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    cities = models.JSONField(default=list, help_text="Cities and towns in this zone, spelled as checkout shows them.")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class DeliveryMethod(TimeStampedModel):
    class Kind(models.TextChoices):
        COURIER = "courier", "Courier delivery"
        COLLECTION = "collection", "Customer collection"

    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=80)
    detail = models.CharField(max_length=160, blank=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.COURIER)
    zone = models.ForeignKey(DeliveryZone, null=True, blank=True, on_delete=models.PROTECT, related_name="methods",
                             help_text="Only offered in this zone. Empty: every city VEYRA serves.")
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(Decimal("0"))])
    free_from = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                    help_text="Free when a seller's part of the order reaches this subtotal. Empty: never free.")
    min_days = models.PositiveSmallIntegerField(default=2)
    max_days = models.PositiveSmallIntegerField(default=4)
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class DeliveryRate(TimeStampedModel):
    """A fee that replaces the method's own for one seller, one zone, or both."""

    method = models.ForeignKey(DeliveryMethod, on_delete=models.CASCADE, related_name="rates")
    zone = models.ForeignKey(DeliveryZone, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    fee = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(zone__isnull=False) | Q(seller__isnull=False), name="rate_targets_something"),
            models.UniqueConstraint(fields=["method", "zone", "seller"], name="one_rate_per_target", nulls_distinct=False),
        ]
