"""Every stock change in VEYRA goes through here.

Each function runs in a transaction, locks the stock record (SELECT ... FOR UPDATE) before reading it, checks the
rules, changes the quantities and writes one ledger line per quantity changed. Two sales of the last unit, from any
channel, are therefore served one after the other, and the second one sees that nothing is left.
"""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .models import (AdjustmentReason, Bucket, InventoryLocation, InventoryMovement, InventoryRecord, MovementType,
                     ReturnCondition, StockReservation, StockReturn)

log = logging.getLogger("veyra.inventory")

RESERVATION_MINUTES = getattr(settings, "STOCK_RESERVATION_MINUTES", 30)


class OutOfStock(APIException):
    status_code = 409
    default_code = "out_of_stock"
    default_detail = "Sorry, that is no longer in stock."


class StockRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_stock_change"


# ------------------------------------------------------------------ locations and records

def default_location(owner=None) -> InventoryLocation:
    loc = InventoryLocation.objects.filter(owner=owner, is_default=True).first()
    if loc:
        return loc
    name = "VEYRA warehouse" if owner is None else "Main store"
    loc, _ = InventoryLocation.objects.get_or_create(owner=owner, name=name, defaults={"is_default": True})
    return loc


def record_for(variant, location: InventoryLocation | None = None) -> InventoryRecord:
    location = location or default_location(variant.product.seller)
    if location.owner_id != variant.product.seller_id:
        raise StockRuleBroken("That location belongs to someone else.")
    record, _ = InventoryRecord.objects.get_or_create(variant=variant, location=location)
    return record


def _locked(record: InventoryRecord) -> InventoryRecord:
    return (InventoryRecord.objects.select_for_update(of=("self",))
            .select_related("variant__product", "location").get(pk=record.pk))


def _move(record: InventoryRecord, movement_type: str, bucket: str, change: int, *, user=None, reason="", reference="",
          reservation=None, stock_return=None) -> InventoryMovement:
    """Change one quantity on a locked record and write its ledger line. The caller has checked the rules."""
    before = getattr(record, bucket)
    after = before + change
    was_available = record.available
    if after < 0:
        raise StockRuleBroken(f"That would leave {Bucket(bucket).label.lower()} below zero.")
    setattr(record, bucket, after)
    record.last_movement_at = timezone.now()
    if record.reserved > record.on_hand:
        raise OutOfStock("Those units are held for online orders and cannot be removed.")
    record.save(update_fields=[bucket, "last_movement_at"])
    if was_available > record.reorder_threshold >= record.available:
        _low_stock(record)
    return InventoryMovement.objects.create(
        record=record, product=record.variant.product, variant=record.variant, seller=record.variant.product.seller,
        location=record.location, movement_type=movement_type, bucket=bucket, quantity_change=change,
        previous_quantity=before, new_quantity=after, reason=reason[:300], reference=reference[:60],
        reservation=reservation, stock_return=stock_return, user=user)


def _low_stock(record: InventoryRecord) -> None:
    """Tell whoever restocks it, once a day per size, when a size drops to its reorder threshold."""
    from django.core.cache import cache

    from apps.notifications.services import notify_seller, notify_staff

    if not cache.add(f"low-stock:{record.pk}", 1, 6 * 3600):
        return
    v = record.variant
    product = v.product
    title = f"Low stock: {product.name}, {v.colour.name} {v.size}"
    body = (f"Only {record.available} left of {product.name} ({product.style_code}) in {v.colour.name}, size {v.size}, "
            f"at {record.location.name}.")
    if product.seller_id:
        notify_seller("seller.low_stock", product.seller, title=title, body=body + " Restock it from the Stock page.",
                      link="/seller/pos/stock", action="Open stock")
    else:
        notify_staff("staff.low_stock", title=title, body=body)


def _positive(quantity: int) -> int:
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        raise StockRuleBroken("Enter a whole number greater than zero.")
    return quantity


def _out_of_stock(record: InventoryRecord, wanted: int) -> OutOfStock:
    v = record.variant
    left = record.available
    what = f"{v.product.name} in {v.colour.name}, size {v.size}"
    return OutOfStock(f"{what} is out of stock." if left <= 0 else f"Only {left} of {what} left.")


# ------------------------------------------------------------------ receiving stock

