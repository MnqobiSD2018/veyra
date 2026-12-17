"""
Figures for a seller's dashboard (Parts 5, 32 and 34). Everything is counted from the store's own records.

Online and in-store figures are never added together into one "sales" number: online customers pay VEYRA, which owes
the seller the supplier price; in-store (POS) customers pay the seller directly, at the seller's till.
"""

from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.catalogue.models import Product, ProductStatus
from apps.inventory.models import InventoryRecord
from apps.orders.models import OrderLine, SellerOrder
from apps.payments.models import Refund
from apps.pos.models import Sale, SaleLine
from apps.reviews.models import Review, ReviewStatus
from apps.reviews.services import seller_rating
from apps.settlements import services as settlements
from apps.settlements.models import Settlement
from apps.stores.roles import StoreCapability as C

ZERO = Decimal("0")
SO = SellerOrder.Status
PAID = [SO.AWAITING_STOCK, SO.AWAITING_ACCEPTANCE, SO.PROCESSING, SO.READY, SO.DISPATCHED, SO.DELIVERED, SO.DELIVERY_FAILED, SO.RETURNED]
SOLD = [SO.AWAITING_STOCK, SO.AWAITING_ACCEPTANCE, SO.PROCESSING, SO.READY, SO.DISPATCHED, SO.DELIVERED]  # not returned
TO_ACT = [SO.AWAITING_STOCK, SO.AWAITING_ACCEPTANCE, SO.PROCESSING, SO.READY]
PERIODS = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}


def _sum(qs, field) -> Decimal:
    return qs.aggregate(t=Sum(field))["t"] or ZERO


def _n(qs, field) -> int:
    return qs.aggregate(t=Sum(field))["t"] or 0


def products(store) -> dict:
    qs = Product.objects.filter(seller=store)
    by = dict(qs.values_list("status").annotate(n=Count("id")))
    return {
        "total": qs.exclude(status=ProductStatus.ARCHIVED).count(),
        "active": by.get(ProductStatus.PUBLISHED, 0),
        "pending": by.get(ProductStatus.PENDING, 0) + by.get(ProductStatus.APPROVED, 0),
        "draft": by.get(ProductStatus.DRAFT, 0),
        "rejected": by.get(ProductStatus.REJECTED, 0),
        "archived": by.get(ProductStatus.ARCHIVED, 0),
    }


def stock(store) -> dict:
    records = InventoryRecord.objects.filter(location__owner=store, variant__product__seller=store)
    live = records.exclude(variant__product__status=ProductStatus.ARCHIVED)
    return {
        "on_hand": _n(live, "on_hand"),
        "reserved": _n(live, "reserved"),
        "damaged": _n(live, "damaged"),
        "low": live.filter(on_hand__lte=F("reserved") + F("reorder_threshold")).count(),
        "out": live.filter(on_hand__lte=F("reserved")).count(),
    }


def online(store, since=None) -> dict:
    subs = SellerOrder.objects.filter(seller=store)
    lines = OrderLine.objects.filter(suborder__seller=store, suborder__status__in=SOLD)
    if since:
        subs = subs.filter(order__paid_at__gte=since)
        lines = lines.filter(suborder__order__paid_at__gte=since)
    paid = subs.filter(status__in=PAID)
    return {
        "orders": paid.count(),
        "awaiting_action": SellerOrder.objects.filter(seller=store, status__in=TO_ACT).count(),
        "in_transit": subs.filter(status=SO.DISPATCHED).count(),
        "completed": subs.filter(status=SO.DELIVERED).count(),
        "cancelled": subs.filter(status=SO.CANCELLED).exclude(order__paid_at__isnull=True).count(),
        "returned": subs.filter(status__in=[SO.RETURNED, SO.DELIVERY_FAILED]).count(),
        "units": _n(lines, "quantity"),
        "supplier_earnings": _sum(lines, "seller_payable"),
    }


def in_store(store, since=None) -> dict:
    sales = Sale.objects.filter(store=store)
    if since:
        sales = sales.filter(created_at__gte=since)
    done = sales.filter(status=Sale.Status.COMPLETED)
    return {
        "sales": done.count(),
        "units": _n(done, "units"),
        "turnover": _sum(done, "total"),
        "reversed": sales.filter(status=Sale.Status.REVERSED).count(),
    }


def refunds(store) -> dict:
    rows = Refund.objects.filter(suborder__seller=store)
    recoveries = Settlement.objects.filter(seller=store, kind=Settlement.Kind.RECOVERY)
    return {"count": rows.count(), "customer_refunds": _sum(rows, "amount"), "recovered_from_you": -_sum(recoveries, "amount")}


def overview(access) -> dict:
    """Only the sections the person's role allows: money is the owner's; managers see stock and orders."""
    store = access.store
    out: dict = {"store": access.store_name, "role": access.role}
    if access.can(C.PRODUCTS_MANAGE) or access.can(C.INVENTORY_VIEW):
        out["products"] = products(store)
        out["stock"] = stock(store)
    if access.can(C.ORDERS_FULFIL):
        o = online(store)
        if not access.can(C.FINANCE_VIEW):
            o.pop("supplier_earnings")
        out["online"] = o
    if access.can(C.POS_REPORTS):
        out["in_store"] = in_store(store)
    if access.can(C.FINANCE_VIEW):
        b = settlements.balances(store)
        out["money"] = {**b, "available": max(b["available"], ZERO), "owed_to_veyra": -min(b["available"], ZERO), "refunds": refunds(store)}
        rating = seller_rating(store)
        out["rating"] = {"average": rating.get("average"), "count": rating.get("count", 0)}
    return out


