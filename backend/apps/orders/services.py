"""Checkout and the life of an order.

Placing an order happens in one database transaction: the bag is checked, every line is priced from the approved
price, stock is held (reserved) for every line, delivery is priced per seller, and the order is written. If any
line cannot be held, nothing is kept. Stock leaves for good only when payment is verified; an order that is not
paid in time expires and its stock goes back on sale.
"""

import logging
import random
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.cart import services as cart_service
from apps.catalogue.models import ProductVariant
from apps.inventory import services as inventory
from apps.inventory.models import InventoryRecord, StockReservation
from apps.ledger import services as ledger
from apps.ledger.models import Account, LedgerTransaction
from apps.payments import providers
from apps.pricing import services as pricing
from apps.shipping import services as shipping
from apps.shipping.models import DeliveryMethod

from .models import Order, OrderEvent, OrderLine, OrderStatus, SellerOrder

log = logging.getLogger("veyra.orders")

ZERO = Decimal("0.00")
PHONE = re.compile(r"^(\+?263|0)7[1378]\d{7}$")


class CheckoutConflict(APIException):
    """The bag or its prices changed since the shopper last saw them. Nothing was ordered."""

    status_code = 409
    default_code = "checkout_changed"


class OrderRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_order_change"


# ------------------------------------------------------------------ working out the order

@dataclass
class Part:
    """One seller's share of a bag."""

    seller_id: int | None
    seller_name: str
    lines: list = field(default_factory=list)  # cart_service.Line
    subtotal: Decimal = ZERO
    delivery_fee: Decimal = ZERO
    free_by_threshold: bool = False


@dataclass
class Quote:
    parts: list[Part]
    method: DeliveryMethod
    city: str

    @property
    def subtotal(self) -> Decimal:
        return sum((p.subtotal for p in self.parts), ZERO)

    @property
    def delivery_total(self) -> Decimal:
        return sum((p.delivery_fee for p in self.parts), ZERO)

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.delivery_total


def seller_name(seller) -> str:
    if seller is None:
        return "VEYRA"
    return seller.get_full_name().strip() or "A VEYRA partner"


def quote(summary: cart_service.Summary, method: DeliveryMethod, city: str) -> Quote:
    """Split the bag by seller and price delivery for each part."""
    parts: "OrderedDict[int | None, Part]" = OrderedDict()
    for line in sorted(summary.lines, key=lambda l: (l.product.seller_id is not None, l.product.seller_id or 0)):
        seller = line.product.seller
        part = parts.setdefault(seller and seller.pk, Part(seller and seller.pk, seller_name(seller)))
        part.lines.append(line)
        part.subtotal += line.line_total
    for part in parts.values():
        fee = shipping.fee_for(method, city, part.seller_id, part.subtotal)
        part.delivery_fee, part.free_by_threshold = fee.amount, fee.free_by_threshold
    return Quote(list(parts.values()), method, city)


def delivery_method(code: str, city: str) -> DeliveryMethod:
    method = DeliveryMethod.objects.select_related("zone").filter(code=code, is_active=True).first()
    if method is None:
        raise ValidationError({"delivery_method": ["Choose a delivery method."]})
    if city not in shipping.served_cities():
        raise ValidationError({"city": ["We don’t deliver there yet. Choose your nearest city or town."]})
    if not shipping.offered(method, city):
        raise ValidationError({"delivery_method": [f"{method.name} isn’t available in {city}."]})
    return method


# ------------------------------------------------------------------ placing an order

def _new_number() -> str:
    for _ in range(20):
        number = f"VY-{random.SystemRandom().randint(100000, 999999)}"
        if not Order.objects.filter(number=number).exists():
            return number
    raise RuntimeError("Could not find a free order number.")


def _hold(variant: ProductVariant, quantity: int, reference: str, minutes: int):
    """Reserve stock at one location: the default first. Locks the record, so two buyers cannot both get the last unit."""
    records = list(InventoryRecord.objects.filter(variant=variant).select_related("location").order_by("-location__is_default", "pk"))
    for record in records:
        if record.available >= quantity:
            try:
                return inventory.reserve(record, quantity, reference, minutes=minutes)
            except inventory.OutOfStock:
                continue  # taken a moment ago: try the next location
    raise inventory.OutOfStock(f"Sorry, {variant.product.name} in {variant.colour.name}"
                               f"{'' if variant.size == 'One size' else f', size {variant.size}'} has just sold out.")


