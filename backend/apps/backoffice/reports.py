"""
Reports (Part 13): tables built from the database for a date range and filters, shown in the dashboard and exported as
CSV, Excel or PDF. Each report says which columns are money, so staff without finance access get the report without them.
"""

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Callable

from django.db.models import Count, Max, Q, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.roles import AccountType
from apps.accounts.roles import Capability as C
from apps.catalogue.models import Category, ProductViewDay
from apps.imaging import services as imaging
from apps.inventory.models import InventoryRecord
from apps.ledger.models import Account, LedgerTransaction
from apps.orders.models import Order, OrderLine
from apps.promotions.models import Campaign, Coupon
from apps.settlements.models import Payout
from apps.wishlist.models import WishlistItem

from . import analytics as an
from . import figures

ZERO = Decimal("0")


@dataclass
class Col:
    key: str
    label: str
    kind: str = "text"  # text, int, money, date, datetime, percent, decimal

    @property
    def money(self) -> bool:
        return self.kind == "money"


@dataclass
class Report:
    key: str
    title: str
    description: str
    columns: list[Col]
    rows: Callable
    needs: tuple = (C.REPORTS_VIEW,)
    filters: tuple = ("seller", "category", "product")
    totals: bool = True
    extra: dict = field(default_factory=dict)


def _per_seller_names(ids):
    names = figures.store_names(ids)
    return lambda s: names.get(s, "VEYRA") if s else "VEYRA"


# ------------------------------------------------------------------ rows

def sales_rows(rng, f):
    for r in an.channel_series(rng, f):
        yield {"period": r["date"], "online_orders": r["online_orders"], "online_units": r["online_units"], "online_sales": r["online_sales"],
               "pos_transactions": r["pos_transactions"], "pos_units": r["pos_units"], "pos_sales": r["pos_sales"],
               "total_volume": (r["online_sales"] or 0) + (r["pos_sales"] or 0)}


def revenue_rows(rng, f):
    entries = an.ledger_entries(f)
    fees = an.per_bucket(entries.filter(account=Account.PAYMENT_FEES), "transaction__created_at", rng, d=Sum("debit"), c=Sum("credit"))
    disc = an.per_bucket(entries.filter(account=Account.DISCOUNTS), "transaction__created_at", rng, d=Sum("debit"), c=Sum("credit"))
    refunds = an.Refund.objects.all()
    if f.seller:
        refunds = refunds.filter(suborder__seller_id=f.seller)
    ref = an.per_bucket(refunds, "created_at", rng, t=Sum("amount"))
    for r in an.revenue_series(rng, f):
        b = r["date"]
        net = lambda d: (d.get(b, {}).get("d") or ZERO) - (d.get(b, {}).get("c") or ZERO)
        yield {"period": b, "online_sales": r["online_sales"], "markup_revenue": r["markup_revenue"], "discounts": net(disc),
               "payment_fees": net(fees), "seller_earnings": r["seller_earnings"], "refunds": ref.get(b, {}).get("t") or ZERO}


def commission_rows(rng, f):
    lines = an.paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    rows = lines.values("suborder__seller_id").annotate(units=Sum("quantity"), sales=Sum("line_total"), payable=Sum("seller_payable"),
                                                         markup=Sum("markup_total"), discounts=Sum("veyra_funded")).order_by("-markup")
    name = _per_seller_names(r["suborder__seller_id"] for r in rows)
    for r in rows:
        yield {"seller": name(r["suborder__seller_id"]), "units": r["units"], "online_sales": r["sales"], "seller_payable": r["payable"],
               "markup": r["markup"], "promo_discounts": r["discounts"] or ZERO,
               "margin": round(float(r["markup"] / r["sales"] * 100), 1) if r["sales"] else None}


