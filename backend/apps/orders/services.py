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
from django.db.models import F
from django.db.models.functions import Greatest, Least
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.cart import services as cart_service
from apps.catalogue.models import ProductVariant
from apps.inventory import services as inventory
from apps.inventory.models import InventoryRecord, StockReservation
from apps.ledger import services as ledger
from apps.ledger.models import Account, LedgerTransaction
from apps.payments import providers
from apps.dollar_deals.models import Deal
from apps.promotions import coupons, offers
from apps.shipping import services as shipping
from apps.settlements import services as settlements
from apps.shipping.models import DeliveryMethod

from . import emails
from .models import Order, OrderEvent, OrderLine, OrderStatus, SellerOrder, ShipmentIssue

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
    coupon_discount: Decimal = ZERO


@dataclass
class Quote:
    parts: list[Part]
    method: DeliveryMethod
    city: str
    coupon: coupons.Applied | None = None

    @property
    def subtotal(self) -> Decimal:
        return sum((p.subtotal for p in self.parts), ZERO)

    @property
    def delivery_total(self) -> Decimal:
        return sum((p.delivery_fee for p in self.parts), ZERO)

    @property
    def discount_total(self) -> Decimal:
        return self.coupon.discount if self.coupon else ZERO

    @property
    def total(self) -> Decimal:
        return self.subtotal - self.discount_total + self.delivery_total


def seller_name(seller) -> str:
    if seller is None:
        return "VEYRA"
    return seller.get_full_name().strip() or "A VEYRA partner"


def apply_coupon(summary: cart_service.Summary, code: str, *, user=None, email: str = "", lock: bool = False) -> coupons.Applied:
    """Work out a coupon's discount on the bag's full-price pieces, shared over those lines to the cent."""
    coupon = coupons.find(code, lock=lock)
    eligible = [l for l in summary.lines if l.offer is None]
    amount = coupons.discount_for(coupon, sum((l.line_total for l in eligible), ZERO), user=user, email=email)
    shares = coupons.allocate(amount, [l.line_total for l in eligible])
    return coupons.Applied(coupon, amount, {l.item.pk: share for l, share in zip(eligible, shares)})


