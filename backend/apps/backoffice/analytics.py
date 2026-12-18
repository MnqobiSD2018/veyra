"""
Analytics for the admin dashboard (Parts 4, 13 and 34). Every figure is counted from the database for the range asked
for; nothing is stored, estimated or invented. Online sales (paid to VEYRA) and in-store POS sales (paid to the seller at
the till) are always reported separately; only "total marketplace volume" adds them, and says so.

A range is a start and end date (inclusive, in the shop's time zone), split into days, weeks, months or years. The
previous period is the same number of days immediately before it, for comparison.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DateField, F, Q, Sum
from django.db.models.functions import Trunc
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.accounts.roles import AccountType
from apps.catalogue.models import Category, Product, ProductStatus, ProductViewDay
from apps.inventory.models import Bucket, InventoryMovement, InventoryRecord, MovementType
from apps.ledger.models import Account, LedgerEntry, LedgerTransaction
from apps.orders.models import Order, OrderLine, OrderStatus, SellerOrder
from apps.payments.models import Payment, Refund
from apps.pos.models import Sale, SaleLine
from apps.reviews.models import Review, ReviewStatus
from apps.sellers.models import SellerProfile
from apps.wishlist.models import WishlistItem

from . import figures

ZERO = Decimal("0")
INTERVALS = ("day", "week", "month", "year")
PRESETS = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}
MAX_DAYS = 366 * 5
SO = SellerOrder.Status


@dataclass(frozen=True)
class Range:
    start: date
    end: date
    interval: str

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def start_dt(self) -> datetime:
        return timezone.make_aware(datetime.combine(self.start, time.min))

    @property
    def end_dt(self) -> datetime:
        """Exclusive: midnight after the last day."""
        return timezone.make_aware(datetime.combine(self.end + timedelta(days=1), time.min))

    def previous(self) -> "Range":
        end = self.start - timedelta(days=1)
        return Range(end - timedelta(days=self.days - 1), end, self.interval)

    def within(self, field: str) -> Q:
        return Q(**{f"{field}__gte": self.start_dt, f"{field}__lt": self.end_dt})

    def describe(self) -> dict:
        p = self.previous()
        return {"start": self.start, "end": self.end, "interval": self.interval, "days": self.days,
                "previous_start": p.start, "previous_end": p.end}


def auto_interval(days: int) -> str:
    return "day" if days <= 45 else "week" if days <= 200 else "month" if days <= 1100 else "year"


def parse_range(params) -> Range:
    """From ?period=7d|30d|90d|365d|mtd|ytd or ?start=YYYY-MM-DD&end=YYYY-MM-DD, with an optional ?interval."""
    today = timezone.localdate()
    period = params.get("period") or ("custom" if params.get("start") else "30d")
    if period == "custom":
        try:
            start = date.fromisoformat(params.get("start", ""))
            end = date.fromisoformat(params.get("end") or today.isoformat())
        except ValueError:
            raise ValidationError({"start": "Give dates as YYYY-MM-DD."})
        if end < start:
            raise ValidationError({"end": "The end date must be on or after the start date."})
        if (end - start).days + 1 > MAX_DAYS:
            raise ValidationError({"start": "Choose a range of five years or less."})
    elif period == "mtd":
        start, end = today.replace(day=1), today
    elif period == "ytd":
        start, end = today.replace(month=1, day=1), today
    elif period in PRESETS:
        start, end = today - timedelta(days=PRESETS[period] - 1), today
    else:
        raise ValidationError({"period": f"Use one of {', '.join([*PRESETS, 'mtd', 'ytd', 'custom'])}."})
    interval = params.get("interval") or auto_interval((end - start).days + 1)
    if interval not in INTERVALS:
        raise ValidationError({"interval": f"Use one of {', '.join(INTERVALS)}."})
    return Range(start, end, interval)


def bucket_of(d: date, interval: str) -> date:
    if interval == "week":
        return d - timedelta(days=d.weekday())
    if interval == "month":
        return d.replace(day=1)
    if interval == "year":
        return d.replace(month=1, day=1)
    return d


def buckets(rng: Range) -> list[date]:
    out, d = [], bucket_of(rng.start, rng.interval)
    while d <= rng.end:
        out.append(d)
        if rng.interval == "day":
            d += timedelta(days=1)
        elif rng.interval == "week":
            d += timedelta(days=7)
        elif rng.interval == "month":
            d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            d = d.replace(year=d.year + 1)
    return out


def per_bucket(qs, field: str, rng: Range, **aggregates) -> dict[date, dict]:
    """Aggregates per bucket start, in the shop's time zone."""
    rows = (qs.filter(rng.within(field)).annotate(b=Trunc(field, rng.interval, output_field=DateField(), tzinfo=timezone.get_current_timezone()))
            .values("b").annotate(**aggregates))
    return {r["b"]: r for r in rows}