def seller_earnings_rows(rng, f):
    entries = an.ledger_entries(f).filter(account=an.Account.SELLER_PAYABLE)

    def by_seller(qs, field_name):
        return {r["seller_id"]: r["t"] for r in qs.values("seller_id").annotate(t=Sum(field_name))}
    earned = by_seller(entries.filter(rng.within("transaction__created_at"), transaction__kind=LedgerTransaction.Kind.PAYMENT_RECEIVED), "credit")
    paid = by_seller(entries.filter(rng.within("transaction__created_at"), transaction__kind=LedgerTransaction.Kind.SELLER_PAYOUT), "debit")
    reversed_ = by_seller(entries.filter(rng.within("transaction__created_at"), transaction__kind__in=[LedgerTransaction.Kind.REVERSAL, LedgerTransaction.Kind.REFUND]), "debit")
    balance = {r["seller_id"]: (r["c"] or ZERO) - (r["d"] or ZERO) for r in entries.values("seller_id").annotate(c=Sum("credit"), d=Sum("debit"))}
    pos = {r["sale__store_id"]: r["t"] for r in f.pos_lines().filter(rng.within("sale__created_at")).values("sale__store_id").annotate(t=Sum("line_total"))}
    ids = {s for s in (set(earned) | set(paid) | set(reversed_) | set(pos) | {k for k, v in balance.items() if v}) if s}
    name = _per_seller_names(ids)
    for s in sorted(ids, key=name):
        yield {"seller": name(s), "earned_online": earned.get(s) or ZERO, "reversed": reversed_.get(s) or ZERO, "paid": paid.get(s) or ZERO,
               "owed_now": balance.get(s) or ZERO, "pos_sales": pos.get(s) or ZERO}


def payout_rows(rng, f):
    qs = Payout.objects.filter(rng.within("created_at")).select_related("seller")
    if f.seller:
        qs = qs.filter(seller_id=f.seller)
    name = _per_seller_names(qs.values_list("seller_id", flat=True))
    for p in qs.order_by("-created_at"):
        yield {"number": p.number, "seller": name(p.seller_id), "status": p.get_status_display(), "amount": p.amount,
               "amount_paid": p.amount_paid, "method": p.get_method_display() if p.method else "", "reference": p.reference,
               "created": p.created_at, "paid_on": p.paid_on}


def product_rows(rng, f):
    lines = an.paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    online = {r["product_id"]: r for r in lines.values("product_id").annotate(u=Sum("quantity"), s=Sum("line_total"))}
    pos = {r["product_id"]: r for r in f.pos_lines().filter(rng.within("sale__created_at")).values("product_id").annotate(u=Sum("quantity"), s=Sum("line_total"))}
    views = dict(ProductViewDay.objects.filter(date__gte=rng.start, date__lte=rng.end).values_list("product_id").annotate(v=Sum("views")))
    wishes = dict(WishlistItem.objects.values_list("product_id").annotate(n=Count("id")))
    stock = {r["variant__product_id"]: (r["h"] or 0) - (r["r"] or 0) for r in InventoryRecord.objects.values("variant__product_id").annotate(h=Sum("on_hand"), r=Sum("reserved"))}
    products = f.products().filter(Q(id__in=set(online) | set(pos)) | Q(status="published")).select_related("category")
    name = _per_seller_names(products.values_list("seller_id", flat=True))
    rows = []
    for p in products:
        o, t = online.get(p.pk, {}), pos.get(p.pk, {})
        rows.append({"product": p.name, "style": p.style_code, "seller": name(p.seller_id), "category": p.category.name,
                     "status": p.get_status_display(), "views": views.get(p.pk, 0), "wishlisted": wishes.get(p.pk, 0),
                     "online_units": o.get("u") or 0, "online_sales": o.get("s") or ZERO, "pos_units": t.get("u") or 0,
                     "pos_sales": t.get("s") or ZERO, "available": stock.get(p.pk, 0)})
    return sorted(rows, key=lambda r: (-(r["online_units"] + r["pos_units"]), r["product"]))


