"""Analytics and reports (Step 15: Parts 4, 13 and 34). Chart totals must equal what the database holds, online and
in-store money must stay apart, staff without finance access never see amounts, and every export opens correctly."""

import csv
import io
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone
from openpyxl import load_workbook

from apps.audit.models import AuditEntry
from apps.catalogue.models import ProductViewDay
from apps.catalogue.tests import factories as f
from apps.inventory.models import InventoryRecord
from apps.ledger import services as ledger
from apps.ledger.models import Account
from apps.orders.models import Order, OrderLine
from apps.orders.tests.test_checkout import CheckoutBase, seller, staff
from apps.pos.models import SaleLine
from apps.pos.tests.test_pos import variant

from .test_admin import api

D = Decimal
NUMBERS = iter(range(1, 1000))


def till(user, product, quantity, price):
    res = api(user).post("/api/v1/seller/pos/transactions/", {
        "idempotency_key": f"6f1c2f9e-7a6b-4a39-9d1e-{next(NUMBERS):012d}", "payment_method": "cash", "amount_tendered": "500",
        "lines": [{"variant_id": variant(product).pk, "quantity": quantity, "unit_price": price}]}, format="json")
    assert res.status_code == 201, res.content


class AnalyticsBase(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.boss = staff("boss@example.com", "super_admin")
        self.alice, self.bongi = seller("alice@example.com"), seller("bongi@example.com")
        self.top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=30, seller=self.alice)
        self.skirt = f.product("Pleated Skirt", price="26", supplier="20", sizes=("M",), stock=30, seller=self.bongi)
        # Two paid online orders and one left unpaid; the first has both sellers.
        self.add(self.top, quantity=2)
        self.add(self.skirt)
        self.first = self.place(method="collect")["number"]
        self.assertEqual(self.confirm(self.first).status_code, 200)
        self.add(self.top)
        self.second = self.place(method="collect")["number"]
        self.assertEqual(self.confirm(self.second).status_code, 200)
        self.add(self.skirt)
        self.unpaid = self.place(method="collect")["number"]
        # In-store sales at Alice's till.
        till(self.alice, self.top, 3, "13.00")

    def get(self, user, url, **params):
        res = api(user).get(url, params)
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()