def fill(rng: Range, sources: dict[str, tuple[dict, str]]) -> list[dict]:
    """One row per bucket. sources maps an output key to (per_bucket result, aggregate name); missing buckets are 0."""
    out = []
    for b in buckets(rng):
        row: dict = {"date": b}
        for key, (data, agg) in sources.items():
            v = data.get(b, {}).get(agg)
            row[key] = v if v is not None else 0
        out.append(row)
    return out


def change(now, before) -> float | None:
    """Percentage change from the previous period, or None when there is nothing to compare with."""
    now, before = Decimal(now or 0), Decimal(before or 0)
    if before == 0:
        return None
    return round(float((now - before) / abs(before) * 100), 1)


def compared(now: dict, before: dict) -> dict:
    return {k: {"value": v, "previous": before.get(k), "change": change(v, before.get(k))} for k, v in now.items()}


# ------------------------------------------------------------------ filters

@dataclass(frozen=True)
class Filters:
    seller: int | None = None
    category: int | None = None
    product: int | None = None
    order_status: str = ""
    payment_status: str = ""

    @classmethod
    def parse(cls, params) -> "Filters":
        def num(key):
            v = params.get(key)
            if v in (None, ""):
                return None
            try:
                return int(v)
            except ValueError:
                raise ValidationError({key: "Must be a number."})
        status, pay = params.get("order_status", ""), params.get("payment_status", "")
        if status and status not in OrderStatus.values:
            raise ValidationError({"order_status": f"Use one of {', '.join(OrderStatus.values)}."})
        if pay and pay not in Payment.Status.values:
            raise ValidationError({"payment_status": f"Use one of {', '.join(Payment.Status.values)}."})
        return cls(num("seller"), num("category"), num("product"), status, pay)

    def category_ids(self) -> list[int]:
        ids, frontier = [self.category], [self.category]
        while frontier:
            frontier = list(Category.objects.filter(parent_id__in=frontier).values_list("id", flat=True))
            ids += frontier
        return ids

    def lines(self, qs=None):
        """Online order lines, filtered."""
        qs = OrderLine.objects.all() if qs is None else qs
        if self.seller:
            qs = qs.filter(suborder__seller_id=self.seller)
        if self.category:
            qs = qs.filter(product__category_id__in=self.category_ids())
        if self.product:
            qs = qs.filter(product_id=self.product)
        if self.order_status:
            qs = qs.filter(suborder__order__status=self.order_status)
        if self.payment_status:
            qs = qs.filter(suborder__order__payments__status=self.payment_status).distinct()
        return qs

    def orders(self, qs=None):
        qs = Order.objects.all() if qs is None else qs
        if self.seller:
            qs = qs.filter(suborders__seller_id=self.seller)
        if self.category:
            qs = qs.filter(suborders__lines__product__category_id__in=self.category_ids())
        if self.product:
            qs = qs.filter(suborders__lines__product_id=self.product)
        if self.order_status:
            qs = qs.filter(status=self.order_status)
        if self.payment_status:
            qs = qs.filter(payments__status=self.payment_status)
        return qs.distinct() if (self.seller or self.category or self.product or self.payment_status) else qs

    def pos_lines(self, qs=None):
        """Till lines of completed sales. Order and payment status don't apply to till sales."""
        qs = SaleLine.objects.filter(sale__status=Sale.Status.COMPLETED) if qs is None else qs
        if self.seller:
            qs = qs.filter(sale__store_id=self.seller)
        if self.category:
            qs = qs.filter(product__category_id__in=self.category_ids())
        if self.product:
            qs = qs.filter(product_id=self.product)
        return qs

    def pos_sales(self):
        qs = Sale.objects.filter(status=Sale.Status.COMPLETED)
        if self.seller:
            qs = qs.filter(store_id=self.seller)
        if self.category or self.product:
            qs = qs.filter(id__in=self.pos_lines().values("sale_id"))
        return qs

    def products(self, qs=None):
        qs = Product.objects.all() if qs is None else qs
        if self.seller:
            qs = qs.filter(seller_id=self.seller)
        if self.category:
            qs = qs.filter(category_id__in=self.category_ids())
        if self.product:
            qs = qs.filter(pk=self.product)
        return qs

    @property
    def channel_only(self) -> bool:
        """Order or payment status filters only make sense for online orders."""
        return bool(self.order_status or self.payment_status)


