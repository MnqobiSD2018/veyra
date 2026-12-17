"""
Figures for VEYRA's own admin dashboard (Parts 4, 11 and 31). Every number is counted from the database when asked for;
nothing is stored or estimated. Physical (POS) turnover belongs to sellers and is always kept apart from online payments
and from VEYRA's own revenue.
"""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.roles import AccountType
from apps.accounts.roles import Capability as C
from apps.catalogue.models import Product, ProductStatus
from apps.dollar_deals.models import Deal, DealStatus
from apps.imaging.models import PhotoStatus, ProductPhoto
from apps.inventory.models import InventoryMovement, InventoryRecord, MovementType
from apps.ledger import services as ledger
from apps.ledger.models import Account
from apps.orders import services as orders
from apps.orders.models import Order, OrderLine, OrderStatus, SellerOrder, ShipmentIssue
from apps.payments.models import Payment, Refund
from apps.pos.models import Sale, SaleLine
from apps.pricing.models import PriceRequest
from apps.reviews.models import Review, ReviewStatus
from apps.sellers.models import SellerProfile, SellerStatus
from apps.settlements.models import Payout, PayoutAccount, Settlement, SettlementStatus
from apps.support.models import Ticket, TicketKind, TicketStatus

ZERO = Decimal("0")
SO = SellerOrder.Status
OPEN_SHIPMENT = [SO.AWAITING_STOCK, SO.AWAITING_ACCEPTANCE, SO.PROCESSING, SO.READY, SO.DISPATCHED, SO.DELIVERY_FAILED]
BEFORE_DISPATCH = [SO.AWAITING_STOCK, SO.AWAITING_ACCEPTANCE, SO.PROCESSING, SO.READY]
PERIODS = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}


def _sum(qs, field) -> Decimal:
    return qs.aggregate(t=Sum(field))["t"] or ZERO


def since(period: str):
    days = PERIODS.get(period, 30)
    start = timezone.localdate() - timedelta(days=days - 1)
    return start, timezone.make_aware(timezone.datetime.combine(start, timezone.datetime.min.time()))


def store_names(ids) -> dict:
    return dict(SellerProfile.objects.filter(user_id__in=set(ids)).values_list("user_id", "store_name"))


# ------------------------------------------------------------------ overview

def order_counts() -> dict:
    paid = Order.objects.filter(status=OrderStatus.PAID)
    in_progress = paid.filter(suborders__status__in=OPEN_SHIPMENT).distinct()
    return {
        "total": Order.objects.count(),
        "awaiting_payment": Order.objects.filter(status=OrderStatus.AWAITING_PAYMENT).count(),
        "in_progress": in_progress.count(),
        "needs_attention": Order.objects.filter(status=OrderStatus.NEEDS_ATTENTION).count(),
        "completed": paid.exclude(pk__in=in_progress.values("pk")).filter(suborders__status=SO.DELIVERED).distinct().count(),
        "cancelled": Order.objects.filter(status__in=[OrderStatus.CANCELLED, OrderStatus.EXPIRED]).count(),
        "refunded": Order.objects.filter(status=OrderStatus.REFUNDED).count(),
    }


def overview(user) -> dict:
    can = user.has_capability
    sellers = SellerProfile.objects.values("status").annotate(n=Count("id"))
    by_status = {r["status"]: r["n"] for r in sellers}
    products = dict(Product.objects.values_list("status").annotate(n=Count("id")))
    o = order_counts()
    out: dict = {
        "people": {
            "customers": User.objects.filter(account_type=AccountType.CUSTOMER).count(),
            "sellers": by_status.get(SellerStatus.APPROVED, 0) + by_status.get(SellerStatus.SUSPENDED, 0),
            "active_sellers": by_status.get(SellerStatus.APPROVED, 0),
            "pending_applications": by_status.get(SellerStatus.PENDING, 0),
        },
        "products": {
            "total": sum(n for s, n in products.items() if s != ProductStatus.ARCHIVED),
            "live": products.get(ProductStatus.PUBLISHED, 0),
            "pending": products.get(ProductStatus.PENDING, 0),
        },
        "orders": {**o, "pending": o["awaiting_payment"] + o["in_progress"] + o["needs_attention"]},
        "support": {
            "open_tickets": Ticket.objects.filter(status=TicketStatus.OPEN).count(),
            "refund_requests": Ticket.objects.filter(kind=TicketKind.REFUND, status__in=[TicketStatus.OPEN, TicketStatus.PENDING]).count(),
        },
    }
    if can(C.FINANCE_VIEW):
        b = ledger.balances()
        paid_orders = Order.objects.filter(paid_at__isnull=False)
        payouts = Payout.objects.filter(status__in=[Payout.Status.REQUESTED, Payout.Status.APPROVED])
        out["money"] = {
            "merchandise_sales": _sum(paid_orders, "subtotal"),
            "paid_orders": paid_orders.count(),
            "veyra_markup_revenue": b.get(Account.MARKUP_REVENUE, ZERO),
            "discounts_paid_by_veyra": b.get(Account.DISCOUNTS, ZERO),
            "owed_to_sellers": b.get(Account.SELLER_PAYABLE, ZERO),
            "pending_payouts": payouts.count(),
            "pending_payouts_amount": _sum(payouts, "amount"),
            "refunds_to_pay": Refund.objects.filter(status=Refund.Status.APPROVED).count(),
        }
    out["attention"] = attention(user)
    return out