def category_rows(rng, f):
    lines = an.paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    online = {r["product__category_id"]: r for r in lines.values("product__category_id").annotate(u=Sum("quantity"), s=Sum("line_total"))}
    pos = {r["product__category_id"]: r for r in f.pos_lines().filter(rng.within("sale__created_at")).values("product__category_id").annotate(u=Sum("quantity"), s=Sum("line_total"))}
    live = dict(f.products().filter(status="published").values_list("category_id").annotate(n=Count("id")))
    cats = Category.objects.filter(id__in=set(online) | set(pos) | set(live)).select_related("parent")
    rows = [{"category": f"{c.parent.name} › {c.name}" if c.parent_id else c.name, "department": c.get_group_display(),
             "live_products": live.get(c.pk, 0), "online_units": online.get(c.pk, {}).get("u") or 0,
             "online_sales": online.get(c.pk, {}).get("s") or ZERO, "pos_units": pos.get(c.pk, {}).get("u") or 0,
             "pos_sales": pos.get(c.pk, {}).get("s") or ZERO} for c in cats]
    return sorted(rows, key=lambda r: (-(r["online_units"] + r["pos_units"]), r["category"]))


def customer_rows(rng, f):
    paid = Order.objects.filter(paid_at__isnull=False)
    in_range = {r["user_id"]: r for r in f.orders(paid.filter(rng.within("paid_at"))).values("user_id").annotate(n=Count("id", distinct=True), s=Sum("subtotal"))}
    ever = {r["user_id"]: r for r in paid.filter(user_id__in=in_range).values("user_id").annotate(n=Count("id"), last=Max("paid_at"))}
    joined = User.objects.filter(account_type=AccountType.CUSTOMER).filter(Q(id__in=in_range) | rng.within("date_joined"))
    for u in joined.order_by("-date_joined"):
        r, e = in_range.get(u.pk, {}), ever.get(u.pk, {})
        yield {"name": u.full_name or "–", "email": u.email, "joined": u.date_joined, "orders": r.get("n") or 0, "spent": r.get("s") or ZERO,
               "orders_ever": e.get("n") or 0, "last_order": e.get("last"), "returning": "Yes" if (e.get("n") or 0) > (r.get("n") or 0) else "No",
               "status": "Restricted" if not u.is_active else "Active"}


def inventory_rows(rng, f):
    sold_online = dict(an.paid_lines(f).filter(rng.within("suborder__order__paid_at")).values_list("variant_id").annotate(u=Sum("quantity")))
    sold_pos = dict(f.pos_lines().filter(rng.within("sale__created_at")).values_list("variant_id").annotate(u=Sum("quantity")))
    recs = (InventoryRecord.objects.filter(variant__product__in=f.products()).select_related("variant__product", "variant__colour", "location")
            .order_by("variant__product__name", "variant__sku", "location__name"))
    name = _per_seller_names(recs.values_list("variant__product__seller_id", flat=True))
    for r in recs:
        v = r.variant
        yield {"product": v.product.name, "sku": v.sku, "colour": v.colour.name, "size": v.size, "seller": name(v.product.seller_id), "location": r.location.name, "on_hand": r.on_hand,
               "reserved": r.reserved, "available": r.available, "damaged": r.damaged, "low_stock": "Yes" if r.is_low else "No",
               "sold_online": sold_online.get(v.pk, 0), "sold_pos": sold_pos.get(v.pk, 0)}


def order_rows(rng, f):
    qs = f.orders(Order.objects.filter(rng.within("created_at"))).prefetch_related("payments", "suborders").order_by("-created_at")
    for o in qs:
        pays = sorted(o.payments.all(), key=lambda p: p.created_at)
        subs = list(o.suborders.all())
        yield {"number": o.number, "placed": o.created_at, "customer": o.full_name, "status": o.get_status_display(),
               "payment": pays[-1].get_status_display() if pays else "None", "method": o.payment_method.replace("_", " "),
               "shipments": len(subs), "delivered": sum(s.status == an.SO.DELIVERED for s in subs), "city": o.city,
               "subtotal": o.subtotal, "discount": o.discount_total, "delivery": o.delivery_total, "total": o.total, "paid": o.paid_at}