def analytics(store, period: str) -> dict:
    days = PERIODS.get(period, 30)
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    since = timezone.make_aware(timezone.datetime.combine(start, timezone.datetime.min.time()))

    lines = OrderLine.objects.filter(suborder__seller=store, suborder__status__in=SOLD, suborder__order__paid_at__gte=since)
    sale_lines = SaleLine.objects.filter(sale__store=store, sale__status=Sale.Status.COMPLETED, sale__created_at__gte=since)

    on_day = {r["d"]: r for r in lines.annotate(d=TruncDate("suborder__order__paid_at")).values("d")
              .annotate(units=Sum("quantity"), amount=Sum("seller_payable"))}
    pos_day = {r["d"]: r for r in sale_lines.annotate(d=TruncDate("sale__created_at")).values("d")
               .annotate(units=Sum("quantity"), amount=Sum("line_total"))}
    series = []
    for i in range(days):
        d = start + timedelta(days=i)
        o, p = on_day.get(d, {}), pos_day.get(d, {})
        series.append({"date": d, "online_units": o.get("units") or 0, "online_earnings": o.get("amount") or ZERO,
                       "pos_units": p.get("units") or 0, "pos_turnover": p.get("amount") or ZERO})

    top: dict[int, dict] = {}
    for r in lines.values("product_id", "product_name").annotate(units=Sum("quantity"), amount=Sum("seller_payable")):
        top.setdefault(r["product_id"], {"id": r["product_id"], "name": r["product_name"], "online_units": 0,
                                         "online_earnings": ZERO, "pos_units": 0, "pos_turnover": ZERO})
        top[r["product_id"]].update(online_units=r["units"], online_earnings=r["amount"])
    for r in sale_lines.values("product_id", "product_name").annotate(units=Sum("quantity"), amount=Sum("line_total")):
        top.setdefault(r["product_id"], {"id": r["product_id"], "name": r["product_name"], "online_units": 0,
                                         "online_earnings": ZERO, "pos_units": 0, "pos_turnover": ZERO})
        top[r["product_id"]].update(pos_units=r["units"], pos_turnover=r["amount"])
    ranked = sorted(top.values(), key=lambda r: (r["online_units"] + r["pos_units"], r["online_earnings"]), reverse=True)[:10]

    cost = {p.pk: p.cost_price for p in Product.objects.filter(seller=store, pk__in=[r["id"] for r in ranked if r["id"]])}
    for r in ranked:
        c = cost.get(r["id"])
        r["cost_of_units"] = (c * (r["online_units"] + r["pos_units"])) if c is not None else None

    return {"period": period if period in PERIODS else "30d", "start": start, "end": today,
            "online": online(store, since), "in_store": in_store(store, since), "series": series, "top_products": ranked}


def earnings(store) -> dict:
    lines = OrderLine.objects.filter(suborder__seller=store, suborder__status__in=SOLD)
    b = settlements.balances(store)
    pos = in_store(store)
    return {
        "online_units": _n(lines, "quantity"),
        "pos_units": pos["units"],
        "online_supplier_earnings": _sum(lines, "seller_payable"),
        "pos_turnover": pos["turnover"],
        # A refund after a payout leaves a recovery that can make "available" negative: shown apart, never netted silently.
        "awaiting_settlement": b["pending"] + max(b["available"], ZERO) + b["in_payout"],
        "available": max(b["available"], ZERO),
        "owed_to_veyra": -min(b["available"], ZERO),
        "in_payout": b["in_payout"],
        "paid": b["paid"],
        "refunds": refunds(store),
    }


def reviews(store, status: str | None = None):
    qs = Review.objects.filter(seller=store, status=ReviewStatus.PUBLISHED).select_related("product").order_by("-published_at")
    if status and status.isdigit():
        qs = qs.filter(rating=int(status))
    return qs


def product_figures(store, ids) -> dict[int, dict]:
    """Units sold per product, online and in store, for the products list."""
    out = {i: {"online_units": 0, "pos_units": 0} for i in ids}
    for r in (OrderLine.objects.filter(suborder__seller=store, suborder__status__in=SOLD, product_id__in=ids)
              .values("product_id").annotate(n=Sum("quantity"))):
        out[r["product_id"]]["online_units"] = r["n"]
    for r in (SaleLine.objects.filter(sale__store=store, sale__status=Sale.Status.COMPLETED, product_id__in=ids)
              .values("product_id").annotate(n=Sum("quantity"))):
        out[r["product_id"]]["pos_units"] = r["n"]
    return out


def stock_for(store, ids) -> dict[int, dict]:
    out = {i: {"on_hand": 0, "available": 0, "low": False} for i in ids}
    for r in InventoryRecord.objects.filter(location__owner=store, variant__product_id__in=ids).values(
            "variant__product_id", "on_hand", "reserved", "reorder_threshold"):
        row = out[r["variant__product_id"]]
        row["on_hand"] += r["on_hand"]
        row["available"] += r["on_hand"] - r["reserved"]
        row["low"] = row["low"] or (r["on_hand"] - r["reserved"] <= r["reorder_threshold"])
    return out


def recent_orders(store, limit=5):
    return (SellerOrder.objects.filter(seller=store, status__in=PAID).select_related("order")
            .order_by("-order__paid_at")[:limit])