def attention(user) -> list[dict]:
    """The queues waiting on staff, limited to the ones this person can act on."""
    can = user.has_capability
    items = []

    def add(cap, key, label, count, to):
        if can(cap) and count:
            items.append({"key": key, "label": label, "count": count, "to": to})

    add(C.SELLERS_MANAGE, "applications", "Seller applications to review", SellerProfile.objects.filter(status=SellerStatus.PENDING).count(), "/admin/sellers?status=pending")
    add(C.PRODUCTS_MODERATE, "products", "Products to review", Product.objects.filter(status=ProductStatus.PENDING).count(), "/admin/products?status=pending")
    add(C.IMAGES_MODERATE, "photos", "Photos to review", ProductPhoto.objects.filter(status__in=[PhotoStatus.PENDING_MODERATION, PhotoStatus.FAILED]).count(), "/admin/images")
    add(C.PRICING_MANAGE, "prices", "Prices to approve", PriceRequest.objects.filter(status=PriceRequest.Status.PENDING).count(), "/admin/pricing")
    add(C.PAYMENTS_VERIFY, "payments", "Bank transfers to verify", Payment.objects.filter(status=Payment.Status.PENDING, order__status=OrderStatus.AWAITING_PAYMENT).count(), "/admin/finance/payments")
    add(C.ORDERS_MANAGE, "attention", "Orders needing attention", Order.objects.filter(status=OrderStatus.NEEDS_ATTENTION).count(), "/admin/orders?status=needs_attention")
    add(C.ORDERS_VIEW, "late", "Shipments past their dispatch date", len(late_shipments()), "/admin/fulfilment")
    add(C.PAYOUTS_MANAGE, "settlements", "Settlements ready to approve", Settlement.objects.filter(status=SettlementStatus.READY).count(), "/admin/finance/settlements?status=ready")
    add(C.PAYOUTS_MANAGE, "payouts", "Payout requests", Payout.objects.filter(status=Payout.Status.REQUESTED).count(), "/admin/finance/payouts")
    add(C.PAYOUTS_MANAGE, "accounts", "Payout details to verify", PayoutAccount.objects.filter(status=PayoutAccount.Status.PENDING).count(), "/admin/finance/accounts")
    add(C.REFUNDS_PROCESS, "refunds", "Refunds to pay", Refund.objects.filter(status=Refund.Status.APPROVED).count(), "/admin/finance/refunds")
    add(C.SUPPORT_HANDLE, "tickets", "Open support tickets", Ticket.objects.filter(status=TicketStatus.OPEN).count(), "/admin/support")
    add(C.SUPPORT_HANDLE, "issues", "Open delivery problems", ShipmentIssue.objects.filter(resolved_at__isnull=True).count(), "/admin/support/disputes")
    add(C.DEALS_MANAGE, "deals", "$2 Edit offers to review", Deal.objects.filter(status=DealStatus.SUBMITTED).count(), "/admin/deals")
    add(C.REVIEWS_MODERATE, "reviews", "Customer reviews to read", Review.objects.filter(status=ReviewStatus.PENDING).count(), "/admin/products/reviews")
    return items


# ------------------------------------------------------------------ fulfilment (31.5)

def late_shipments() -> list[SellerOrder]:
    today = timezone.localdate()
    subs = SellerOrder.objects.filter(status__in=BEFORE_DISPATCH, order__paid_at__isnull=False).select_related("order")
    return [s for s in subs if (d := orders.dispatch_by(s)) and d < today]