def promotion_rows(rng, f):
    lines = an.paid_lines(f).filter(rng.within("suborder__order__paid_at"))
    camp = {r["campaign_item__campaign_id"]: r for r in lines.filter(campaign_item__isnull=False).values("campaign_item__campaign_id")
            .annotate(u=Sum("quantity"), s=Sum("line_total"), d=Sum("discount_total"), v=Sum("veyra_funded"), sf=Sum("seller_funded"))}
    for c in Campaign.objects.filter(Q(id__in=camp) | Q(starts_at__lt=rng.end_dt, ends_at__gte=rng.start_dt)).annotate(n_items=Count("items")).order_by("-starts_at"):
        r = camp.get(c.pk, {})
        yield {"promotion": c.name, "kind": c.get_kind_display(), "status": c.get_status_display(), "starts": c.starts_at, "ends": c.ends_at,
               "products": c.n_items, "units": r.get("u") or 0, "sales": r.get("s") or ZERO, "discount": r.get("d") or ZERO,
               "veyra_funded": r.get("v") or ZERO, "seller_funded": r.get("sf") or ZERO}
    deals = lines.filter(offer_kind="deal").aggregate(u=Sum("quantity"), s=Sum("line_total"), d=Sum("discount_total"), v=Sum("veyra_funded"), sf=Sum("seller_funded"))
    if deals["u"]:
        yield {"promotion": "$2 Edit", "kind": "$2 Edit", "status": "Running", "starts": None, "ends": None, "products": None,
               "units": deals["u"], "sales": deals["s"] or ZERO, "discount": deals["d"] or ZERO, "veyra_funded": deals["v"] or ZERO, "seller_funded": deals["sf"] or ZERO}
    orders = f.orders(Order.objects.filter(rng.within("paid_at"), coupon__isnull=False))
    for r in orders.values("coupon_id", "coupon__code", "coupon__kind").annotate(n=Count("id", distinct=True), s=Sum("subtotal"), d=Sum("discount_total")).order_by("-n"):
        yield {"promotion": f"Coupon {r['coupon__code']}", "kind": dict(an_coupon_kinds()).get(r["coupon__kind"], "Coupon"), "status": "",
               "starts": None, "ends": None, "products": None, "units": r["n"], "sales": r["s"] or ZERO, "discount": r["d"] or ZERO,
               "veyra_funded": r["d"] or ZERO, "seller_funded": ZERO}


def an_coupon_kinds():
    from apps.promotions.models import CouponKind

    return [(k, f"Coupon ({label.lower()})") for k, label in CouponKind.choices]


def imaging_rows(rng, f):
    first, last = rng.start.isoformat()[:7], rng.end.isoformat()[:7]
    for r in imaging.usage():
        if first <= r["month"] <= last:
            total = r["processed"] + r["failed"]
            yield {"month": r["month"], "provider": r["provider"], "processed": r["processed"], "failed": r["failed"],
                   "failure_rate": round(r["failed"] / total * 100, 1) if total else None, "average_ms": r["average_ms"]}


