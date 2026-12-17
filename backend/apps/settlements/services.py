"""Seller settlements and payouts.

Rules (spec Part 29.4–29.5):
- Nothing is owed until the customer's payment is verified, and nothing is paid for unpaid, cancelled or refunded
  orders.
- A settlement is released (becomes "ready") at the point the policy names; by default once payment is verified, the
  seller has confirmed the stock and accepted the order.
- Finance approves ready settlements; they are then paid in a payout. Before approving and again before paying, every
  safeguard is checked: payment confirmed, seller active, stock confirmed, seller accepted (when the policy needs it),
  no open problem or dispute, not refunded, and payout details verified.
- A payout is "paid" only with the real amount, method, reference and date. Only then does the ledger record the money
  as paid to the seller.
"""

import logging
import random
import re
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.ledger import services as ledger
from apps.ledger.models import Account, LedgerTransaction
from apps.orders.models import OrderStatus, SellerOrder
from apps.sellers import services as sellers

from . import crypto
from .models import (AUTOMATIC, Payout, PayoutAccount, PayoutMethod, ReleasePoint, Settlement, SettlementPolicy,
                     SettlementStatus as S)

log = logging.getLogger("veyra.settlements")
audit = logging.getLogger("veyra.audit")
ZERO = Decimal("0.00")


class SettlementRuleBroken(APIException):
    status_code = 400
    default_code = "settlement_rule"


# ------------------------------------------------------------------ keeping settlements in step with the order

def create_for(sub: SellerOrder) -> Settlement | None:
    """Called when an order is placed. VEYRA's own stock has no seller to pay."""
    if sub.seller_id is None:
        return None
    return Settlement.objects.create(suborder=sub, seller_id=sub.seller_id, amount=sub.seller_payable)


def _open_issue(sub: SellerOrder) -> bool:
    return sub.issues.filter(resolved_at__isnull=True).exists()


def _automatic_status(sub: SellerOrder, policy: SettlementPolicy) -> str:
    order = sub.order
    if order.status in {OrderStatus.CANCELLED, OrderStatus.EXPIRED}:
        return S.CANCELLED
    if order.status == OrderStatus.AWAITING_PAYMENT:
        return S.AWAITING_PAYMENT
    if sub.status in {SellerOrder.Status.CANCELLED, SellerOrder.Status.RETURNED} or sub.refunded_at:
        return S.REVERSED
    if order.status == OrderStatus.REFUNDED:  # the whole payment went back before anything was owed
        return S.CANCELLED
    if order.status != OrderStatus.PAID:  # needs attention: money in, but no stock to sell
        return S.PAYMENT_PENDING
    if _open_issue(sub):
        return S.DISPUTED
    if not sub.stock_confirmed_at:
        return S.AWAITING_STOCK
    point = policy.release_after
    if point in {ReleasePoint.ACCEPTED, ReleasePoint.DISPATCHED, ReleasePoint.DELIVERED} and not sub.accepted_at:
        return S.AWAITING_ACCEPTANCE
    if point in {ReleasePoint.DISPATCHED, ReleasePoint.DELIVERED} and not sub.dispatched_at:
        return S.AWAITING_DISPATCH
    if point == ReleasePoint.DELIVERED and not sub.delivered_at:
        return S.AWAITING_DELIVERY
    return S.READY


def refresh(sub: SellerOrder) -> Settlement | None:
    """Re-work the settlement's status after anything happens to its shipment. People's decisions (approved, on hold,
    rejected, paid) stay, except that a new dispute or a refund always stops an unpaid settlement."""
    st = Settlement.objects.select_for_update(of=("self",)).filter(suborder=sub, kind=Settlement.Kind.PAYABLE).select_related("payout").first()
    if st is None or st.status == S.PAID:
        return st
    sub =SellerOrder.objects.select_related("order").get(pk=sub.pk)
    auto = _automatic_status(sub, SettlementPolicy.current())
    if st.status in AUTOMATIC:
        new = auto
    elif auto in {S.REVERSED, S.CANCELLED} or (auto == S.DISPUTED and st.status == S.PENDING):
        new = auto  # a refund stops any unpaid settlement; a new problem stops an approved one (a held one stays held)
    else:
        new = st.status
    if new != st.status:
        if st.payout_id and st.payout.status in {Payout.Status.REQUESTED, Payout.Status.APPROVED}:
            _drop_from_payout(st)
        st.status = new
        if new in AUTOMATIC:
            st.approved_by, st.approved_at = None, None
        st.save(update_fields=["status", "payout", "approved_by", "approved_at", "updated_at"])
    return st