def fulfilment() -> dict:
    subs = SellerOrder.objects.filter(order__paid_at__isnull=False)
    counts = dict(subs.values_list("status").annotate(n=Count("id")))
    late = late_shipments()
    names = store_names([s.seller_id for s in late if s.seller_id])
    open_issues = ShipmentIssue.objects.filter(resolved_at__isnull=True).select_related("suborder")
    performance = seller_performance()
    return {
        "counts": {
            "new": counts.get(SO.AWAITING_STOCK, 0),
            "awaiting_acceptance": counts.get(SO.AWAITING_ACCEPTANCE, 0),
            "awaiting_dispatch": counts.get(SO.PROCESSING, 0) + counts.get(SO.READY, 0),
            "in_transit": counts.get(SO.DISPATCHED, 0),
            "delivered": counts.get(SO.DELIVERED, 0),
            "delivery_failed": counts.get(SO.DELIVERY_FAILED, 0),
            "returned": counts.get(SO.RETURNED, 0),
            "late": len(late),
            "disputed": open_issues.count(),
        },
        "late": [{"number": s.number, "order": s.order.number, "seller": names.get(s.seller_id, s.seller_name), "status": s.status,
                  "status_label": s.get_status_display(), "dispatch_by": orders.dispatch_by(s), "paid_at": s.order.paid_at}
                 for s in sorted(late, key=lambda s: s.order.paid_at)[:50]],
        "disputes": [{"id": i.id, "shipment": i.suborder.number, "kind": i.get_kind_display(), "raised_by": i.get_raised_by_display(),
                      "message": i.message, "created_at": i.created_at} for i in open_issues.order_by("created_at")[:50]],
        "sellers": performance,
        "alerts": [p for p in performance if p["alert"]],
    }


def seller_performance(days: int = 90) -> list[dict]:
    """Per seller over the last 90 days: shipments, how many were late or not fulfilled, and how long acceptance took."""
    start = timezone.now() - timedelta(days=days)
    subs = list(SellerOrder.objects.filter(order__paid_at__gte=start, seller__isnull=False).select_related("order"))
    cannot = dict(ShipmentIssue.objects.filter(created_at__gte=start, kind=ShipmentIssue.Kind.CANNOT_FULFIL)
                  .values_list("suborder__seller").annotate(n=Count("id")))
    rows = defaultdict(lambda: {"shipments": 0, "delivered": 0, "late": 0, "not_fulfilled": 0, "hours": []})
    today = timezone.localdate()
    for s in subs:
        r = rows[s.seller_id]
        r["shipments"] += 1
        r["delivered"] += s.status == SO.DELIVERED
        due = orders.dispatch_by(s)
        sent = timezone.localtime(s.dispatched_at).date() if s.dispatched_at else None
        r["late"] += bool(due and ((sent and sent > due) or (not sent and s.status in BEFORE_DISPATCH and due < today)))
        r["not_fulfilled"] += s.status == SO.CANCELLED and s.accepted_at is not None
        if s.accepted_at and s.order.paid_at:
            r["hours"].append((s.accepted_at - s.order.paid_at).total_seconds() / 3600)
    names = store_names(rows)
    out = []
    for seller, r in rows.items():
        failed = r["not_fulfilled"] + cannot.get(seller, 0)
        out.append({"seller_id": seller, "store": names.get(seller, "–"), "shipments": r["shipments"], "delivered": r["delivered"],
                    "late": r["late"], "not_fulfilled": failed,
                    "average_hours_to_accept": round(sum(r["hours"]) / len(r["hours"]), 1) if r["hours"] else None,
                    # Spec 31.5: flag sellers who repeatedly fail to fulfil accepted orders.
                    "alert": failed >= 2 or (r["shipments"] >= 4 and r["late"] / r["shipments"] >= 0.5)})
    return sorted(out, key=lambda r: (-r["alert"], -r["not_fulfilled"], -r["late"], r["store"]))


# ------------------------------------------------------------------ POS (31.1)