PERIOD = Col("period", "Period", "date")
REPORTS: dict[str, Report] = {r.key: r for r in [
    Report("sales", "Sales", "Online orders and in-store (POS) sales per period. Online sales are paid to VEYRA; POS sales are paid to the seller at the till.",
           [PERIOD, Col("online_orders", "Online orders", "int"), Col("online_units", "Online units", "int"), Col("online_sales", "Online sales", "money"),
            Col("pos_transactions", "POS sales", "int"), Col("pos_units", "POS units", "int"), Col("pos_sales", "POS takings", "money"),
            Col("total_volume", "Total marketplace volume", "money")], sales_rows, filters=("seller", "category", "product", "order_status", "payment_status")),
    Report("revenue", "Revenue", "VEYRA's revenue per period, from the ledger: markup earned (net of reversals), discounts VEYRA paid for, payment fees, what sellers earned and refunds approved.",
           [PERIOD, Col("online_sales", "Online sales", "money"), Col("markup_revenue", "VEYRA markup revenue", "money"), Col("discounts", "Discounts paid by VEYRA", "money"),
            Col("payment_fees", "Payment fees", "money"), Col("seller_earnings", "Seller earnings", "money"), Col("refunds", "Refunds approved", "money")],
           revenue_rows, needs=(C.REPORTS_VIEW, C.FINANCE_VIEW), filters=("seller",)),
    Report("commission", "Commission", "VEYRA's markup on each seller's online sales, before coupon discounts.",
           [Col("seller", "Seller"), Col("units", "Units", "int"), Col("online_sales", "Online sales", "money"), Col("seller_payable", "Supplier price", "money"),
            Col("markup", "VEYRA markup", "money"), Col("promo_discounts", "Promotions paid by VEYRA", "money"), Col("margin", "Markup share", "percent")],
           commission_rows, needs=(C.REPORTS_VIEW, C.FINANCE_VIEW)),
    Report("seller-earnings", "Seller earnings", "What each seller earned online, what was reversed and paid in the range, and what VEYRA owes them now. POS takings are collected by the seller and shown apart.",
           [Col("seller", "Seller"), Col("earned_online", "Earned online", "money"), Col("reversed", "Reversed or refunded", "money"), Col("paid", "Paid out", "money"),
            Col("owed_now", "Owed by VEYRA now", "money"), Col("pos_sales", "POS takings (collected by seller)", "money")],
           seller_earnings_rows, needs=(C.REPORTS_VIEW, C.FINANCE_VIEW), filters=("seller",)),
    Report("payouts", "Payouts", "Payouts created in the range, with the transfer details recorded by finance.",
           [Col("number", "Payout"), Col("seller", "Seller"), Col("status", "Status"), Col("amount", "Amount", "money"), Col("amount_paid", "Amount paid", "money"),
            Col("method", "Method"), Col("reference", "Reference"), Col("created", "Created", "datetime"), Col("paid_on", "Paid on", "date")],
           payout_rows, needs=(C.REPORTS_VIEW, C.FINANCE_VIEW), filters=("seller",)),
    Report("products", "Product performance", "Each live product, and any product sold in the range: views, wishlists, units and sales online and in store, and stock available now.",
           [Col("product", "Product"), Col("style", "Style"), Col("seller", "Seller"), Col("category", "Category"), Col("status", "Status"),
            Col("views", "Views", "int"), Col("wishlisted", "Wishlisted", "int"), Col("online_units", "Online units", "int"), Col("online_sales", "Online sales", "money"),
            Col("pos_units", "POS units", "int"), Col("pos_sales", "POS takings", "money"), Col("available", "Available now", "int")], product_rows),
    Report("categories", "Categories", "Units and sales per category, online and in store.",
           [Col("category", "Category"), Col("department", "Department"), Col("live_products", "Live products", "int"), Col("online_units", "Online units", "int"), Col("online_sales", "Online sales", "money"),
            Col("pos_units", "POS units", "int"), Col("pos_sales", "POS takings", "money")], category_rows, filters=("seller", "category")),
    Report("customers", "Customers", "Customers who joined or bought in the range, with what they spent then and how many orders they have placed in all.",
           [Col("name", "Name"), Col("email", "Email"), Col("joined", "Joined", "date"), Col("orders", "Orders in range", "int"), Col("spent", "Spent in range", "money"),
            Col("orders_ever", "Orders ever", "int"), Col("last_order", "Last order", "date"), Col("returning", "Returning"), Col("status", "Account")],
           customer_rows, needs=(C.REPORTS_VIEW, C.CUSTOMERS_VIEW), filters=("seller", "category", "product")),
    Report("inventory", "Inventory", "Stock now for each variant and location, and units sold in the range online and in store.",
           [Col("product", "Product"), Col("sku", "SKU"), Col("colour", "Colour"), Col("size", "Size"), Col("seller", "Seller"), Col("location", "Location"),
            Col("on_hand", "On hand", "int"), Col("reserved", "Reserved", "int"), Col("available", "Available", "int"), Col("damaged", "Damaged", "int"), Col("low_stock", "Low stock"),
            Col("sold_online", "Sold online", "int"), Col("sold_pos", "Sold in store", "int")], inventory_rows, totals=False),
    Report("orders", "Orders", "Online orders placed in the range.",
           [Col("number", "Order"), Col("placed", "Placed", "datetime"), Col("customer", "Customer"), Col("status", "Status"), Col("payment", "Payment"),
            Col("method", "Method"), Col("shipments", "Shipments", "int"), Col("delivered", "Delivered", "int"), Col("city", "City"),
            Col("subtotal", "Subtotal", "money"), Col("discount", "Discount", "money"), Col("delivery", "Delivery", "money"), Col("total", "Total", "money"),
            Col("paid", "Paid", "datetime")], order_rows, filters=("seller", "category", "product", "order_status", "payment_status")),
    Report("promotions", "Promotions", "Campaigns running in the range, the $2 Edit and coupons, with what sold and who paid for the discounts.",
           [Col("promotion", "Promotion"), Col("kind", "Kind"), Col("status", "Status"), Col("starts", "Starts", "date"), Col("ends", "Ends", "date"),
            Col("products", "Products", "int"), Col("units", "Units or orders", "int"), Col("sales", "Sales", "money"), Col("discount", "Discount given", "money"),
            Col("veyra_funded", "Paid by VEYRA", "money"), Col("seller_funded", "Paid by sellers", "money")], promotion_rows, filters=("seller", "category", "product"), totals=False),
    Report("imaging", "Image processing", "Photographs processed per month and provider, failures and average time.",
           [Col("month", "Month"), Col("provider", "Provider"), Col("processed", "Processed", "int"), Col("failed", "Failed", "int"),
            Col("failure_rate", "Failure rate", "percent"), Col("average_ms", "Average time (ms)", "int")], imaging_rows, filters=()),
]}