def quote(summary: cart_service.Summary, method: DeliveryMethod, city: str, coupon: coupons.Applied | None = None) -> Quote:
    """Split the bag by seller, price delivery for each part and share out any coupon discount."""
    parts: "OrderedDict[int | None, Part]" = OrderedDict()
    for line in sorted(summary.lines, key=lambda l: (l.product.seller_id is not None, l.product.seller_id or 0)):
        seller = line.product.seller
        part = parts.setdefault(seller and seller.pk, Part(seller and seller.pk, seller_name(seller)))
        part.lines.append(line)
        part.subtotal += line.line_total
        if coupon:
            part.coupon_discount += coupon.shares.get(line.item.pk, ZERO)
    for part in parts.values():
        fee = shipping.fee_for(method, city, part.seller_id, part.subtotal)
        part.delivery_fee, part.free_by_threshold = fee.amount, fee.free_by_threshold
    q = Quote(list(parts.values()), method, city, coupon)
    if coupon and q.total <= ZERO:
        raise ValidationError({"coupon_code": ["That code can’t pay for the whole order."]})
    return q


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
def place_order(request, contact: Contact, method_code: str, payment_code: str, expected_total: Decimal,
                coupon_code: str = "") -> tuple[Order, dict]:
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
    user = request.user if request.user.is_authenticated else None
    # The coupon row is locked so two orders can't both take its last use.
    applied = apply_coupon(summary, coupon_code, user=user, email=contact.email, lock=True) if coupon_code.strip() else None
    q = quote(summary, method, contact.city, applied)
    if q.total != expected_total:
        raise CheckoutConflict(f"The total is now {q.total}, not {expected_total}. Please check your order before you pay.")

    now = timezone.now()
    minutes = provider.payment_minutes()
    number = _new_number()
    order = Order.objects.create(
        number=number, user=user, email=contact.email.strip().lower(), full_name=contact.full_name.strip(),
        phone=re.sub(r"[\s-]", "", contact.phone), address_line1="" if collection else contact.address_line1.strip(),
        suburb="" if collection else contact.suburb.strip(), city=contact.city, instructions=contact.instructions.strip()[:300],
        delivery_method=method, delivery_method_name=method.name, is_collection=collection, payment_method=provider.code,
        subtotal=q.subtotal, delivery_total=q.delivery_total, discount_total=q.discount_total, total=q.total,
        coupon=applied.coupon if applied else None, coupon_code=applied.coupon.code if applied else "",
        payment_due_at=now + timedelta(minutes=minutes))

    for i, part in enumerate(q.parts):
        sub = SellerOrder.objects.create(
            order=order, seller_id=part.seller_id, seller_name=part.seller_name, number=f"{number}-{chr(65 + i)}",
            subtotal=part.subtotal, delivery_fee=part.delivery_fee, delivery_free_by_threshold=part.free_by_threshold,
            min_days=method.min_days, max_days=method.max_days, seller_payable=ZERO, markup_total=ZERO,
            coupon_discount=part.coupon_discount)
        payable = markup = promo = ZERO
        for line in part.lines:
            item, product = line.item, line.product
            offer = _claim_offer(line.offer, item.quantity)
            price = offers.price(product, item.quantity, offer)  # read fresh from pricing, never from the bag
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
                line_total=price.line_total, seller_payable=price.seller_payable, markup_total=price.markup_total,
                unit_regular_price=price.unit_regular_price, offer_kind=price.offer_kind, deal_id=price.deal_id,
                campaign_item_id=price.campaign_item_id, discount_total=price.discount_total, seller_funded=price.seller_funded,
                veyra_funded=price.veyra_funded, coupon_discount=applied.shares.get(item.pk, ZERO) if applied else ZERO)
            payable += price.seller_payable
            markup += price.markup_total
            promo += price.veyra_funded
        SellerOrder.objects.filter(pk=sub.pk).update(seller_payable=payable, markup_total=markup, promo_discount=promo)
        sub.seller_payable = payable
        settlements.create_for(sub)

    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.PLACED, by=user)
    from apps.payments import services as payments  # payments depends on orders, so import here

    payment = payments.start(order, provider)
    cart_service.clear(cart)
    _remember_guest_order(request, order)
    emails.placed(order, payment.instructions)
    log.info("order %s placed: %s parts, total %s", number, len(q.parts), q.total)
    return order, payment.instructions


def _claim_offer(offer: offers.Offer | None, quantity: int) -> offers.Offer | None:
    """Take units from a $2 deal for this order. The deal is locked, so two shoppers can't both get its last unit."""
    if offer is None or offer.kind != offers.DEAL:
        return offer
    deal = Deal.objects.select_for_update().get(pk=offer.deal_id)
    if not offers.live_deals().filter(pk=deal.pk).exists() or deal.units_left < quantity:
        left = deal.units_left if offers.live_deals().filter(pk=deal.pk).exists() else 0
        raise CheckoutConflict(f"Only {left} {'is' if left == 1 else 'are'} left at $2. Please check your bag." if left
                               else "A $2 piece in your bag has just sold out at that price. Please check your bag.")
    if quantity > deal.per_order_limit:
        raise CheckoutConflict(f"You can buy up to {deal.per_order_limit} at $2 in one order. Please check your bag.")
    Deal.objects.filter(pk=deal.pk).update(units_claimed=F("units_claimed") + quantity)
    return offer


def _give_back_deal_units(order: Order) -> None:
    for line in OrderLine.objects.filter(suborder__order=order, deal__isnull=False):
        Deal.objects.filter(pk=line.deal_id).update(units_claimed=Greatest(F("units_claimed") - line.quantity, 0))


