"""
The one place that decides what a piece costs right now: its approved price, or a promotional price from the $2 Edit
or a running flash sale. Listings, the bag, checkout and the order all read it from here, so the price advertised is
the price charged.

When a piece is sold below its approved price, the line records the difference and who pays it:
    seller_payable + markup_total - veyra_funded == line_total
    seller_funded + veyra_funded == discount_total == (regular price - price paid) × quantity
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from django.db.models import DecimalField, F, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.dollar_deals.models import DEAL_PRICE, Deal, DealStatus
from apps.pricing import services as pricing

from .models import CampaignItem, CampaignKind, CampaignStatus

ZERO = Decimal("0.00")
DEAL, FLASH = "deal", "flash"
LABELS = {DEAL: "The $2 Edit", FLASH: "Flash sale"}


@dataclass(frozen=True)
class Offer:
    kind: str
    unit_price: Decimal
    regular_price: Decimal
    ends_at: datetime | None
    units_left: int | None = None
    per_order_limit: int | None = None
    deal_id: int | None = None
    campaign_item_id: int | None = None
    campaign_name: str = ""
    seller_unit_payable: Decimal | None = None

    @property
    def label(self) -> str:
        return LABELS[self.kind]

    @property
    def limit(self) -> int | None:
        """The most units one order may have at this price."""
        if self.kind != DEAL:
            return None
        return min(self.per_order_limit or 0, self.units_left or 0)


def live_deals(now=None) -> QuerySet[Deal]:
    now = now or timezone.now()
    return (Deal.objects.filter(status=DealStatus.APPROVED, starts_at__lte=now, units_claimed__lt=F("units_offered"))
            .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now)))


def live_sale_items(now=None) -> QuerySet[CampaignItem]:
    now = now or timezone.now()
    return CampaignItem.objects.filter(campaign__kind=CampaignKind.FLASH_SALE, campaign__status=CampaignStatus.SCHEDULED,
                                       campaign__starts_at__lte=now, campaign__ends_at__gt=now)


def offers_for(products) -> dict[int, Offer]:
    """The promotional price, if any, for each of these products (with their `price` loaded). The $2 Edit wins."""
    prices = {p.pk: p.price for p in products if p.price is not None}
    if not prices:
        return {}
    now = timezone.now()
    out: dict[int, Offer] = {}
    for item in live_sale_items(now).filter(product_id__in=prices).select_related("campaign").order_by("sale_price"):
        regular = prices[item.product_id]
        if item.sale_price < regular and item.product_id not in out:
            out[item.product_id] = Offer(FLASH, item.sale_price, regular, item.campaign.ends_at, campaign_item_id=item.pk,
                                         campaign_name=item.campaign.name)
    for deal in live_deals(now).filter(product_id__in=prices):
        regular = prices[deal.product_id]
        if DEAL_PRICE < regular:
            out[deal.product_id] = Offer(DEAL, DEAL_PRICE, regular, deal.ends_at, deal.units_left, deal.per_order_limit,
                                         deal_id=deal.pk, seller_unit_payable=deal.seller_unit_payable)
    return out


def offer_for(product) -> Offer | None:
    return offers_for([product]).get(product.pk)


def annotate(qs: QuerySet) -> QuerySet:
    """Adds `offer_price` (or None) and `effective_price` to a product queryset, for filtering and sorting."""
    now = timezone.now()
    money = DecimalField(max_digits=12, decimal_places=2)
    deal = live_deals(now).filter(product=OuterRef("pk"), product__price__gt=DEAL_PRICE).values("price")[:1]
    sale = (live_sale_items(now).filter(product=OuterRef("pk"), sale_price__lt=OuterRef("price"))
            .order_by("sale_price").values("sale_price")[:1])
    return (qs.annotate(deal_price=Subquery(deal, output_field=money), sale_price=Subquery(sale, output_field=money))
            .annotate(offer_price=Coalesce("deal_price", "sale_price", output_field=money),
                      effective_price=Coalesce("deal_price", "sale_price", "price", output_field=money)))


@dataclass(frozen=True)
class PricedLine:
    """Everything an order line stores about its price. Read fresh at checkout; never taken from the browser."""

    currency: str
    quantity: int
    unit_supplier_price: Decimal
    unit_regular_price: Decimal
    unit_retail_price: Decimal  # what the shopper pays per unit
    unit_markup: Decimal  # VEYRA's usual markup per unit
    line_total: Decimal
    seller_payable: Decimal
    markup_total: Decimal
    discount_total: Decimal
    seller_funded: Decimal
    veyra_funded: Decimal
    offer_kind: str = ""
    deal_id: int | None = None
    campaign_item_id: int | None = None


def price(product, quantity: int, offer: Offer | None = None) -> PricedLine:
    base = pricing.price_line(product, quantity)
    regular, supplier, markup, q = base.unit_retail_price, base.unit_supplier_price, base.unit_markup, quantity
    if offer is None or offer.unit_price >= regular:
        return PricedLine(base.currency, q, supplier, regular, regular, markup, base.line_total, base.seller_payable,
                          base.markup_total, ZERO, ZERO, ZERO)
    paid = offer.unit_price
    if offer.kind == DEAL:
        # What the seller agreed to, kept within what they are normally owed, and never so low that VEYRA would
        # earn more than its usual markup from a cheaper sale.
        seller_unit = min(max(offer.seller_unit_payable or ZERO, max(ZERO, paid - markup)), supplier)
    else:
        seller_unit = supplier  # flash sales are paid for by VEYRA: the seller is owed their full price
    veyra_unit = seller_unit + markup - paid
    return PricedLine(base.currency, q, supplier, regular, paid, markup, paid * q, seller_unit * q, markup * q,
                      (regular - paid) * q, (supplier - seller_unit) * q, veyra_unit * q, offer.kind, offer.deal_id,
                      offer.campaign_item_id)