def allowed(report: Report, user) -> bool:
    return all(user.has_capability(c) for c in report.needs)


def columns_for(report: Report, user) -> list[Col]:
    finance = user.has_capability(C.FINANCE_VIEW)
    return [c for c in report.columns if finance or not c.money]


def build(report: Report, user, rng, f, limit: int | None = None) -> dict:
    cols = columns_for(report, user)
    rows = []
    for i, r in enumerate(report.rows(rng, f)):
        rows.append({c.key: r.get(c.key) for c in cols})
    totals = None
    if report.totals and rows:
        totals = {c.key: sum((r[c.key] or 0) for r in rows) for c in cols if c.kind in ("int", "money")}
    return {"key": report.key, "title": report.title, "description": report.description, "range": rng.describe(),
            "columns": [{"key": c.key, "label": c.label, "kind": c.kind} for c in cols], "count": len(rows),
            "rows": rows[:limit] if limit else rows, "totals": totals}


# ------------------------------------------------------------------ files

def _cell(value, kind):
    if value is None:
        return ""
    if kind == "money":
        return Decimal(value).quantize(Decimal("0.01"))
    if isinstance(value, datetime):
        local = timezone.localtime(value).replace(tzinfo=None) if timezone.is_aware(value) else value
        return local.date() if kind == "date" else local
    return value