def _retake_deal_units(order: Order) -> None:
    """A lapsed order paid late keeps its $2 price (the customer paid it); its units count against the deal again."""
    for line in OrderLine.objects.filter(suborder__order=order, deal__isnull=False):
        Deal.objects.filter(pk=line.deal_id).update(units_claimed=Least(F("units_claimed") + line.quantity, F("units_offered")))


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

    lapsed_order = order.status in {OrderStatus.EXPIRED, OrderStatus.CANCELLED}
    order.paid_at = now
    if not held:
        order.status = OrderStatus.NEEDS_ATTENTION
        order.save(update_fields=["status", "paid_at", "updated_at"])
        OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.ATTENTION, internal=True, by=user,
                                  message="Paid after the order expired, and the stock is gone. Refund the customer.")
        ledger.post(LedgerTransaction.Kind.PAYMENT_RECEIVED, f"Late payment for {order.number}; owed back to the customer",
                    [ledger.Line(Account.CASH, debit=order.total), ledger.Line(Account.REFUND_LIABILITY, credit=order.total)],
                    order=order, payment=payment, user=user)
        for sub in order.suborders.all():
            settlements.refresh(sub)
        return order

    if lapsed_order:
        _retake_deal_units(order)
    for line in lines:
        if line.reservation and line.reservation.status == StockReservation.Status.ACTIVE:
            inventory.complete_reservation(line.reservation, user)
    order.status, order.cancelled_at, order.cancel_reason = OrderStatus.PAID, None, ""
    order.save(update_fields=["status", "paid_at", "cancelled_at", "cancel_reason", "updated_at"])
    subs = list(order.suborders.all())
    SellerOrder.objects.filter(order=order).update(status=SellerOrder.Status.AWAITING_STOCK, cancelled_at=None, updated_at=now)
    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.PAYMENT_CONFIRMED, by=user)

    entries = [ledger.Line(Account.CASH, debit=order.total)]
    for sub in subs:
        # Discounts VEYRA pays for (promotional prices and coupons) are recorded, never hidden in a smaller markup.
        entries += [ledger.Line(Account.DISCOUNTS, debit=sub.promo_discount + sub.coupon_discount, suborder_id=sub.pk),
                    ledger.Line(Account.SELLER_PAYABLE, credit=sub.seller_payable, seller_id=sub.seller_id, suborder_id=sub.pk),
                    ledger.Line(Account.MARKUP_REVENUE, credit=sub.markup_total, suborder_id=sub.pk),
                    ledger.Line(Account.DELIVERY_FEES, credit=sub.delivery_fee, suborder_id=sub.pk)]
    ledger.post(LedgerTransaction.Kind.PAYMENT_RECEIVED, f"Payment {payment.reference} for {order.number}", entries,
                order=order, payment=payment, user=user)
    for sub in subs:
        settlements.refresh(sub)
        emails.new_order_for_seller(sub)
    emails.paid(order)
    log.info("order %s paid", order.number)
    return order


# ------------------------------------------------------------------ cancelling and expiring

def _release(order: Order, user=None, expired=False) -> None:
    for line in OrderLine.objects.filter(suborder__order=order).select_related("reservation"):
        if line.reservation and line.reservation.status == StockReservation.Status.ACTIVE:
            inventory.release_reservation(line.reservation, user, expired=expired)
    _give_back_deal_units(order)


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
    for sub in order.suborders.all():
        settlements.refresh(sub)
    emails.cancelled(order, reason)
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
            for sub in order.suborders.all():
                settlements.refresh(sub)
            emails.expired(order)
            done += 1
    return done


# ------------------------------------------------------------------ fulfilment, by the seller (or VEYRA staff)

St = SellerOrder.Status
DISPATCH_WORKING_DAYS = 2  # a paid shipment should leave within this many working days


@dataclass(frozen=True)
class Step:
    sources: frozenset
    target: str
    event: str
    stamp: str


