from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from .models import Account, LedgerEntry, LedgerTransaction

ZERO = Decimal("0.00")


class Unbalanced(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    account: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    seller_id: int | None = None
    suborder_id: int | None = None


@transaction.atomic
def post(kind: str, memo: str, lines: list[Line], *, order=None, payment=None, user=None, reverses=None) -> LedgerTransaction:
    """Record one balanced financial event. Zero lines are dropped; an unbalanced event is refused."""
    lines = [l for l in lines if l.debit or l.credit]
    debits, credits = sum((l.debit for l in lines), ZERO), sum((l.credit for l in lines), ZERO)
    if not lines or debits != credits:
        raise Unbalanced(f"Debits {debits} and credits {credits} must be equal and not zero.")
    tx = LedgerTransaction.objects.create(kind=kind, memo=memo[:300], order=order, payment=payment, created_by=user, reverses=reverses)
    LedgerEntry.objects.bulk_create([LedgerEntry(transaction=tx, account=l.account, debit=l.debit, credit=l.credit,
                                                 seller_id=l.seller_id, suborder_id=l.suborder_id) for l in lines])
    return tx


@transaction.atomic
def reverse(tx: LedgerTransaction, memo: str, user=None) -> LedgerTransaction:
    """Undo a transaction by posting its mirror image. The original stays."""
    lines = [Line(e.account, debit=e.credit, credit=e.debit, seller_id=e.seller_id, suborder_id=e.suborder_id) for e in tx.entries.all()]
    return post(LedgerTransaction.Kind.REVERSAL, memo, lines, order=tx.order, payment=tx.payment, user=user, reverses=tx)


def balances(**filters) -> dict[str, Decimal]:
    """Balance per account as credit minus debit (positive = owed by VEYRA or earned), except cash (debit minus credit)."""
    rows = LedgerEntry.objects.filter(**filters).values("account").annotate(d=Sum("debit"), c=Sum("credit"))
    out = defaultdict(lambda: ZERO)
    for r in rows:
        out[r["account"]] = (r["d"] - r["c"]) if r["account"] in {Account.CASH, Account.PAYMENT_FEES, Account.DISCOUNTS} else (r["c"] - r["d"])
    return dict(out)
