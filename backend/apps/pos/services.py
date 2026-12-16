"""Selling in a seller's shop from the same stock and at the same approved prices as the online shop."""

import logging
import secrets
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, F, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.catalogue.models import ProductVariant
from apps.inventory import services as inventory
from apps.inventory.models import InventoryLocation, InventoryRecord, ReturnCondition, StockReturn
from apps.pricing import services as pricing
from apps.stores.services import StoreAccess

from .models import PaymentMethod, Sale, SaleLine

log = logging.getLogger("veyra.pos")
ZERO = Decimal("0.00")
MAX_UNITS_PER_LINE = 99


class SaleConflict(APIException):
    """The till showed something the server no longer agrees with: nothing was sold."""

    status_code = 409
    default_code = "sale_changed"


class SaleRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_sale"


def location_for(access: StoreAccess, location_id: int | None = None) -> InventoryLocation:
    if location_id is None:
        return inventory.default_location(access.store)
    loc = InventoryLocation.objects.filter(pk=location_id, owner=access.store, is_active=True).first()
    if loc is None:
        raise ValidationError({"location": ["Choose one of your store’s locations."]})
    return loc


@dataclass(frozen=True)
class Wanted:
    variant_id: int
    quantity: int
    unit_price: Decimal  # what the till showed; checked against the approved price, never used as the price


def _same_request(sale: Sale, wanted: list[Wanted], method_code: str) -> bool:
    got = sorted((l.variant_id, l.quantity) for l in sale.lines.all())
    return got == sorted((w.variant_id, w.quantity) for w in _merge(wanted)) and sale.payment_method.code == method_code


def _merge(wanted: list[Wanted]) -> list[Wanted]:
    merged: "OrderedDict[int, Wanted]" = OrderedDict()
    for w in wanted:
        prev = merged.get(w.variant_id)
        merged[w.variant_id] = Wanted(w.variant_id, w.quantity + (prev.quantity if prev else 0), w.unit_price)
    return list(merged.values())


def _new_number() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(20):
        n = f"R-{timezone.localdate():%y%m%d}-" + "".join(secrets.choice(alphabet) for _ in range(5))
        if not Sale.objects.filter(number=n).exists():
            return n
    raise RuntimeError("Could not find a free receipt number.")


def record_sale(access: StoreAccess, cashier, key: uuid.UUID, wanted: list[Wanted], method_code: str, *, location_id=None,
                payment_reference="", amount_tendered: Decimal | None = None, customer_name="", customer_phone="") -> tuple[Sale, bool]:
    """
    Record a sale and take the stock, all or nothing. Returns (sale, created). Sending the same `key` again
    returns the first sale instead of selling twice, whether the first attempt finished or is still running.
    """
    existing = Sale.objects.filter(store=access.store, idempotency_key=key).first()
    if existing:
        return _replay(existing, wanted, method_code)
    try:
        with transaction.atomic():
            return _record(access, cashier, key, wanted, method_code, location_id, payment_reference, amount_tendered,
                           customer_name, customer_phone), True
    except IntegrityError:
        # The same sale was recorded by a parallel attempt a moment ago.
        existing = Sale.objects.filter(store=access.store, idempotency_key=key).first()
        if existing is None:
            raise
        return _replay(existing, wanted, method_code)


def _replay(sale: Sale, wanted, method_code) -> tuple[Sale, bool]:
    if not _same_request(sale, wanted, method_code):
        raise SaleConflict("This sale was already recorded with different items. Start a new sale.")
    return sale, False


def _record(access, cashier, key, wanted, method_code, location_id, payment_reference, amount_tendered, customer_name, customer_phone) -> Sale:
    if not wanted:
        raise SaleRuleBroken("Add something to the sale first.")
    method = PaymentMethod.objects.filter(code=method_code, is_active=True).first()
    if method is None:
        raise ValidationError({"payment_method": ["Choose how the customer paid."]})
    location = location_for(access, location_id)
    wanted = _merge(wanted)
    for w in wanted:
        if not 1 <= w.quantity <= MAX_UNITS_PER_LINE:
            raise SaleRuleBroken(f"A line can hold 1 to {MAX_UNITS_PER_LINE} pieces.")

    variants = {v.pk: v for v in ProductVariant.objects.filter(pk__in=[w.variant_id for w in wanted], product__seller=access.store)
                .select_related("product__pricing", "colour").prefetch_related("colour__images")}
    if len(variants) != len(wanted):
        raise SaleRuleBroken("One of these pieces isn’t from your store.")

    # Lock the stock records in one fixed order, so two tills (or a till and an online checkout) never deadlock.
    records = {r.variant_id: r for r in InventoryRecord.objects.select_for_update(of=("self",))
               .filter(location=location, variant_id__in=variants).order_by("pk")}

    lines, total, units = [], ZERO, 0
    for w in wanted:
        v = variants[w.variant_id]
        name = f"{v.product.name} in {v.colour.name}" + ("" if v.size == "One size" else f", size {v.size}")
        if not pricing.is_purchasable(v.product):
            raise SaleConflict(f"{name} has no approved price, so it can’t be sold. Ask VEYRA to approve its price.")
        price = pricing.price_line(v.product, w.quantity)
        if price.unit_retail_price != w.unit_price:
            raise SaleConflict(f"The price of {name} is now {price.unit_retail_price}. Check the sale and try again.")
        record = records.get(v.pk)
        left = record.available if record else 0
        if left < w.quantity:
            raise inventory.OutOfStock(f"Only {left} of {name} left here." if left else f"{name} is sold out here.")
        image = next(iter(v.colour.images.all()), None)
        lines.append((v, record, price, image))
        total += price.line_total
        units += w.quantity

    if method.is_cash:
        if amount_tendered is None or amount_tendered < total:
            raise ValidationError({"amount_tendered": [f"Enter the cash received: at least {total}."]})
    else:
        amount_tendered = None

    sale = Sale.objects.create(
        number=_new_number(), store=access.store, location=location, cashier=cashier, idempotency_key=key, subtotal=total,
        total=total, units=units, payment_method=method, payment_method_name=method.name,
        payment_reference=payment_reference.strip()[:80] if method.asks_reference else "",
        amount_tendered=amount_tendered, change_given=(amount_tendered - total) if amount_tendered is not None else None,
        customer_name=customer_name.strip()[:120], customer_phone=customer_phone.strip()[:32])
    for v, record, price, image in lines:
        SaleLine.objects.create(
            sale=sale, product=v.product, variant=v, product_name=v.product.name, style_code=v.product.style_code, sku=v.sku,
            colour=v.colour.name, size=v.size, photo_id=image.photo_id if image else "", quantity=price.quantity,
            unit_price=price.unit_retail_price, line_total=price.line_total)
        inventory.sell_in_store(record, price.quantity, sale.number, cashier)
    log.info("store %s: sale %s by %s, %s units, %s", access.store.pk, sale.number, cashier.pk, units, total)
    return sale