@transaction.atomic
def set_initial_stock(record: InventoryRecord, quantity: int, user=None, reason="Initial stock") -> InventoryMovement | None:
    """The starting quantity of a new variant. Later changes are restocks or adjustments, never a second 'initial'."""
    record = _locked(record)
    if record.movements.exists():
        raise StockRuleBroken("This variant already has stock history. Use a restock or an adjustment.")
    if quantity == 0:
        return None
    return _move(record, MovementType.INITIAL, Bucket.ON_HAND, _positive(quantity), user=user, reason=reason)


@transaction.atomic
def restock(record: InventoryRecord, quantity: int, user, reference="", note="") -> InventoryMovement:
    record = _locked(record)
    quantity = _positive(quantity)
    movement = _move(record, MovementType.RESTOCK, Bucket.ON_HAND, quantity, user=user, reason=note or "Stock received", reference=reference)
    if record.incoming:
        record.incoming = max(0, record.incoming - quantity)
        record.save(update_fields=["incoming"])
    return movement


@transaction.atomic
def adjust(record: InventoryRecord, change: int, reason: str, user, note="") -> list[InventoryMovement]:
    """
    Correct a record, always with a reason. Damaged items move from on hand to damaged rather than vanishing;
    lost items and count corrections change on hand. Units held for online orders cannot be adjusted away.
    """
    if reason not in AdjustmentReason.values:
        raise StockRuleBroken("Choose a reason for the adjustment.")
    if reason == AdjustmentReason.OTHER and not note.strip():
        raise StockRuleBroken("Describe the reason when you choose “Other”.")
    if not isinstance(change, int) or isinstance(change, bool) or change == 0:
        raise StockRuleBroken("Enter how many units to add or remove.")
    record = _locked(record)
    label = AdjustmentReason(reason).label + (f": {note.strip()}" if note.strip() else "")

    if reason == AdjustmentReason.DAMAGED:
        if change > 0:
            raise StockRuleBroken("Damaged items can only be taken out of sellable stock.")
        if record.available < -change:
            raise _out_of_stock(record, -change)
        return [_move(record, MovementType.DAMAGED, Bucket.ON_HAND, change, user=user, reason=label),
                _move(record, MovementType.DAMAGED, Bucket.DAMAGED, -change, user=user, reason=label)]

    if change < 0 and record.available < -change:
        raise _out_of_stock(record, -change)
    kind = MovementType.CORRECTION if reason == AdjustmentReason.COUNT_CORRECTION else MovementType.ADJUSTMENT
    return [_move(record, kind, Bucket.ON_HAND, change, user=user, reason=label)]


# ------------------------------------------------------------------ selling

@transaction.atomic
def reserve(record: InventoryRecord, quantity: int, reference: str, user=None, minutes: int | None = None) -> StockReservation:
    """Hold units for an online order. Fails cleanly if another sale took them first."""
    quantity = _positive(quantity)
    record = _locked(record)
    if record.available < quantity:
        raise _out_of_stock(record, quantity)
    reservation = StockReservation.objects.create(
        record=record, quantity=quantity, reference=reference,
        expires_at=timezone.now() + timedelta(minutes=minutes or RESERVATION_MINUTES))
    _move(record, MovementType.RESERVATION, Bucket.RESERVED, quantity, user=user, reference=reference, reservation=reservation)
    return reservation


def _close(reservation: StockReservation, status: str) -> tuple[StockReservation, InventoryRecord]:
    reservation = StockReservation.objects.select_for_update().get(pk=reservation.pk)
    if reservation.status != StockReservation.Status.ACTIVE:
        raise StockRuleBroken(f"This reservation is already {reservation.get_status_display().lower()}.")
    record = _locked(reservation.record)
    reservation.status, reservation.closed_at = status, timezone.now()
    reservation.save(update_fields=["status", "closed_at", "updated_at"])
    return reservation, record


@transaction.atomic
def complete_reservation(reservation: StockReservation, user=None) -> StockReservation:
    """The order is paid: the held units leave stock for good."""
    reservation, record = _close(reservation, StockReservation.Status.COMPLETED)
    q, ref = reservation.quantity, reservation.reference
    _move(record, MovementType.ORDER_COMPLETED, Bucket.RESERVED, -q, user=user, reference=ref, reservation=reservation)
    _move(record, MovementType.ORDER_COMPLETED, Bucket.ON_HAND, -q, user=user, reference=ref, reservation=reservation)
    return reservation


@transaction.atomic
def release_reservation(reservation: StockReservation, user=None, expired=False) -> StockReservation:
    """The order was cancelled or its payment window passed: the units go back on sale."""
    status = StockReservation.Status.EXPIRED if expired else StockReservation.Status.RELEASED
    reservation, record = _close(reservation, status)
    _move(record, MovementType.RESERVATION_RELEASED, Bucket.RESERVED, -reservation.quantity, user=user,
          reference=reservation.reference, reservation=reservation, reason="Payment window expired" if expired else "Order cancelled")
    return reservation