@dataclass(frozen=True)
class Contact:
    email: str
    full_name: str
    phone: str
    address_line1: str
    suburb: str
    city: str
    instructions: str


def check_contact(c: Contact, collection: bool) -> None:
    errors = {}
    if not c.full_name.strip():
        errors["full_name"] = ["Enter your name."]
    if not PHONE.match(re.sub(r"[\s-]", "", c.phone)):
        errors["phone"] = ["Enter a Zimbabwean mobile number, such as 077 123 4567."]
    if not collection and not c.address_line1.strip():
        errors["address_line1"] = ["Enter your street address."]
    if not collection and not c.suburb.strip():
        errors["suburb"] = ["Enter your suburb or area."]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def place_order(request, contact: Contact, method_code: str, payment_code: str, expected_total: Decimal) -> tuple[Order, dict]:
    """
    Turn the shopper's bag into an order. Refuses (and changes nothing) if the bag changed, the total differs from
    the one the shopper saw, or any piece cannot be held.
    """
    provider = providers.get(payment_code)
    method = delivery_method(method_code, contact.city)
    collection = method.kind == DeliveryMethod.Kind.COLLECTION
    check_contact(contact, collection)

    cart = cart_service.cart_for(request)
    summary = cart_service.check(cart)
    if summary.notices:
        # Nothing is kept (this transaction rolls back), so the bag shows the same notices when it is next loaded.
        raise CheckoutConflict("Your bag changed. Please check it before you pay.")
    if not summary.lines:
        raise CheckoutConflict("Your bag is empty.")
    q = quote(summary, method, contact.city)
    if q.total != expected_total:
        raise CheckoutConflict(f"The total is now {q.total}, not {expected_total}. Please check your order before you pay.")

    now = timezone.now()
    minutes = provider.payment_minutes()
    number = _new_number()
    user = request.user if request.user.is_authenticated else None
    order = Order.objects.create(
        number=number, user=user, email=contact.email.strip().lower(), full_name=contact.full_name.strip(),
        phone=re.sub(r"[\s-]", "", contact.phone), address_line1="" if collection else contact.address_line1.strip(),
        suburb="" if collection else contact.suburb.strip(), city=contact.city, instructions=contact.instructions.strip()[:300],
        delivery_method=method, delivery_method_name=method.name, is_collection=collection, payment_method=provider.code,
        subtotal=q.subtotal, delivery_total=q.delivery_total, total=q.total, payment_due_at=now + timedelta(minutes=minutes))

    for i, part in enumerate(q.parts):
        sub = SellerOrder.objects.create(
            order=order, seller_id=part.seller_id, seller_name=part.seller_name, number=f"{number}-{chr(65 + i)}",
            subtotal=part.subtotal, delivery_fee=part.delivery_fee, delivery_free_by_threshold=part.free_by_threshold,
            min_days=method.min_days, max_days=method.max_days, seller_payable=ZERO, markup_total=ZERO)
        payable = markup = ZERO
        for line in part.lines:
            item, product = line.item, line.product
            price = pricing.price_line(product, item.quantity)  # read fresh from pricing, never from the bag
            if price.unit_retail_price != line.unit_price:
                raise CheckoutConflict("A price changed while you were checking out. Please check your bag.")
            # Held a little longer than the payment window, so the order expires (and releases it) first.
            reservation = _hold(item.variant, item.quantity, number, minutes + 60)
            image = next((img for c in product.colours.all() if c.pk == item.variant.colour_id for img in c.images.all()), None)
            OrderLine.objects.create(
                suborder=sub, product=product, variant=item.variant, reservation=reservation, product_name=product.name,
                product_slug=product.slug, style_code=product.style_code, sku=item.variant.sku, colour=item.variant.colour.name,
                size=item.variant.size, photo_id=image.photo_id if image else "", quantity=item.quantity, currency=price.currency,
                unit_supplier_price=price.unit_supplier_price, unit_retail_price=price.unit_retail_price, unit_markup=price.unit_markup,
                line_total=price.line_total, seller_payable=price.seller_payable, markup_total=price.markup_total)
            payable += price.seller_payable
            markup += price.markup_total
        SellerOrder.objects.filter(pk=sub.pk).update(seller_payable=payable, markup_total=markup)

    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.PLACED, by=user)
    from apps.payments import services as payments  # payments depends on orders, so import here

    payment = payments.start(order, provider)
    cart_service.clear(cart)
    _remember_guest_order(request, order)
    log.info("order %s placed: %s parts, total %s", number, len(q.parts), q.total)
    return order, payment.instructions


