import re
import threading
import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from apps.sellers.tests.factories import approved_seller
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from apps.catalogue.models import ProductVariant
from apps.catalogue.tests import factories as f
from apps.inventory import services as inventory
from apps.inventory.models import InventoryMovement, InventoryRecord
from apps.ledger.models import LedgerEntry
from apps.pos import services
from apps.pos.models import PaymentMethod, Sale, SaleLine
from apps.pricing import services as pricing
from apps.stores.models import StoreMember

User = get_user_model()
D = Decimal
URL = "/api/v1/seller/pos/"


def seller(email, name="Rudo"):
    return approved_seller(email, first_name=name, last_name="Store")


def variant(product, size="M"):
    return ProductVariant.objects.get(product=product, size=size)


def record(product, size="M"):
    return InventoryRecord.objects.get(variant__product=product, variant__size=size)


class PosBase(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = seller("rudo@example.com")
        self.api = APIClient()
        self.api.force_login(self.owner)
        self.dress = f.product("Market Dress", price="13", supplier="10", sizes=("M", "L"), stock=10, seller=self.owner)

    def staff(self, role, email=None, store=None):
        store = store or self.owner
        user = User.objects.create_user(email or f"{role}-{store.pk}@example.com", "pw", account_type="store_staff", first_name=role.title())
        StoreMember.objects.create(user=user, store=store, role=role, added_by=store)
        return user

    def as_(self, user):
        api = APIClient()
        api.force_login(user)
        return api

    def sell(self, lines=None, api=None, method="cash", key=None, **extra):
        lines = lines if lines is not None else [(self.dress, "M", 2)]
        body = {"idempotency_key": str(key or uuid.uuid4()), "payment_method": method,
                "lines": [{"variant_id": variant(p, s).pk, "quantity": q, "unit_price": str(p.price)} for p, s, q in lines]}
        if method == "cash" and "amount_tendered" not in extra:
            extra["amount_tendered"] = "1000"
        return (api or self.api).post(f"{URL}transactions/", {**body, **extra}, format="json")


class ScenarioTests(PosBase):
    def test_scenario_a_physical_sale(self):
        """10 units; 2 sold at the till for the approved price; stock is 8 everywhere; a receipt exists."""
        setup = self.api.get(f"{URL}setup/").json()
        self.assertEqual(setup["role"], "owner")
        self.assertEqual([m["code"] for m in setup["payment_methods"]], ["cash", "mobile_money", "card", "bank_transfer"])
        till = self.api.get(f"{URL}products/").json()["results"]
        size_m = next(v for v in till[0]["colours"][0]["variants"] if v["size"] == "M")
        self.assertEqual((till[0]["price"], size_m["available"]), (13.0, 10))

        res = self.sell(amount_tendered="30")
        self.assertEqual(res.status_code, 201, res.content)
        sale = res.json()
        self.assertEqual((sale["total"], sale["units"], sale["change_given"], sale["cashier"]), (26.0, 2, 4.0, "Rudo Store"))
        self.assertEqual(sale["lines"][0]["unit_price"], 13.0)
        self.assertEqual(record(self.dress).on_hand, 8)
        self.assertEqual(variant(self.dress).available, 8, "the online shop reads the same stock")
        self.assertEqual(InventoryMovement.objects.filter(reference=sale["number"], movement_type="pos_sale").count(), 1)

        pdf = self.api.get(f"{URL}transactions/{sale['number']}/receipt/")
        self.assertEqual((pdf.status_code, pdf["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(pdf.content.startswith(b"%PDF-1.4") and pdf.content.rstrip().endswith(b"%%EOF"))
        self.assertIn(b"Market Dress", pdf.content)
        self.assertIn(sale["number"].encode(), pdf.content)

        summary = self.api.get(f"{URL}summary/").json()
        self.assertEqual((summary["transactions"], summary["gross"], summary["units"]), (1, 26.0, 2))
        self.assertEqual(summary["by_payment_method"], [{"method": "Cash", "transactions": 1, "amount": 26.0}])
        self.assertEqual(summary["best_variants"][0]["size"], "M")
        self.assertEqual(LedgerEntry.objects.count(), 0, "a shop's takings are not VEYRA's money")

    def test_scenario_c_online_hold_blocks_the_till(self):
        r = record(self.dress)
        inventory.adjust(r, -9, "count_correction", None)
        inventory.reserve(r, 1, "VY-100000")  # an online customer is paying for the last one
        self.assertEqual(self.api.get(f"{URL}products/").json()["results"][0]["colours"][0]["variants"][0]["available"], 0)
        res = self.sell([(self.dress, "M", 1)])
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "out_of_stock"))
        self.assertEqual(res.json()["error"]["message"], "Market Dress in Black, size M is sold out here.")
        r.refresh_from_db()
        self.assertEqual((r.on_hand, r.reserved), (1, 1))
        self.assertEqual(Sale.objects.count(), 0)

    def test_scenario_g_restock(self):
        inventory.adjust(record(self.dress), -5, "count_correction", None)
        keeper = self.as_(self.staff("inventory_assistant"))
        rows = keeper.get("/api/v1/seller/store/inventory/").json()["results"]
        row = next(r for r in rows if r["size"] == "M")
        self.assertEqual(row["on_hand"], 5)
        res = keeper.post(f"/api/v1/seller/store/inventory/{row['id']}/restock/", {"quantity": 20, "reference": "DN-55"}, format="json")
        self.assertEqual((res.status_code, res.json()["on_hand"]), (200, 25))
        history = keeper.get("/api/v1/seller/store/inventory/movements/", {"record": row["id"]}).json()["results"]
        self.assertEqual((history[0]["type"], history[0]["quantity_change"], history[0]["reference"]), ("restock", 20, "DN-55"))
        self.assertEqual(variant(self.dress).available, 25, "online")
        till = self.api.get(f"{URL}products/").json()["results"][0]["colours"][0]["variants"]
        self.assertEqual(next(v["available"] for v in till if v["size"] == "M"), 25, "till")
        # The assistant can't sell, see takings or touch the till's records.
        self.assertEqual(self.sell(api=keeper).status_code, 403)
        self.assertEqual(keeper.get(f"{URL}summary/").status_code, 403)

    def test_scenario_h_cashier(self):
        # The seller adds a cashier, who sets their own password from the emailed link and signs in.
        with self.captureOnCommitCallbacks(execute=True):
            res = self.api.post("/api/v1/seller/store/staff/", {"email": "Tendai@Example.com", "first_name": "Tendai", "role": "cashier"}, format="json")
        self.assertEqual((res.status_code, res.json()["has_password"]), (201, False))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Rudo Store has added you", mail.outbox[0].body)
        uid, token = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body).groups()
        cashier_api = APIClient()
        res = cashier_api.post("/api/v1/auth/password/reset/confirm/", {"uid": uid, "token": token, "password": "Till-Pass-2026",
                                                                         "password_confirm": "Till-Pass-2026"}, format="json")
        self.assertEqual(res.status_code, 204, res.content)
        res = cashier_api.post("/api/v1/auth/login/", {"email": "tendai@example.com", "password": "Till-Pass-2026"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        me = cashier_api.get("/api/v1/auth/me/").json()["user"]
        self.assertEqual((me["account_type"], me["store"]["role"], me["store"]["name"]), ("store_staff", "cashier", "Rudo Store"))

        # Cashier sells and sees their own receipts.
        mine = self.sell(api=cashier_api).json()
        theirs = self.sell().json()  # one the owner rang up
        listed = [s["number"] for s in cashier_api.get(f"{URL}transactions/").json()["results"]]
        self.assertEqual(listed, [mine["number"]])
        self.assertEqual(cashier_api.get(f"{URL}transactions/{mine['number']}/receipt/").status_code, 200)
        self.assertEqual(cashier_api.get(f"{URL}transactions/{theirs['number']}/").status_code, 404)
        self.assertEqual(len(self.api.get(f"{URL}transactions/").json()["results"]), 2, "the owner sees every sale")

        # Cashier can't change prices, see payouts, other sellers' records, reports, staff or reverse sales.
        self.assertEqual(cashier_api.get(f"/api/v1/seller/products/{self.dress.pk}/pricing/").status_code, 403)
        self.assertEqual(cashier_api.post(f"/api/v1/seller/products/{self.dress.pk}/pricing/", {"supplier_price": "1"}, format="json").status_code, 403)
        self.assertEqual(cashier_api.get("/api/v1/manage/pricing/products/").status_code, 403)
        self.assertEqual(cashier_api.get("/api/v1/seller/orders/").status_code, 403)
        self.assertEqual(cashier_api.get(f"{URL}summary/").status_code, 403)
        self.assertEqual(cashier_api.get("/api/v1/seller/store/staff/").status_code, 403)
        self.assertEqual(cashier_api.post(f"{URL}transactions/{mine['number']}/reverse/", {"reason": "x", "stock": "restock", "confirm": True},
                                          format="json").status_code, 403)
        # A sale can't carry a different price.
        lines = [{"variant_id": variant(self.dress).pk, "quantity": 1, "unit_price": "1.00"}]
        res = cashier_api.post(f"{URL}transactions/", {"idempotency_key": str(uuid.uuid4()), "payment_method": "card", "lines": lines}, format="json")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(pricing.price_line(self.dress, 1).unit_retail_price, D("13.00"))

    def test_stores_are_kept_apart(self):
        other = seller("farai@example.com", "Farai")
        coat = f.product("Farai Coat", price="50", sizes=("M",), stock=3, seller=other)
        their_cashier = self.as_(self.staff("cashier", "c@farai.example", store=other))
        mine = self.sell().json()
        self.assertEqual(their_cashier.get(f"{URL}transactions/{mine['number']}/").status_code, 404)
        self.assertEqual(self.as_(other).get(f"{URL}transactions/{mine['number']}/").status_code, 404)
        self.assertEqual([p["name"] for p in their_cashier.get(f"{URL}products/").json()["results"]], ["Farai Coat"])
        res = self.sell([(self.dress, "M", 1)], api=their_cashier)
        self.assertEqual(res.json()["error"]["message"], "One of these pieces isn’t from your store.")
        self.assertEqual(record(self.dress).on_hand, 8, "only Rudo's own sale took stock")
        self.assertEqual(self.as_(other).get("/api/v1/seller/store/inventory/").json()["results"][0]["product"], "Farai Coat")
        assert coat
        # Customers and VEYRA staff aren't store people.
        customer = self.as_(User.objects.create_user("shopper@example.com", "pw"))
        self.assertEqual(customer.get(f"{URL}setup/").status_code, 403)


class SaleRulesTests(PosBase):
    def test_repeat_attempts_are_recorded_once(self):
        key = uuid.uuid4()
        first = self.sell(key=key)
        again = self.sell(key=key)
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["number"], again.json()["number"])
        self.assertEqual((Sale.objects.count(), record(self.dress).on_hand), (1, 8))
        res = self.sell([(self.dress, "L", 1)], key=key)
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "sale_changed"))

    def test_prices_and_stock_are_checked_again(self):
        stale = self.dress.price
        pricing.set_price(self.dress, D("12"), D("15"))
        res = self.api.post(f"{URL}transactions/", {"idempotency_key": str(uuid.uuid4()), "payment_method": "card", "lines": [
            {"variant_id": variant(self.dress).pk, "quantity": 1, "unit_price": str(stale)}]}, format="json")
        self.assertEqual(res.status_code, 409)
        self.assertIn("now 15.00", res.json()["error"]["message"])
        self.dress.refresh_from_db()
        self.assertEqual(self.sell([(self.dress, "M", 11)]).json()["error"]["message"], "Only 10 of Market Dress in Black, size M left here.")
        unpriced = f.product("Unpriced Top", price=None, sizes=("M",), stock=3, seller=self.owner)
        res = self.api.post(f"{URL}transactions/", {"idempotency_key": str(uuid.uuid4()), "payment_method": "card", "lines": [
            {"variant_id": variant(unpriced).pk, "quantity": 1, "unit_price": "10"}]}, format="json")
        self.assertIn("no approved price", res.json()["error"]["message"])
        self.assertNotIn("Unpriced Top", str(self.api.get(f"{URL}products/").json()))

    def test_payment_details(self):
        res = self.sell(amount_tendered="20")
        self.assertEqual(res.json()["error"]["fields"]["amount_tendered"], ["Enter the cash received: at least 26.00."])
        res = self.sell(method="mobile_money", payment_reference="MP2612.1514.A12345")
        body = res.json()
        self.assertEqual((body["payment_method_name"], body["payment_reference"], body["amount_tendered"]),
                         ("Mobile money (EcoCash, OneMoney, InnBucks)", "MP2612.1514.A12345", None))
        self.assertEqual(self.sell(method="cheque").status_code, 400)
        self.assertEqual(self.sell([]).status_code, 400)

    def test_lines_merge_and_snapshot(self):
        sale = self.sell([(self.dress, "M", 1), (self.dress, "M", 2), (self.dress, "L", 1)], method="card").json()
        self.assertEqual([(l["size"], l["quantity"]) for l in sale["lines"]], [("M", 3), ("L", 1)])
        line = SaleLine.objects.first()
        with self.assertRaises(ValueError):
            line.save()
        with self.assertRaises(DatabaseError), transaction.atomic():
            SaleLine.objects.filter(pk=line.pk).update(unit_price=D("1"))

    def test_history_filters(self):
        self.sell(method="card", customer_name="Nyasha Dube")
        self.sell(method="cash")
        rows = lambda **q: self.api.get(f"{URL}transactions/", q).json()["results"]  # noqa: E731
        self.assertEqual(len(rows()), 2)
        self.assertEqual([r["customer_name"] for r in rows(q="nyasha")], ["Nyasha Dube"])
        self.assertEqual([r["payment_method_name"] for r in rows(payment_method="cash")], ["Cash"])
        self.assertEqual(len(rows(q="market dress")), 2)
        self.assertEqual(rows(date_from="2000-01-01", date_to="2000-01-02"), [])


