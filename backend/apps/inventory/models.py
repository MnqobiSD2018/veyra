"""One stock record per variant and location, shared by the online shop, the POS and every dashboard.

Quantities only change through `services.py`, which locks the record, checks the rules and writes a ledger
line for every change. The ledger is append-only: the database itself refuses to update or delete it.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel


class InventoryLocation(TimeStampedModel):
    """Where stock physically sits. Each owner starts with one default location; more are optional."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="inventory_locations",
                              help_text="The seller who runs it. Empty for VEYRA's own stock.")
    name = models.CharField(max_length=80)
    address = models.CharField(max_length=200, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(fields=["owner"], condition=Q(is_default=True), name="one_default_location_per_owner",
                                    nulls_distinct=False),
            models.UniqueConstraint(fields=["owner", "name"], name="unique_location_name_per_owner", nulls_distinct=False),
        ]

    def __str__(self):
        return self.name


class InventoryRecord(models.Model):
    """
    Stock of one variant at one location.

    `on_hand` is sellable stock physically present, including units reserved for online orders.
    Available = on_hand - reserved. Damaged, unsellable and returns awaiting inspection are kept apart and never sold.
    """

    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.PROTECT, related_name="inventory_records")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="records")
    on_hand = models.PositiveIntegerField(default=0)
    reserved = models.PositiveIntegerField(default=0)
    damaged = models.PositiveIntegerField(default=0, help_text="Damaged or not suitable for resale.")
    awaiting_inspection = models.PositiveIntegerField(default=0, help_text="Returned, not yet checked.")
    incoming = models.PositiveIntegerField(default=0, help_text="Ordered from a supplier, not yet received.")
    reorder_threshold = models.PositiveIntegerField(default=3, help_text="Flag as low stock at or below this many available.")
    last_movement_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["variant__product__name", "variant__colour__position", "variant__size_position"]
        constraints = [
            models.UniqueConstraint(fields=["variant", "location"], name="one_record_per_variant_location"),
            # The last line of defence: even a bug elsewhere cannot sell or reserve stock that is not there.
            models.CheckConstraint(condition=Q(reserved__lte=F("on_hand")), name="reserved_within_on_hand"),
        ]

    def __str__(self):
        return f"{self.variant.sku} at {self.location}"

    @property
    def available(self) -> int:
        return self.on_hand - self.reserved

    @property
    def is_low(self) -> bool:
        return self.available <= self.reorder_threshold


class MovementType(models.TextChoices):
    INITIAL = "initial", "Initial stock"
    RESTOCK = "restock", "Restock"
    RESERVATION = "reservation", "Online order reservation"
    RESERVATION_RELEASED = "reservation_released", "Online order cancelled or expired"
    ORDER_COMPLETED = "order_completed", "Online order completed"
    POS_SALE = "pos_sale", "POS sale"
    POS_REFUND = "pos_refund", "POS refund"
    ADJUSTMENT = "adjustment", "Manual adjustment"
    DAMAGED = "damaged", "Damaged stock"
    RETURNED = "returned", "Returned stock"
    INSPECTED = "inspected", "Return inspected"
    CORRECTION = "correction", "Stock count correction"


class Bucket(models.TextChoices):
    """Which quantity on the record a movement changed."""

    ON_HAND = "on_hand", "On hand"
    RESERVED = "reserved", "Reserved"
    DAMAGED = "damaged", "Damaged or unsellable"
    AWAITING_INSPECTION = "awaiting_inspection", "Awaiting inspection"


class AdjustmentReason(models.TextChoices):
    COUNT_CORRECTION = "count_correction", "Stock count correction"
    DAMAGED = "damaged", "Damaged items"
    LOST = "lost", "Lost items"
    SUPPLIER_DISCREPANCY = "supplier_discrepancy", "Supplier discrepancy"
    RETURNED = "returned", "Returned items"
    OTHER = "other", "Other approved reason"


class StockReservation(TimeStampedModel):
    """Units held for an online order between checkout and payment. The POS cannot sell them."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        RELEASED = "released", "Released"
        EXPIRED = "expired", "Expired"

    record = models.ForeignKey(InventoryRecord, on_delete=models.PROTECT, related_name="reservations")
    quantity = models.PositiveIntegerField()
    reference = models.CharField(max_length=60, help_text="The order this is held for.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class ReturnCondition(models.TextChoices):
    SELLABLE = "sellable", "Sellable"
    DAMAGED = "damaged", "Damaged"
    AWAITING_INSPECTION = "awaiting_inspection", "Awaiting inspection"
    UNSUITABLE = "unsuitable", "Not suitable for resale"


class StockReturn(TimeStampedModel):
    """A piece coming back from a customer or a POS sale, classified before anything goes back on sale."""

    class Source(models.TextChoices):
        ONLINE = "online", "Online order"
        POS = "pos", "POS sale"

    record = models.ForeignKey(InventoryRecord, on_delete=models.PROTECT, related_name="returns")
    quantity = models.PositiveIntegerField()
    source = models.CharField(max_length=6, choices=Source.choices)
    condition = models.CharField(max_length=20, choices=ReturnCondition.choices)
    reference = models.CharField(max_length=60, blank=True, help_text="The order or POS sale it came from.")
    note = models.CharField(max_length=300, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    inspected_quantity = models.PositiveIntegerField(default=0, help_text="How many of those awaiting inspection have been checked.")

    class Meta:
        ordering = ["-created_at"]


class InventoryMovement(models.Model):
    """One line of the stock ledger. Never edited, never deleted."""

    record = models.ForeignKey(InventoryRecord, on_delete=models.PROTECT, related_name="movements")
    # Copied from the record so the history reads on its own, even if a product is later renamed or moved.
    product = models.ForeignKey("catalogue.Product", on_delete=models.PROTECT, related_name="+")
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.PROTECT, related_name="+")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    location = models.ForeignKey(InventoryLocation, on_delete=models.PROTECT, related_name="+")
    movement_type = models.CharField(max_length=24, choices=MovementType.choices, db_index=True)
    bucket = models.CharField(max_length=20, choices=Bucket.choices, default=Bucket.ON_HAND)
    quantity_change = models.IntegerField()
    previous_quantity = models.PositiveIntegerField()
    new_quantity = models.PositiveIntegerField()
    reason = models.CharField(max_length=300, blank=True)
    reference = models.CharField(max_length=60, blank=True, help_text="Related order, POS sale or supplier delivery.")
    reservation = models.ForeignKey(StockReservation, null=True, blank=True, on_delete=models.PROTECT, related_name="movements")
    stock_return = models.ForeignKey(StockReturn, null=True, blank=True, on_delete=models.PROTECT, related_name="movements")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                             help_text="Who made the change; empty for automatic ones such as expired reservations.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.CheckConstraint(condition=~Q(quantity_change=0), name="movement_changes_something")]

    def __str__(self):
        return f"{self.get_movement_type_display()} {self.quantity_change:+d} ({self.variant_id})"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Stock movements are permanent. Record a correcting movement instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Stock movements are permanent.")