@transaction.atomic
def reverse(access: StoreAccess, sale: Sale, by, reason: str, stock: str) -> Sale:
    """Undo a completed sale. The sale stays on record, marked reversed. Stock comes back only as the person says."""
    if not reason.strip():
        raise ValidationError({"reason": ["Say why the sale is being reversed."]})
    if stock not in Sale.StockOnReversal.values:
        raise ValidationError({"stock": ["Say what happened to the pieces."]})
    sale = Sale.objects.select_for_update().get(pk=sale.pk, store=access.store)
    if sale.status != Sale.Status.COMPLETED:
        raise SaleRuleBroken("This sale has already been reversed.")
    if stock != Sale.StockOnReversal.NONE:
        condition = ReturnCondition.SELLABLE if stock == Sale.StockOnReversal.RESTOCK else ReturnCondition.DAMAGED
        for line in sale.lines.select_related("variant"):
            if line.variant_id is None:
                continue  # the product was deleted since; nothing to put back
            record = inventory.record_for(line.variant, sale.location)
            inventory.record_return(record, line.quantity, condition, StockReturn.Source.POS, by, reference=sale.number,
                                    note=f"Sale reversed: {reason.strip()[:150]}")
    sale.status, sale.reversed_at, sale.reversed_by = Sale.Status.REVERSED, timezone.now(), by
    sale.reversal_reason, sale.stock_on_reversal = reason.strip()[:300], stock
    sale.save()
    log.warning("store %s: sale %s reversed by %s (%s): %s", access.store.pk, sale.number, by.pk, stock, reason.strip()[:150])
    return sale


def visible_sales(access: StoreAccess, user):
    from apps.stores.roles import StoreCapability

    qs = Sale.objects.filter(store=access.store).select_related("cashier", "reversed_by", "location", "payment_method")
    if not access.can(StoreCapability.POS_HISTORY_ALL):
        qs = qs.filter(cashier=user)  # cashiers see the sales they recorded
    return qs


def get_sale(access: StoreAccess, user, number: str) -> Sale:
    sale = visible_sales(access, user).prefetch_related("lines").filter(number=number).first()
    if sale is None:
        raise NotFound("No sale with that receipt number.")
    return sale


def summary(access: StoreAccess, start, end) -> dict:
    """Totals for a period (dates inclusive, shop's local time), to reconcile the till. Reversed sales are listed apart."""
    sales = Sale.objects.filter(store=access.store, created_at__date__gte=start, created_at__date__lte=end)
    done = sales.filter(status=Sale.Status.COMPLETED)
    totals = done.aggregate(n=Count("id"), gross=Sum("total"), units=Sum("units"))
    reversed_ = sales.filter(status=Sale.Status.REVERSED).aggregate(n=Count("id"), amount=Sum("total"))
    lines = SaleLine.objects.filter(sale__in=done)
    top = lambda *fields: list(lines.values(*fields).annotate(units=Sum("quantity"), amount=Sum("line_total"))  # noqa: E731
                               .order_by("-units", "-amount")[:5])
    low = (InventoryRecord.objects.filter(location__owner=access.store, variant__product__seller=access.store,
                                          on_hand__lte=F("reserved") + F("reorder_threshold"))
           .select_related("variant__product", "variant__colour").order_by("on_hand")[:10])
    return {
        "start": start, "end": end, "currency": "USD",
        "transactions": totals["n"] or 0, "gross": totals["gross"] or ZERO, "units": totals["units"] or 0,
        "by_payment_method": list(done.values(method=F("payment_method_name")).annotate(transactions=Count("id"), amount=Sum("total"))
                                  .order_by("-amount")),
        "reversed": {"transactions": reversed_["n"] or 0, "amount": reversed_["amount"] or ZERO},
        "best_products": top("product_name", "style_code"),
        "best_variants": top("product_name", "colour", "size", "sku"),
        "low_stock": [{"product_name": r.variant.product.name, "colour": r.variant.colour.name, "size": r.variant.size,
                       "sku": r.variant.sku, "available": r.available} for r in low],
        "by_cashier": list(done.values(name=F("cashier__first_name"), email=F("cashier__email"))
                           .annotate(transactions=Count("id"), amount=Sum("total")).order_by("-amount")),
    }