def _text(value, kind) -> str:
    v = _cell(value, kind)
    if v == "":
        return ""
    if kind == "money":
        return f"{v:,.2f}"
    if kind == "percent":
        return f"{v}%"
    if kind == "datetime" and isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def _safe(text: str) -> str:
    """Spreadsheet programs run a cell starting with = + - @ as a formula; quote such text so an export can't carry one."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def title_line(data) -> str:
    r = data["range"]
    return f"VEYRA · {data['title']} · {r['start']} to {r['end']}"


def to_csv(data) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([c["label"] for c in data["columns"]])
    for row in data["rows"]:
        w.writerow([_safe(str(_cell(row[c["key"]], c["kind"]))) if c["kind"] in ("text",) else _cell(row[c["key"]], c["kind"]) for c in data["columns"]])
    if data["totals"]:
        w.writerow(["Total" if i == 0 else (data["totals"].get(c["key"], "") if c["key"] in data["totals"] else "") for i, c in enumerate(data["columns"])])
    return ("﻿" + out.getvalue()).encode("utf-8")  # the mark makes Excel read it as UTF-8


def to_xlsx(data) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = data["title"][:31]
    ws.append([title_line(data)])
    ws["A1"].font = Font(bold=True, size=12)
    ws.append([data["description"]])
    ws.append([])
    ws.append([c["label"] for c in data["columns"]])
    head = 4
    for cell in ws[head]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="F8F7F4")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    formats = {"money": "#,##0.00", "int": "#,##0", "date": "yyyy-mm-dd", "datetime": "yyyy-mm-dd hh:mm", "percent": '0.0"%"', "decimal": "0.00"}
    for row in data["rows"]:
        ws.append([_safe(v) if isinstance(v, str) else v for v in (_cell(row[c["key"]], c["kind"]) for c in data["columns"])])
    if data["totals"]:
        ws.append(["Total" if i == 0 else data["totals"].get(c["key"]) for i, c in enumerate(data["columns"])])
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
    for i, c in enumerate(data["columns"], start=1):
        letter = get_column_letter(i)
        if c["kind"] in formats:
            for cell in ws[letter][head:]:
                cell.number_format = formats[c["kind"]]
        width = max([len(c["label"])] + [len(_text(r[c["key"]], c["kind"])) for r in data["rows"][:500]])
        ws.column_dimensions[letter].width = min(max(10, width + 2), 48)
    ws.freeze_panes = ws.cell(row=head + 1, column=1)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf(data) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    out = io.BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"VEYRA {data['title']}", author="VEYRA")
    small = ParagraphStyle("cell", fontName="Helvetica", fontSize=7, leading=8.5)
    bold = ParagraphStyle("head", parent=small, fontName="Helvetica-Bold")
    right = ParagraphStyle("num", parent=small, alignment=2)
    right_bold = ParagraphStyle("numhead", parent=bold, alignment=2)
    numeric = [c["kind"] in ("int", "money", "percent", "decimal") for c in data["columns"]]
    esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    rows = [[Paragraph(esc(c["label"]), right_bold if numeric[i] else bold) for i, c in enumerate(data["columns"])]]
    for r in data["rows"]:
        rows.append([Paragraph(esc(_text(r[c["key"]], c["kind"])), right if numeric[i] else small) for i, c in enumerate(data["columns"])])
    if data["totals"]:
        rows.append([Paragraph("Total" if i == 0 else esc(_text(data["totals"].get(c["key"]), c["kind"])) if c["key"] in data["totals"] else "",
                               right_bold if numeric[i] else bold) for i, c in enumerate(data["columns"])])
    if len(rows) == 1:
        rows.append([Paragraph("Nothing in this range.", small)] + [""] * (len(data["columns"]) - 1))
    width = page[0] - 24 * mm
    table = LongTable(rows, colWidths=[width / len(data["columns"])] * len(data["columns"]), repeatRows=1)
    style = [("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#111111")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F7F4")]),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if data["totals"]:
        style.append(("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.HexColor("#111111")))
    table.setStyle(TableStyle(style))
    stamp = timezone.localtime().strftime("%Y-%m-%d %H:%M")

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#5E5B57"))
        canvas.drawString(12 * mm, 7 * mm, f"Made {stamp} from VEYRA's records.")
        canvas.drawRightString(page[0] - 12 * mm, 7 * mm, f"Page {d.page}")
        canvas.restoreState()

    story = [Paragraph(esc(title_line(data)), ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=13, leading=16)),
             Paragraph(esc(data["description"]), ParagraphStyle("d", fontName="Helvetica", fontSize=8, leading=10, textColor=colors.HexColor("#5E5B57"))),
             Spacer(1, 5 * mm), table]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


FORMATS = {"csv": (to_csv, "text/csv; charset=utf-8"),
           "xlsx": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
           "pdf": (to_pdf, "application/pdf")}