GUEST_ORDERS_KEY = "veyra_orders"


def _remember_guest_order(request, order: Order) -> None:
    """A guest may see the orders placed in this browser session without signing in."""
    if order.user_id is None:
        request.session[GUEST_ORDERS_KEY] = [order.number, *request.session.get(GUEST_ORDERS_KEY, [])][:20]


def visible_to(request):
    """Orders this shopper may see: their account's, or a guest's from this browser session."""
    if request.user.is_authenticated:
        return Order.objects.filter(user=request.user)
    return Order.objects.filter(number__in=request.session.get(GUEST_ORDERS_KEY, []), user__isnull=True)


# ------------------------------------------------------------------ payment

@transaction.atomic
def payment_verified(payment, user=None) -> Order:
    """
    The money is in. Make the held stock leave, record who is owed what, and release the order to the sellers.
    Safe to call twice: the second call changes nothing.
    """
    order = Order.objects.select_for_update().get(pk=payment.order_id)
    if order.status in {OrderStatus.PAID, OrderStatus.NEEDS_ATTENTION}:
        return order
    now = timezone.now()
    lines = list(OrderLine.objects.filter(suborder__order=order).select_related("reservation", "variant__product", "variant__colour"))

    held = True
    lapsed = [l for l in lines if not (l.reservation and l.reservation.status == StockReservation.Status.ACTIVE)]
    if lapsed:
        # Paid after the order (or its stock hold) lapsed: try to hold the stock again before selling it.
        try:
            with transaction.atomic():
                for line in lapsed:
                    if line.variant is None:
                        raise inventory.OutOfStock()
                    line.reservation = _hold(line.variant, line.quantity, order.number, 60)
                    OrderLine.objects.filter(pk=line.pk).update(reservation=line.reservation)  # the one field that may change
        except inventory.OutOfStock:
            held = False

    order.paid_at = now
    if not held:
        order.status = OrderStatus.NEEDS_ATTENTION
        order.save(update_fields=["status", "paid_at", "updated_at"])
        OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.ATTENTION, internal=True, by=user,
                                  message="Paid after the order expired, and the stock is gone. Refund the customer.")
        ledger.post(LedgerTransaction.Kind.PAYMENT_RECEIVED, f"Late payment for {order.number}; owed back to the customer",
                    [ledger.Line(Account.CASH, debit=order.total), ledger.Line(Account.REFUND_LIABILITY, credit=order.total)],
                    order=order, payment=payment, user=user)
        return order

    for line in lines:
        if line.reservation and line.reservation.status == StockReservation.Status.ACTIVE:
            inventory.complete_reservation(line.reservation, user)
    order.status, order.cancelled_at, order.cancel_reason = OrderStatus.PAID, None, ""
    order.save(update_fields=["status", "paid_at", "cancelled_at", "cancel_reason", "updated_at"])
    subs = list(order.suborders.all())
    SellerOrder.objects.filter(order=order).update(status=SellerOrder.Status.AWAITING_ACCEPTANCE, cancelled_at=None, updated_at=now)
    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.PAYMENT_CONFIRMED, by=user)

    entries = [ledger.Line(Account.CASH, debit=order.total)]
    for sub in subs:
        entries += [ledger.Line(Account.SELLER_PAYABLE, credit=sub.seller_payable, seller_id=sub.seller_id, suborder_id=sub.pk),
                    ledger.Line(Account.MARKUP_REVENUE, credit=sub.markup_total, suborder_id=sub.pk),
                    ledger.Line(Account.DELIVERY_FEES, credit=sub.delivery_fee, suborder_id=sub.pk)]
    ledger.post(LedgerTransaction.Kind.PAYMENT_RECEIVED, f"Payment {payment.reference} for {order.number}", entries,
                order=order, payment=payment, user=user)
    log.info("order %s paid", order.number)
    return order


# ------------------------------------------------------------------ cancelling and expiring

def _release(order: Order, user=None, expired=False) -> None:
    for line in OrderLine.objects.filter(suborder__order=order).select_related("reservation"):
        if line.reservation and line.reservation.status == StockReservation.Status.ACTIVE:
            inventory.release_reservation(line.reservation, user, expired=expired)