STEPS = {
    "confirm_stock": Step(frozenset({St.AWAITING_STOCK}), St.AWAITING_ACCEPTANCE, OrderEvent.Kind.STOCK_CONFIRMED, "stock_confirmed_at"),
    # Accepting also confirms the stock, so a seller can do both in one go.
    "accept": Step(frozenset({St.AWAITING_STOCK, St.AWAITING_ACCEPTANCE}), St.PROCESSING, OrderEvent.Kind.ACCEPTED, "accepted_at"),
    "ready": Step(frozenset({St.PROCESSING}), St.READY, OrderEvent.Kind.READY, "ready_at"),
    "dispatch": Step(frozenset({St.PROCESSING, St.READY, St.DELIVERY_FAILED}), St.DISPATCHED, OrderEvent.Kind.DISPATCHED, "dispatched_at"),
    "deliver": Step(frozenset({St.DISPATCHED}), St.DELIVERED, OrderEvent.Kind.DELIVERED, "delivered_at"),
    "delivery_failed": Step(frozenset({St.DISPATCHED}), St.DELIVERY_FAILED, OrderEvent.Kind.DELIVERY_FAILED, ""),
    "return": Step(frozenset({St.DELIVERY_FAILED}), St.RETURNED, OrderEvent.Kind.RETURNED, ""),
}
# Seller-only steps stay off the customer's timeline; the rest are shown.
INTERNAL_EVENTS = {OrderEvent.Kind.STOCK_CONFIRMED}


def allowed_steps(sub: SellerOrder) -> list[str]:
    """What can be done to this shipment now (shown as buttons)."""
    if sub.order.status != OrderStatus.PAID or sub.refunded_at:
        return []
    out = [name for name, step in STEPS.items() if sub.status in step.sources]
    if sub.order.is_collection:
        out = [n for n in out if n not in {"dispatch", "delivery_failed", "return"}]
        if sub.status == St.READY:
            out.append("deliver")  # collected from the seller
    return out


@transaction.atomic
def advance(sub: SellerOrder, action: str, user, courier: str = "", tracking: str = "", *, received_by: str = "", note: str = "",
            by_seller: bool = False) -> SellerOrder:
    if action not in STEPS:
        raise OrderRuleBroken("Unknown step.")
    sub = SellerOrder.objects.select_for_update(of=("self",)).select_related("order").get(pk=sub.pk)
    step = STEPS[action]
    if sub.order.status != OrderStatus.PAID:
        raise OrderRuleBroken("This order hasn’t been paid, so it can’t be fulfilled.")
    if sub.refunded_at:
        raise OrderRuleBroken("This shipment has been refunded.")
    if action not in allowed_steps(sub):
        raise OrderRuleBroken(f"This shipment is {sub.get_status_display().lower()}, so that can’t be done now.")
    if action == "dispatch" and not tracking.strip():
        raise OrderRuleBroken("Enter the courier’s tracking reference.")
    if action == "deliver" and by_seller and not received_by.strip():
        # Proof of delivery: a seller can't simply say it arrived.
        raise OrderRuleBroken("Enter the name of the person who received the parcel."
                              if not sub.order.is_collection else "Enter the name of the person who collected it.")
    if action in {"delivery_failed", "return"} and not note.strip():
        raise OrderRuleBroken("Say what happened.")

    now = timezone.now()
    sub.status = step.target
    if step.stamp:
        setattr(sub, step.stamp, now)
    if action == "accept" and not sub.stock_confirmed_at:
        sub.stock_confirmed_at = now
    if action == "dispatch":
        sub.courier, sub.tracking_reference = courier.strip()[:80], tracking.strip()[:80]
    if action == "deliver":
        sub.received_by = received_by.strip()[:120]
    if note.strip():
        sub.delivery_note = note.strip()[:300]
    sub.save()

    message = {"dispatch": f"{sub.courier} {sub.tracking_reference}".strip(),
               "deliver": f"Received by {sub.received_by}" if sub.received_by else "",
               "ready": "Ready for collection" if sub.order.is_collection else "",
               "delivery_failed": note.strip(), "return": note.strip()}.get(action, "")
    OrderEvent.objects.create(order=sub.order, suborder=sub, kind=step.event, message=message[:300], by=user,
                              internal=step.event in INTERNAL_EVENTS)
    settlements.refresh(sub)
    if action in {"dispatch", "deliver", "delivery_failed"} or (action == "ready" and sub.order.is_collection):
        emails.shipment_update(sub, action)
    return sub