def paid_lines(f: Filters):
    return f.lines(OrderLine.objects.filter(suborder__order__paid_at__isnull=False))


def ledger_entries(f: Filters):
    qs = LedgerEntry.objects.all()
    if f.seller:
        qs = qs.filter(Q(seller_id=f.seller) | Q(suborder__seller_id=f.seller))
    return qs


# ------------------------------------------------------------------ channels: online against in-store (Part 34)

def _sales_totals(rng: Range, f: Filters) -> dict:
    lines = paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    o = lines.aggregate(sales=Sum("line_total"), units=Sum("quantity"), orders=Count("suborder__order", distinct=True))
    pos = f.pos_lines().filter(rng.within("sale__created_at")).aggregate(sales=Sum("line_total"), units=Sum("quantity"),
                                                                        transactions=Count("sale", distinct=True))
    online, till = o["sales"] or ZERO, (pos["sales"] or ZERO) if not f.channel_only else ZERO
    return {
        "online_sales": online, "online_orders": o["orders"] or 0, "online_units": o["units"] or 0,
        "pos_sales": till, "pos_transactions": (pos["transactions"] or 0) if not f.channel_only else 0,
        "pos_units": (pos["units"] or 0) if not f.channel_only else 0,
        "total_volume": online + till,
    }


def channel_series(rng: Range, f: Filters) -> list[dict]:
    online = per_bucket(paid_lines(f), "suborder__order__paid_at", rng, sales=Sum("line_total"), units=Sum("quantity"),
                        orders=Count("suborder__order", distinct=True))
    pos = {} if f.channel_only else per_bucket(f.pos_lines(), "sale__created_at", rng, sales=Sum("line_total"),
                                               units=Sum("quantity"), transactions=Count("sale", distinct=True))
    return fill(rng, {"online_sales": (online, "sales"), "online_units": (online, "units"), "online_orders": (online, "orders"),
                      "pos_sales": (pos, "sales"), "pos_units": (pos, "units"), "pos_transactions": (pos, "transactions")})


# ------------------------------------------------------------------ money (finance only)

def _money_totals(rng: Range, f: Filters) -> dict:
    """From the ledger, so reversals and refunds are already netted off exactly as the books show them."""
    entries = ledger_entries(f).filter(rng.within("transaction__created_at"))

    def net(account, credit_positive=True, **extra):
        a = entries.filter(account=account, **extra).aggregate(d=Sum("debit"), c=Sum("credit"))
        d, c = a["d"] or ZERO, a["c"] or ZERO
        return c - d if credit_positive else d - c

    lines = paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    refunds = Refund.objects.filter(rng.within("created_at"))
    if f.seller:
        refunds = refunds.filter(suborder__seller_id=f.seller)
    return {
        "markup_revenue": net(Account.MARKUP_REVENUE),
        "payment_fees": net(Account.PAYMENT_FEES, credit_positive=False),
        "discounts": net(Account.DISCOUNTS, credit_positive=False),
        "seller_earnings": _sum(entries.filter(account=Account.SELLER_PAYABLE, transaction__kind=LedgerTransaction.Kind.PAYMENT_RECEIVED), "credit"),
        "seller_paid": _sum(entries.filter(account=Account.SELLER_PAYABLE, transaction__kind=LedgerTransaction.Kind.SELLER_PAYOUT), "debit"),
        "refunds": _sum(refunds, "amount"),
        "refund_count": refunds.count(),
        "markup_on_sales": _sum(lines, "markup_total"),
    }


def _sum(qs, field) -> Decimal:
    return qs.aggregate(t=Sum(field))["t"] or ZERO


def outstanding_to_sellers(f: Filters) -> Decimal:
    """Owed to sellers today, whatever the range: the running balance of the seller-payable account."""
    a = ledger_entries(f).filter(account=Account.SELLER_PAYABLE).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (a["c"] or ZERO) - (a["d"] or ZERO)