@transaction.atomic
def cancel(order: Order, user=None, reason: str = "Cancelled by the customer") -> Order:
    """Cancel an unpaid order. Paid orders are refunded instead (Step 9)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != OrderStatus.AWAITING_PAYMENT:
        raise OrderRuleBroken("Only an order that hasn’t been paid can be cancelled here.")
    _release(order, user)
    now = timezone.now()
    order.status, order.cancelled_at, order.cancel_reason = OrderStatus.CANCELLED, now, reason[:300]
    order.save(update_fields=["status", "cancelled_at", "cancel_reason", "updated_at"])
    order.suborders.update(status=SellerOrder.Status.CANCELLED, cancelled_at=now, updated_at=now)
    order.payments.filter(status="pending").update(status="cancelled", updated_at=now)
    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.CANCELLED, message=reason[:300], by=user)
    return order


def expire_overdue(now=None) -> int:
    """Expire unpaid orders past their payment window and put their stock back on sale."""
    now = now or timezone.now()
    done = 0
    for pk in Order.objects.filter(status=OrderStatus.AWAITING_PAYMENT, payment_due_at__lte=now).values_list("pk", flat=True):
        with transaction.atomic():
            order = Order.objects.select_for_update().get(pk=pk)
            if order.status != OrderStatus.AWAITING_PAYMENT:
                continue
            _release(order, expired=True)
            order.status, order.cancelled_at, order.cancel_reason = OrderStatus.EXPIRED, now, "Not paid in time"
            order.save(update_fields=["status", "cancelled_at", "cancel_reason", "updated_at"])
            order.suborders.update(status=SellerOrder.Status.CANCELLED, cancelled_at=now, updated_at=now)
            OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.EXPIRED)
            done += 1
    return done


# ------------------------------------------------------------------ fulfilment (staff now; sellers in Step 9)

NEXT = {
    "accept": (SellerOrder.Status.AWAITING_ACCEPTANCE, SellerOrder.Status.PROCESSING, OrderEvent.Kind.ACCEPTED, "accepted_at"),
    "dispatch": (SellerOrder.Status.PROCESSING, SellerOrder.Status.DISPATCHED, OrderEvent.Kind.DISPATCHED, "dispatched_at"),
    "deliver": (SellerOrder.Status.DISPATCHED, SellerOrder.Status.DELIVERED, OrderEvent.Kind.DELIVERED, "delivered_at"),
}


@transaction.atomic
def advance(sub: SellerOrder, action: str, user, courier: str = "", tracking: str = "") -> SellerOrder:
    if action not in NEXT:
        raise OrderRuleBroken("Unknown step.")
    sub = SellerOrder.objects.select_for_update().select_related("order").get(pk=sub.pk)
    source, target, kind, stamp = NEXT[action]
    if sub.order.status != OrderStatus.PAID:
        raise OrderRuleBroken("This order hasn’t been paid, so it can’t be fulfilled.")
    if sub.status != source:
        raise OrderRuleBroken(f"This shipment is {sub.get_status_display().lower()}, so it can’t be {kind.label.lower()} now.")
    if action == "dispatch" and not sub.order.is_collection and not tracking.strip():
        raise OrderRuleBroken("Enter the courier’s tracking reference.")
    sub.status = target
    setattr(sub, stamp, timezone.now())
    if action == "dispatch":
        sub.courier, sub.tracking_reference = courier.strip()[:80], tracking.strip()[:80]
    sub.save()
    message = f"{sub.courier} {sub.tracking_reference}".strip() if action == "dispatch" else ""
    OrderEvent.objects.create(order=sub.order, suborder=sub, kind=kind, message=message, by=user)
    return sub


# ------------------------------------------------------------------ what the customer sees

STAGES = ["placed", "confirmed", "processing", "dispatched", "delivered"]
SUB_STAGE = {
    SellerOrder.Status.AWAITING_PAYMENT: "placed",
    SellerOrder.Status.AWAITING_ACCEPTANCE: "confirmed",
    SellerOrder.Status.PROCESSING: "processing",
    SellerOrder.Status.DISPATCHED: "dispatched",
    SellerOrder.Status.DELIVERED: "delivered",
    SellerOrder.Status.CANCELLED: "placed",
}


def stage_of(order: Order) -> str:
    """The overall stage is the least advanced shipment's, so "delivered" means everything arrived."""
    subs = [s for s in order.suborders.all() if s.status != SellerOrder.Status.CANCELLED]
    if not subs:
        return "placed"
    return min((SUB_STAGE[s.status] for s in subs), key=STAGES.index)
