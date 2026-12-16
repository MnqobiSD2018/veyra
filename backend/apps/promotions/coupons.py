"""Coupon codes at checkout. VEYRA pays for them; they never apply to pieces already on a promotional price."""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Coupon, CouponKind

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
CODE = re.compile(r"^[A-Za-z0-9-]{3,30}$")


def _refuse(message: str):
    raise ValidationError({"coupon_code": [message]})


def find(code: str, *, lock: bool = False) -> Coupon:
    code = (code or "").strip()
    if not CODE.match(code):
        _refuse("That code isn’t valid.")
    qs = Coupon.objects.select_for_update() if lock else Coupon.objects
    coupon = qs.filter(code__iexact=code).first()
    if coupon is None:
        _refuse("That code isn’t valid.")
    return coupon


def _orders_using(coupon: Coupon):
    from apps.orders.models import Order, OrderStatus

    return Order.objects.filter(coupon=coupon).exclude(status__in=[OrderStatus.EXPIRED, OrderStatus.CANCELLED])


def _customer_orders(user, email):
    from apps.orders.models import Order, OrderStatus

    who = Q(user=user) if user is not None and user.is_authenticated else Q(email__iexact=(email or "").strip())
    return Order.objects.filter(who).exclude(status__in=[OrderStatus.EXPIRED, OrderStatus.CANCELLED])


def discount_for(coupon: Coupon, eligible_subtotal: Decimal, *, user=None, email: str = "") -> Decimal:
    """What this coupon takes off, or a clear refusal. `email` is checked for guests once they have given it."""
    now = timezone.now()
    if not coupon.is_active or coupon.starts_at > now:
        _refuse("That code isn’t valid.")
    if coupon.ends_at and coupon.ends_at <= now:
        _refuse("That code has expired.")
    if coupon.usage_limit is not None and _orders_using(coupon).count() >= coupon.usage_limit:
        _refuse("That code has been fully used.")
    known = (user is not None and user.is_authenticated) or bool((email or "").strip())
    if known:
        if _orders_using(coupon).filter(pk__in=_customer_orders(user, email).values("pk")).count() >= coupon.per_customer_limit:
            _refuse("You’ve already used that code.")
        if coupon.first_order_only and _customer_orders(user, email).exists():
            _refuse("That code is for a first order only.")
    if eligible_subtotal <= ZERO:
        _refuse("That code doesn’t apply to $2 Edit or sale pieces.")
    if eligible_subtotal < coupon.min_subtotal:
        _refuse(f"That code needs at least ${coupon.min_subtotal} of full-price pieces.")
    if coupon.kind == CouponKind.PERCENT:
        amount = (eligible_subtotal * coupon.value / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        if coupon.max_discount is not None:
            amount = min(amount, coupon.max_discount)
    else:
        amount = coupon.value
    return min(amount, eligible_subtotal)


def allocate(amount: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split a discount over lines in proportion to their totals, to the cent, so the parts add up exactly."""
    total = sum(weights, ZERO)
    if amount <= ZERO or total <= ZERO:
        return [ZERO for _ in weights]
    shares = [(amount * w / total).quantize(CENT, rounding=ROUND_HALF_UP) if w > ZERO else ZERO for w in weights]
    biggest = max(range(len(weights)), key=lambda i: weights[i])
    shares[biggest] += amount - sum(shares, ZERO)
    return shares


@dataclass
class Applied:
    coupon: Coupon
    discount: Decimal
    shares: dict  # cart item id -> discount on that line