def revenue_series(rng: Range, f: Filters) -> list[dict]:
    entries = ledger_entries(f)
    markup_c = per_bucket(entries.filter(account=Account.MARKUP_REVENUE), "transaction__created_at", rng, c=Sum("credit"), d=Sum("debit"))
    earned = per_bucket(entries.filter(account=Account.SELLER_PAYABLE, transaction__kind=LedgerTransaction.Kind.PAYMENT_RECEIVED),
                        "transaction__created_at", rng, c=Sum("credit"))
    paid = per_bucket(entries.filter(account=Account.SELLER_PAYABLE, transaction__kind=LedgerTransaction.Kind.SELLER_PAYOUT),
                      "transaction__created_at", rng, d=Sum("debit"))
    online = per_bucket(paid_lines(f), "suborder__order__paid_at", rng, sales=Sum("line_total"))
    rows = fill(rng, {"online_sales": (online, "sales"), "seller_earnings": (earned, "c"), "seller_paid": (paid, "d")})
    for r in rows:
        m = markup_c.get(r["date"], {})
        r["markup_revenue"] = (m.get("c") or ZERO) - (m.get("d") or ZERO)
    return rows


# ------------------------------------------------------------------ sections

def summary(rng: Range, f: Filters, finance: bool) -> dict:
    """Part 34's headline figures."""
    prev = rng.previous()
    now, before = _sales_totals(rng, f), _sales_totals(prev, f)
    out = {"range": rng.describe(), "series": channel_series(rng, f)}
    if finance:
        now |= _money_totals(rng, f)
        before |= _money_totals(prev, f)
        out["outstanding_to_sellers"] = outstanding_to_sellers(f)
        out["revenue_series"] = revenue_series(rng, f)
    out["totals"] = compared(now, before)
    return out


def ranked(qs, key: str, label: str, value: str, n: int = 10, **extra) -> list[dict]:
    rows = qs.values(key, label).annotate(value=Sum(value), **extra).order_by("-value", label)[:n]
    return [{"id": r[key], "name": r[label] or "–", **{k: r[k] for k in ("value", *extra)}} for r in rows if r["value"]]


def sales(rng: Range, f: Filters, finance: bool) -> dict:
    lines = paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    pos = f.pos_lines().filter(rng.within("sale__created_at")) if not f.channel_only else SaleLine.objects.none()
    measure = "line_total" if finance else "quantity"
    by_category = list(lines.values("product__category_id", "product__category__name")
                       .annotate(value=Sum(measure), units=Sum("quantity")).order_by("-value")[:12])
    by_seller = list(lines.values("suborder__seller_id", "suborder__seller_name")
                     .annotate(value=Sum(measure), units=Sum("quantity")).order_by("-value")[:10])
    pos_by_store = list(pos.values("sale__store_id").annotate(value=Sum(measure), units=Sum("quantity")).order_by("-value")[:10])
    names = figures.store_names(r["sale__store_id"] for r in pos_by_store)
    return {
        "range": rng.describe(), "measure": "sales" if finance else "units",
        "series": channel_series(rng, f),
        "totals": compared(_sales_totals(rng, f), _sales_totals(rng.previous(), f)),
        "by_category": [{"id": r["product__category_id"], "name": r["product__category__name"] or "Uncategorised", "value": r["value"], "units": r["units"]} for r in by_category],
        "by_seller": [{"id": r["suborder__seller_id"], "name": r["suborder__seller_name"] or "VEYRA", "value": r["value"], "units": r["units"]} for r in by_seller],
        "pos_by_store": [{"id": r["sale__store_id"], "name": names.get(r["sale__store_id"], "–"), "value": r["value"], "units": r["units"]} for r in pos_by_store],
        "best_sellers": [{"id": r["product_id"], "name": r["product_name"], "units": r["units"], "value": r["value"]}
                         for r in lines.values("product_id", "product_name").annotate(units=Sum("quantity"), value=Sum(measure)).order_by("-units", "product_name")[:10]],
        "pos_best_sellers": [{"id": r["product_id"], "name": r["product_name"], "units": r["units"], "value": r["value"]}
                             for r in pos.values("product_id", "product_name").annotate(units=Sum("quantity"), value=Sum(measure)).order_by("-units", "product_name")[:10]],
        "by_variant": [{"name": f"{r['product_name']} · {r['colour']} · {r['size']}", "units": r["units"]}
                       for r in lines.values("product_name", "colour", "size").annotate(units=Sum("quantity")).order_by("-units", "product_name")[:10]],
    }