def pos(period: str) -> dict:
    start, start_dt = since(period)
    sales = Sale.objects.filter(created_at__gte=start_dt)
    done = sales.filter(status=Sale.Status.COMPLETED)
    by_store = list(done.values("store_id").annotate(sales=Count("id"), units=Sum("units"), turnover=Sum("total")).order_by("-turnover"))
    reversed_by_store = dict(sales.filter(status=Sale.Status.REVERSED).values_list("store_id").annotate(n=Count("id")))
    names = store_names([r["store_id"] for r in by_store] + list(reversed_by_store))
    days = {r["d"]: r for r in done.annotate(d=TruncDate("created_at")).values("d").annotate(sales=Count("id"), turnover=Sum("total"))}
    series = [{"date": d, "sales": days.get(d, {}).get("sales", 0), "turnover": days.get(d, {}).get("turnover") or ZERO}
              for d in (start + timedelta(days=i) for i in range((timezone.localdate() - start).days + 1))]
    alerts = []
    for store, n in reversed_by_store.items():
        total = n + next((r["sales"] for r in by_store if r["store_id"] == store), 0)
        if n >= 3 and n / total >= 0.2:
            alerts.append({"store": names.get(store, "–"), "message": f"{n} of {total} till sales reversed in this period."})
    return {
        "period": period,
        "active_tills": Sale.objects.filter(created_at__gte=timezone.now() - timedelta(days=30)).values("store").distinct().count(),
        "transactions": done.count(),
        "units": done.aggregate(t=Sum("units"))["t"] or 0,
        "turnover": _sum(done, "total"),
        "reversals": sales.filter(status=Sale.Status.REVERSED).count(),
        "by_store": [{**r, "store": names.get(r["store_id"], "–"), "reversals": reversed_by_store.get(r["store_id"], 0)} for r in by_store],
        "by_method": list(done.values("payment_method_name").annotate(sales=Count("id"), turnover=Sum("total")).order_by("-turnover")),
        "series": series,
        "best_sellers": list(SaleLine.objects.filter(sale__in=done).values("product_id", "product_name", "style_code")
                             .annotate(units=Sum("quantity"), turnover=Sum("line_total")).order_by("-units")[:10]),
        "recent_reversals": [{"number": s.number, "store": names.get(s.store_id, "–"), "total": s.total, "reason": s.reversal_reason,
                              "reversed_at": s.reversed_at} for s in sales.filter(status=Sale.Status.REVERSED).order_by("-reversed_at")[:10]],
        "alerts": alerts,
    }


# ------------------------------------------------------------------ inventory (31.2)

def inventory() -> dict:
    live = InventoryRecord.objects.exclude(variant__product__status=ProductStatus.ARCHIVED)
    totals = live.aggregate(on_hand=Sum("on_hand"), reserved=Sum("reserved"), damaged=Sum("damaged"), incoming=Sum("incoming"))
    low = live.filter(on_hand__lte=F("reserved") + F("reorder_threshold"), on_hand__gt=F("reserved"))
    out = live.filter(on_hand__lte=F("reserved"))
    by_seller = list(live.values("variant__product__seller_id").annotate(
        units=Sum("on_hand"), held=Sum("reserved"), broken=Sum("damaged"), records=Count("id"),
        low_count=Count("id", filter=Q(on_hand__lte=F("reserved") + F("reorder_threshold"), on_hand__gt=F("reserved"))),
        out_count=Count("id", filter=Q(on_hand__lte=F("reserved")))).order_by("-units"))
    names = store_names([r["variant__product__seller_id"] for r in by_seller if r["variant__product__seller_id"]])
    week = timezone.now() - timedelta(days=7)
    moves = InventoryMovement.objects.select_related("product", "variant", "user")
    manual = [MovementType.ADJUSTMENT, MovementType.CORRECTION, MovementType.DAMAGED]
    big = moves.filter(movement_type__in=manual, quantity_change__lte=-10, created_at__gte=week)
    busy = (moves.filter(movement_type__in=manual, created_at__gte=week).values("record_id", "variant__sku", "product__name")
            .annotate(n=Count("id")).filter(n__gte=5))
    suspicious = [{"kind": "large_reduction", "sku": m.variant.sku, "product": m.product.name, "change": m.quantity_change,
                   "reason": m.reason, "by": m.user.email if m.user else "", "at": m.created_at} for m in big.order_by("-created_at")[:20]]
    suspicious += [{"kind": "many_adjustments", "sku": r["variant__sku"], "product": r["product__name"], "change": None,
                    "reason": f"{r['n']} manual changes in 7 days", "by": "", "at": None} for r in busy[:20]]

    def row(m):
        return {"id": m.id, "at": m.created_at, "type": m.movement_type, "type_label": m.get_movement_type_display(), "sku": m.variant.sku,
                "product": m.product.name, "change": m.quantity_change, "reason": m.reason, "by": m.user.email if m.user else ""}

    return {
        "totals": {k: v or 0 for k, v in totals.items()} | {"records": live.count(), "low": low.count(), "out": out.count()},
        "by_seller": [{"seller_id": r["variant__product__seller_id"], "store": names.get(r["variant__product__seller_id"], "VEYRA")
                       if r["variant__product__seller_id"] else "VEYRA", "on_hand": r["units"], "reserved": r["held"], "damaged": r["broken"], "records": r["records"],
                       "low": r["low_count"], "out": r["out_count"]}
                      for r in by_seller],
        "restocks": [row(m) for m in moves.filter(movement_type__in=[MovementType.RESTOCK, MovementType.INITIAL]).order_by("-created_at")[:15]],
        "adjustments": [row(m) for m in moves.filter(movement_type__in=manual).order_by("-created_at")[:15]],
        "suspicious": suspicious,
    }