class ChartTotalsMatchTheDatabase(AnalyticsBase):
    def test_summary_totals_and_series_equal_the_records(self):
        s = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="7d")
        t = {k: v["value"] for k, v in s["totals"].items()}
        paid_lines = OrderLine.objects.filter(suborder__order__paid_at__isnull=False)
        online = paid_lines.aggregate(t=Sum("line_total"))["t"]
        pos = SaleLine.objects.aggregate(t=Sum("line_total"))["t"]
        self.assertEqual((D(str(t["online_sales"])), D(str(t["pos_sales"]))), (online, pos))
        self.assertEqual((online, pos), (D("65"), D("39")), "2 tops + skirt, then 1 top online; 3 tops at the till")
        self.assertEqual(D(str(t["total_volume"])), online + pos, "only the marketplace volume adds the two channels")
        self.assertEqual((t["online_orders"], t["online_units"], t["pos_transactions"], t["pos_units"]), (2, 4, 1, 3))
        # The series covers every day and adds up to the totals.
        self.assertEqual(len(s["series"]), 7)
        self.assertEqual(sum(D(str(r["online_sales"])) for r in s["series"]), online)
        self.assertEqual(sum(D(str(r["pos_sales"])) for r in s["series"]), pos)
        # Money from the ledger.
        b = ledger.balances()
        self.assertEqual(D(str(t["markup_revenue"])), b[Account.MARKUP_REVENUE])
        self.assertEqual(D(str(t["seller_earnings"])), paid_lines.aggregate(t=Sum("seller_payable"))["t"])
        self.assertEqual(D(str(s["outstanding_to_sellers"])), b[Account.SELLER_PAYABLE])
        self.assertEqual(sum(D(str(r["markup_revenue"])) for r in s["revenue_series"]), b[Account.MARKUP_REVENUE])
        self.assertEqual(D(str(t["seller_paid"])), D("0"))
        # Nothing happened before, so there is no change to report rather than an invented percentage.
        self.assertEqual((s["totals"]["online_sales"]["previous"], s["totals"]["online_sales"]["change"]), (0, None))

    def test_previous_period_comparison(self):
        Order.objects.filter(number=self.second).update(paid_at=timezone.now() - timedelta(days=10))
        t = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="7d")["totals"]["online_sales"]
        self.assertEqual((t["value"], t["previous"], t["change"]), (52.0, 13.0, 300.0))

    def test_sales_breakdowns_add_up(self):
        s = self.get(self.boss, "/api/v1/manage/analytics/sales/", period="30d")
        self.assertEqual({r["name"]: r["value"] for r in s["by_seller"]}, {"Alice": 39.0, "Bongi": 26.0})
        self.assertEqual(sum(r["value"] for r in s["by_category"]), 65.0)
        self.assertEqual([(r["name"], r["units"]) for r in s["best_sellers"]], [("Linen Top", 3), ("Pleated Skirt", 1)])
        self.assertEqual([(r["name"], r["units"], r["value"]) for r in s["pos_by_store"]], [("Alice", 3, 39.0)])

    def test_orders_customers_sellers_products_and_inventory(self):
        o = self.get(self.boss, "/api/v1/manage/analytics/orders/", period="7d")
        self.assertEqual({k: v["value"] for k, v in o["totals"].items()},
                         {"placed": 3, "paid": 2, "cancelled": 0, "awaiting_payment": 1, "average_order_value": 32.5})
        self.assertEqual(sum(r["value"] for r in o["by_status"]), 3)
        self.assertEqual(sum(r["placed"] for r in o["series"]), 3)

        c = self.get(self.boss, "/api/v1/manage/analytics/customers/", period="7d")
        self.assertEqual(c["guest_orders"], 2, "these orders were placed without an account")
        self.assertEqual(c["series"][-1]["orders"], 2)

        s = self.get(self.boss, "/api/v1/manage/analytics/sellers/", period="7d")
        alice = next(r for r in s["comparison"] if r["name"] == "Alice")
        self.assertEqual((alice["online_value"], alice["pos_value"], alice["online_units"], alice["pos_units"]), (39.0, 39.0, 3, 3))

        p = self.get(self.boss, "/api/v1/manage/analytics/products/", period="7d")
        self.assertEqual(p["best_selling"][0], {"id": self.top.pk, "name": "Linen Top", "value": 3})

        i = self.get(self.boss, "/api/v1/manage/analytics/inventory/", period="7d")["totals"]
        self.assertEqual(i["sold_pos"], 3, "till sales leave the shelf at once")
        self.assertEqual(i["on_hand"], InventoryRecord.objects.aggregate(t=Sum("on_hand"))["t"])

    def test_filters_and_ranges(self):
        alice = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="7d", seller=self.alice.pk)["totals"]
        self.assertEqual((alice["online_sales"]["value"], alice["pos_sales"]["value"]), (39.0, 39.0))
        cat = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="7d", product=self.skirt.pk)["totals"]
        self.assertEqual((cat["online_sales"]["value"], cat["pos_sales"]["value"]), (26.0, 0))
        paid = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="7d", order_status="paid")["totals"]
        self.assertEqual((paid["online_sales"]["value"], paid["pos_sales"]["value"]), (65.0, 0), "order filters leave till sales out")
        old = self.get(self.boss, "/api/v1/manage/analytics/summary/", period="custom", start="2024-01-01", end="2024-12-31")
        self.assertEqual((old["totals"]["online_sales"]["value"], old["range"]["interval"], len(old["series"])), (0, "month", 12))
        weeks = self.get(self.boss, "/api/v1/manage/analytics/sales/", period="90d", interval="week")
        self.assertTrue(all(timezone.datetime.fromisoformat(r["date"]).weekday() == 0 for r in weeks["series"]))
        for bad in ({"period": "custom", "start": "2026-02-30"}, {"period": "custom", "start": "2026-05-01", "end": "2026-04-01"},
                    {"period": "forever"}, {"interval": "hour"}, {"order_status": "lost"}, {"seller": "x"}):
            self.assertEqual(api(self.boss).get("/api/v1/manage/analytics/summary/", bad).status_code, 400, bad)
        self.assertEqual(api(self.boss).get("/api/v1/manage/analytics/nothing/").status_code, 404)


class MoneyAndRoles(AnalyticsBase):
    def test_staff_without_finance_see_units_not_money(self):
        s = self.get(self.ops, "/api/v1/manage/analytics/summary/", period="7d")
        self.assertFalse(s["finance"])
        self.assertNotIn("online_sales", s["totals"])
        self.assertNotIn("markup_revenue", s["totals"])
        self.assertEqual(s["totals"]["online_units"]["value"], 4)
        self.assertNotIn("online_sales", s["series"][0])
        sales = self.get(self.ops, "/api/v1/manage/analytics/sales/", period="7d")
        self.assertEqual((sales["measure"], sales["by_seller"][0]["value"]), ("units", 3))
        report = self.get(self.ops, "/api/v1/manage/reports/products/", period="7d")
        self.assertNotIn("online_sales", [c["key"] for c in report["columns"]])
        self.assertEqual(api(self.ops).get("/api/v1/manage/reports/revenue/").status_code, 403)
        options = self.get(self.ops, "/api/v1/manage/analytics/options/")
        self.assertNotIn("revenue", [r["key"] for r in options["reports"]])
        self.assertIn("revenue", [r["key"] for r in self.get(self.finance, "/api/v1/manage/analytics/options/")["reports"]])

    def test_roles_without_reports_are_kept_out(self):
        for role in ("product_moderator", "marketing_manager", "support_agent"):
            u = staff(f"{role}@example.com", role)
            self.assertEqual(api(u).get("/api/v1/manage/analytics/summary/").status_code, 403, role)
            self.assertEqual(api(u).get("/api/v1/manage/reports/sales/", {"file": "csv"}).status_code, 403, role)
        self.assertEqual(api(self.alice).get("/api/v1/manage/analytics/summary/").status_code, 403)
        self.assertEqual(api(self.finance).get("/api/v1/manage/reports/customers/").status_code, 403, "finance has no customer access")


