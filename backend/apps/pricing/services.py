"""Every price calculation and every price change in VEYRA.

Money is `Decimal` throughout and is rounded once, to the cent, half up (10.005 -> 10.01). Nothing here accepts a
float, and no price ever comes from the browser: the shop, the bag, checkout and the POS all read the approved
price from here.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from apps.catalogue.models import Category, Product

from .models import (CENT, Currency, MarkupRule, MarkupType, PriceHistory, PriceRequest, PricingStatus,
                     ProductPricing)

log = logging.getLogger("veyra.pricing")

DEFAULT_MARKUP = Decimal(str(getattr(settings, "PRICING_DEFAULT_MARKUP_PERCENT", 30)))
MAX_PRICE = Decimal("100000.00")


class PriceRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_price"


class PriceUnavailable(APIException):
    status_code = 409
    default_code = "price_unavailable"
    default_detail = "This piece is not on sale at the moment."


# ------------------------------------------------------------------ arithmetic

def money(value) -> Decimal:
    """A positive or zero amount in cents. Floats are refused: they cannot hold most prices exactly."""
    if isinstance(value, float) or isinstance(value, bool):
        raise TypeError("Pass money as Decimal, int or str, never float.")
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PriceRuleBroken("Enter an amount such as 12.50.") from None
    if not d.is_finite():
        raise PriceRuleBroken("Enter an amount such as 12.50.")
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Quote:
    supplier_price: Decimal
    markup_type: str
    markup_value: Decimal
    retail_price: Decimal

    @property
    def markup_amount(self) -> Decimal:
        return self.retail_price - self.supplier_price

    @property
    def margin_percent(self) -> Decimal:
        return (self.markup_amount / self.retail_price * 100).quantize(Decimal("0.1")) if self.retail_price else Decimal("0")


def calculate(supplier_price, markup_type: str, markup_value) -> Quote:
    """$10 + 30% = $13.00; $10 + $4 fixed = $14.00."""
    supplier, value = money(supplier_price), Decimal(str(markup_value))
    if markup_type == MarkupType.PERCENT:
        if not Decimal("0") <= value <= Decimal("1000"):
            raise PriceRuleBroken("A percentage markup must be between 0 and 1000.")
        retail = money(supplier * (Decimal("100") + value) / Decimal("100"))
    elif markup_type == MarkupType.FIXED:
        value = money(value)
        if value < 0:
            raise PriceRuleBroken("A fixed markup cannot be negative.")
        retail = supplier + value
    else:
        raise PriceRuleBroken("Choose a percentage or a fixed markup.")
    return Quote(supplier, markup_type, value, retail)


def proposed_markup(category: Category | None) -> tuple[str, Decimal]:
    """The nearest active rule up the category tree, then the default rule, then the setting."""
    seen = set()
    while category is not None and category.pk not in seen:
        seen.add(category.pk)
        rule = MarkupRule.objects.filter(category=category, is_active=True).first()
        if rule:
            return rule.markup_type, rule.value
        category = category.parent
    rule = MarkupRule.objects.filter(category__isnull=True, is_active=True).first()
    return (rule.markup_type, rule.value) if rule else (MarkupType.PERCENT, DEFAULT_MARKUP)


def _check_supplier_price(amount) -> Decimal:
    supplier = money(amount)
    if supplier < CENT:
        raise PriceRuleBroken("The supplier price must be more than zero.")
    if supplier > MAX_PRICE:
        raise PriceRuleBroken("That supplier price is higher than VEYRA accepts. Contact us about it.")
    return supplier


def _check_currency(currency: str) -> str:
    if currency not in Currency.values:
        raise PriceRuleBroken("Prices are in US dollars for now.")
    return currency


# ------------------------------------------------------------------ the workflow

def pricing_for(product: Product) -> ProductPricing:
    pricing, _ = ProductPricing.objects.get_or_create(product=product)
    return pricing


@transaction.atomic
def submit_supplier_price(product: Product, supplier_price, user, currency: str = Currency.USD, note: str = "") -> PriceRequest:
    """
    Put a supplier price forward for review. There is deliberately no way to pass a retail price or a markup here:
    the seller says what they want to receive; VEYRA decides what the customer pays.
    An approved price stays in force until the new one is approved. A newer submission replaces an older pending one.
    """
    supplier = _check_supplier_price(supplier_price)
    _check_currency(currency)
    product = Product.objects.select_for_update().get(pk=product.pk)
    pricing_for(product)
    PriceRequest.objects.filter(product=product, status=PriceRequest.Status.PENDING).update(
        status=PriceRequest.Status.SUPERSEDED, updated_at=timezone.now())
    req = PriceRequest.objects.create(product=product, supplier_price=supplier, currency=currency,
                                      supplier_note=note.strip()[:500], submitted_by=user)
    log.info("supplier price %s submitted for %s by user %s", supplier, product.style_code, getattr(user, "pk", None))
    if product.seller_id:
        from apps.notifications.services import backend, notify_staff

        notify_staff("staff.price_review", title=f"Price to review: {product.name}",
                     body=f"The seller of {product.name} ({product.style_code}) asks for {currency} {supplier} per piece.",
                     link=backend(f"/django-admin/pricing/pricerequest/{req.pk}/change/"), action="Review the price")
    return req


@transaction.atomic
def approve(request: PriceRequest, user, markup_type: str, markup_value, final_retail=None, override_reason: str = "",
            compare_at_price=None, effective_at: datetime | None = None, note: str = "") -> PriceRequest:
    """
    Set the markup, check the result and approve it. `final_retail` overrides the calculated price and needs a reason.
    With a future `effective_at` the price is scheduled; `apply_scheduled` puts it in force when the time comes.
    """
    req = PriceRequest.objects.select_for_update().get(pk=request.pk)
    if req.status != PriceRequest.Status.PENDING:
        raise PriceRuleBroken(f"This request is already {req.get_status_display().lower()}.")
    quote = calculate(req.supplier_price, markup_type, markup_value)
    final = quote.retail_price if final_retail in (None, "") else money(final_retail)
    if final != quote.retail_price and not override_reason.strip():
        raise PriceRuleBroken(f"The calculated price is {quote.retail_price}. Give a reason for setting {final} instead.")
    if final < req.supplier_price:
        raise PriceRuleBroken("The retail price cannot be lower than the supplier price.")
    if final > MAX_PRICE:
        raise PriceRuleBroken("That retail price is too high.")
    compare = money(compare_at_price) if compare_at_price not in (None, "") else None
    if compare is not None and compare <= final:
        raise PriceRuleBroken("The earlier (struck-through) price must be higher than the retail price.")

    now = timezone.now()
    req.markup_type, req.markup_value = quote.markup_type, quote.markup_value
    req.calculated_retail, req.final_retail, req.compare_at_price = quote.retail_price, final, compare
    req.override_reason = override_reason.strip()[:300] if final != quote.retail_price else ""
    req.review_note, req.reviewed_by, req.reviewed_at = note.strip()[:500], user, now
    req.effective_at = effective_at if effective_at and effective_at > now else now
    req.status = PriceRequest.Status.SCHEDULED if req.effective_at > now else PriceRequest.Status.APPROVED
    req.save()
    if req.status == PriceRequest.Status.APPROVED:
        _put_in_force(req)
    _tell_seller(req, approved=True)
    return req


def _put_in_force(req: PriceRequest) -> None:
    """Make an approved request the product's price. The caller holds the transaction."""
    pricing = ProductPricing.objects.select_for_update().get(product=req.product_id)
    # A newer price that is already in force wins over an older scheduled one.
    if pricing.effective_from and req.effective_at < pricing.effective_from:
        req.status = PriceRequest.Status.SUPERSEDED
        req.save(update_fields=["status", "updated_at"])
        return
    pricing.currency, pricing.supplier_price = req.currency, req.supplier_price
    pricing.markup_type, pricing.markup_value = req.markup_type, req.markup_value
    pricing.retail_price, pricing.compare_at_price = req.final_retail, req.compare_at_price
    pricing.markup_amount = req.final_retail - req.supplier_price
    pricing.effective_from, pricing.approved_at, pricing.approved_by = req.effective_at, req.reviewed_at, req.reviewed_by
    if pricing.status == PricingStatus.AWAITING:
        pricing.status = PricingStatus.APPROVED
    pricing.save()
    Product.objects.filter(pk=req.product_id).update(price=req.final_retail, compare_at_price=req.compare_at_price)
    _history(pricing, PriceHistory.Event.APPROVED, req.reviewed_by, req.override_reason or req.review_note, request=req)
    log.info("price %s in force for product %s", req.final_retail, req.product_id)
    from apps.catalogue.services import publish_if_ready

    publish_if_ready(Product.objects.get(pk=req.product_id), req.reviewed_by)