# ------------------------------------------------------------------ money (31.4)

def finance() -> dict:
    b = ledger.balances()
    payable = Settlement.objects.filter(kind=Settlement.Kind.PAYABLE)
    pre = [SettlementStatus.AWAITING_PAYMENT, SettlementStatus.PAYMENT_PENDING, SettlementStatus.AWAITING_STOCK,
           SettlementStatus.AWAITING_ACCEPTANCE, SettlementStatus.AWAITING_DISPATCH, SettlementStatus.AWAITING_DELIVERY]
    verified = Payment.objects.filter(status=Payment.Status.VERIFIED)

    def group(qs):
        return {"count": qs.count(), "amount": _sum(qs, "amount")}

    return {
        "customer_payments": {"count": verified.count(), "amount": _sum(verified, "amount_received")},
        "unallocated": group(Payment.objects.filter(status=Payment.Status.VERIFIED, order__status=OrderStatus.NEEDS_ATTENTION)),
        "awaiting_settlement": group(payable.filter(status__in=pre)),
        "ready_for_approval": group(payable.filter(status=SettlementStatus.READY)),
        "approved_not_paid": group(payable.filter(status=SettlementStatus.PENDING)),
        "on_hold": group(payable.filter(status__in=[SettlementStatus.ON_HOLD, SettlementStatus.DISPUTED])),
        "payouts_paid": {"count": Payout.objects.filter(status=Payout.Status.PAID).count(),
                         "amount": _sum(Payout.objects.filter(status=Payout.Status.PAID), "amount_paid")},
        "payouts_failed": group(Payout.objects.filter(status=Payout.Status.FAILED)),
        "payouts_waiting": group(Payout.objects.filter(status__in=[Payout.Status.REQUESTED, Payout.Status.APPROVED])),
        "refunds_owed": group(Refund.objects.filter(status=Refund.Status.APPROVED)),
        "refunds_paid": {"count": Refund.objects.filter(status=Refund.Status.PAID).count(),
                         "amount": _sum(Refund.objects.filter(status=Refund.Status.PAID), "amount_paid")},
        "recoveries": group(Settlement.objects.filter(kind=Settlement.Kind.RECOVERY).exclude(status=SettlementStatus.PAID)),
        "ledger": {"cash": b.get(Account.CASH, ZERO), "owed_to_sellers": b.get(Account.SELLER_PAYABLE, ZERO),
                   "markup_revenue": b.get(Account.MARKUP_REVENUE, ZERO), "delivery_fees": b.get(Account.DELIVERY_FEES, ZERO),
                   "refunds_owed": b.get(Account.REFUND_LIABILITY, ZERO), "discounts": b.get(Account.DISCOUNTS, ZERO),
                   "payment_fees": b.get(Account.PAYMENT_FEES, ZERO)},
    }


# ------------------------------------------------------------------ one seller (Part 11)

def seller(profile: SellerProfile) -> dict:
    from apps.reviews.services import seller_rating
    from apps.sellers import dashboard
    from apps.settlements import services as settlements

    store = profile.user
    complaints = Ticket.objects.filter(Q(seller=store) | Q(suborder__seller=store)).distinct()
    rating = seller_rating(store)
    perf = next((p for p in seller_performance() if p["seller_id"] == store.pk), None)
    return {
        "products": dashboard.products(store),
        "stock": dashboard.stock(store),
        "online": dashboard.online(store),
        "in_store": dashboard.in_store(store),
        "money": settlements.balances(store),
        "rating": {"average": rating.get("average"), "count": rating.get("count", 0)},
        "performance": perf,
        "complaints": {"open": complaints.filter(status__in=[TicketStatus.OPEN, TicketStatus.PENDING]).count(), "total": complaints.count()},
        "recent_orders": [{"number": s.number, "status": s.status, "status_label": s.get_status_display(), "paid_at": s.order.paid_at,
                           "seller_payable": s.seller_payable} for s in SellerOrder.objects.filter(seller=store, order__paid_at__isnull=False)
                          .select_related("order").order_by("-order__paid_at")[:10]],
        "recent_tickets": [{"number": t.number, "subject": t.subject, "status": t.status, "kind": t.kind, "created_at": t.created_at}
                           for t in complaints.order_by("-created_at")[:10]],
    }


def money_or_none(user, value):
    return value if user.has_capability(C.FINANCE_VIEW) else None


def order_lines_count(order) -> int:
    return OrderLine.objects.filter(suborder__order=order).aggregate(t=Sum("quantity"))["t"] or 0