def dispatch_by(sub: SellerOrder):
    """When a paid shipment should leave, counted in working days (Sundays off)."""
    if not sub.order.paid_at:
        return None
    d, days = timezone.localtime(sub.order.paid_at), DISPATCH_WORKING_DAYS
    while days:
        d += timedelta(days=1)
        if d.weekday() != 6:
            days -= 1
    return d.date()


# ------------------------------------------------------------------ problems

CUSTOMER_KINDS = {ShipmentIssue.Kind.MISSING, ShipmentIssue.Kind.DELAYED, ShipmentIssue.Kind.DAMAGED, ShipmentIssue.Kind.OTHER}
SELLER_KINDS = {ShipmentIssue.Kind.CANNOT_FULFIL, ShipmentIssue.Kind.OTHER}


@transaction.atomic
def report_issue(sub: SellerOrder, user, kind: str, message: str, raised_by: str) -> ShipmentIssue:
    """A seller who can't fulfil, or a customer whose parcel is missing, late or wrong. VEYRA is told at once and the
    seller's settlement for the shipment waits until the problem is resolved."""
    sub = SellerOrder.objects.select_for_update(of=("self",)).select_related("order").get(pk=sub.pk)
    allowed = SELLER_KINDS if raised_by == ShipmentIssue.By.SELLER else CUSTOMER_KINDS if raised_by == ShipmentIssue.By.CUSTOMER else set(ShipmentIssue.Kind.values)
    if kind not in allowed:
        raise ValidationError({"kind": ["Choose what the problem is."]})
    if not message.strip():
        raise ValidationError({"message": ["Tell us what happened."]})
    if sub.order.status != OrderStatus.PAID or sub.refunded_at or sub.status in {St.CANCELLED, St.RETURNED}:
        raise OrderRuleBroken("Problems can be reported on paid shipments that are still open. Contact us for anything else.")
    if sub.issues.filter(resolved_at__isnull=True, raised_by=raised_by).exists():
        raise OrderRuleBroken("A problem with this shipment is already open. We’ll be in touch.")
    issue = ShipmentIssue.objects.create(suborder=sub, kind=kind, raised_by=raised_by, message=message.strip()[:500], user=user)
    OrderEvent.objects.create(order=sub.order, suborder=sub, kind=OrderEvent.Kind.ISSUE, by=user,
                              message=f"{issue.get_kind_display()}: {issue.message}"[:300],
                              internal=raised_by != ShipmentIssue.By.CUSTOMER)
    settlements.refresh(sub)
    emails.issue_reported(issue)
    return issue


@transaction.atomic
def resolve_issue(issue: ShipmentIssue, user, resolution: str) -> ShipmentIssue:
    issue = ShipmentIssue.objects.select_for_update().select_related("suborder__order").get(pk=issue.pk)
    if issue.resolved_at:
        raise OrderRuleBroken("This problem is already resolved.")
    if not resolution.strip():
        raise ValidationError({"resolution": ["Say how it was resolved."]})
    issue.resolved_at, issue.resolved_by, issue.resolution = timezone.now(), user, resolution.strip()[:500]
    issue.save(update_fields=["resolved_at", "resolved_by", "resolution", "updated_at"])
    OrderEvent.objects.create(order=issue.suborder.order, suborder=issue.suborder, kind=OrderEvent.Kind.ISSUE_RESOLVED, by=user,
                              message=issue.resolution[:300], internal=issue.raised_by != ShipmentIssue.By.CUSTOMER)
    settlements.refresh(issue.suborder)
    from apps.support import services as support

    support.issue_resolved(issue)
    return issue


# ------------------------------------------------------------------ refunds (spec Scenario I)

RETURN_CHOICES = {"sellable", "damaged", "awaiting_inspection", "unsuitable", "not_returned"}


def _refund_number() -> str:
    from apps.payments.models import Refund

    for _ in range(20):
        number = f"RF-{random.SystemRandom().randint(100000, 999999)}"
        if not Refund.objects.filter(number=number).exists():
            return number
    raise RuntimeError("No free refund number.")