def _customer_counts(rng: Range) -> dict:
    customers = User.objects.filter(account_type=AccountType.CUSTOMER)
    paid = Order.objects.filter(paid_at__isnull=False, user__isnull=False)
    active = set(paid.filter(rng.within("paid_at")).values_list("user_id", flat=True))
    earlier = set(paid.filter(paid_at__lt=rng.start_dt, user_id__in=active).values_list("user_id", flat=True))
    return {"new_customers": customers.filter(rng.within("date_joined")).count(), "active_customers": len(active),
            "returning_customers": len(earlier), "total_customers": customers.filter(date_joined__lt=rng.end_dt).count()}


def customers(rng: Range, f: Filters, finance: bool) -> dict:
    now, before = _customer_counts(rng), _customer_counts(rng.previous())
    base = User.objects.filter(account_type=AccountType.CUSTOMER)
    joined = per_bucket(base, "date_joined", rng, n=Count("id"))
    paid = Order.objects.filter(paid_at__isnull=False)
    buying = per_bucket(paid, "paid_at", rng, orders=Count("id"), buyers=Count("user", distinct=True), sales=Sum("subtotal"))
    series = fill(rng, {"new_customers": (joined, "n"), "orders": (buying, "orders"), "buyers": (buying, "buyers"),
                        **({"sales": (buying, "sales")} if finance else {})})
    running = base.filter(date_joined__lt=rng.start_dt).count()
    for r in series:
        running += r["new_customers"]
        r["total_customers"] = running
    guests = paid.filter(rng.within("paid_at"), user__isnull=True).count()
    return {"range": rng.describe(), "totals": compared(now, before), "series": series, "guest_orders": guests}


def sellers(rng: Range, f: Filters, finance: bool) -> dict:
    applied = per_bucket(SellerProfile.objects.filter(submitted_at__isnull=False), "submitted_at", rng, n=Count("id"))
    approved = per_bucket(SellerProfile.objects.filter(approved_at__isnull=False), "approved_at", rng, n=Count("id"))
    lines = paid_lines(f).filter(rng.within("suborder__order__paid_at"), suborder__seller__isnull=False)
    pos = f.pos_lines().filter(rng.within("sale__created_at"))
    measure = "line_total" if finance else "quantity"
    online = {r["suborder__seller_id"]: r for r in lines.values("suborder__seller_id").annotate(v=Sum(measure), u=Sum("quantity"))}
    till = {r["sale__store_id"]: r for r in pos.values("sale__store_id").annotate(v=Sum(measure), u=Sum("quantity"))}
    ids = set(online) | set(till)
    names = figures.store_names(ids)
    ratings = {r["seller"]: r for r in Review.objects.filter(status=ReviewStatus.PUBLISHED, seller_id__in=ids)
               .values("seller").annotate(n=Count("id"), total=Sum("rating"))}
    compare = sorted(({"id": s, "name": names.get(s, "–"), "online_value": (online.get(s) or {}).get("v") or 0, "pos_value": (till.get(s) or {}).get("v") or 0,
                       "online_units": (online.get(s) or {}).get("u") or 0, "pos_units": (till.get(s) or {}).get("u") or 0,
                       "rating": round(ratings[s]["total"] / ratings[s]["n"], 1) if s in ratings else None,
                       "reviews": ratings.get(s, {}).get("n", 0)} for s in ids),
                     key=lambda r: (-(r["online_value"] + r["pos_value"]), r["name"]))
    perf = figures.seller_performance(days=max(rng.days, 1))
    return {"range": rng.describe(), "measure": "sales" if finance else "units",
            "series": fill(rng, {"applications": (applied, "n"), "approved": (approved, "n")}),
            "comparison": compare[:15], "fulfilment": perf[:15]}