class Exports(AnalyticsBase):
    def file(self, key, kind, **params):
        res = api(self.boss).get(f"/api/v1/manage/reports/{key}/", {"period": "7d", "file": kind, **params})
        self.assertEqual(res.status_code, 200, res.content[:300])
        self.assertIn(f'.{kind}"', res["Content-Disposition"])
        return res

    def test_csv_excel_and_pdf_open_with_the_same_numbers(self):
        preview = self.get(self.boss, "/api/v1/manage/reports/sales/", period="7d")
        self.assertEqual(preview["totals"]["online_sales"], 65.0)
        self.assertEqual(preview["totals"]["pos_sales"], 39.0)

        rows = list(csv.reader(io.StringIO(self.file("sales", "csv").content.decode("utf-8-sig"))))
        head = rows[0]
        self.assertEqual(head[:4], ["Period", "Online orders", "Online units", "Online sales"])
        self.assertEqual(len(rows), 1 + 7 + 1, "a row a day and a total")
        total = rows[-1]
        self.assertEqual((total[0], D(total[head.index("Online sales")]), D(total[head.index("POS takings")])), ("Total", D("65.00"), D("39.00")))

        wb = load_workbook(io.BytesIO(self.file("sales", "xlsx").content))
        ws = wb.active
        values = list(ws.iter_rows(values_only=True))
        header_at = next(i for i, r in enumerate(values) if r and r[0] == "Period")
        self.assertEqual(values[-1][0], "Total")
        self.assertEqual(D(str(values[-1][values[header_at].index("Online sales")])), D("65"))
        self.assertTrue(str(values[0][0]).startswith("VEYRA · Sales · "))

        pdf = self.file("sales", "pdf").content
        self.assertTrue(pdf.startswith(b"%PDF-") and b"%%EOF" in pdf[-1024:])

    def test_every_report_exports_in_every_format(self):
        for key in ("sales", "revenue", "commission", "seller-earnings", "payouts", "products", "categories", "customers",
                    "inventory", "orders", "promotions", "imaging"):
            for kind in ("csv", "xlsx", "pdf"):
                body = self.file(key, kind).content
                self.assertGreater(len(body), 20, (key, kind))
                if kind == "pdf":
                    self.assertTrue(body.startswith(b"%PDF-"), key)
                elif kind == "xlsx":
                    load_workbook(io.BytesIO(body))
        self.assertEqual(AuditEntry.objects.filter(action="report.export", actor=self.boss).count(), 36, "every file made is logged")
        entry = AuditEntry.objects.filter(action="report.export", target_id="customers").first()
        self.assertEqual(entry.category, "access")
        self.assertIn(entry.data["format"], ("csv", "xlsx", "pdf"))

    def test_spreadsheet_formulas_are_not_carried_into_exports(self):
        Order.objects.filter(number=self.first).update(full_name="=HYPERLINK(\"http://x\")")
        rows = list(csv.reader(io.StringIO(self.file("orders", "csv").content.decode("utf-8-sig"))))
        names = [r[2] for r in rows[1:]]
        self.assertIn("'=HYPERLINK(\"http://x\")", names)
        ws = load_workbook(io.BytesIO(self.file("orders", "xlsx").content)).active
        cells = [c.value for c in ws["C"]]
        self.assertIn("'=HYPERLINK(\"http://x\")", cells)

    def test_order_report_follows_its_filters(self):
        paid = self.get(self.boss, "/api/v1/manage/reports/orders/", period="7d", order_status="paid")
        self.assertEqual(paid["count"], 2)
        waiting = self.get(self.boss, "/api/v1/manage/reports/orders/", period="7d", payment_status="pending")
        self.assertEqual([r["number"] for r in waiting["rows"]], [self.unpaid])


class ProductViews(AnalyticsBase):
    def test_shopper_visits_are_counted_once_each_but_not_staff_or_the_seller(self):
        url = f"/api/v1/catalogue/products/{self.top.slug}/"
        self.assertEqual(self.api.get(url).status_code, 200)
        self.assertEqual(self.api.get(url).status_code, 200)
        api(self.boss).get(url)
        api(self.alice).get(url)
        self.assertEqual(ProductViewDay.objects.get(product=self.top).views, 2)
        p = self.get(self.boss, "/api/v1/manage/analytics/products/", period="7d")
        self.assertEqual(p["most_viewed"], [{"id": self.top.pk, "name": "Linen Top", "value": 2}])