def _history(pricing: ProductPricing, event: str, user, reason: str = "", request=None) -> PriceHistory:
    return PriceHistory.objects.create(
        product_id=pricing.product_id, request=request, event=event, currency=pricing.currency,
        supplier_price=pricing.supplier_price, markup_type=pricing.markup_type, markup_value=pricing.markup_value,
        markup_amount=pricing.markup_amount, retail_price=pricing.retail_price, compare_at_price=pricing.compare_at_price,
        effective_from=pricing.effective_from or timezone.now() if event == PriceHistory.Event.APPROVED else timezone.now(),
        reason=reason[:300], user=user)


@transaction.atomic
def reject(request: PriceRequest, user, note: str) -> PriceRequest:
    if not note.strip():
        raise PriceRuleBroken("Say why the price was rejected, so the seller can respond.")
    req = PriceRequest.objects.select_for_update().get(pk=request.pk)
    if req.status != PriceRequest.Status.PENDING:
        raise PriceRuleBroken(f"This request is already {req.get_status_display().lower()}.")
    req.status, req.review_note, req.reviewed_by, req.reviewed_at = PriceRequest.Status.REJECTED, note.strip()[:500], user, timezone.now()
    req.save()
    _tell_seller(req, approved=False)
    return req


def _tell_seller(req: PriceRequest, *, approved: bool) -> None:
    from apps.notifications.services import notify_seller

    product = req.product
    if not product.seller_id:
        return
    if approved:
        when = "" if req.status == PriceRequest.Status.APPROVED else f" from {req.effective_at:%d %b %Y}"
        notify_seller("seller.price_approved", product.seller, title=f"Price approved for {product.name}",
                      body=f"VEYRA approved your price of {req.currency} {req.supplier_price} for {product.name}{when}.",
                      link=f"/seller/products/{product.pk}")
    else:
        notify_seller("seller.price_rejected", product.seller, title=f"Price not approved for {product.name}",
                      body=f"VEYRA couldn’t approve {req.currency} {req.supplier_price} for {product.name}:\n\n{req.review_note}",
                      link=f"/seller/products/{product.pk}")


