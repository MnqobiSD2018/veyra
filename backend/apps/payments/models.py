from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class Payment(TimeStampedModel):
    """One attempt to collect an order's total. An order counts as paid only when a payment is verified."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for the customer"
        VERIFIED = "verified", "Verified"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=20)
    reference = models.CharField(max_length=20, unique=True, help_text="VEYRA's reference, quoted by the customer or sent to the provider.")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    instructions = models.JSONField(default=dict, blank=True, help_text="What the customer is told to do, e.g. bank details.")
    provider_reference = models.CharField(max_length=80, blank=True)
    amount_received = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    received_on = models.DateField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                    help_text="The finance user who confirmed it, for manual payments.")
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.reference} ({self.status})"


class WebhookEvent(models.Model):
    """Every notification a provider sends. The unique key makes a replayed notification a no-op."""

    provider = models.CharField(max_length=20)
    dedupe_key = models.CharField(max_length=160)
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.PROTECT, related_name="webhooks")
    payload = models.JSONField(default=dict)
    outcome = models.CharField(max_length=200, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]
        constraints = [models.UniqueConstraint(fields=["provider", "dedupe_key"], name="webhook_once")]


class Refund(TimeStampedModel):
    """Money owed back to a customer. Approving it records what is owed; it is only "paid" once finance records the
    real transfer (amount, method, reference and date)."""

    class Status(models.TextChoices):
        APPROVED = "approved", "Approved, to be paid"
        PAID = "paid", "Paid to the customer"

    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="refunds")
    suborder = models.OneToOneField("orders.SellerOrder", null=True, blank=True, on_delete=models.PROTECT, related_name="refund",
                                    help_text="Empty when the whole payment is returned, e.g. paid after the stock was gone.")
    number = models.CharField(max_length=16, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED, db_index=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    method = models.CharField(max_length=40, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.number
