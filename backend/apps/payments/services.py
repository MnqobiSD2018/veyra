"""Collecting and verifying payments. An order is paid only when its payment is verified: by finance staff for a
bank transfer, or by asking the provider itself for automatic methods. A notification alone is never enough.
"""

import logging
import secrets
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.orders import services as orders
from apps.orders.models import Order, OrderEvent

from . import providers
from .models import Payment, WebhookEvent

log = logging.getLogger("veyra.payments")


class PaymentRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_payment_change"


def _reference() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I: people type these into banking apps
    for _ in range(20):
        ref = "VYP-" + "".join(secrets.choice(alphabet) for _ in range(8))
        if not Payment.objects.filter(reference=ref).exists():
            return ref
    raise RuntimeError("Could not find a free payment reference.")


def start(order: Order, provider: providers.Provider) -> Payment:
    payment = Payment.objects.create(order=order, provider=provider.code, reference=_reference(), amount=order.total,
                                     currency=order.currency)
    payment.instructions = provider.start(payment)
    payment.save(update_fields=["instructions"])
    return payment


@transaction.atomic
def confirm_received(payment: Payment, amount, received_on: date, bank_reference: str, user, note: str = "") -> Payment:
    """Finance records a bank transfer that has arrived. The amount must match the order total exactly."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if not providers.REGISTRY[payment.provider].manual:
        raise PaymentRuleBroken("This payment is confirmed by its provider, not by hand.")
    if payment.status == Payment.Status.VERIFIED:
        raise PaymentRuleBroken("This payment is already confirmed.")
    if payment.status != Payment.Status.PENDING:
        raise PaymentRuleBroken(f"This payment is {payment.get_status_display().lower()}.")
    amount = Decimal(str(amount))
    if amount != payment.amount:
        raise PaymentRuleBroken(f"The order total is {payment.currency} {payment.amount}, but {amount} was received. "
                                "Record a matching amount, or contact the customer about the difference.")
    if received_on > timezone.localdate():
        raise PaymentRuleBroken("The date received can’t be in the future.")
    if not bank_reference.strip():
        raise PaymentRuleBroken("Enter the bank’s reference for the transfer.")
    payment.status, payment.amount_received, payment.received_on = Payment.Status.VERIFIED, amount, received_on
    payment.provider_reference, payment.note = bank_reference.strip()[:80], note.strip()[:300]
    payment.verified_at, payment.verified_by = timezone.now(), user
    payment.save()
    orders.payment_verified(payment, user)
    log.info("payment %s confirmed by user %s", payment.reference, user.pk)
    return payment


@transaction.atomic
def mark_failed(payment: Payment, user, reason: str) -> Payment:
    if not reason.strip():
        raise PaymentRuleBroken("Say why the payment failed.")
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != Payment.Status.PENDING:
        raise PaymentRuleBroken(f"This payment is {payment.get_status_display().lower()}.")
    payment.status, payment.note = Payment.Status.FAILED, reason.strip()[:300]
    payment.save(update_fields=["status", "note", "updated_at"])
    OrderEvent.objects.create(order=payment.order, kind=OrderEvent.Kind.PAYMENT_FAILED, message=reason.strip()[:300], by=user)
    from apps.orders import emails

    emails.payment_failed(payment, reason.strip())
    return payment


def handle_notification(provider_code: str, request) -> str:
    """
    Process one provider notification. A replay (same event again) is recorded once and otherwise ignored.
    Returns a short outcome for the log and the response.
    """
    provider = providers.get(provider_code)
    notice = provider.parse_notification(request)  # authenticates it, or raises
    try:
        with transaction.atomic():
            event = WebhookEvent.objects.create(provider=provider.code, dedupe_key=notice.dedupe_key[:160], payload=notice.payload)
    except IntegrityError:
        return "duplicate: already processed"

    payment = Payment.objects.filter(reference=notice.payment_reference, provider=provider.code).first()
    if payment is None:
        outcome = "unknown payment reference"
    elif not notice.claims_paid:
        outcome = "not a payment"
    elif payment.status == Payment.Status.VERIFIED:
        outcome = "already verified"
    else:
        # Never trust the notification on its own: ask the provider.
        confirmation = provider.confirm(payment)
        if not confirmation.paid:
            outcome = "provider says not paid"
        elif confirmation.amount != payment.amount:
            outcome = f"amount mismatch: expected {payment.amount}, provider says {confirmation.amount}"
            OrderEvent.objects.create(order=payment.order, kind=OrderEvent.Kind.ATTENTION, internal=True, message=outcome)
        else:
            with transaction.atomic():
                locked = Payment.objects.select_for_update().get(pk=payment.pk)
                if locked.status != Payment.Status.VERIFIED:
                    locked.status, locked.amount_received = Payment.Status.VERIFIED, confirmation.amount
                    locked.provider_reference = (confirmation.provider_reference or notice.provider_reference)[:80]
                    locked.verified_at = timezone.now()
                    locked.save()
                    orders.payment_verified(locked)
            outcome = "verified"
    WebhookEvent.objects.filter(pk=event.pk).update(payment=payment, outcome=outcome[:200])
    log.info("%s notification %s: %s", provider.code, notice.dedupe_key, outcome)
    return outcome