def apply_scheduled(now=None) -> int:
    """Put scheduled prices in force once their time has come. Safe to run as often as you like."""
    now = now or timezone.now()
    done = 0
    due = PriceRequest.objects.filter(status=PriceRequest.Status.SCHEDULED, effective_at__lte=now).order_by("effective_at", "id")
    for pk in due.values_list("pk", flat=True):
        with transaction.atomic():
            req = PriceRequest.objects.select_for_update().get(pk=pk)
            if req.status != PriceRequest.Status.SCHEDULED:
                continue
            req.status = PriceRequest.Status.APPROVED
            req.save(update_fields=["status", "updated_at"])
            _put_in_force(req)
            done += req.status == PriceRequest.Status.APPROVED
    return done


@transaction.atomic
def suspend(product: Product, user, reason: str) -> ProductPricing:
    """Stop sales at the current price at once, for example while a disputed price is reviewed."""
    if not reason.strip():
        raise PriceRuleBroken("Say why sales are being suspended.")
    pricing = ProductPricing.objects.select_for_update().get(product=product)
    if pricing.status != PricingStatus.APPROVED:
        raise PriceRuleBroken("Only an approved price can be suspended.")
    pricing.status, pricing.suspended_reason = PricingStatus.SUSPENDED, reason.strip()[:300]
    pricing.save()
    _history(pricing, PriceHistory.Event.SUSPENDED, user, reason)
    return pricing


@transaction.atomic
def reinstate(product: Product, user, reason: str = "") -> ProductPricing:
    pricing = ProductPricing.objects.select_for_update().get(product=product)
    if pricing.status != PricingStatus.SUSPENDED:
        raise PriceRuleBroken("Sales of this product are not suspended.")
    pricing.status, pricing.suspended_reason = PricingStatus.APPROVED, ""
    pricing.save()
    _history(pricing, PriceHistory.Event.REINSTATED, user, reason)
    return pricing


def set_price(product: Product, supplier_price, retail_price, user=None, compare_at_price=None,
              note: str = "Priced by VEYRA") -> PriceRequest:
    """Submit and approve in one go, as a fixed markup that lands exactly on `retail_price`. For staff and sample data."""
    supplier, retail = _check_supplier_price(supplier_price), money(retail_price)
    req = submit_supplier_price(product, supplier, user, note=note)
    return approve(req, user, MarkupType.FIXED, retail - supplier, compare_at_price=compare_at_price, note=note)


# ------------------------------------------------------------------ reading prices

def is_purchasable(product: Product) -> bool:
    pricing = getattr(product, "pricing", None)
    return bool(pricing and pricing.status == PricingStatus.APPROVED and pricing.retail_price)


@dataclass(frozen=True)
class LinePrice:
    """What an order line or POS sale must store, so later price changes never rewrite it."""

    currency: str
    quantity: int
    unit_supplier_price: Decimal
    unit_retail_price: Decimal
    unit_markup: Decimal
    line_total: Decimal
    seller_payable: Decimal
    markup_total: Decimal


def price_line(product: Product, quantity: int) -> LinePrice:
    """The approved price for `quantity` units, read fresh from the database. Checkout and the POS both call this."""
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        raise PriceRuleBroken("Quantity must be a whole number greater than zero.")
    pricing = ProductPricing.objects.filter(product=product).first()
    if not pricing or pricing.status != PricingStatus.APPROVED or pricing.retail_price is None:
        raise PriceUnavailable()
    supplier = pricing.supplier_price or Decimal("0.00")
    return LinePrice(pricing.currency, quantity, supplier, pricing.retail_price, pricing.retail_price - supplier,
                     pricing.retail_price * quantity, supplier * quantity, (pricing.retail_price - supplier) * quantity)


def purge_history_for(products) -> None:
    """Delete price history for sample products. Only the seed data remover calls this."""
    with transaction.atomic():
        with connection.cursor() as c:
            c.execute("SET LOCAL veyra.allow_ledger_purge = 'on'")
        PriceHistory.objects.filter(product__in=products).delete()