class ReversalTests(PosBase):
    def reverse(self, number, api=None, **body):
        return (api or self.api).post(f"{URL}transactions/{number}/reverse/", {"reason": "Wrong size rung up", "stock": "restock",
                                                                                 "confirm": True, **body}, format="json")

    def test_reverse_and_restock(self):
        number = self.sell().json()["number"]
        self.assertEqual(self.reverse(number, confirm=False).status_code, 400, "must be confirmed")
        manager = self.as_(self.staff("manager"))
        res = self.reverse(number, api=manager)
        self.assertEqual((res.status_code, res.json()["status"], res.json()["reversed_by"]), (200, "reversed", "Manager"))
        self.assertEqual(record(self.dress).on_hand, 10)
        self.assertEqual(self.reverse(number).json()["error"]["message"], "This sale has already been reversed.")
        self.assertEqual(Sale.objects.count(), 1, "kept on record")
        self.assertIn(b"REVERSED", self.api.get(f"{URL}transactions/{number}/receipt/").content)
        summary = self.api.get(f"{URL}summary/").json()
        self.assertEqual((summary["transactions"], summary["gross"], summary["reversed"]), (0, 0.0, {"transactions": 1, "amount": 26.0}))

    def test_damaged_returns_stay_off_sale(self):
        number = self.sell().json()["number"]
        self.reverse(number, stock="damaged", reason="Customer returned it torn")
        r = record(self.dress)
        self.assertEqual((r.on_hand, r.damaged, r.available), (8, 2, 8))

    def test_not_returned(self):
        number = self.sell().json()["number"]
        self.reverse(number, stock="none", reason="Refunded as a goodwill gesture")
        self.assertEqual(record(self.dress).on_hand, 8)