def refresh_policy_wide() -> int:
    """After the policy changes, re-work every settlement still waiting on the old rules."""
    n = 0
    for st in Settlement.objects.filter(status__in=AUTOMATIC, kind=Settlement.Kind.PAYABLE).select_related("suborder"):
        with transaction.atomic():
            before = st.status
            if refresh(st.suborder).status != before:
                n += 1
    return n


# ------------------------------------------------------------------ the safeguards

@dataclass
class Check:
    key: str
    label: str
    ok: bool


def verified_account(seller_id) -> PayoutAccount | None:
    return PayoutAccount.objects.filter(seller_id=seller_id, status=PayoutAccount.Status.VERIFIED).first()


def checks(st: Settlement, policy: SettlementPolicy | None = None) -> list[Check]:
    policy = policy or SettlementPolicy.current()
    if st.kind == Settlement.Kind.RECOVERY:
        return [Check("recovery", "Recovers money from the seller after a refund", True)]
    sub, seller = st.suborder, st.seller
    point = policy.release_after
    out = [
        Check("payment", "Customer payment verified", sub.order.status == OrderStatus.PAID),
        Check("seller", "Seller is approved and not suspended", sellers.approved(seller)),
        Check("stock", "Seller confirmed the stock", bool(sub.stock_confirmed_at)),
    ]
    if point != ReleasePoint.STOCK_CONFIRMED:
        out.append(Check("accepted", "Seller accepted the order", bool(sub.accepted_at)))
    if point in {ReleasePoint.DISPATCHED, ReleasePoint.DELIVERED}:
        out.append(Check("dispatched", "Shipment dispatched", bool(sub.dispatched_at)))
    if point == ReleasePoint.DELIVERED:
        out.append(Check("delivered", "Shipment delivered", bool(sub.delivered_at)))
    out += [
        Check("no_issue", "No open problem or dispute", not _open_issue(sub)),
        Check("not_refunded", "Not cancelled, returned or refunded",
              not sub.refunded_at and sub.status not in {SellerOrder.Status.CANCELLED, SellerOrder.Status.RETURNED}),
    ]
    if policy.require_verified_payout_details:
        out.append(Check("payout_details", "Seller’s payout details verified", verified_account(seller.pk) is not None))
    return out


def _require_checks(st: Settlement, doing: str) -> None:
    failed = [c.label.lower() for c in checks(st) if not c.ok]
    if failed:
        raise SettlementRuleBroken(f"{st.suborder.number} can’t be {doing}: needs {', '.join(failed)}.")


# ------------------------------------------------------------------ finance actions on one settlement

def _locked(st: Settlement) -> Settlement:
    return Settlement.objects.select_for_update(of=("self",)).select_related("suborder__order", "seller", "payout").get(pk=st.pk)


@transaction.atomic
def approve(st: Settlement, user) -> Settlement:
    st = _locked(st)
    if st.status != S.READY:
        raise SettlementRuleBroken(f"Only a settlement that is ready can be approved. This one is {st.get_status_display().lower()}.")
    _require_checks(st, "approved")
    st.status, st.approved_by, st.approved_at = S.PENDING, user, timezone.now()
    st.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    audit.info("settlement %s approved by %s", st.pk, user.email)
    return st


