"""Campaigns, flash sales and coupons: setting them up, scheduling, ending and how they did."""

import logging
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import APIException, ValidationError

from apps.catalogue.services import storefront_products
from apps.core.tasks import enqueue, task

from .models import Campaign, CampaignItem, CampaignKind, CampaignStatus, Coupon, CouponKind

log = logging.getLogger("veyra.promotions")
ZERO = Decimal("0.00")
PAID = ["paid", "refunded", "needs_attention"]


class PromotionRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_promotion"


# ------------------------------------------------------------------ campaigns

def _window(starts_at, ends_at):
    if not starts_at or not ends_at or ends_at <= starts_at:
        raise ValidationError({"ends_at": ["The end must be after the start."]})


def _slug(name: str, exclude=None) -> str:
    base = slugify(name)[:120] or "campaign"
    slug, n = base, 2
    while Campaign.objects.filter(slug=slug).exclude(pk=exclude).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def create_campaign(by, **fields) -> Campaign:
    _window(fields.get("starts_at"), fields.get("ends_at"))
    return Campaign.objects.create(slug=_slug(fields["name"]), created_by=by, **fields)


def _editable(c: Campaign):
    if c.status in {CampaignStatus.ENDED, CampaignStatus.CANCELLED}:
        raise PromotionRuleBroken("This campaign has finished.")
    if c.status == CampaignStatus.SCHEDULED and c.starts_at <= timezone.now():
        raise PromotionRuleBroken("It is running. Cancel it, or let it end.")


@transaction.atomic
def update_campaign(c: Campaign, **fields) -> Campaign:
    c = Campaign.objects.select_for_update().get(pk=c.pk)
    _editable(c)
    for k, v in fields.items():
        setattr(c, k, v)
    _window(c.starts_at, c.ends_at)
    if "name" in fields:
        c.slug = _slug(c.name, exclude=c.pk)
    c.save()
    return c


def _overlapping_sale(product, c: Campaign):
    return (CampaignItem.objects.filter(product=product, campaign__kind=CampaignKind.FLASH_SALE)
            .exclude(campaign=c).exclude(campaign__status__in=[CampaignStatus.ENDED, CampaignStatus.CANCELLED])
            .filter(campaign__starts_at__lt=c.ends_at, campaign__ends_at__gt=c.starts_at).select_related("campaign").first())


@transaction.atomic
def add_item(c: Campaign, product, sale_price, by) -> CampaignItem:
    """Put a piece in a flash sale at a price staff confirmed. VEYRA pays the difference; the seller is paid in full."""
    c = Campaign.objects.select_for_update().get(pk=c.pk)
    _editable(c)
    if c.kind != CampaignKind.FLASH_SALE:
        raise PromotionRuleBroken("Only a flash sale has sale prices.")
    product = storefront_products().filter(pk=product.pk).first()
    if product is None:
        raise PromotionRuleBroken("Only pieces on sale in the shop can join a flash sale.")
    sale_price = Decimal(str(sale_price)).quantize(Decimal("0.01"))
    if not (ZERO < sale_price < product.price):
        raise ValidationError({"sale_price": [f"Choose a price below the current ${product.price}."]})
    if (other := _overlapping_sale(product, c)) is not None:
        raise PromotionRuleBroken(f"{product.name} is already in “{other.campaign.name}” at the same time.")
    try:
        with transaction.atomic():
            return CampaignItem.objects.create(campaign=c, product=product, sale_price=sale_price, regular_price=product.price,
                                               added_by=by)
    except IntegrityError:
        raise PromotionRuleBroken(f"{product.name} is already in this sale.")


@transaction.atomic
def remove_item(c: Campaign, item_id: int) -> None:
    c = Campaign.objects.select_for_update().get(pk=c.pk)
    if c.status in {CampaignStatus.ENDED, CampaignStatus.CANCELLED}:
        raise PromotionRuleBroken("This campaign has finished.")
    deleted, _ = CampaignItem.objects.filter(campaign=c, pk=item_id).delete()
    if not deleted:
        raise PromotionRuleBroken("That piece isn’t in this campaign.")