def products(rng: Range, f: Filters, finance: bool) -> dict:
    live = f.products(Product.objects.filter(status=ProductStatus.PUBLISHED))
    views = (ProductViewDay.objects.filter(product__in=live, date__gte=rng.start, date__lte=rng.end)
             .values("product_id", "product__name").annotate(value=Sum("views")).order_by("-value")[:10])
    wished = (WishlistItem.objects.filter(product__in=live).values("product_id", "product__name")
              .annotate(value=Count("id"), recent=Count("id", filter=rng.within("added_at"))).order_by("-value")[:10])
    lines = paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    best = lines.values("product_id", "product_name").annotate(value=Sum("quantity")).order_by("-value", "product_name")[:10]
    sold = set(lines.values_list("product_id", flat=True)) | set(f.pos_lines().filter(rng.within("sale__created_at")).values_list("product_id", flat=True))
    stock = {r["variant__product_id"]: r for r in InventoryRecord.objects.filter(variant__product__in=live)
             .values("variant__product_id").annotate(on_hand=Sum("on_hand"), reserved=Sum("reserved"))}
    low = dict(InventoryRecord.objects.filter(variant__product__in=live, on_hand__gt=F("reserved"), on_hand__lte=F("reserved") + F("reorder_threshold"))
               .values_list("variant__product_id").annotate(n=Count("id")))
    names = dict(live.values_list("id", "name"))
    slow = sorted(((pid, s["on_hand"] - s["reserved"]) for pid, s in stock.items() if pid not in sold and s["on_hand"] - s["reserved"] > 0),
                  key=lambda t: -t[1])
    out_of_stock = [pid for pid in names if (stock.get(pid) or {"on_hand": 0, "reserved": 0})["on_hand"] - (stock.get(pid) or {"reserved": 0})["reserved"] <= 0]
    return {
        "range": rng.describe(),
        "most_viewed": [{"id": r["product_id"], "name": r["product__name"], "value": r["value"]} for r in views],
        "views_recorded_since": ProductViewDay.objects.order_by("date").values_list("date", flat=True).first(),
        "best_selling": [{"id": r["product_id"], "name": r["product_name"], "value": r["value"]} for r in best],
        "most_wishlisted": [{"id": r["product_id"], "name": r["product__name"], "value": r["value"], "recent": r["recent"]} for r in wished],
        "slow_moving": [{"id": pid, "name": names[pid], "value": avail} for pid, avail in slow[:10]],
        "slow_moving_count": len(slow),
        "out_of_stock": [{"id": pid, "name": names[pid]} for pid in out_of_stock[:20]],
        "out_of_stock_count": len(out_of_stock),
        "low_stock": [{"id": pid, "name": names[pid], "value": stock[pid]["on_hand"] - stock[pid]["reserved"], "low_variants": low[pid]}
                      for pid in sorted(low, key=lambda p: (-low[p], names.get(p, "")))[:20] if pid in names],
        "low_stock_count": len(low),
        "live_products": len(names),
    }


def _order_counts(rng: Range, f: Filters) -> dict:
    placed = f.orders().filter(rng.within("created_at"))
    by = dict(placed.values_list("status").annotate(n=Count("id", distinct=True)))
    paid = f.orders().filter(rng.within("paid_at"))
    agg = paid.aggregate(n=Count("id", distinct=True), sales=Sum("subtotal"))
    return {"placed": sum(by.values()), "paid": agg["n"] or 0,
            "cancelled": by.get(OrderStatus.CANCELLED, 0) + by.get(OrderStatus.EXPIRED, 0),
            "awaiting_payment": by.get(OrderStatus.AWAITING_PAYMENT, 0),
            "average_order_value": (agg["sales"] / agg["n"]).quantize(Decimal("0.01")) if agg["n"] else ZERO}


def orders_section(rng: Range, f: Filters, finance: bool) -> dict:
    now, before = _order_counts(rng, f), _order_counts(rng.previous(), f)
    if not finance:
        now.pop("average_order_value"), before.pop("average_order_value")
    placed = f.orders().filter(rng.within("created_at"))
    by_status = [{"status": s, "label": OrderStatus(s).label, "value": n}
                 for s, n in placed.values_list("status").annotate(n=Count("id", distinct=True)).order_by("-n")]
    subs = SellerOrder.objects.all()
    if f.seller:
        subs = subs.filter(seller_id=f.seller)
    shipments_now = subs.filter(order__in=f.orders().filter(rng.within("paid_at")))
    by_shipment = [{"status": s, "label": SO(s).label, "value": n} for s, n in shipments_now.values_list("status").annotate(n=Count("id")).order_by("-n")]
    placed_b = per_bucket(f.orders(), "created_at", rng, n=Count("id", distinct=True))
    paid_b = per_bucket(f.orders(), "paid_at", rng, n=Count("id", distinct=True))
    cancelled_b = per_bucket(f.orders().filter(status__in=[OrderStatus.CANCELLED, OrderStatus.EXPIRED]), "created_at", rng, n=Count("id", distinct=True))
    dispatched = per_bucket(subs, "dispatched_at", rng, n=Count("id"))
    delivered = per_bucket(subs, "delivered_at", rng, n=Count("id"))
    return {"range": rng.describe(), "totals": compared(now, before), "by_status": by_status, "shipments_by_status": by_shipment,
            "series": fill(rng, {"placed": (placed_b, "n"), "paid": (paid_b, "n"), "cancelled": (cancelled_b, "n"),
                                 "dispatched": (dispatched, "n"), "delivered": (delivered, "n")}),
            "completed_shipments": shipments_now.filter(status=SO.DELIVERED).count(),
            "open_shipments": shipments_now.filter(status__in=figures.OPEN_SHIPMENT).count()}


