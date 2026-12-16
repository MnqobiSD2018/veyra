"""What VEYRA owes each seller, when it may be paid, and the record of every payout.

A settlement is created for each seller's part of an order (a suborder) when the order is placed. It moves through
the release conditions on its own (payment verified, stock confirmed, seller accepted…) and becomes "ready". Finance
then approves it, and it is paid as part of a payout. A payout is only "paid" once the amount, method, reference and
date of the real transfer are recorded; that is also when the ledger moves the money from "owed to seller" to paid.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel

from . import crypto


def money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, **kw)


class ReleasePoint(models.TextChoices):
    STOCK_CONFIRMED = "stock_confirmed", "After verified payment and stock confirmation"
    ACCEPTED = "accepted", "After the seller accepts (default)"
    DISPATCHED = "dispatched", "After dispatch"
    DELIVERED = "delivered", "After delivery"


class SettlementPolicy(models.Model):
    """The one set of release rules. Edited by a Super Admin."""

    release_after = models.CharField(max_length=20, choices=ReleasePoint.choices, default=ReleasePoint.ACCEPTED)
    require_verified_payout_details = models.BooleanField(default=True)
    sellers_can_request_payouts = models.BooleanField(default=True)
    minimum_payout = money(default=0)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "settlement policy"

    @classmethod
    def current(cls) -> "SettlementPolicy":
        return cls.objects.order_by("pk").first() or cls.objects.create()


class PayoutMethod(models.TextChoices):
    BANK_TRANSFER = "bank_transfer", "Bank transfer"
    MOBILE_MONEY = "mobile_money", "Mobile money"


class PayoutAccount(TimeStampedModel):
    """Where a seller wants to be paid. New details only take effect once finance has verified them, so a stolen
    password alone can't redirect a seller's money."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for verification"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"
        REPLACED = "replaced", "Replaced"

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payout_accounts")
    method = models.CharField(max_length=20, choices=PayoutMethod.choices)
    account_name = models.CharField(max_length=120)
    bank_name = models.CharField(max_length=80, blank=True)
    branch = models.CharField(max_length=80, blank=True)
    mobile_provider = models.CharField(max_length=40, blank=True)
    number_sealed = models.TextField(help_text="Account or mobile number, encrypted.")
    number_last4 = models.CharField(max_length=4)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["seller"], condition=Q(status="verified"), name="one_verified_payout_account")]

    @property
    def number(self) -> str:
        return crypto.unseal(self.number_sealed)

    @property
    def masked(self) -> str:
        return f"•••• {self.number_last4}"

    def summary(self) -> str:
        where = self.bank_name if self.method == PayoutMethod.BANK_TRANSFER else self.mobile_provider
        return f"{self.get_method_display()}, {where} {self.masked}".replace("  ", " ")


class SettlementStatus(models.TextChoices):
    AWAITING_PAYMENT = "awaiting_payment", "Awaiting customer payment"
    PAYMENT_PENDING = "payment_pending", "Payment verification pending"
    AWAITING_STOCK = "awaiting_stock", "Awaiting stock confirmation"
    AWAITING_ACCEPTANCE = "awaiting_acceptance", "Awaiting seller acceptance"
    AWAITING_DISPATCH = "awaiting_dispatch", "Awaiting dispatch"
    AWAITING_DELIVERY = "awaiting_delivery", "Awaiting delivery"
    READY = "ready", "Ready for settlement"
    PENDING = "pending", "Settlement pending"
    PAID = "paid", "Paid"
    ON_HOLD = "on_hold", "On hold"
    FAILED = "failed", "Rejected"
    REVERSED = "reversed", "Reversed"
    DISPUTED = "disputed", "Disputed"
    CANCELLED = "cancelled", "Cancelled, never paid"


# Statuses worked out from the order; the rest are set by people and only change when someone acts.
AUTOMATIC = {SettlementStatus.AWAITING_PAYMENT, SettlementStatus.PAYMENT_PENDING, SettlementStatus.AWAITING_STOCK,
             SettlementStatus.AWAITING_ACCEPTANCE, SettlementStatus.AWAITING_DISPATCH, SettlementStatus.AWAITING_DELIVERY,
             SettlementStatus.READY, SettlementStatus.DISPUTED}


class Settlement(TimeStampedModel):
    class Kind(models.TextChoices):
        PAYABLE = "payable", "Owed to the seller"
        RECOVERY = "recovery", "Recovered from the seller (refund after payout)"

    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PAYABLE)
    suborder = models.ForeignKey("orders.SellerOrder", on_delete=models.PROTECT, related_name="settlements")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="settlements")
    amount = money(help_text="Positive when VEYRA owes the seller; negative for a recovery.")
    status = models.CharField(max_length=20, choices=SettlementStatus.choices, default=SettlementStatus.AWAITING_PAYMENT, db_index=True)
    status_note = models.CharField(max_length=300, blank=True, help_text="Why it is on hold, rejected or reversed.")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    payout = models.ForeignKey("Payout", null=True, blank=True, on_delete=models.PROTECT, related_name="settlements")

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["suborder"], condition=Q(kind="payable"), name="one_payable_settlement")]

    def __str__(self):
        return f"{self.suborder.number} {self.amount} ({self.status})"


class Payout(TimeStampedModel):
    """Money sent to a seller for one or more settlements."""

    class Status(models.TextChoices):
        REQUESTED = "requested", "Requested by the seller"
        APPROVED = "approved", "Approved, to be paid"
        PAID = "paid", "Paid"
        REJECTED = "rejected", "Rejected"
        FAILED = "failed", "Transfer failed"

    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payouts")
    number = models.CharField(max_length=16, unique=True)
    amount = money()
    status = models.CharField(max_length=10, choices=Status.choices, db_index=True)
    account = models.ForeignKey(PayoutAccount, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    # The real transfer, recorded by finance. All required before a payout counts as paid.
    amount_paid = money(null=True, blank=True)
    method = models.CharField(max_length=20, choices=PayoutMethod.choices, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    paid_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    reason = models.CharField(max_length=300, blank=True, help_text="Why it was rejected or failed.")

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.number
