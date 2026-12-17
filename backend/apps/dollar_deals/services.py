"""The $2 Edit: offering a piece at $2, deciding on it, and ending it."""

import logging
from dataclasses import asdict, dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from apps.catalogue.services import storefront_products
from apps.core.tasks import enqueue
from apps.promotions.models import Funding
from apps.sellers import services as sellers

from .models import DEAL_PRICE, OPEN, Deal, DealEvent, DealSettings, DealStatus

log = logging.getLogger("veyra.deals")

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
MAX_UNITS = 500


class DealRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_deal"


@dataclass(frozen=True)
class Terms:
    """What one unit sold at $2 means for the seller and for VEYRA, worked out from the approved price."""

    deal_price: Decimal
    regular_price: Decimal
    supplier_price: Decimal  # what the seller is normally owed
    usual_markup: Decimal  # VEYRA's usual commission (markup)
    discount: Decimal  # regular price - $2
    funding: str
    seller_share_percent: int
    seller_contribution: Decimal  # the seller's part of the discount
    veyra_contribution: Decimal  # VEYRA's part of the discount
    seller_unit_payable: Decimal  # what the seller is owed per unit at $2
    veyra_unit_keeps: Decimal  # $2 - what the seller is owed; below zero means VEYRA pays to sell it

    def as_dict(self) -> dict:
        return asdict(self)


def _share(discount: Decimal, funding: str, percent: int) -> Decimal:
    if funding == Funding.VEYRA:
        return ZERO
    if funding == Funding.SELLER:
        return discount
    return (discount * percent / 100).quantize(CENT, rounding=ROUND_HALF_UP)


def terms_for(product, funding: str | None = None, percent: int | None = None) -> Terms:
    from apps.pricing import services as pricing

    s = DealSettings.current()
    funding = funding or s.funding
    percent = s.seller_share_percent if percent is None else percent
    try:
        base = pricing.price_line(product, 1)
    except pricing.PriceUnavailable:
        raise DealRuleBroken("This piece has no approved price yet.")
    regular, supplier = base.unit_retail_price, base.unit_supplier_price
    if regular <= DEAL_PRICE:
        raise DealRuleBroken(f"This piece already costs ${regular}. The $2 Edit is for pieces that normally cost more than $2.")
    discount = regular - DEAL_PRICE
    seller_part = _share(discount, funding, percent if funding == Funding.SHARED else 0)
    seller_unit = supplier - seller_part
    if seller_unit < ZERO:
        raise DealRuleBroken(f"At $2 your share of the discount (${seller_part}) would be more than the ${supplier} you’re "
                             "owed for each one. Choose a piece with a lower price.")
    return Terms(DEAL_PRICE, regular, supplier, base.unit_markup, discount, funding,
                 percent if funding == Funding.SHARED else (100 if funding == Funding.SELLER else 0),
                 seller_part, discount - seller_part, seller_unit, DEAL_PRICE - seller_unit)


def _on_sale(product):
    found = storefront_products().filter(pk=product.pk).first()
    if found is None:
        raise DealRuleBroken("Only pieces that are on sale in the shop can join the $2 Edit.")
    return found


def _period(starts_at, ends_at, s: DealSettings):
    now = timezone.now()
    starts_at = starts_at or now
    if starts_at < now - timedelta(minutes=5):
        raise ValidationError({"starts_at": ["Choose a start from now on."]})
    ends_at = ends_at or starts_at + timedelta(days=s.max_days)
    if ends_at <= starts_at:
        raise ValidationError({"ends_at": ["The end must be after the start."]})
    if ends_at - starts_at > timedelta(days=s.max_days):
        raise ValidationError({"ends_at": [f"A $2 deal can run for up to {s.max_days} days."]})
    return starts_at, ends_at


def _units(units: int, product) -> int:
    stock = product.stock_total
    if not isinstance(units, int) or units < 1:
        raise ValidationError({"units": ["Offer at least one."]})
    if units > min(stock, MAX_UNITS):
        raise ValidationError({"units": [f"You have {stock} in stock, so you can offer up to {min(stock, MAX_UNITS)}."]})
    return units


def _event(deal, kind, by=None, note=""):
    DealEvent.objects.create(deal=deal, kind=kind, by=by, note=note[:300])


def _schedule_end(deal):
    if deal.ends_at:
        enqueue("promotions.expire", run_after=deal.ends_at)


