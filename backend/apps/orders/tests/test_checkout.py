from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from apps.sellers.tests.factories import approved_seller
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.inventory import services as inventory
from apps.inventory.models import InventoryRecord, StockReservation
from apps.ledger import services as ledger
from apps.ledger.models import Account, LedgerEntry
from apps.orders import services
from apps.orders.models import Order, OrderLine, SellerOrder
from apps.payments.models import Payment
from apps.pricing import services as pricing
from apps.shipping.models import DeliveryMethod, DeliveryRate, DeliveryZone

User = get_user_model()
D = Decimal

CONTACT = {"email": "Tariro@Example.com", "full_name": "Tariro Moyo", "phone": "077 123 4567", "address_line1": "12 Fife Avenue",
           "suburb": "Avondale", "city": "Harare", "instructions": "Gate code 4411"}


def staff(email, *roles):
    return User.objects.create_user(email, "pw", account_type="staff", staff_roles=list(roles))


def seller(email):
    return approved_seller(email, first_name=email.split("@")[0].title())


def record(product, size="M"):
    return InventoryRecord.objects.get(variant__product=product, variant__size=size)


class CheckoutBase(TestCase):
    def setUp(self):
        cache.clear()  # rate-limit counters
        self.api = APIClient()
        self.finance = staff("finance@example.com", "finance_admin")
        self.ops = staff("ops@example.com", "admin_staff")

    def add(self, product, size="M", quantity=1, api=None):
        res = (api or self.api).post("/api/v1/cart/items/", {"product_id": str(product.pk), "colour": "Black", "size": size,
                                                             "quantity": quantity}, format="json")
        self.assertEqual(res.status_code, 201, res.content)

    def quote(self, method="standard", city="Harare", api=None):
        return (api or self.api).post("/api/v1/checkout/quote/", {"city": city, "delivery_method": method}, format="json")

    def checkout(self, method="standard", expected=None, api=None, **over):
        api = api or self.api
        if expected is None:
            expected = self.quote(method, over.get("city", "Harare"), api).json()["total"]
        body = {**CONTACT, "delivery_method": method, "payment_method": "bank_transfer", "expected_total": str(expected), **over}
        return api.post("/api/v1/checkout/", body, format="json")

    def place(self, *args, **kw):
        res = self.checkout(*args, **kw)
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()["order"]

    def confirm(self, number, amount=None, user=None):
        order = Order.objects.get(number=number)
        payment = order.payments.get()
        api = APIClient()
        api.force_login(user or self.finance)
        return api.post(f"/api/v1/manage/payments/{payment.pk}/confirm/", {
            "amount_received": str(amount if amount is not None else order.total), "received_on": timezone.localdate().isoformat(),
            "bank_reference": "CBZ-88231"}, format="json")


