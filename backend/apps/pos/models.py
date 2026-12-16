"""Physical sales recorded by sellers in their own shops.

The money from these sales is the seller's, taken by the seller: it never enters VEYRA's ledger (apps/ledger),
which records only money VEYRA itself received online. A sale is permanent; a mistake is put right by reversing
it, which keeps the original and records who reversed it, when and why.
"""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class PaymentMethod(models.Model):
    """How a shopper may pay in store. VEYRA staff approve the list (Django admin); sellers choose from it."""

    code = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    is_cash = models.BooleanField(default=False, help_text="Ask for the amount tendered and work out the change.")
    asks_reference = models.BooleanField(default=False, help_text="Offer a field for the transaction reference.")
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self):
        return self.name


class Sale(TimeStampedModel):
    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        REVERSED = "reversed", "Reversed"

    class StockOnReversal(models.TextChoices):
        RESTOCK = "restock", "Back on sale"
        DAMAGED = "damaged", "Returned damaged"
        NONE = "none", "Not returned"

    number = models.CharField(max_length=20, unique=True, help_text="The receipt number.")
    store = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pos_sales",
                              help_text="The seller whose shop made the sale.")
    location = models.ForeignKey("inventory.InventoryLocation", on_delete=models.PROTECT, related_name="pos_sales")
    cashier = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="pos_sales_recorded")
    idempotency_key = models.UUIDField(help_text="Sent by the till with each attempt, so a retried sale is recorded once.")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.COMPLETED, db_index=True)
    currency = models.CharField(max_length=3, default="USD")
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    units = models.PositiveIntegerField()
    payment_method = models.ForeignKey(PaymentMethod, on_delete=models.PROTECT, related_name="sales")
    payment_method_name = models.CharField(max_length=60)
    payment_reference = models.CharField(max_length=80, blank=True)
    amount_tendered = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    change_given = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    customer_name = models.CharField(max_length=120, blank=True)
    customer_phone = models.CharField(max_length=32, blank=True)
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reversal_reason = models.CharField(max_length=300, blank=True)
    stock_on_reversal = models.CharField(max_length=10, choices=StockOnReversal.choices, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["store", "idempotency_key"], name="pos_sale_once"),
            models.CheckConstraint(condition=models.Q(total__gte=0), name="pos_total_not_negative"),
        ]
        indexes = [models.Index(fields=["store", "created_at"])]

    def __str__(self):
        return self.number


class SaleLine(models.Model):
    """One variant in a sale, with the product details and approved price as they were at the till."""

    sale = models.ForeignKey(Sale, on_delete=models.PROTECT, related_name="lines")
    product = models.ForeignKey("catalogue.Product", null=True, on_delete=models.SET_NULL, related_name="+")
    variant = models.ForeignKey("catalogue.ProductVariant", null=True, on_delete=models.SET_NULL, related_name="+")
    product_name = models.CharField(max_length=160)
    style_code = models.CharField(max_length=20)
    sku = models.CharField(max_length=40)
    colour = models.CharField(max_length=60)
    size = models.CharField(max_length=20)
    photo_id = models.CharField(max_length=200, blank=True)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("A recorded sale line never changes; reverse the sale instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("A recorded sale line is never deleted; reverse the sale instead.")