@transaction.atomic
def hold(st: Settlement, user, reason: str) -> Settlement:
    st = _locked(st)
    if not reason.strip():
        raise SettlementRuleBroken("Say why the settlement is on hold.")
    if st.status in {S.PAID, S.REVERSED, S.CANCELLED}:
        raise SettlementRuleBroken(f"A settlement that is {st.get_status_display().lower()} can’t be put on hold.")
    if st.payout_id and st.payout.status in {Payout.Status.REQUESTED, Payout.Status.APPROVED}:
        _drop_from_payout(st)
    st.status, st.status_note = S.ON_HOLD, reason.strip()[:300]
    st.save(update_fields=["status", "status_note", "payout", "updated_at"])
    audit.info("settlement %s held by %s: %s", st.pk, user.email, reason)
    return st


@transaction.atomic
def reject(st: Settlement, user, reason: str) -> Settlement:
    st = _locked(st)
    if not reason.strip():
        raise SettlementRuleBroken("Say why the settlement is rejected.")
    if st.status in {S.PAID, S.REVERSED, S.CANCELLED}:
        raise SettlementRuleBroken(f"A settlement that is {st.get_status_display().lower()} can’t be rejected.")
    if st.payout_id and st.payout.status in {Payout.Status.REQUESTED, Payout.Status.APPROVED}:
        _drop_from_payout(st)
    st.status, st.status_note = S.FAILED, reason.strip()[:300]
    st.save(update_fields=["status", "status_note", "payout", "updated_at"])
    audit.info("settlement %s rejected by %s: %s", st.pk, user.email, reason)
    return st


@transaction.atomic
def release(st: Settlement, user) -> Settlement:
    """Take a settlement off hold (or out of rejected) and let its status follow the order again."""
    st = _locked(st)
    if st.status not in {S.ON_HOLD, S.FAILED}:
        raise SettlementRuleBroken("Only a settlement on hold or rejected can be released.")
    st.status, st.status_note = S.AWAITING_PAYMENT, ""  # any automatic status; refresh works out the right one
    st.save(update_fields=["status", "status_note", "updated_at"])
    audit.info("settlement %s released by %s", st.pk, user.email)
    return refresh(st.suborder)


# ------------------------------------------------------------------ what a seller is owed

def balances(seller) -> dict:
    """Available: approved and not yet in a payout (recoveries netted off). Pending: still waiting on the order or on
    finance. In payout: requested or approved, not yet paid. Paid: total of paid payouts."""
    rows = Settlement.objects.filter(seller=seller)
    total = lambda qs: qs.aggregate(t=Sum("amount"))["t"] or ZERO  # noqa: E731
    waiting = {S.AWAITING_STOCK, S.AWAITING_ACCEPTANCE, S.AWAITING_DISPATCH, S.AWAITING_DELIVERY, S.READY, S.ON_HOLD,
               S.DISPUTED, S.PAYMENT_PENDING}
    return {
        "available": total(rows.filter(status=S.PENDING, payout__isnull=True)),
        "pending": total(rows.filter(status__in=waiting)),
        "in_payout": total(Settlement.objects.filter(seller=seller, payout__status__in=[Payout.Status.REQUESTED, Payout.Status.APPROVED])),
        "paid": Payout.objects.filter(seller=seller, status=Payout.Status.PAID).aggregate(t=Sum("amount_paid"))["t"] or ZERO,
    }


# ------------------------------------------------------------------ payouts

def _new_number() -> str:
    stamp = timezone.localdate().strftime("%y%m")
    for _ in range(20):
        number = f"PO-{stamp}-{random.SystemRandom().randint(10000, 99999)}"
        if not Payout.objects.filter(number=number).exists():
            return number
    raise RuntimeError("No free payout number.")


def _drop_from_payout(st: Settlement) -> None:
    """Take a settlement out of an unpaid payout and correct the payout's amount (closing it if nothing is left)."""
    payout = Payout.objects.select_for_update().get(pk=st.payout_id)
    st.payout = None
    Settlement.objects.filter(pk=st.pk).update(payout=None)
    rest = payout.settlements.exclude(pk=st.pk)
    payout.amount = rest.aggregate(t=Sum("amount"))["t"] or ZERO
    if payout.amount <= 0:
        rest.update(payout=None)
        payout.status, payout.reason = Payout.Status.REJECTED, "Nothing left to pay after a settlement was stopped."
    payout.save(update_fields=["amount", "status", "reason", "updated_at"])


