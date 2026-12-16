"""VEYRA's double-entry financial ledger.

Every financial event is one `LedgerTransaction` whose entries balance: total debits equal total credits. The
database checks the balance when the transaction commits and refuses to change or delete entries afterwards.
Mistakes are fixed with a reversing transaction, never by editing history.

The customer's money is never all VEYRA's: it is split into what is owed to each seller, VEYRA's markup and
delivery fees, each in its own account.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q


class Account(models.TextChoices):
    # Assets
    CASH = "cash", "Customer payments received"
    # Liabilities
    SELLER_PAYABLE = "seller_payable", "Owed to sellers"
    DELIVERY_FEES = "delivery_fees", "Delivery fees collected"
    REFUND_LIABILITY = "refund_liability", "Refunds owed to customers"
    # Income
    MARKUP_REVENUE = "markup_revenue", "VEYRA markup revenue"
    # Contra / expense
    PAYMENT_FEES = "payment_fees", "Payment processing fees"
    DISCOUNTS = "discounts", "Discounts given"


class LedgerTransaction(models.Model):
    class Kind(models.TextChoices):
        PAYMENT_RECEIVED = "payment_received", "Customer payment received"
        REVERSAL = "reversal", "Reversal"
        ADJUSTMENT = "adjustment", "Adjustment"
        SELLER_PAYOUT = "seller_payout", "Seller payout"
        REFUND = "refund", "Refund"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    memo = models.CharField(max_length=300)
    order = models.ForeignKey("orders.Order", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_transactions")
    payment = models.ForeignKey("payments.Payment", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_transactions")
    reverses = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"#{self.pk} {self.get_kind_display()}: {self.memo}"


class LedgerEntry(models.Model):
    transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="entries")
    account = models.CharField(max_length=20, choices=Account.choices, db_index=True)
    debit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    credit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                               help_text="For amounts owed to or paid to one seller. Empty on seller lines means VEYRA's own stock.")
    suborder = models.ForeignKey("orders.SellerOrder", null=True, blank=True, on_delete=models.PROTECT, related_name="ledger_entries")

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "ledger entries"
        constraints = [
            models.CheckConstraint(condition=Q(debit__gte=0) & Q(credit__gte=0), name="ledger_amounts_not_negative"),
            models.CheckConstraint(condition=(Q(debit=0) & Q(credit__gt=0)) | (Q(credit=0) & Q(debit__gt=0)),
                                   name="ledger_entry_one_side"),
        ]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValueError("Ledger entries are permanent. Post a reversing transaction instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Ledger entries are permanent.")