def release_expired(now=None) -> int:
    """Release every reservation whose time is up. Safe to run as often as you like."""
    now = now or timezone.now()
    count = 0
    for pk in StockReservation.objects.filter(status=StockReservation.Status.ACTIVE, expires_at__lte=now).values_list("pk", flat=True):
        try:
            release_reservation(StockReservation(pk=pk), expired=True)
            count += 1
        except StockRuleBroken:
            pass  # completed or released by someone else in the meantime
    return count


@transaction.atomic
def sell_in_store(record: InventoryRecord, quantity: int, reference: str, user) -> InventoryMovement:
    """A completed POS sale. Units held for online orders are not available to it."""
    quantity = _positive(quantity)
    record = _locked(record)
    if record.available < quantity:
        raise _out_of_stock(record, quantity)
    return _move(record, MovementType.POS_SALE, Bucket.ON_HAND, -quantity, user=user, reference=reference)


# ------------------------------------------------------------------ returns

RETURN_BUCKET = {
    ReturnCondition.SELLABLE: Bucket.ON_HAND,
    ReturnCondition.DAMAGED: Bucket.DAMAGED,
    ReturnCondition.UNSUITABLE: Bucket.DAMAGED,
    ReturnCondition.AWAITING_INSPECTION: Bucket.AWAITING_INSPECTION,
}


@transaction.atomic
def record_return(record: InventoryRecord, quantity: int, condition: str, source: str, user, reference="", note="") -> StockReturn:
    """Only sellable returns go back on sale; the rest are kept apart, so nothing damaged is sold by mistake."""
    if condition not in ReturnCondition.values:
        raise StockRuleBroken("Say what condition the returned piece is in.")
    if source not in StockReturn.Source.values:
        raise StockRuleBroken("Say whether it came back from an online order or a POS sale.")
    quantity = _positive(quantity)
    record = _locked(record)
    ret = StockReturn.objects.create(record=record, quantity=quantity, source=source, condition=condition,
                                     reference=reference, note=note, recorded_by=user)
    kind = MovementType.POS_REFUND if source == StockReturn.Source.POS else MovementType.RETURNED
    _move(record, kind, RETURN_BUCKET[condition], quantity, user=user, reference=reference,
          reason=f"Returned: {ReturnCondition(condition).label.lower()}" + (f". {note}" if note else ""), stock_return=ret)
    return ret


@transaction.atomic
def inspect_return(stock_return: StockReturn, quantity: int, outcome: str, user) -> StockReturn:
    """Decide what happens to returned pieces that were waiting to be checked."""
    if outcome not in {ReturnCondition.SELLABLE, ReturnCondition.DAMAGED, ReturnCondition.UNSUITABLE}:
        raise StockRuleBroken("An inspected piece is sellable, damaged or not suitable for resale.")
    ret = StockReturn.objects.select_for_update().get(pk=stock_return.pk)
    if ret.condition != ReturnCondition.AWAITING_INSPECTION:
        raise StockRuleBroken("This return was not waiting for inspection.")
    quantity = _positive(quantity)
    if quantity > ret.quantity - ret.inspected_quantity:
        raise StockRuleBroken(f"Only {ret.quantity - ret.inspected_quantity} of this return still need checking.")
    record = _locked(ret.record)
    why = f"Inspected: {ReturnCondition(outcome).label.lower()}"
    _move(record, MovementType.INSPECTED, Bucket.AWAITING_INSPECTION, -quantity, user=user, reason=why, reference=ret.reference, stock_return=ret)
    _move(record, MovementType.INSPECTED, RETURN_BUCKET[outcome], quantity, user=user, reason=why, reference=ret.reference, stock_return=ret)
    ret.inspected_quantity += quantity
    ret.save(update_fields=["inspected_quantity", "updated_at"])
    return ret


# ------------------------------------------------------------------ housekeeping

def purge_ledger_for(products) -> None:
    """Delete stock history for the given products. Only the seed data remover may do this; the database refuses otherwise."""
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SET LOCAL veyra.allow_ledger_purge = 'on'")
        InventoryMovement.objects.filter(product__in=products).delete()
        StockReturn.objects.filter(record__variant__product__in=products).delete()
        StockReservation.objects.filter(record__variant__product__in=products).delete()
        InventoryRecord.objects.filter(variant__product__in=products).delete()