@transaction.atomic
def create_payout(seller, user, *, requested: bool, settlement_ids=None) -> Payout:
    """Gather approved settlements (all available ones, or those chosen) into one payout. A seller's request starts as
    "requested"; one made by finance is approved at once."""
    policy = SettlementPolicy.current()
    if requested and not policy.sellers_can_request_payouts:
        raise SettlementRuleBroken("Payout requests are switched off. VEYRA pays approved settlements on its own schedule.")
    qs = Settlement.objects.select_for_update().filter(seller=seller, status=S.PENDING, payout__isnull=True)
    if settlement_ids is not None:
        qs = qs.filter(pk__in=settlement_ids)
        if qs.count() != len(set(settlement_ids)):
            raise SettlementRuleBroken("Only approved settlements that aren’t already in a payout can be paid.")
    rows = list(qs.select_related("suborder__order", "seller"))
    amount = sum((r.amount for r in rows), ZERO)
    if not rows or amount <= 0:
        raise SettlementRuleBroken("There’s nothing available to pay yet.")
    if amount < policy.minimum_payout:
        raise SettlementRuleBroken(f"The smallest payout is {policy.minimum_payout}. {amount} is available.")
    account = verified_account(seller.pk)
    if account is None and policy.require_verified_payout_details:
        raise SettlementRuleBroken("The seller’s payout details haven’t been verified yet.")
    now = timezone.now()
    payout = Payout.objects.create(seller=seller, number=_new_number(), amount=amount, account=account, requested_by=user,
                                   status=Payout.Status.REQUESTED if requested else Payout.Status.APPROVED,
                                   approved_by=None if requested else user, approved_at=None if requested else now)
    Settlement.objects.filter(pk__in=[r.pk for r in rows]).update(payout=payout, updated_at=now)
    audit.info("payout %s for %s created by %s", payout.number, amount, user.email)
    if requested:
        from apps.notifications.services import backend, notify_staff

        notify_staff("staff.payout_request", title=f"Payout request {payout.number}: {amount} USD",
                     body=f"{seller.email} asked to be paid {amount} USD for {len(rows)} order{'s' if len(rows) != 1 else ''}.",
                     link=backend(f"/django-admin/settlements/payout/{payout.pk}/change/"), action="Review the payout")
        _tell(payout, f"Payout {payout.number} requested", f"We’ve received your request for {amount} USD. Finance will review it, "
              "usually within two working days.")
    else:
        _tell(payout, f"Payout {payout.number} on its way", f"VEYRA is paying you {amount} USD. We’ll tell you when it has been sent.")
    return payout


def _tell(payout: Payout, title: str, body: str) -> None:
    from apps.notifications.services import notify_seller

    notify_seller("seller.payout", payout.seller, title=title, body=body, link="/seller/payouts", action="See your payouts")


def _locked_payout(payout: Payout) -> Payout:
    return Payout.objects.select_for_update(of=("self",)).select_related("seller", "account").get(pk=payout.pk)


@transaction.atomic
def approve_payout(payout: Payout, user) -> Payout:
    payout = _locked_payout(payout)
    if payout.status != Payout.Status.REQUESTED:
        raise SettlementRuleBroken("Only a requested payout can be approved.")
    payout.status, payout.approved_by, payout.approved_at = Payout.Status.APPROVED, user, timezone.now()
    payout.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    _tell(payout, f"Payout {payout.number} approved", f"Finance approved your payout of {payout.amount} USD. We’ll tell you when it has been sent.")
    return payout


