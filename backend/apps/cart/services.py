"""The bag: adding, changing and checking it, and merging a guest's bag in at sign-in.

The server decides what is in stock and what things cost. Every time the bag is read it is checked again: pieces
that are no longer on sale or are sold out are taken out, quantities above what is left are lowered, and changed
prices are pointed out. The shopper is told about each change once.
"""

import logging
import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from django.db.models import F, Q, Sum
from rest_framework.exceptions import APIException, NotFound

from apps.catalogue.models import Product, ProductVariant
from apps.catalogue.services import storefront_products, with_details
from apps.inventory.models import InventoryRecord
from apps.inventory.services import OutOfStock
from apps.promotions import offers as promo

from .models import Cart, CartItem

log = logging.getLogger("veyra.cart")

GUEST_SESSION_KEY = "veyra_guest"
MAX_PER_LINE = 20


class CartProblem(APIException):
    status_code = 400
    default_code = "invalid_cart_item"


# ------------------------------------------------------------------ whose bag

def guest_token(request, create: bool = False) -> uuid.UUID | None:
    """The browser session's guest id, shared by the bag and the wishlist."""
    raw = request.session.get(GUEST_SESSION_KEY)
    if raw:
        try:
            return uuid.UUID(raw)
        except ValueError:
            pass
    if not create:
        return None
    token = uuid.uuid4()
    request.session[GUEST_SESSION_KEY] = token.hex
    return token


def cart_for(request, create: bool = False) -> Cart | None:
    user = request.user if request.user.is_authenticated else None
    if user:
        return Cart.objects.get_or_create(user=user)[0] if create else Cart.objects.filter(user=user).first()
    token = guest_token(request, create)
    if token is None:
        return None
    return Cart.objects.get_or_create(guest_token=token)[0] if create else Cart.objects.filter(guest_token=token).first()


# ------------------------------------------------------------------ stock and products

def available(variant_id: int) -> int:
    """Units that can be sold now. Reads the shared inventory, never anything the browser sent."""
    n = InventoryRecord.objects.filter(variant_id=variant_id).aggregate(n=Sum(F("on_hand") - F("reserved")))["n"]
    return max(0, n or 0)


def on_sale(product_ids) -> dict[int, Product]:
    """The products among these that can be bought now: published, in an active category, with an approved price."""
    return {p.pk: p for p in with_details(storefront_products().filter(pk__in=product_ids))}


def find_product(ref) -> Product:
    """A product id, or a style code such as VY-001 (bags saved in the browser before Step 3 hold those)."""
    ref = str(ref).strip()
    q = Q(pk=int(ref)) if ref.isdigit() else Q(style_code=ref.upper()) if re.fullmatch(r"[A-Za-z0-9-]{1,20}", ref) else None
    product = storefront_products().filter(q).first() if q is not None else None
    if not product:
        raise NotFound("That piece is no longer available.")
    return product


def _label(variant: ProductVariant) -> str:
    size = "" if variant.size == "One size" else f", size {variant.size}"
    return f"{variant.product.name} in {variant.colour.name}{size}"


# ------------------------------------------------------------------ changing the bag

def _lock(cart: Cart) -> Cart:
    """Serialise changes to one bag, so two quick taps cannot both add the last unit."""
    return Cart.objects.select_for_update().get(pk=cart.pk)


@transaction.atomic
def add(cart: Cart, product_ref, colour: str, size: str, quantity: int = 1) -> int:
    """Add up to `quantity`, as many as stock allows. Returns how many were added; refuses if none could be."""
    if not isinstance(quantity, int) or quantity < 1:
        raise CartProblem("Choose a quantity of at least one.")
    product = find_product(product_ref)
    variant = (ProductVariant.objects.select_related("product", "colour")
               .filter(product=product, colour__name=colour, size=size).first())
    if not variant:
        raise CartProblem(f"{product.name} doesn’t come in {colour}{'' if size == 'One size' else f', size {size}'}.")
    cart = _lock(cart)
    item = CartItem.objects.filter(cart=cart, variant=variant).first()
    in_bag = item.quantity if item else 0
    room = min(available(variant.pk), MAX_PER_LINE) - in_bag
    offer = promo.offer_for(product)
    if offer and offer.limit is not None:
        room = min(room, offer.limit - _in_bag(cart, product))
    adding = max(0, min(quantity, room))
    if adding == 0:
        left = available(variant.pk)
        if left == 0:
            raise OutOfStock(f"{_label(variant)} is sold out.")
        if offer and offer.limit is not None:
            raise CartProblem(f"You can buy up to {offer.limit} of {product.name} at ${offer.unit_price} in one order.")
        raise OutOfStock(f"All {min(left, MAX_PER_LINE)} of {_label(variant)} that you can order are already in your bag.")
    price = offer.unit_price if offer else product.price
    if item:
        item.quantity += adding
        item.price_seen = price
        item.save(update_fields=["quantity", "price_seen"])
    else:
        CartItem.objects.create(cart=cart, variant=variant, quantity=adding, price_seen=price)
    cart.save(update_fields=["updated_at"])
    return adding