class CheckoutTests(CheckoutBase):
    def test_options_list_only_working_payment_methods(self):
        body = self.api.get("/api/v1/checkout/options/").json()
        self.assertEqual([p["code"] for p in body["payment_methods"]], ["bank_transfer"], "Paynow stays off until configured")
        self.assertIn("Harare", body["cities"])
        express = next(m for m in body["delivery_methods"] if m["code"] == "express")
        self.assertEqual(express["cities"], ["Harare", "Chitungwiza"])

    def test_quote_and_order_totals_come_from_the_server(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress, quantity=2)
        q = self.quote().json()
        self.assertEqual((q["subtotal"], q["delivery_total"], q["total"]), (120.0, 8.0, 128.0))
        self.add(dress, size="S")
        q = self.quote().json()
        self.assertEqual((q["subtotal"], q["delivery_total"], q["total"], q["parts"][0]["free_delivery"]), (180.0, 0.0, 180.0, True))
        # The browser's totals are not trusted: a different expected total is refused and nothing is ordered.
        res = self.checkout(expected="1.00")
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "checkout_changed"))
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(record(dress).reserved, 0)

        order = self.place()
        self.assertEqual((order["status"], order["total"], order["stage"], order["email"]), ("awaiting_payment", 180.0, "placed",
                                                                                            "tariro@example.com"))
        self.assertEqual(order["payment"]["instructions"]["kind"], "bank_transfer")
        self.assertIn(order["payment"]["reference"], order["payment"]["instructions"]["message"])
        self.assertNotIn("unit_supplier_price", str(order), "customers never see supplier prices")
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 0, "the bag is emptied")
        # Stock is held, not sold.
        r = record(dress)
        self.assertEqual((r.on_hand, r.reserved, r.available), (5, 2, 3))

    def test_prices_are_snapshotted(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        number = self.place()["number"]
        pricing.set_price(dress, D("80"), D("104"))
        line = OrderLine.objects.get(suborder__order__number=number)
        self.assertEqual((line.unit_retail_price, line.unit_supplier_price, line.line_total), (D("60.00"), D("46.15"), D("60.00")))
        line.product_name = "Changed"
        with self.assertRaises(Exception):
            line.save()
        with self.assertRaises(DatabaseError), transaction.atomic():
            OrderLine.objects.filter(pk=line.pk).update(unit_retail_price=D("1"))

    def test_a_price_change_before_paying_stops_checkout(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        expected = self.quote().json()["total"]
        pricing.set_price(dress, D("50"), D("65"))
        res = self.checkout(expected=expected)
        self.assertEqual(res.status_code, 409)
        self.assertIn("Your bag changed", res.json()["error"]["message"])
        self.assertEqual(self.place()["total"], 73.0, "the shopper can go on at the new price")

    def test_validation(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        res = self.checkout(phone="12345")
        self.assertEqual(res.json()["error"]["fields"]["phone"], ["Enter a Zimbabwean mobile number, such as 077 123 4567."])
        res = self.checkout(method="express", city="Bulawayo", expected="68.00")
        self.assertEqual(res.json()["error"]["fields"]["delivery_method"], ["Harare next day isn’t available in Bulawayo."])
        res = self.checkout(city="Paris", expected="68.00")
        self.assertIn("city", res.json()["error"]["fields"])
        res = self.checkout(payment_method="paynow")
        self.assertEqual(res.json()["error"]["code"], "payment_method_unavailable")
        # Collection needs no address.
        order = self.place(method="collect", address_line1="", suburb="")
        self.assertEqual((order["is_collection"], order["delivery_total"], order["address_line1"]), (True, 0.0, ""))

    def test_empty_bag(self):
        res = self.checkout(expected="0")
        self.assertEqual(res.status_code, 409)

    def test_last_unit_cannot_be_held_twice(self):
        dress = f.product("Silk Dress", price="60", sizes=("M",), stock=1)
        other = APIClient()
        self.add(dress)
        self.add(dress, api=other)
        self.place()
        res = self.checkout(api=other)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(Order.objects.count(), 1)
        r = record(dress)
        self.assertEqual((r.on_hand, r.reserved), (1, 1))

    def test_a_failed_line_keeps_nothing(self):
        a = f.product("Silk Dress", price="60", sizes=("M",), stock=2)
        b = f.product("Wool Coat", price="200", sizes=("M",), stock=1)
        self.add(a)
        self.add(b)
        expected = self.quote().json()["total"]
        # Between the shopper's last look and paying, the coat sells in store.
        inventory.sell_in_store(record(b), 1, "POS-9", None)
        res = self.checkout(expected=expected)
        self.assertEqual(res.status_code, 409)
        self.assertEqual((Order.objects.count(), record(a).reserved, StockReservation.objects.count()), (0, 0, 0))


class PaymentAndFulfilmentTests(CheckoutBase):
    def test_scenario_b_online_sale(self):
        """Seller has 10 units; a customer buys 3; payment is verified; stock and the seller's view follow."""
        alice, bob = seller("alice@example.com"), seller("bob@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        f.product("Bob's Belt", price="20", sizes=("M",), stock=3, seller=bob)
        self.add(top, quantity=3)
        number = self.place(method="collect")["number"]
        self.assertEqual(record(top).available, 7, "held at once, so the till can't sell it")

        # Not paid yet: the seller doesn't see it as one to fulfil, and fulfilment is refused.
        sub = SellerOrder.objects.get(order__number=number)
        with self.assertRaises(services.OrderRuleBroken):
            services.advance(sub, "accept", self.ops)

        res = self.confirm(number)
        self.assertEqual((res.status_code, res.json()["status"], res.json()["order_status"]), (200, "verified", "paid"))
        r = record(top)
        self.assertEqual((r.on_hand, r.reserved, r.available), (7, 0, 7), "sold for good")
        self.assertEqual(StockReservation.objects.get().status, "completed")

        seller_api = APIClient()
        seller_api.force_login(alice)
        mine = seller_api.get("/api/v1/seller/orders/").json()["results"]
        self.assertEqual([(o["order_number"], o["paid"], o["status"], o["seller_payable"]) for o in mine],
                         [(number, True, "awaiting_stock", 30.0)])
        self.assertNotIn("unit_retail_price", str(mine), "sellers see what they are owed, not VEYRA's markup")
        seller_api.force_login(bob)
        self.assertEqual(seller_api.get("/api/v1/seller/orders/").json()["results"], [])
        self.assertEqual(seller_api.get(f"/api/v1/seller/orders/{sub.number}/").status_code, 404)
        self.api.force_login(User.objects.create_user("c@example.com", "pw"))
        self.assertEqual(self.api.get("/api/v1/seller/orders/").status_code, 403)

    def test_scenario_e_payment_records_who_is_owed_what(self):
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        self.add(top)
        number = self.place(method="collect")["number"]
        self.assertEqual(LedgerEntry.objects.count(), 0, "nothing is recorded until money arrives")
        self.confirm(number)
        b = ledger.balances()
        self.assertEqual((b[Account.CASH], b[Account.SELLER_PAYABLE], b[Account.MARKUP_REVENUE]), (D("13.00"), D("10.00"), D("3.00")))
        self.assertEqual(ledger.balances(seller=alice)[Account.SELLER_PAYABLE], D("10.00"))

        # Customer collection updates (the full settlement side of Scenario E is in apps/settlements/tests).
        sub = SellerOrder.objects.get()
        for step in ["accept", "ready", "deliver"]:
            services.advance(sub, step, self.ops)
        order = self.api.post("/api/v1/orders/track/", {"number": number, "email": "TARIRO@example.com"}, format="json").json()
        self.assertEqual(order["stage"], "delivered")
        self.assertEqual([e["kind"] for e in order["timeline"]],
                         ["placed", "payment_confirmed", "accepted", "ready", "delivered"])

    def test_scenario_f_three_sellers_one_payment(self):
        sellers = [seller(f"s{i}@example.com") for i in range(3)]
        pieces = [f.product(f"Piece {i}", price=str(40 + i * 10), sizes=("M",), stock=5, seller=s) for i, s in enumerate(sellers)]
        for p in pieces:
            self.add(p)
        q = self.quote().json()
        self.assertEqual([(p["subtotal"], p["delivery_fee"]) for p in q["parts"]], [(40.0, 8.0), (50.0, 8.0), (60.0, 8.0)])
        self.assertEqual(q["total"], 174.0, "each seller ships separately, so each part is charged delivery")
        order = self.place()
        self.assertEqual(len(order["shipments"]), 3)
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(sorted(s["number"][-1] for s in order["shipments"]), ["A", "B", "C"])
        self.confirm(order["number"])

        for s in sellers:
            api = APIClient()
            api.force_login(s)
            rows = api.get("/api/v1/seller/orders/").json()["results"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(len(rows[0]["lines"]), 1)
            self.assertEqual(ledger.balances(seller=s)[Account.SELLER_PAYABLE],
                             SellerOrder.objects.get(seller=s).seller_payable, "independent settlement per seller")

        # Each seller's shipment moves on its own; the order is "delivered" only when all are.
        subs = list(SellerOrder.objects.order_by("number"))
        services.advance(subs[0], "accept", self.ops)
        services.advance(subs[0], "dispatch", self.ops, "Courier Guy", "CG123")
        services.advance(subs[0], "deliver", self.ops)
        mine = self.api.get(f"/api/v1/orders/{order['number']}/").json()
        self.assertEqual([s["stage"] for s in mine["shipments"]], ["delivered", "confirmed", "confirmed"])
        self.assertEqual(mine["stage"], "confirmed")
        self.assertEqual(mine["shipments"][0]["tracking_reference"], "CG123")

        tx_total = LedgerEntry.objects.filter(transaction__order__number=order["number"])
        self.assertEqual(sum(e.debit for e in tx_total), sum(e.credit for e in tx_total))
        self.assertEqual(ledger.balances()[Account.DELIVERY_FEES], D("24.00"))

    def test_finance_confirmation_rules(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        number = self.place()["number"]
        res = self.confirm(number, amount="60.00")
        self.assertEqual(res.status_code, 400)
        self.assertIn("68.00", res.json()["error"]["message"])
        self.assertEqual(self.confirm(number, user=self.ops).status_code, 403, "only finance confirms money")
        self.assertEqual(self.confirm(number).status_code, 200)
        res = self.confirm(number)
        self.assertEqual((res.status_code, res.json()["error"]["message"]), (400, "This payment is already confirmed."))
        self.assertEqual(LedgerEntry.objects.filter(account=Account.CASH).count(), 1, "recorded once")
        # Paid orders can't be cancelled here.
        self.assertEqual(self.api.post(f"/api/v1/orders/{number}/cancel/").status_code, 400)

    def test_dispatch_needs_tracking(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        number = self.place()["number"]
        self.confirm(number)
        api = APIClient()
        api.force_login(self.ops)
        sub = SellerOrder.objects.get().number
        url = f"/api/v1/manage/orders/{number}/shipments/{sub}/"
        self.assertEqual(api.post(url + "dispatch/", {}, format="json").status_code, 400, "accept first")
        self.assertEqual(api.post(url + "accept/", {}, format="json").status_code, 200)
        res = api.post(url + "dispatch/", {}, format="json")
        self.assertEqual(res.json()["error"]["message"], "Enter the courier’s tracking reference.")
        res = api.post(url + "dispatch/", {"courier": "Courier Guy", "tracking_reference": "CG1"}, format="json")
        self.assertEqual(res.json()["shipments"][0]["status"], "dispatched")
        finance = APIClient()
        finance.force_login(self.finance)
        self.assertEqual(finance.post(url + "deliver/", {}, format="json").status_code, 403)


class CancelAndExpiryTests(CheckoutBase):
    def test_customer_cancels_unpaid_order(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress, quantity=2)
        number = self.place()["number"]
        res = self.api.post(f"/api/v1/orders/{number}/cancel/")
        self.assertEqual((res.status_code, res.json()["status"]), (200, "cancelled"))
        self.assertEqual(record(dress).reserved, 0)
        self.assertEqual(Payment.objects.get().status, "cancelled")
        # Someone else can't cancel it.
        self.assertEqual(APIClient().post(f"/api/v1/orders/{number}/cancel/").status_code, 404)

    def test_unpaid_orders_expire_and_release_stock(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress, quantity=2)
        number = self.place()["number"]
        self.assertEqual(services.expire_overdue(), 0)
        self.assertEqual(services.expire_overdue(timezone.now() + timedelta(hours=49)), 1)
        order = Order.objects.get()
        self.assertEqual((order.status, record(dress).reserved), ("expired", 0))
        self.assertEqual(StockReservation.objects.get().status, "expired")

        # The money arrives late, and the stock is still there: the order goes ahead.
        res = self.confirm(number)
        self.assertEqual(res.json()["order_status"], "paid")
        r = record(dress)
        self.assertEqual((r.on_hand, r.reserved), (3, 0))

    def test_late_payment_for_sold_stock_needs_attention(self):
        dress = f.product("Silk Dress", price="60", sizes=("M",), stock=1)
        self.add(dress)
        number = self.place()["number"]
        services.expire_overdue(timezone.now() + timedelta(hours=49))
        inventory.sell_in_store(record(dress), 1, "POS-2", None)
        res = self.confirm(number)
        self.assertEqual(res.json()["order_status"], "needs_attention")
        self.assertEqual(ledger.balances()[Account.REFUND_LIABILITY], D("68.00"), "owed back to the customer")
        self.assertEqual(record(dress).on_hand, 0, "never oversold")
        staff_view = APIClient()
        staff_view.force_login(self.ops)
        timeline = staff_view.get(f"/api/v1/manage/orders/{number}/").json()["timeline"]
        self.assertIn("Refund the customer", timeline[-1]["message"])
        customer_view = self.api.get(f"/api/v1/orders/{number}/").json()["timeline"]
        self.assertNotIn("attention", [e["kind"] for e in customer_view], "internal notes stay internal")


class OrderAccessTests(CheckoutBase):
    def test_guests_see_their_own_orders_and_track_by_email(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        number = self.place()["number"]
        self.assertEqual([o["number"] for o in self.api.get("/api/v1/orders/").json()["results"]], [number])
        stranger = APIClient()
        self.assertEqual(stranger.get("/api/v1/orders/").json()["results"], [])
        self.assertEqual(stranger.get(f"/api/v1/orders/{number}/").status_code, 404)
        res = stranger.post("/api/v1/orders/track/", {"number": number, "email": "wrong@example.com"}, format="json")
        self.assertEqual(res.status_code, 404)
        res = stranger.post("/api/v1/orders/track/", {"number": number[3:], "email": "tariro@example.com"}, format="json")
        self.assertEqual(res.json()["number"], number, "the VY- prefix is optional")

    def test_signed_in_orders_belong_to_the_account(self):
        me = User.objects.create_user("tariro@example.com", "pw")
        self.api.force_login(me)
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress)
        number = self.place()["number"]
        self.assertEqual(Order.objects.get().user, me)
        other = APIClient()
        other.force_login(User.objects.create_user("other@example.com", "pw"))
        self.assertEqual(other.get(f"/api/v1/orders/{number}/").status_code, 404)
        self.assertEqual(other.get("/api/v1/manage/orders/").status_code, 403)
        self.assertEqual(other.get("/api/v1/manage/payments/").status_code, 403)
        self.assertEqual(other.get("/api/v1/manage/ledger/").status_code, 403)


class ShippingTests(TestCase):
    def test_fee_precedence(self):
        from apps.shipping import services as shipping

        s = seller("s@example.com")
        std = DeliveryMethod.objects.get(code="standard")
        harare = DeliveryZone.objects.get(name="Harare metro")
        self.assertEqual(shipping.fee_for(std, "Mutare", s.pk, D("10")).amount, D("8.00"))
        DeliveryRate.objects.create(method=std, zone=harare, fee=D("4"))
        DeliveryRate.objects.create(method=std, seller=s, fee=D("6"))
        self.assertEqual(shipping.fee_for(std, "Harare", None, D("10")).amount, D("4.00"), "zone rate")
        self.assertEqual(shipping.fee_for(std, "Mutare", s.pk, D("10")).amount, D("6.00"), "seller rate")
        DeliveryRate.objects.create(method=std, zone=harare, seller=s, fee=D("3"))
        self.assertEqual(shipping.fee_for(std, "Harare", s.pk, D("10")).amount, D("3.00"), "seller in zone wins")
        fee = shipping.fee_for(std, "Harare", s.pk, D("150"))
        self.assertEqual((fee.amount, fee.free_by_threshold), (D("0.00"), True))

    def test_staff_edit_delivery_settings(self):
        api = APIClient()
        api.force_login(staff("ops@example.com", "admin_staff"))
        std = DeliveryMethod.objects.get(code="standard")
        res = api.patch(f"/api/v1/manage/delivery/methods/{std.pk}/", {"fee": "9.50"}, format="json")
        self.assertEqual((res.status_code, res.json()["fee"]), (200, 9.5))
        res = api.patch(f"/api/v1/manage/delivery/methods/{std.pk}/", {"min_days": 6}, format="json")
        self.assertEqual(res.status_code, 400)
        finance = APIClient()
        finance.force_login(staff("finance@example.com", "finance_admin"))
        self.assertEqual(finance.patch(f"/api/v1/manage/delivery/methods/{std.pk}/", {"fee": "1"}, format="json").status_code, 403)


class LedgerTests(TestCase):
    def test_unbalanced_postings_are_refused(self):
        with self.assertRaises(ledger.Unbalanced):
            ledger.post("adjustment", "bad", [ledger.Line(Account.CASH, debit=D("5"))])

    def test_entries_are_permanent_and_balance_at_commit(self):
        tx = ledger.post("adjustment", "ok", [ledger.Line(Account.CASH, debit=D("5")), ledger.Line(Account.DISCOUNTS, credit=D("5"))])
        entry = tx.entries.first()
        with self.assertRaises(Exception):
            entry.save()
        with self.assertRaises(DatabaseError), transaction.atomic():
            LedgerEntry.objects.filter(pk=entry.pk).update(debit=D("6"))
        with self.assertRaises(DatabaseError), transaction.atomic():
            LedgerEntry.objects.filter(pk=entry.pk).delete()
        # Even writing around post(), the database refuses an unbalanced transaction when it commits.
        with self.assertRaises(DatabaseError), transaction.atomic():
            LedgerEntry.objects.bulk_create([LedgerEntry(transaction=tx, account=Account.CASH, debit=D("1"))])
            with connection.cursor() as c:
                c.execute("SET CONSTRAINTS ALL IMMEDIATE")

    def test_reversal_mirrors(self):
        tx = ledger.post("adjustment", "ok", [ledger.Line(Account.CASH, debit=D("5")), ledger.Line(Account.DISCOUNTS, credit=D("5"))])
        ledger.reverse(tx, "undo")
        self.assertEqual(ledger.balances()[Account.CASH], D("0.00"))


class LapsedHoldTests(CheckoutBase):
    def test_payment_after_the_stock_hold_lapsed_takes_it_again(self):
        dress = f.product("Silk Dress", price="60", stock=5)
        self.add(dress, quantity=2)
        number = self.place()["number"]
        inventory.release_expired(timezone.now() + timedelta(days=3))  # the hold timed out; the order didn't expire yet
        self.assertEqual(record(dress).reserved, 0)
        self.assertEqual(self.confirm(number).json()["order_status"], "paid")
        r = record(dress)
        self.assertEqual((r.on_hand, r.reserved), (3, 0))


class SeedRemovalTests(CheckoutBase):
    def test_orders_keep_the_sample_catalogue_in_place(self):
        from io import StringIO

        from django.core.management import CommandError, call_command

        sample = f.product("Sample Dress", price="60", stock=5, is_seed=True)
        self.add(sample)
        self.place()
        with self.assertRaisesMessage(CommandError, "Orders are permanent records"):
            call_command("seed_catalogue", "--remove", stdout=StringIO())
        self.assertTrue(Order.objects.exists())


class RateLimitTests(CheckoutBase):
    def test_tracking_lookups_are_limited(self):
        for _ in range(20):
            self.api.post("/api/v1/orders/track/", {"number": "VY-000000", "email": "a@example.com"}, format="json")
        res = self.api.post("/api/v1/orders/track/", {"number": "VY-000000", "email": "a@example.com"}, format="json")
        self.assertEqual(res.status_code, 429, "order numbers can't be guessed by brute force")