@transaction.atomic
def reject_payout(payout: Payout, user, reason: str, *, failed=False) -> Payout:
    """Refuse a request, or record that an approved transfer failed. Its settlements become available again."""
    payout = _locked_payout(payout)
    allowed = {Payout.Status.APPROVED} if failed else {Payout.Status.REQUESTED, Payout.Status.APPROVED}
    if payout.status not in allowed:
        raise SettlementRuleBroken("A paid payout can’t be changed. Record a correction instead." if payout.status == Payout.Status.PAID
                                   else f"This payout is already {payout.get_status_display().lower()}.")
    if not reason.strip():
        raise SettlementRuleBroken("Give a reason.")
    payout.status, payout.reason = (Payout.Status.FAILED if failed else Payout.Status.REJECTED), reason.strip()[:300]
    payout.save(update_fields=["status", "reason", "updated_at"])
    payout.settlements.update(payout=None, updated_at=timezone.now())
    audit.info("payout %s %s by %s: %s", payout.number, payout.status, user.email, reason)
    _tell(payout, f"Payout {payout.number} {'failed' if failed else 'not approved'}",
          f"{'The transfer of' if failed else 'We couldn’t approve the payout of'} {payout.amount} USD "
          f"{'didn’t go through' if failed else ''}: {payout.reason}\n\nThe orders it covered are available to pay again.".replace("  ", " "))
    return payout


@transaction.atomic
def record_paid(payout: Payout, user, *, amount: Decimal, method: str, reference: str, paid_on, notes: str = "") -> Payout:
    """Record the real transfer. Every safeguard is checked again, because things can change between approval and
    payment. The ledger moves the money from "owed to the seller" to paid only here."""
    payout = _locked_payout(payout)
    if payout.status != Payout.Status.APPROVED:
        raise SettlementRuleBroken("Only an approved payout can be marked paid." if payout.status != Payout.Status.PAID
                                   else "This payout is already recorded as paid.")
    if amount != payout.amount:
        raise SettlementRuleBroken(f"Record the exact amount sent: {payout.amount}. If a different amount was sent, mark this "
                                   "payout failed and make a new one.")
    if method not in PayoutMethod.values:
        raise SettlementRuleBroken("Choose how the money was sent.")
    if not reference.strip():
        raise SettlementRuleBroken("Enter the bank or mobile money transaction reference.")
    if paid_on is None or paid_on > timezone.localdate():
        raise SettlementRuleBroken("Enter the date the money was sent (not a future date).")
    rows = list(payout.settlements.select_for_update(of=("self",)).select_related("suborder__order", "seller"))
    for st in rows:
        if st.status != S.PENDING:
            raise SettlementRuleBroken(f"{st.suborder.number} is now {st.get_status_display().lower()}. Take it out of this payout first.")
        _require_checks(st, "paid")
    if sum((r.amount for r in rows), ZERO) != payout.amount:
        raise SettlementRuleBroken("The payout no longer matches its settlements. Reject it and make a new one.")

    now = timezone.now()
    payout.status, payout.amount_paid, payout.method, payout.reference = Payout.Status.PAID, amount, method, reference.strip()[:80]
    payout.paid_on, payout.paid_by, payout.paid_at, payout.notes = paid_on, user, now, notes.strip()[:500]
    payout.save()
    Settlement.objects.filter(pk__in=[r.pk for r in rows]).update(status=S.PAID, updated_at=now)
    # Owed to the seller goes down by each settlement (a recovery adds back what the seller owed); cash goes out once.
    entries = [ledger.Line(Account.SELLER_PAYABLE, debit=r.amount, seller_id=r.seller_id, suborder_id=r.suborder_id) for r in rows if r.amount > 0]
    entries += [ledger.Line(Account.SELLER_PAYABLE, credit=-r.amount, seller_id=r.seller_id, suborder_id=r.suborder_id) for r in rows if r.amount < 0]
    entries.append(ledger.Line(Account.CASH, credit=amount))
    ledger.post(LedgerTransaction.Kind.SELLER_PAYOUT, f"Payout {payout.number} to {payout.seller.email}, ref {payout.reference}", entries, user=user)
    audit.info("payout %s recorded paid by %s, ref %s", payout.number, user.email, payout.reference)
    _email_seller_paid(payout)
    return payout


def _email_seller_paid(payout: Payout) -> None:
    _tell(payout, f"Payout {payout.number} sent",
          f"VEYRA has sent you {payout.amount_paid} USD ({payout.get_method_display().lower()}, reference {payout.reference}, "
          f"on {payout.paid_on:%d %b %Y}).\n\nYou can see which orders it covers under Payouts in your seller area.")


# ------------------------------------------------------------------ refunds that affect a settlement