@transaction.atomic
def set_quantity(cart: Cart, item_id: int, quantity: int) -> None:
    """Change a line. Zero removes it; more than is left (or than a promotion allows) is lowered."""
    cart = _lock(cart)
    item = CartItem.objects.select_related("variant__product", "variant__colour").filter(cart=cart, pk=item_id).first()
    if not item:
        raise NotFound("That piece is no longer in your bag.")
    if quantity <= 0:
        item.delete()
    else:
        offer = promo.offer_for(item.variant.product)
        if offer and offer.limit is not None:
            quantity = min(quantity, max(1, offer.limit - _in_bag(cart, item.variant.product, exclude=item.pk)))
        item.quantity = min(quantity, available(item.variant_id), MAX_PER_LINE)
        if item.quantity == 0:
            raise OutOfStock(f"{_label(item.variant)} is sold out.")
        item.save(update_fields=["quantity"])
    cart.save(update_fields=["updated_at"])


def _in_bag(cart: Cart, product: Product, exclude: int | None = None) -> int:
    """Units of this product already in the bag, over all its colours and sizes."""
    qs = CartItem.objects.filter(cart=cart, variant__product=product)
    if exclude:
        qs = qs.exclude(pk=exclude)
    return qs.aggregate(n=Sum("quantity"))["n"] or 0


def remove(cart: Cart, item_id: int) -> None:
    deleted, _ = CartItem.objects.filter(cart=cart, pk=item_id).delete()
    if not deleted:
        raise NotFound("That piece is no longer in your bag.")


def clear(cart: Cart) -> None:
    cart.items.all().delete()


# ------------------------------------------------------------------ reading the bag

@dataclass
class Line:
    item: CartItem
    product: Product
    unit_price: Decimal
    available: int
    offer: promo.Offer | None = None

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.item.quantity


@dataclass
class Summary:
    lines: list[Line] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return sum(l.item.quantity for l in self.lines)

    @property
    def subtotal(self) -> Decimal:
        return sum((l.line_total for l in self.lines), Decimal("0.00"))


@transaction.atomic
def check(cart: Cart | None) -> Summary:
    """Read the bag and bring it up to date with the shop. Every change made is explained in `notices`."""
    summary = Summary()
    if cart is None:
        return summary
    cart = _lock(cart)
    items = list(cart.items.select_related("variant__product", "variant__colour"))
    products = on_sale({i.variant.product_id for i in items})
    offers = promo.offers_for(products.values())
    for p in products.values():
        p._offer = offers.get(p.pk)  # so the bag's product cards show the same price without asking again
    promo_used: dict[int, int] = {}
    stock = dict(InventoryRecord.objects.filter(variant__in=[i.variant_id for i in items]).values("variant")
                 .annotate(n=Sum(F("on_hand") - F("reserved"))).values_list("variant", "n"))
    for item in items:
        name = _label(item.variant)
        product = products.get(item.variant.product_id)
        left = max(0, stock.get(item.variant_id) or 0)
        if product is None:
            item.delete()
            summary.notices.append(f"{name} is no longer available, so we took it out of your bag.")
            continue
        if left == 0:
            item.delete()
            summary.notices.append(f"{name} has sold out, so we took it out of your bag.")
            continue
        changed = []
        offer = offers.get(product.pk)
        price = offer.unit_price if offer else product.price
        if item.quantity > min(left, MAX_PER_LINE):
            item.quantity = min(left, MAX_PER_LINE)
            changed.append("quantity")
            summary.notices.append(f"Only {left} of {name} {'is' if left == 1 else 'are'} left, so we changed your bag to {item.quantity}.")
        if offer and offer.limit is not None:
            room = offer.limit - promo_used.get(product.pk, 0)
            if room <= 0:
                item.delete()
                summary.notices.append(f"You can buy up to {offer.limit} of {product.name} at ${price} in one order, "
                                       f"so we took {name} out of your bag.")
                continue
            if item.quantity > room:
                item.quantity = room
                changed.append("quantity")
                summary.notices.append(f"You can buy up to {offer.limit} of {product.name} at ${price} in one order, "
                                       f"so we changed your bag to {room}.")
            promo_used[product.pk] = promo_used.get(product.pk, 0) + item.quantity
        if item.price_seen is not None and item.price_seen != price:
            direction = "gone down" if price < item.price_seen else "gone up"
            summary.notices.append(f"The price of {product.name} has {direction} from ${item.price_seen} to ${price}.")
        if item.price_seen != price:
            item.price_seen = price
            changed.append("price_seen")
        if changed:
            item.save(update_fields=list(dict.fromkeys(changed)))
        most = min(left, MAX_PER_LINE) if not (offer and offer.limit is not None) else min(left, MAX_PER_LINE, offer.limit)
        summary.lines.append(Line(item, product, price, most, offer))
    return summary


# ------------------------------------------------------------------ signing in

def merge_guest_into_user(sender, request, user, **kwargs):
    """At sign-in, the guest's bag joins the customer's own. Quantities add up, within what is in stock."""
    token = guest_token(request) if request is not None and hasattr(request, "session") else None
    if token is None:
        return
    guest = Cart.objects.filter(guest_token=token).first()
    if guest is None:
        return
    with transaction.atomic():
        mine = _lock(Cart.objects.get_or_create(user=user)[0])
        for g in guest.items.all():
            item, created = CartItem.objects.get_or_create(cart=mine, variant=g.variant,
                                                           defaults={"quantity": g.quantity, "price_seen": g.price_seen})
            if not created:
                item.quantity = max(1, min(item.quantity + g.quantity, max(available(g.variant_id), item.quantity), MAX_PER_LINE))
                item.save(update_fields=["quantity"])
        guest.delete()
    log.info("guest bag merged into user %s", user.pk)