ADJUSTMENTS = [MovementType.ADJUSTMENT, MovementType.DAMAGED, MovementType.CORRECTION]


def inventory_section(rng: Range, f: Filters, finance: bool) -> dict:
    # Sellable shelf stock only: a completed order also moves the reserved count, which would count each unit twice.
    moves = InventoryMovement.objects.filter(rng.within("created_at")).filter(Q(bucket=Bucket.ON_HAND) | Q(movement_type=MovementType.POS_REFUND))
    if f.seller:
        moves = moves.filter(seller_id=f.seller)
    if f.category:
        moves = moves.filter(product__category_id__in=f.category_ids())
    if f.product:
        moves = moves.filter(product_id=f.product)
    sold_online = -_sum(moves.filter(movement_type=MovementType.ORDER_COMPLETED), "quantity_change")
    sold_pos = -_sum(moves.filter(movement_type__in=[MovementType.POS_SALE, MovementType.POS_REFUND]), "quantity_change")
    records = InventoryRecord.objects.filter(variant__product__in=f.products())
    on_hand = records.aggregate(t=Sum("on_hand"))["t"] or 0
    sold = int(sold_online + sold_pos)
    by_type = [{"type": t, "label": MovementType(t).label, "in": i or 0, "out": -(o or 0), "count": n}
               for t, i, o, n in moves.values_list("movement_type").annotate(i=Sum("quantity_change", filter=Q(quantity_change__gt=0)),
                                                                            o=Sum("quantity_change", filter=Q(quantity_change__lt=0)), n=Count("id")).order_by("-n")]
    stocked = per_bucket(moves.filter(movement_type__in=[MovementType.INITIAL, MovementType.RESTOCK]), "created_at", rng, n=Sum("quantity_change"))
    online_b = per_bucket(moves.filter(movement_type=MovementType.ORDER_COMPLETED), "created_at", rng, n=Sum("quantity_change"))
    pos_b = per_bucket(moves.filter(movement_type__in=[MovementType.POS_SALE, MovementType.POS_REFUND]), "created_at", rng, n=Sum("quantity_change"))
    adj_b = per_bucket(moves.filter(movement_type__in=ADJUSTMENTS), "created_at", rng, n=Sum("quantity_change"))
    series = fill(rng, {"stocked": (stocked, "n"), "sold_online": (online_b, "n"), "sold_pos": (pos_b, "n"), "adjusted": (adj_b, "n")})
    for r in series:
        r["sold_online"], r["sold_pos"] = -r["sold_online"], -r["sold_pos"]
    adjustments = moves.filter(movement_type__in=ADJUSTMENTS)
    return {"range": rng.describe(),
            "totals": {"units_sold": sold, "sold_online": int(sold_online), "sold_pos": int(sold_pos), "on_hand": on_hand,
                       "turnover": round(sold / on_hand * 100, 1) if on_hand else None,
                       "adjustments": adjustments.count(), "units_adjusted": int(_sum(adjustments, "quantity_change"))},
            "series": series, "by_type": by_type}


SECTIONS = {"summary": summary, "sales": sales, "customers": customers, "sellers": sellers, "products": products,
            "orders": orders_section, "inventory": inventory_section}
# Amounts of money, removed for staff without finance access (Part 12: only finance roles see money).
MONEY_KEYS = {"online_sales", "pos_sales", "total_volume", "sales", "average_order_value"}


def strip_money(data):
    """A copy without money. Rankings already count units for these staff, so their "value" stays."""
    if isinstance(data, dict):
        return {k: strip_money(v) for k, v in data.items() if k not in MONEY_KEYS or not isinstance(v, (Decimal, int, float, dict))}
    if isinstance(data, list):
        return [strip_money(v) for v in data]
    return data