def on_refund(sub: SellerOrder, user) -> None:
    """A shipment was refunded. An unpaid settlement is reversed; if the seller was already paid, the money is
    recovered from their next payout."""
    st = Settlement.objects.select_for_update().filter(suborder=sub, kind=Settlement.Kind.PAYABLE).first()
    if st is None:
        return
    if st.status == S.PAID:
        Settlement.objects.create(kind=Settlement.Kind.RECOVERY, suborder=sub, seller_id=st.seller_id, amount=-st.amount,
                                  status=S.PENDING, approved_by=user, approved_at=timezone.now(),
                                  status_note=f"Refund of {sub.number} after the seller was paid")
        return
    if st.payout_id and st.payout.status in {Payout.Status.REQUESTED, Payout.Status.APPROVED}:
        _drop_from_payout(st)
    st.status, st.status_note = S.REVERSED, "Shipment refunded"
    st.save(update_fields=["status", "status_note", "payout", "updated_at"])


# ------------------------------------------------------------------ payout details

DIGITS = re.compile(r"^[0-9]{6,20}$")
MOBILE = re.compile(r"^(\+?263|0)7[1378]\d{7}$")


@transaction.atomic
def submit_account(seller, user, *, method: str, account_name: str, number: str, bank_name="", branch="", mobile_provider="") -> PayoutAccount:
    """New details wait for finance to verify them. Until then, any verified details stay in use."""
    from rest_framework.exceptions import ValidationError

    number = re.sub(r"[\s-]", "", number)
    errors = {}
    if method not in PayoutMethod.values:
        errors["method"] = ["Choose bank transfer or mobile money."]
    if not account_name.strip():
        errors["account_name"] = ["Enter the name the account is registered in."]
    if method == PayoutMethod.BANK_TRANSFER:
        if not bank_name.strip():
            errors["bank_name"] = ["Enter the bank."]
        if not DIGITS.match(number):
            errors["number"] = ["Enter the account number (digits only)."]
    elif method == PayoutMethod.MOBILE_MONEY:
        if not mobile_provider.strip():
            errors["mobile_provider"] = ["Choose the mobile money service."]
        if not MOBILE.match(number):
            errors["number"] = ["Enter a Zimbabwean mobile number, such as 077 123 4567."]
    if errors:
        raise ValidationError(errors)
    # Only one set waits at a time: a newer submission replaces an older one still waiting.
    PayoutAccount.objects.filter(seller=seller, status=PayoutAccount.Status.PENDING).update(
        status=PayoutAccount.Status.REPLACED, updated_at=timezone.now())
    acct = PayoutAccount.objects.create(
        seller=seller, method=method, account_name=account_name.strip()[:120], bank_name=bank_name.strip()[:80],
        branch=branch.strip()[:80], mobile_provider=mobile_provider.strip()[:40], number_sealed=crypto.seal(number),
        number_last4=number[-4:], submitted_by=user)
    audit.info("payout details submitted for seller %s by %s", seller.pk, user.email)
    return acct


@transaction.atomic
def review_account(acct: PayoutAccount, user, *, approve: bool, note: str = "") -> PayoutAccount:
    acct = PayoutAccount.objects.select_for_update().get(pk=acct.pk)
    if acct.status != PayoutAccount.Status.PENDING:
        raise SettlementRuleBroken("These details have already been reviewed.")
    if acct.submitted_by_id == user.pk:
        raise SettlementRuleBroken("Someone else must verify details you entered.")
    now = timezone.now()
    if approve:
        PayoutAccount.objects.filter(seller=acct.seller, status=PayoutAccount.Status.VERIFIED).update(
            status=PayoutAccount.Status.REPLACED, updated_at=now)
        acct.status = PayoutAccount.Status.VERIFIED
    else:
        if not note.strip():
            raise SettlementRuleBroken("Say why the details are rejected, so the seller can fix them.")
        acct.status = PayoutAccount.Status.REJECTED
    acct.reviewed_by, acct.reviewed_at, acct.review_note = user, now, note.strip()[:300]
    acct.save()
    audit.info("payout details %s %s by %s", acct.pk, acct.status, user.email)
    return acct
