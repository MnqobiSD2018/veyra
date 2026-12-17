from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import DatabaseError, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.inventory.models import InventoryMovement
from apps.ledger import services as ledger
from apps.ledger.models import Account
from apps.orders.models import Order, SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, record, seller, staff
from apps.payments.models import Refund
from apps.settlements.models import Payout, PayoutAccount, Settlement, SettlementPolicy
from apps.sellers.models import SellerProfile
from apps.stores.models import StoreMember

User = get_user_model()
D = Decimal
TODAY = lambda: timezone.localdate().isoformat()  # noqa: E731


def client(user):
    api = APIClient()
    api.force_login(user)
    return api


class SettlementBase(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.finance2 = staff("finance2@example.com", "finance_admin")  # a second person, to verify details
        self.boss = staff("boss@example.com", "super_admin")

    def paid_order(self, *products, method="collect"):
        for p in products:
            self.add(p)
        number = self.place(method=method)["number"]
        self.assertEqual(self.confirm(number).status_code, 200)
        return number

    def details(self, who, number="62011234567", verify=True):
        res = client(who).post("/api/v1/seller/finance/account/", {"method": "bank_transfer", "account_name": "Alice Moyo",
                                                                   "bank_name": "CBZ", "branch": "Avondale", "number": number}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        if verify:
            ok = client(self.finance2).post(f"/api/v1/manage/payout-accounts/{res.json()['id']}/verify/", {}, format="json")
            self.assertEqual(ok.status_code, 200, ok.content)
        return res.json()

    def step(self, who, sub, step, **body):
        return client(who).post(f"/api/v1/seller/orders/{sub}/{step}/", body, format="json")

    def settlement(self, sub_number) -> Settlement:
        return Settlement.objects.get(suborder__number=sub_number, kind="payable")


class ScenarioE(SettlementBase):
    def test_customer_payment_and_supplier_settlement(self):
        """$13 sale: VEYRA verifies $13, owes the seller $10 and keeps $3; the seller confirms and accepts; finance releases
        and records the real $10 payout; the seller sees it all and fulfils; the customer gets updates."""
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        self.add(top)
        number = self.place(method="collect")["number"]
        sub = SellerOrder.objects.get(order__number=number).number
        self.assertEqual(self.settlement(sub).status, "awaiting_payment")

        with self.captureOnCommitCallbacks(execute=True):
            self.confirm(number)
        b = ledger.balances()
        self.assertEqual((b[Account.CASH], b[Account.SELLER_PAYABLE], b[Account.MARKUP_REVENUE]), (D("13.00"), D("10.00"), D("3.00")))
        self.assertEqual(self.settlement(sub).status, "awaiting_stock")
        self.assertTrue(any(sub in m.subject for m in mail.outbox), "the seller is told about the new order")

        seller_api = client(alice)
        mine = seller_api.get(f"/api/v1/seller/orders/{sub}/").json()
        self.assertEqual((mine["status"], mine["settlement"]["status"], mine["seller_payable"]), ("awaiting_stock", "awaiting_stock", 10.0))
        self.assertEqual(mine["delivery"]["phone"], "0771234567", "the seller gets what they need to fulfil")
        self.assertEqual(mine["actions"], ["confirm_stock", "accept", "report"])
        self.assertIsNotNone(mine["dispatch_by"])

        fin = client(self.finance)
        st = self.settlement(sub)
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/").status_code, 400, "not released yet")

        self.assertEqual(self.step(alice, sub, "confirm_stock").json()["settlement"]["status"], "awaiting_acceptance")
        self.assertEqual(self.step(alice, sub, "accept").json()["settlement"]["status"], "ready")

        # Ready, but the safeguards still stop approval until payout details are verified.
        detail = fin.get(f"/api/v1/manage/settlements/{st.pk}/").json()
        self.assertEqual([c["key"] for c in detail["checks"] if not c["ok"]], ["payout_details"])
        res = fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("payout details verified", res.json()["error"]["message"])

        acct = self.details(alice, verify=False)
        self.assertEqual(acct["number"], "•••• 4567", "masked, even to the seller")
        self.assertNotIn("62011234567", str(PayoutAccount.objects.values_list("number_sealed", flat=True)), "encrypted at rest")
        self.assertEqual(client(self.finance2).post(f"/api/v1/manage/payout-accounts/{acct['id']}/verify/", {}, format="json").status_code, 200)
        self.assertEqual(client(self.ops).post(f"/api/v1/manage/payout-accounts/{acct['id']}/reveal/").status_code, 403)
        with self.assertLogs("veyra.audit", "INFO"):
            self.assertEqual(fin.post(f"/api/v1/manage/payout-accounts/{acct['id']}/reveal/").json()["number"], "62011234567")

        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/").json()["status"], "pending")
        overview = seller_api.get("/api/v1/seller/finance/").json()
        self.assertEqual((overview["balances"]["available"], overview["can_request"]), (10.0, True))

        payout = seller_api.post("/api/v1/seller/finance/payouts/").json()
        self.assertEqual((payout["status"], payout["amount"], payout["settlements"]), ("requested", 10.0, [sub]))
        self.assertEqual(self.finance.notifications.filter(kind="staff.payout_request").count(), 1, "finance is told")
        pid = Payout.objects.get().pk
        # Paying needs an approved payout and the real transfer's details.
        pay = {"amount": "10.00", "method": "bank_transfer", "reference": "CBZ-TRF-5521", "paid_on": TODAY()}
        self.assertEqual(fin.post(f"/api/v1/manage/payouts/{pid}/pay/", pay, format="json").status_code, 400)
        self.assertEqual(fin.post(f"/api/v1/manage/payouts/{pid}/approve/").json()["status"], "approved")
        for bad in [{**pay, "amount": "9.00"}, {**pay, "reference": " "}, {**pay, "paid_on": (timezone.localdate() + timedelta(days=2)).isoformat()}]:
            self.assertEqual(fin.post(f"/api/v1/manage/payouts/{pid}/pay/", bad, format="json").status_code, 400, bad)
        self.assertEqual(Payout.objects.get().status, "approved", "never marked paid without the real details")
        self.assertEqual(client(self.ops).post(f"/api/v1/manage/payouts/{pid}/pay/", pay, format="json").status_code, 403)
        paid = fin.post(f"/api/v1/manage/payouts/{pid}/pay/", pay, format="json").json()
        self.assertEqual((paid["status"], paid["reference"], paid["paid_by"]), ("paid", "CBZ-TRF-5521", "finance@example.com"))
        self.assertEqual([n.title for n in alice.notifications.filter(kind="seller.payout").order_by("pk")],
                         [f"Payout {paid['number']} {w}" for w in ["requested", "approved", "sent"]])
        b = ledger.balances()
        self.assertEqual((b[Account.CASH], b[Account.SELLER_PAYABLE], b[Account.MARKUP_REVENUE]), (D("3.00"), D("0.00"), D("3.00")))

        # The seller sees the settlement as paid, with the reference.
        rows = seller_api.get("/api/v1/seller/finance/settlements/").json()["results"]
        self.assertEqual([(r["shipment"], r["status"], r["payout_number"]) for r in rows], [(sub, "paid", paid["number"])])
        self.assertEqual(seller_api.get("/api/v1/seller/finance/").json()["balances"]["paid"], 10.0)
        self.assertNotIn("markup", str(rows))

        # A paid payout is final, even to the database.
        with self.assertRaises(DatabaseError), transaction.atomic():
            Payout.objects.filter(pk=pid).update(amount=D("1"))

        # The seller fulfils; a seller can't simply say it arrived.
        self.assertEqual(self.step(alice, sub, "ready").status_code, 200)
        res = self.step(alice, sub, "deliver")
        self.assertEqual(res.json()["error"]["message"], "Enter the name of the person who collected it.")
        done = self.step(alice, sub, "deliver", received_by="Tariro Moyo").json()
        self.assertEqual((done["status"], done["received_by"], done["delivery"]), ("delivered", "Tariro Moyo", None),
                         "the customer's details are hidden once the parcel is delivered")
        order = self.api.post("/api/v1/orders/track/", {"number": number, "email": "tariro@example.com"}, format="json").json()
        self.assertEqual([e["kind"] for e in order["timeline"]], ["placed", "payment_confirmed", "accepted", "ready", "delivered"])
        self.assertEqual(order["shipments"][0]["received_by"], "Tariro Moyo")

    def test_delivery_steps_for_a_courier_order(self):
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        number = self.paid_order(top, method="standard")
        sub = SellerOrder.objects.get().number
        self.step(alice, sub, "accept")
        self.assertEqual(self.step(alice, sub, "dispatch").json()["error"]["message"], "Enter the courier’s tracking reference.")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.step(alice, sub, "dispatch", courier="Courier Guy", tracking_reference="CG-1").status_code, 200)
        self.assertTrue(any("on its way" in m.body for m in mail.outbox), "the customer is told it was dispatched")
        self.assertEqual(self.step(alice, sub, "delivery_failed").json()["error"]["message"], "Say what happened.")
        self.assertEqual(self.step(alice, sub, "delivery_failed", note="Nobody home").json()["status"], "delivery_failed")
        self.assertEqual(self.step(alice, sub, "dispatch", courier="Courier Guy", tracking_reference="CG-2").json()["status"], "dispatched")
        self.assertEqual(self.step(alice, sub, "deliver", received_by="Gate guard").json()["status"], "delivered")
        self.assertEqual(self.step(alice, sub, "deliver", received_by="x").status_code, 400, "no step twice")
        mine = self.api.get(f"/api/v1/orders/{number}/").json()
        self.assertEqual(mine["stage"], "delivered")


class ScenarioF(SettlementBase):
    def test_three_sellers_settle_and_fulfil_independently(self):
        sellers = [seller(f"s{i}@example.com") for i in range(3)]
        pieces = [f.product(f"Piece {i}", price="26", supplier="20", sizes=("M",), stock=5, seller=s) for i, s in enumerate(sellers)]
        number = self.paid_order(*pieces, method="standard")
        self.assertEqual(Settlement.objects.count(), 3)
        subs = {s.seller_id: s.number for s in SellerOrder.objects.all()}

        for s in sellers:
            rows = client(s).get("/api/v1/seller/orders/").json()
            self.assertEqual([r["number"] for r in rows["results"]], [subs[s.pk]], "each seller sees only their own")
            self.assertEqual(rows["counts"]["new"], 1)
            self.assertEqual(rows["counts"]["problems"], 0)
            other = next(n for pk, n in subs.items() if pk != s.pk)
            self.assertEqual(self.step(s, other, "accept").status_code, 404, "and can't act on another's")

        # Only the first seller moves: only their settlement is released and paid.
        first = sellers[0]
        self.details(first)
        self.step(first, subs[first.pk], "accept")
        fin = client(self.finance)
        st = self.settlement(subs[first.pk])
        fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/")
        res = fin.post("/api/v1/manage/payouts/", {"seller": first.email}, format="json")
        self.assertEqual((res.status_code, res.json()["status"]), (201, "approved"))
        fin.post(f"/api/v1/manage/payouts/{res.json()['id']}/pay/", {"amount": "20.00", "method": "bank_transfer",
                                                                     "reference": "R1", "paid_on": TODAY()}, format="json")
        self.assertEqual(sorted(Settlement.objects.values_list("status", flat=True)), ["awaiting_stock", "awaiting_stock", "paid"])
        self.assertEqual(ledger.balances(seller=first)[Account.SELLER_PAYABLE], D("0.00"))
        self.assertEqual(ledger.balances(seller=sellers[1])[Account.SELLER_PAYABLE], D("20.00"))
        self.assertEqual(fin.post("/api/v1/manage/payouts/", {"seller": sellers[1].email}, format="json").status_code, 400,
                         "nothing approved for the second seller yet")

        order = self.api.get(f"/api/v1/orders/{number}/").json()
        self.assertEqual([s["stage"] for s in order["shipments"]], ["processing", "confirmed", "confirmed"])


class ScenarioI(SettlementBase):
    def test_online_refund_and_return(self):
        """Refunded through the authorised process: the money owed back is recorded, stock comes back only if sellable,
        movements are recorded, and the seller's unpaid settlement is reversed."""
        alice = seller("alice@example.com")
        dress = f.product("Silk Dress", price="26", supplier="20", sizes=("S", "M"), stock=5, seller=alice)
        self.add(dress, size="S")
        self.add(dress, size="M")
        number = self.place(method="standard")["number"]
        self.confirm(number)
        sub = SellerOrder.objects.get()
        sub_api = client(alice)
        sub_api.post(f"/api/v1/seller/orders/{sub.number}/accept/", {}, format="json")
        sub_api.post(f"/api/v1/seller/orders/{sub.number}/dispatch/", {"courier": "CG", "tracking_reference": "CG9"}, format="json")
        sub_api.post(f"/api/v1/seller/orders/{sub.number}/deliver/", {"received_by": "Tariro"}, format="json")
        self.assertEqual((record(dress, "S").on_hand, record(dress, "M").on_hand), (4, 4))

        lines = {l.size: l.pk for l in sub.lines.all()}
        url = f"/api/v1/manage/orders/{number}/shipments/{sub.number}/refund/"
        body = {"reason": "Customer returned both, one torn", "returns": {str(lines["S"]): "sellable", str(lines["M"]): "damaged"}}
        self.assertEqual(client(self.ops).post(url, body, format="json").status_code, 403, "refunds need refunds.process")
        self.assertEqual(client(self.finance).post(url, {**body, "returns": {str(lines["S"]): "sellable"}}, format="json").status_code, 400,
                         "every piece must be accounted for")
        res = client(self.finance).post(url, body, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual((res.json()["status"], res.json()["shipments"][0]["status"]), ("refunded", "returned"))

        s, m = record(dress, "S"), record(dress, "M")
        self.assertEqual((s.on_hand, m.on_hand, m.damaged), (5, 4, 1), "only the sellable piece goes back on sale")
        self.assertEqual(InventoryMovement.objects.filter(reference=sub.number, movement_type="returned").count(), 2)

        b = ledger.balances()
        total = D("52.00") + sub.delivery_fee
        self.assertEqual((b[Account.REFUND_LIABILITY], b[Account.SELLER_PAYABLE], b[Account.MARKUP_REVENUE], b[Account.CASH]),
                         (total, D("0.00"), D("0.00"), total), "owed back, not yet paid")
        self.assertEqual(self.settlement(sub.number).status, "reversed")
        self.assertEqual(client(self.finance).post(url, body, format="json").status_code, 400, "only once")

        refund = Refund.objects.get()
        pay = f"/api/v1/manage/refunds/{refund.pk}/pay/"
        self.assertEqual(client(self.finance).post(pay, {"amount": str(total), "method": "Bank transfer", "reference": " ",
                                                         "paid_on": TODAY()}, format="json").status_code, 400)
        res = client(self.finance).post(pay, {"amount": str(total), "method": "Bank transfer", "reference": "CBZ-RF-1",
                                              "paid_on": TODAY()}, format="json")
        self.assertEqual(res.json()["status"], "paid")
        b = ledger.balances()
        self.assertEqual((b[Account.REFUND_LIABILITY], b[Account.CASH]), (D("0.00"), D("0.00")))
        mine = self.api.get(f"/api/v1/orders/{number}/").json()
        self.assertEqual(mine["refunds"][0]["status"], "paid")
        self.assertIn("refund_paid", [e["kind"] for e in mine["timeline"]])
        with self.assertRaises(DatabaseError), transaction.atomic():
            Refund.objects.filter(pk=refund.pk).update(reference="changed")

    def test_refund_after_the_seller_was_paid_is_recovered_from_the_next_payout(self):
        alice = seller("alice@example.com")
        a = f.product("Top A", price="26", supplier="20", sizes=("M",), stock=5, seller=alice)
        b = f.product("Top B", price="39", supplier="30", sizes=("M",), stock=5, seller=alice)
        self.details(alice)
        fin = client(self.finance)

        first = self.paid_order(a)
        sub1 = SellerOrder.objects.get(order__number=first).number
        self.step(alice, sub1, "accept")
        fin.post(f"/api/v1/manage/settlements/{self.settlement(sub1).pk}/approve/")
        p = fin.post("/api/v1/manage/payouts/", {"seller": alice.email}, format="json").json()
        fin.post(f"/api/v1/manage/payouts/{p['id']}/pay/", {"amount": "20.00", "method": "bank_transfer", "reference": "P1",
                                                            "paid_on": TODAY()}, format="json")
        line = SellerOrder.objects.get(number=sub1).lines.get()
        fin.post(f"/api/v1/manage/orders/{first}/shipments/{sub1}/refund/",
                 {"reason": "Faulty", "returns": {str(line.pk): "not_returned"}}, format="json")
        self.assertEqual(self.settlement(sub1).status, "paid", "a paid settlement stays as it was")
        self.assertEqual(ledger.balances(seller=alice)[Account.SELLER_PAYABLE], D("-20.00"), "the seller now owes it back")

        second = self.paid_order(b)
        sub2 = SellerOrder.objects.get(order__number=second).number
        self.step(alice, sub2, "accept")
        fin.post(f"/api/v1/manage/settlements/{self.settlement(sub2).pk}/approve/")
        self.assertEqual(client(alice).get("/api/v1/seller/finance/").json()["balances"]["available"], 10.0, "30 owed less 20 recovered")
        p2 = fin.post("/api/v1/manage/payouts/", {"seller": alice.email}, format="json").json()
        self.assertEqual(p2["amount"], 10.0)
        fin.post(f"/api/v1/manage/payouts/{p2['id']}/pay/", {"amount": "10.00", "method": "bank_transfer", "reference": "P2",
                                                             "paid_on": TODAY()}, format="json")
        self.assertEqual(ledger.balances(seller=alice)[Account.SELLER_PAYABLE], D("0.00"))


class SafeguardTests(SettlementBase):
    def setUp(self):
        super().setUp()
        self.alice = seller("alice@example.com")
        self.top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=self.alice)
        self.details(self.alice)

    def accepted(self):
        number = self.paid_order(self.top)
        sub = SellerOrder.objects.get(order__number=number).number
        self.step(self.alice, sub, "accept")
        return number, sub

    def test_a_customer_problem_holds_the_settlement_until_resolved(self):
        number, sub = self.accepted()
        fin = client(self.finance)
        st = self.settlement(sub)
        fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/")
        payout = fin.post("/api/v1/manage/payouts/", {"seller": self.alice.email}, format="json").json()

        res = self.api.post(f"/api/v1/orders/{number}/shipments/{sub}/report/", {"kind": "damaged", "message": "Wrong colour"}, format="json")
        self.assertEqual(res.json()["shipments"][0]["open_problem"], "Arrived damaged or wrong")
        st.refresh_from_db()
        self.assertEqual((st.status, st.payout_id), ("disputed", None), "taken out of the unpaid payout")
        self.assertEqual(Payout.objects.get(pk=payout["id"]).status, "rejected")
        self.assertEqual(self.api.post(f"/api/v1/orders/{number}/shipments/{sub}/report/", {"kind": "other", "message": "x"},
                                       format="json").status_code, 400, "one open problem at a time")

        # A guest, or the customer on another device, reports with the order number and email, like tracking.
        stranger = APIClient()
        body = {"number": number, "email": "nobody@example.com", "shipment": sub, "kind": "missing", "message": "Not here"}
        self.assertEqual(stranger.post("/api/v1/orders/track/report/", body, format="json").status_code, 404)
        res = stranger.post("/api/v1/orders/track/report/", {**body, "email": "TARIRO@example.com"}, format="json")
        self.assertEqual(res.status_code, 400, "one open problem at a time, from any device")
        issue = client(self.ops).get("/api/v1/manage/issues/?open=1").json()["results"][0]
        self.assertEqual(issue["shipment"], sub)
        client(self.ops).post(f"/api/v1/manage/issues/{issue['id']}/resolve/", {"resolution": "Exchanged"}, format="json")
        self.assertEqual(self.settlement(sub).status, "ready", "needs approving again")

    def test_seller_cannot_fulfil(self):
        number = self.paid_order(self.top)
        sub = SellerOrder.objects.get().number
        res = self.step(self.alice, sub, "report", kind="cannot_fulfil", message="Damaged in the store")
        self.assertEqual(res.json()["settlement"]["status"], "disputed")
        problems = client(self.alice).get("/api/v1/seller/orders/?tab=problems").json()
        self.assertEqual(([r["number"] for r in problems["results"]], problems["counts"]["problems"]), ([sub], 1))
        self.assertNotIn("report", res.json()["actions"])
        self.assertEqual(self.step(self.alice, sub, "report", kind="missing", message="x").status_code, 400)
        timeline = self.api.get(f"/api/v1/orders/{number}/").json()["timeline"]
        self.assertNotIn("issue", [e["kind"] for e in timeline], "the seller's report is for VEYRA, not the customer")

    def test_hold_reject_release(self):
        _, sub = self.accepted()
        fin = client(self.finance)
        st = self.settlement(sub)
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/hold/", {"reason": " "}, format="json").status_code, 400)
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/hold/", {"reason": "Fraud check"}, format="json").json()["status"], "on_hold")
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/approve/").status_code, 400)
        self.step(self.alice, sub, "ready")
        self.assertEqual(self.settlement(sub).status, "on_hold", "people's decisions stay")
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/reject/", {"reason": "Seller unverified"}, format="json").json()["status"], "failed")
        self.assertEqual(fin.post(f"/api/v1/manage/settlements/{st.pk}/release/").json()["status"], "ready")
        self.assertEqual(client(self.ops).post(f"/api/v1/manage/settlements/{st.pk}/approve/").status_code, 403)

    def test_cancelled_and_unpaid_orders_are_never_payable(self):
        self.add(self.top)
        number = self.place(method="collect")["number"]
        sub = SellerOrder.objects.get().number
        self.assertEqual(client(self.finance).post(f"/api/v1/manage/settlements/{self.settlement(sub).pk}/approve/").status_code, 400)
        self.api.post(f"/api/v1/orders/{number}/cancel/")
        self.assertEqual(self.settlement(sub).status, "cancelled")
        self.assertEqual(client(self.alice).get("/api/v1/seller/finance/settlements/").json()["results"], [])

    def test_policy_decides_when_settlements_are_released(self):
        number = self.paid_order(self.top, method="standard")
        sub = SellerOrder.objects.get().number
        boss = client(self.boss)
        self.assertEqual(client(self.finance).put("/api/v1/manage/settlement-policy/", {"release_after": "delivered"},
                                                  format="json").status_code, 403, "a Super Admin setting")
        res = boss.put("/api/v1/manage/settlement-policy/", {"release_after": "stock_confirmed"}, format="json")
        self.assertEqual(res.json()["release_after"], "stock_confirmed")
        self.step(self.alice, sub, "confirm_stock")
        self.assertEqual(self.settlement(sub).status, "ready", "released before acceptance")

        boss.put("/api/v1/manage/settlement-policy/", {"release_after": "delivered"}, format="json")
        self.assertEqual(self.settlement(sub).status, "awaiting_acceptance", "re-checked when the policy changes")
        self.step(self.alice, sub, "accept")
        self.step(self.alice, sub, "dispatch", courier="CG", tracking_reference="1")
        self.assertEqual(self.settlement(sub).status, "awaiting_delivery")
        self.step(self.alice, sub, "deliver", received_by="Tariro")
        self.assertEqual(self.settlement(sub).status, "ready")

    def test_new_payout_details_need_someone_else_to_verify_them(self):
        old = PayoutAccount.objects.get(status="verified")
        new = self.details(self.alice, number="62019999999", verify=False)
        self.assertEqual(PayoutAccount.objects.get(status="verified"), old, "old details stay in use until the new ones are checked")
        overview = client(self.alice).get("/api/v1/seller/finance/").json()
        self.assertEqual((overview["account"]["number"], overview["pending_account"]["number"]), ("•••• 4567", "•••• 9999"))
        res = client(self.finance).post(f"/api/v1/manage/payout-accounts/{new['id']}/reject/", {"note": ""}, format="json")
        self.assertEqual(res.status_code, 400, "a rejection says why")
        bad = client(self.alice).post("/api/v1/seller/finance/account/", {"method": "mobile_money", "account_name": "A", "number": "123"},
                                      format="json")
        self.assertEqual(set(bad.json()["error"]["fields"]), {"mobile_provider", "number"})

    def test_paid_needs_the_checks_to_still_pass(self):
        number, sub = self.accepted()
        fin = client(self.finance)
        fin.post(f"/api/v1/manage/settlements/{self.settlement(sub).pk}/approve/")
        payout = fin.post("/api/v1/manage/payouts/", {"seller": self.alice.email}, format="json").json()
        SellerProfile.objects.filter(user=self.alice).update(status="suspended")  # the seller is suspended in between
        res = fin.post(f"/api/v1/manage/payouts/{payout['id']}/pay/", {"amount": "10.00", "method": "bank_transfer",
                                                                       "reference": "X", "paid_on": TODAY()}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("seller is approved and not suspended", res.json()["error"]["message"])
        self.assertEqual(fin.post(f"/api/v1/manage/payouts/{payout['id']}/fail/", {"reason": "Seller suspended"},
                                  format="json").json()["status"], "failed")
        self.assertEqual(self.settlement(sub).payout_id, None, "available again for a later payout")


class StoreRoleTests(SettlementBase):
    def member(self, store, role):
        user = User.objects.create_user(f"{role}@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(user=user, store=store, role=role, added_by=store)
        return user

    def test_who_in_the_store_sees_orders_and_money(self):
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        self.paid_order(top)
        sub = SellerOrder.objects.get().number
        manager, cashier = self.member(alice, "manager"), self.member(alice, "cashier")
        self.assertEqual(self.step(manager, sub, "accept").status_code, 200, "managers fulfil online orders")
        self.assertEqual(client(cashier).get("/api/v1/seller/orders/").status_code, 403)
        self.assertEqual(client(manager).get("/api/v1/seller/finance/").status_code, 403, "money is for the owner")
        self.assertEqual(client(cashier).get("/api/v1/seller/finance/payouts/").status_code, 403)
        customer = User.objects.create_user("c@example.com", "pw")
        self.assertEqual(client(customer).get("/api/v1/seller/orders/").status_code, 403)
        self.assertEqual(client(customer).get("/api/v1/manage/settlements/").status_code, 403)

    def test_late_payment_refund(self):
        dress = f.product("Silk Dress", price="60", stock=1)
        self.add(dress)
        number = self.place()["number"]
        order = Order.objects.get(number=number)
        Order.objects.filter(pk=order.pk).update(payment_due_at=timezone.now() - timedelta(minutes=1))
        from apps.orders import services
        services.expire_overdue()
        other = APIClient()
        self.add(dress, api=other)
        self.place(api=other)  # the last piece goes to someone else
        self.confirm(number)
        self.assertEqual(Order.objects.get(number=number).status, "needs_attention")
        fin = client(self.finance)
        res = fin.post(f"/api/v1/manage/orders/{number}/refund-payment/", {}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        refund = Refund.objects.get(order__number=number)
        fin.post(f"/api/v1/manage/refunds/{refund.pk}/pay/", {"amount": str(refund.amount), "method": "EcoCash", "reference": "MP1",
                                                              "paid_on": TODAY()}, format="json")
        self.assertEqual(Order.objects.get(number=number).status, "refunded")
        self.assertEqual(ledger.balances(transaction__order__number=number)[Account.REFUND_LIABILITY], D("0.00"))