@transaction.atomic
def refund_shipment(sub: SellerOrder, user, reason: str, returns: dict[int, str]):
    """
    Refund one seller's shipment in full. Records what is now owed to the customer (paid later, with its reference),
    takes back the seller's amount and VEYRA's markup and delivery fee, and puts returned pieces back into stock only
    if they are sellable. `returns` maps each order line to the condition it came back in, or "not_returned".
    """
    from apps.payments.models import Refund

    sub = SellerOrder.objects.select_for_update(of=("self",)).select_related("order", "seller").get(pk=sub.pk)
    order = sub.order
    if order.status != OrderStatus.PAID:
        raise OrderRuleBroken("Only a paid order can be refunded here.")
    if sub.refunded_at or Refund.objects.filter(suborder=sub).exists():
        raise OrderRuleBroken("This shipment has already been refunded.")
    if not reason.strip():
        raise ValidationError({"reason": ["Say why it is being refunded."]})
    lines = list(sub.lines.select_related("variant__product", "reservation__record"))
    if {l.pk for l in lines} != set(returns) or any(v not in RETURN_CHOICES for v in returns.values()):
        raise ValidationError({"returns": ["Say for every piece whether it came back, and in what condition."]})

    amount = sub.subtotal - sub.coupon_discount + sub.delivery_fee
    if sub.seller_payable + sub.markup_total - sub.promo_discount != sub.subtotal:
        raise OrderRuleBroken("This shipment’s amounts don’t add up. Contact finance.")
    now = timezone.now()
    for line in lines:
        condition = returns[line.pk]
        if condition == "not_returned" or line.variant is None:
            continue
        record = line.reservation.record if line.reservation else inventory.record_for(line.variant)
        inventory.record_return(record, line.quantity, condition, "online", user, reference=sub.number, note=reason.strip()[:120])

    refund = Refund.objects.create(order=order, suborder=sub, number=_refund_number(), amount=amount, reason=reason.strip()[:300],
                                   approved_by=user)
    ledger.post(LedgerTransaction.Kind.REFUND, f"Refund {refund.number} for {sub.number}: {reason.strip()}"[:300], [
        ledger.Line(Account.SELLER_PAYABLE, debit=sub.seller_payable, seller_id=sub.seller_id, suborder_id=sub.pk),
        ledger.Line(Account.MARKUP_REVENUE, debit=sub.markup_total, suborder_id=sub.pk),
        ledger.Line(Account.DELIVERY_FEES, debit=sub.delivery_fee, suborder_id=sub.pk),
        ledger.Line(Account.DISCOUNTS, credit=sub.promo_discount + sub.coupon_discount, suborder_id=sub.pk),
        ledger.Line(Account.REFUND_LIABILITY, credit=amount, suborder_id=sub.pk),
    ], order=order, user=user)

    sub.refunded_at = now
    if sub.status not in {St.DELIVERED, St.DISPATCHED, St.DELIVERY_FAILED, St.RETURNED}:
        sub.status, sub.cancelled_at = St.CANCELLED, now
    elif sub.status != St.RETURNED:
        sub.status = St.RETURNED
    sub.save()
    for issue in sub.issues.filter(resolved_at__isnull=True):
        issue.resolved_at, issue.resolved_by, issue.resolution = now, user, f"Refunded ({refund.number})"
        issue.save(update_fields=["resolved_at", "resolved_by", "resolution", "updated_at"])
    OrderEvent.objects.create(order=order, suborder=sub, kind=OrderEvent.Kind.REFUNDED, by=user,
                              message=f"{amount} {order.currency} to be refunded")
    if not order.suborders.exclude(pk=sub.pk).filter(refunded_at__isnull=True).exclude(status=St.CANCELLED).exists():
        order.status = OrderStatus.REFUNDED
        order.save(update_fields=["status", "updated_at"])
    settlements.on_refund(sub, user)
    emails.refund_update(refund)
    return refund