class StaffManagementTests(PosBase):
    def test_owner_and_manager_rights(self):
        manager = self.as_(self.staff("manager"))
        res = manager.post("/api/v1/seller/store/staff/", {"email": "m2@example.com", "first_name": "M", "role": "manager"}, format="json")
        self.assertEqual(res.status_code, 403, "managers can't add managers")
        res = manager.post("/api/v1/seller/store/staff/", {"email": "c2@example.com", "first_name": "C", "role": "cashier"}, format="json")
        self.assertEqual(res.status_code, 201)
        res = self.api.post("/api/v1/seller/store/staff/", {"email": "rudo@example.com", "first_name": "X", "role": "cashier"}, format="json")
        self.assertIn("already has a VEYRA account", res.json()["error"]["fields"]["email"][0])

    def test_switching_someone_off_ends_their_access(self):
        user = self.staff("cashier")
        till = self.as_(user)
        self.assertEqual(till.get(f"{URL}setup/").status_code, 200)
        member = StoreMember.objects.get(user=user)
        res = self.api.patch(f"/api/v1/seller/store/staff/{member.pk}/", {"is_active": False}, format="json")
        self.assertEqual((res.status_code, res.json()["is_active"]), (200, False))
        self.assertIn(till.get(f"{URL}setup/").status_code, {401, 403})
        other = seller("farai@example.com", "Farai")
        self.assertEqual(self.as_(other).patch(f"/api/v1/seller/store/staff/{member.pk}/", {"is_active": True}, format="json").status_code, 404)