@transaction.atomic
def submit(product, seller, by, *, units: int, starts_at=None, ends_at=None, price, agree: bool) -> Deal:
    """A seller offers one of their pieces at $2. They must confirm the price and the earnings they were shown."""
    if product.seller_id != seller.pk:
        raise PermissionDenied("You can only offer your own pieces.")
    if not sellers.approved(seller):
        raise PermissionDenied("Your store needs to be approved first.")
    try:
        price = Decimal(str(price))
    except Exception:  # noqa: BLE001
        price = None
    if price != DEAL_PRICE:
        raise ValidationError({"price": ["Every piece in the $2 Edit sells for exactly $2.00."]})
    if not agree:
        raise ValidationError({"agree": ["Confirm the $2 price and what you’ll earn."]})
    product = _on_sale(product)
    s = DealSettings.current()
    terms = terms_for(product)
    starts_at, ends_at = _period(starts_at, ends_at, s)
    try:
        with transaction.atomic():
            deal = Deal.objects.create(
                product=product, seller=seller, units_offered=_units(units, product), per_order_limit=s.per_order_limit,
                starts_at=starts_at, ends_at=ends_at, funding=terms.funding, seller_share_percent=terms.seller_share_percent,
                regular_price=terms.regular_price, supplier_price=terms.supplier_price,
                seller_unit_payable=terms.seller_unit_payable, submitted_by=by, submitted_at=timezone.now())
    except IntegrityError:
        raise DealRuleBroken("This piece is already in the $2 Edit or waiting for review.")
    _event(deal, DealEvent.Kind.SUBMITTED, by)
    log.info("deal %s submitted for %s", deal.pk, product.style_code)
    return deal


@transaction.atomic
def add(product, by, *, units: int, starts_at=None, ends_at=None, per_order_limit: int | None = None) -> Deal:
    """VEYRA puts a piece in the $2 Edit itself. VEYRA pays the whole discount, so the seller is paid in full."""
    product = _on_sale(product)
    s = DealSettings.current()
    terms = terms_for(product, Funding.VEYRA, 0)
    starts_at, ends_at = _period(starts_at, ends_at, s)
    now = timezone.now()
    try:
        with transaction.atomic():
            deal = Deal.objects.create(
                product=product, seller_id=product.seller_id, status=DealStatus.APPROVED, units_offered=_units(units, product),
                per_order_limit=per_order_limit or s.per_order_limit, starts_at=starts_at, ends_at=ends_at, funding=Funding.VEYRA,
                regular_price=terms.regular_price, supplier_price=terms.supplier_price,
                seller_unit_payable=terms.seller_unit_payable, submitted_by=by, submitted_at=now, reviewed_by=by, reviewed_at=now)
    except IntegrityError:
        raise DealRuleBroken("This piece is already in the $2 Edit or waiting for review.")
    _event(deal, DealEvent.Kind.ADDED, by)
    _schedule_end(deal)
    return deal


def _lock(deal) -> Deal:
    return Deal.objects.select_for_update(of=("self",)).select_related("product", "seller").get(pk=deal.pk)


@transaction.atomic
def approve(deal, by, note: str = "") -> Deal:
    deal = _lock(deal)
    if deal.status != DealStatus.SUBMITTED:
        raise DealRuleBroken("Only a deal waiting for review can be approved.")
    if deal.seller_id and deal.seller_id == by.pk:
        raise PermissionDenied("You can’t approve a deal for your own store.")
    if deal.seller_id and not sellers.approved(deal.seller):
        raise DealRuleBroken("The seller isn’t approved at the moment.")
    _on_sale(deal.product)
    if terms_for(deal.product, deal.funding, deal.seller_share_percent).regular_price != deal.regular_price:
        raise DealRuleBroken("The piece’s price has changed since it was offered, so the seller’s earnings would be "
                             "different. Refuse it and ask the seller to offer it again.")
    if deal.ends_at and deal.ends_at <= timezone.now():
        raise DealRuleBroken("Its period has already ended.")
    deal.status, deal.reviewed_by, deal.reviewed_at, deal.decision_note = DealStatus.APPROVED, by, timezone.now(), note.strip()[:300]
    deal.save()
    _event(deal, DealEvent.Kind.APPROVED, by, note)
    _schedule_end(deal)
    _tell(deal, "seller.deal_approved", f"{deal.product.name} is in the $2 Edit",
          f"VEYRA approved your $2 offer for {deal.product.name}: {deal.units_offered} pieces, and you earn "
          f"{deal.seller_unit_payable} for each one sold.")
    return deal