@transaction.atomic
def refund_late_payment(order: Order, user, reason: str):
    """Paid after the stock was gone: the whole payment is owed back (the ledger recorded that when it arrived)."""
    from apps.payments.models import Refund

    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != OrderStatus.NEEDS_ATTENTION:
        raise OrderRuleBroken("Only a payment that couldn’t be matched to stock is refunded this way.")
    if order.refunds.exists():
        raise OrderRuleBroken("A refund for this payment already exists.")
    refund = Refund.objects.create(order=order, number=_refund_number(), amount=order.total, reason=(reason.strip() or
                                   "Paid after the order expired and the stock was sold")[:300], approved_by=user)
    OrderEvent.objects.create(order=order, kind=OrderEvent.Kind.REFUNDED, by=user, message=f"{order.total} {order.currency} to be refunded")
    emails.refund_update(refund)
    return refund


@transaction.atomic
def pay_refund(refund, user, *, amount: Decimal, method: str, reference: str, paid_on):
    """Record the real transfer back to the customer. Only now does the ledger show the money as gone."""
    from apps.payments.models import Refund

    refund = Refund.objects.select_for_update(of=("self",)).select_related("order", "suborder").get(pk=refund.pk)
    if refund.status == Refund.Status.PAID:
        raise OrderRuleBroken("This refund is already recorded as paid.")
    if amount != refund.amount:
        raise OrderRuleBroken(f"Record the exact amount returned: {refund.amount}.")
    if not method.strip():
        raise ValidationError({"method": ["Say how the money was returned."]})
    if not reference.strip():
        raise ValidationError({"reference": ["Enter the transfer reference."]})
    if paid_on is None or paid_on > timezone.localdate():
        raise ValidationError({"paid_on": ["Enter the date the money was returned (not a future date)."]})
    refund.status, refund.amount_paid, refund.method, refund.reference = Refund.Status.PAID, amount, method.strip()[:40], reference.strip()[:80]
    refund.paid_on, refund.paid_by, refund.paid_at = paid_on, user, timezone.now()
    refund.save()
    ledger.post(LedgerTransaction.Kind.REFUND, f"Refund {refund.number} paid, ref {refund.reference}",
                [ledger.Line(Account.REFUND_LIABILITY, debit=amount, suborder_id=refund.suborder_id), ledger.Line(Account.CASH, credit=amount)],
                order=refund.order, user=user)
    OrderEvent.objects.create(order=refund.order, suborder=refund.suborder, kind=OrderEvent.Kind.REFUND_PAID, by=user,
                              message=f"{amount} {refund.order.currency} returned by {refund.method}")
    if refund.suborder_id is None and refund.order.status == OrderStatus.NEEDS_ATTENTION:
        Order.objects.filter(pk=refund.order_id).update(status=OrderStatus.REFUNDED, updated_at=timezone.now())
        for sub in refund.order.suborders.all():
            settlements.refresh(sub)
    emails.refund_update(refund)
    return refund


# ------------------------------------------------------------------ what the customer sees

STAGES = ["placed", "confirmed", "processing", "dispatched", "delivered"]
SUB_STAGE = {
    SellerOrder.Status.AWAITING_PAYMENT: "placed",
    SellerOrder.Status.AWAITING_STOCK: "confirmed",
    SellerOrder.Status.AWAITING_ACCEPTANCE: "confirmed",
    SellerOrder.Status.PROCESSING: "processing",
    SellerOrder.Status.READY: "processing",
    SellerOrder.Status.DISPATCHED: "dispatched",
    SellerOrder.Status.DELIVERY_FAILED: "dispatched",
    SellerOrder.Status.DELIVERED: "delivered",
    SellerOrder.Status.RETURNED: "placed",
    SellerOrder.Status.CANCELLED: "placed",
}
CLOSED = {SellerOrder.Status.CANCELLED, SellerOrder.Status.RETURNED}


def stage_of(order: Order) -> str:
    """The overall stage is the least advanced shipment's, so "delivered" means everything arrived."""
    subs = [s for s in order.suborders.all() if s.status not in CLOSED]
    if not subs:
        return "placed"
    return min((SUB_STAGE[s.status] for s in subs), key=STAGES.index)