class TillRaceTests(TransactionTestCase):
    """Scenario C at the same moment: an online checkout and the till both want the last unit."""

    def test_one_wins_and_stock_never_goes_negative(self):
        # Earlier tests of this kind empty the database, including rows the migrations seeded.
        PaymentMethod.objects.get_or_create(code="card", defaults={"name": "Card"})
        owner = seller("race@example.com")
        dress = f.product("Last Dress", price="13", sizes=("M",), stock=1, seller=owner)
        from apps.stores.services import access_for

        access, v = access_for(owner), variant(dress)
        barrier, results = threading.Barrier(2), []

        def online():
            barrier.wait()
            try:
                inventory.reserve(record(dress), 1, "VY-200000")
                results.append("online")
            except inventory.OutOfStock:
                results.append("online refused")
            finally:
                connection.close()

        def till():
            barrier.wait()
            try:
                services.record_sale(access, owner, uuid.uuid4(), [services.Wanted(v.pk, 1, D("13.00"))], "card")
                results.append("till")
            except inventory.OutOfStock:
                results.append("till refused")
            except Exception as e:  # noqa: BLE001 - shown in the failure message
                results.append(f"till error: {e!r}")
            finally:
                connection.close()

        threads = [threading.Thread(target=online), threading.Thread(target=till)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(len(results), 2, results)
        self.assertEqual(sum(1 for r in results if "refused" not in r), 1, results)
        r = record(dress)
        self.assertGreaterEqual(r.on_hand, 0)
        self.assertEqual(r.on_hand - r.reserved, 0)