def _tell(deal, kind: str, title: str, body: str) -> None:
    from apps.notifications.services import notify_seller

    if deal.seller_id:
        notify_seller(kind, deal.seller, title=title, body=body, link="/seller/deals", action="See your deals")


def _reason(reason: str) -> str:
    if not (reason or "").strip():
        raise ValidationError({"reason": ["Say why, so the seller knows."]})
    return reason.strip()[:300]


@transaction.atomic
def reject(deal, by, reason: str) -> Deal:
    deal = _lock(deal)
    if deal.status != DealStatus.SUBMITTED:
        raise DealRuleBroken("Only a deal waiting for review can be refused.")
    deal.status, deal.reviewed_by, deal.reviewed_at, deal.decision_note = DealStatus.REJECTED, by, timezone.now(), _reason(reason)
    deal.save()
    _event(deal, DealEvent.Kind.REJECTED, by, deal.decision_note)
    _tell(deal, "seller.deal_rejected", f"Your $2 offer for {deal.product.name}",
          f"VEYRA couldn’t accept {deal.product.name} for the $2 Edit:\n\n{deal.decision_note}")
    return deal


@transaction.atomic
def remove(deal, by, reason: str) -> Deal:
    """Take a deal out of the $2 Edit now. Orders already placed keep their price."""
    deal = _lock(deal)
    if deal.status != DealStatus.APPROVED:
        raise DealRuleBroken("Only an approved deal can be removed.")
    deal.status, deal.ended_at, deal.decision_note = DealStatus.REMOVED, timezone.now(), _reason(reason)
    deal.save()
    _event(deal, DealEvent.Kind.REMOVED, by, deal.decision_note)
    _tell(deal, "seller.deal_removed", f"{deal.product.name} has left the $2 Edit",
          f"VEYRA took {deal.product.name} out of the $2 Edit:\n\n{deal.decision_note}\n\nOrders already placed keep their price.")
    return deal


@transaction.atomic
def withdraw(deal, seller, by) -> Deal:
    deal = _lock(deal)
    if deal.seller_id != seller.pk:
        raise PermissionDenied("That isn’t your deal.")
    if deal.status not in OPEN:
        raise DealRuleBroken("This deal has already finished.")
    deal.status, deal.ended_at = DealStatus.WITHDRAWN, timezone.now()
    deal.save()
    _event(deal, DealEvent.Kind.WITHDRAWN, by)
    return deal


def end_due(now=None) -> int:
    """Close approved deals whose period is over (they already stopped selling at their end time)."""
    now = now or timezone.now()
    done = 0
    for pk in Deal.objects.filter(status=DealStatus.APPROVED, ends_at__lte=now).values_list("pk", flat=True):
        with transaction.atomic():
            deal = Deal.objects.select_for_update().get(pk=pk)
            if deal.status == DealStatus.APPROVED and deal.ends_at and deal.ends_at <= now:
                deal.status, deal.ended_at = DealStatus.ENDED, now
                deal.save(update_fields=["status", "ended_at", "updated_at"])
                _event(deal, DealEvent.Kind.ENDED, note="Its period ended.")
                done += 1
    return done


def with_sales(qs):
    """Adds what each deal has sold (paid orders only) and what its discounts cost, and who paid for them."""
    paid = Q(order_lines__suborder__order__status__in=["paid", "refunded", "needs_attention"])
    return qs.annotate(
        units_sold=Sum("order_lines__quantity", filter=paid, default=0),
        orders=Count("order_lines__suborder__order", filter=paid, distinct=True),
        revenue=Sum("order_lines__line_total", filter=paid, default=ZERO),
        seller_earned=Sum("order_lines__seller_payable", filter=paid, default=ZERO),
        veyra_funded=Sum("order_lines__veyra_funded", filter=paid, default=ZERO),
        seller_funded=Sum("order_lines__seller_funded", filter=paid, default=ZERO),
    )


def live_state(deal, now=None) -> str:
    """What a shopper sees: live, scheduled, sold out, or the deal's own status."""
    now = now or timezone.now()
    if deal.status != DealStatus.APPROVED:
        return deal.status
    if deal.ends_at and deal.ends_at <= now:
        return DealStatus.ENDED
    if deal.starts_at > now:
        return "scheduled"
    if deal.units_left <= 0:
        return "sold_out"
    return "live"