@transaction.atomic
def schedule(c: Campaign, by) -> Campaign:
    c = Campaign.objects.select_for_update().get(pk=c.pk)
    if c.status != CampaignStatus.DRAFT:
        raise PromotionRuleBroken("Only a draft can be scheduled.")
    if c.ends_at <= timezone.now():
        raise PromotionRuleBroken("Its end has already passed.")
    if c.kind == CampaignKind.FLASH_SALE and not c.items.exists():
        raise PromotionRuleBroken("Add at least one piece first.")
    for item in c.items.select_related("product"):
        if (other := _overlapping_sale(item.product, c)) is not None:
            raise PromotionRuleBroken(f"{item.product.name} is already in “{other.campaign.name}” at the same time.")
    c.status, c.scheduled_by = CampaignStatus.SCHEDULED, by
    c.save(update_fields=["status", "scheduled_by", "updated_at"])
    enqueue("promotions.expire", run_after=c.ends_at)
    return c


@transaction.atomic
def cancel(c: Campaign, by) -> Campaign:
    """Stop it now. Orders already placed keep their prices."""
    c = Campaign.objects.select_for_update().get(pk=c.pk)
    if c.status in {CampaignStatus.ENDED, CampaignStatus.CANCELLED}:
        raise PromotionRuleBroken("This campaign has already finished.")
    c.status, c.ended_at = CampaignStatus.CANCELLED, timezone.now()
    c.save(update_fields=["status", "ended_at", "updated_at"])
    return c


def end_due(now=None) -> int:
    now = now or timezone.now()
    return Campaign.objects.filter(status=CampaignStatus.SCHEDULED, ends_at__lte=now).update(
        status=CampaignStatus.ENDED, ended_at=now, updated_at=now)


def campaign_results(c: Campaign) -> dict:
    from apps.orders.models import Order, OrderLine

    lines = OrderLine.objects.filter(campaign_item__campaign=c, suborder__order__status__in=PAID)
    sold = lines.aggregate(units=Sum("quantity", default=0), revenue=Sum("line_total", default=ZERO),
                           veyra_funded=Sum("veyra_funded", default=ZERO))
    orders = Order.objects.filter(coupon__campaign=c, status__in=PAID)
    coupons = orders.aggregate(orders=Count("pk"), discount=Sum("discount_total", default=ZERO))
    return {"units_sold": sold["units"], "revenue": sold["revenue"], "discounts_paid_by_veyra": sold["veyra_funded"],
            "coupon_orders": coupons["orders"], "coupon_discounts": coupons["discount"]}


# ------------------------------------------------------------------ coupons

def check_coupon(fields: dict, instance: Coupon | None = None) -> None:
    get = lambda k: fields.get(k, getattr(instance, k, None))  # noqa: E731
    kind, value = get("kind"), get("value")
    if kind == CouponKind.PERCENT and value is not None and not (Decimal("1") <= value <= Decimal("90")):
        raise ValidationError({"value": ["A percentage must be between 1 and 90."]})
    if kind == CouponKind.FIXED and get("max_discount") is not None:
        raise ValidationError({"max_discount": ["Only percentage coupons have a cap."]})
    if get("ends_at") and get("starts_at") and get("ends_at") <= get("starts_at"):
        raise ValidationError({"ends_at": ["The end must be after the start."]})


def coupon_usage(qs):
    live = ~Q(orders__status__in=["expired", "cancelled"])
    return qs.annotate(times_used=Count("orders", filter=live, distinct=True),
                       discount_given=Sum("orders__discount_total", filter=Q(orders__status__in=PAID), default=ZERO))


# ------------------------------------------------------------------ ending on time

@task("promotions.expire")
def expire():
    """Close campaigns and $2 deals whose time is up. Prices stop applying at the end time on their own; this tidies up."""
    from apps.dollar_deals import services as deals

    n = end_due() + deals.end_due()
    if n:
        log.info("ended %s promotions", n)
