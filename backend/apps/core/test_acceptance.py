"""
Step 16 acceptance (Parts 21, 25 and 35). The customer journey runs end to end through the public API exactly as the
storefront calls it. The seller, administrator and $2 Edit journeys and Scenarios A to I have their own tests, listed in
docs/ACCEPTANCE.md; this file adds the customer journey and the analytics side of Scenario I.
"""

import re

from django.core import mail
from django.test.utils import override_settings
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.orders.models import SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, seller, staff
from apps.pos.tests.test_pos import variant
from apps.reviews.models import Review

PASSWORD = "Harare-Jacaranda-2026!"


def signed_in(user) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


@override_settings(TASKS_RUN_INLINE=True)
class CustomerJourney(CheckoutBase):
    """Register → Browse → Select product → Select colour and size → Add to cart → Checkout → Pay → View order →
    Track order → Review product."""

    def setUp(self):
        super().setUp()
        self.alice = seller("alice@example.com")
        self.dress = f.product("Noor Column Dress", price="60", supplier="45", colours=(("Black", "#111111"), ("Ivory", "#f4efe6")),
                               sizes=("S", "M"), stock=4, seller=self.alice)
        f.product("Court Sneaker", price="80", sizes=("40",), stock=3)

    def test_the_customer_journey(self):
        shopper = APIClient()

        # Register, and confirm the email address from the link that was sent.
        with self.captureOnCommitCallbacks(execute=True):
            res = shopper.post("/api/v1/auth/register/", {"first_name": "Tariro", "last_name": "Moyo", "email": "tariro@example.com",
                                                          "phone": "077 123 4567", "password": PASSWORD, "password_confirm": PASSWORD,
                                                          "accept_terms": True}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        link = next(m.body for m in mail.outbox if "verify-email" in m.body)
        uid, token = re.search(r"uid=([^&\s]+)&token=([^\s]+)", link).groups()
        self.assertEqual(shopper.post("/api/v1/auth/email/verify/", {"uid": uid, "token": token}, format="json").status_code, 200)
        self.assertTrue(shopper.get("/api/v1/auth/me/").json()["user"]["email_verified"])

        # Browse, search and filter real products.
        names = lambda **q: [p["name"] for p in shopper.get("/api/v1/catalogue/products/", q).json()["results"]]  # noqa: E731
        self.assertEqual(set(names()), {"Noor Column Dress", "Court Sneaker"})
        self.assertEqual(names(q="column"), ["Noor Column Dress"])
        self.assertEqual(names(colour="Ivory"), ["Noor Column Dress"])
        self.assertEqual(names(size="40"), ["Court Sneaker"])

        # Select the product, a colour and a size.
        detail = shopper.get(f"/api/v1/catalogue/products/{self.dress.slug}/").json()
        self.assertEqual([c["name"] for c in detail["colours"]], ["Black", "Ivory"])
        self.assertEqual(detail["price"], 60.0)

        # Add to bag and check out; the server prices the bag itself.
        self.add(self.dress, size="M", quantity=2, api=shopper)
        bag = shopper.get("/api/v1/cart/").json()
        self.assertEqual((bag["count"], bag["subtotal"]), (2, 120.0))
        tampered = self.checkout(method="collect", expected="1.00", api=shopper)
        self.assertEqual(tampered.status_code, 409, "a total the server didn't work out is refused")
        number = self.place(method="collect", api=shopper)["number"]

        # Pay: finance confirms the bank transfer.
        self.assertEqual(self.confirm(number).status_code, 200)

        # View the order.
        mine = shopper.get("/api/v1/orders/").json()["results"]
        self.assertEqual([(o["number"], o["status"]) for o in mine], [(number, "paid")])
        self.assertEqual(signed_in(staff("x@example.com")).get(f"/api/v1/orders/{number}/").status_code, 404,
                         "nobody else sees it")

        # The seller fulfils; the customer tracks each step.
        sub = SellerOrder.objects.get(order__number=number).number
        for step, body in (("confirm_stock", {}), ("accept", {}), ("ready", {}), ("deliver", {"received_by": "Tariro Moyo"})):
            res = signed_in(self.alice).post(f"/api/v1/seller/orders/{sub}/{step}/", body, format="json")
            self.assertEqual(res.status_code, 200, (step, res.content))
        tracked = APIClient().post("/api/v1/orders/track/", {"number": number, "email": "tariro@example.com"}, format="json").json()
        self.assertEqual([e["kind"] for e in tracked["timeline"]], ["placed", "payment_confirmed", "accepted", "ready", "delivered"])
        self.assertEqual(shopper.get(f"/api/v1/orders/{number}/").json()["shipments"][0]["status"], "delivered")

        # Review the product: allowed now it has arrived, published after moderation.
        self.assertTrue(shopper.get(f"/api/v1/account/review-eligibility/?product={self.dress.slug}").json()["can_review"])
        res = shopper.post("/api/v1/account/reviews/", {"product": self.dress.slug, "rating": 5, "title": "Perfect fit",
                                                        "body": "Beautiful weight, true to size and the black is a real black."}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        moderator = signed_in(staff("mod@example.com", "product_moderator"))
        self.assertEqual(moderator.post(f"/api/v1/manage/reviews/{res.json()['id']}/publish/").status_code, 200)
        self.assertEqual(Review.objects.get().status, "published")
        reviews = shopper.get(f"/api/v1/catalogue/products/{self.dress.slug}/reviews/").json()
        self.assertEqual((reviews["summary"]["count"], reviews["results"][0]["verified"]), (1, True))


class AnalyticsReflectReversals(CheckoutBase):
    """Scenario I, last line: analytics reflect a reversal correctly."""

    def test_till_reversal_and_online_refund(self):
        boss = signed_in(staff("boss@example.com", "super_admin"))
        alice = seller("alice@example.com")
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=alice)
        sale = signed_in(alice).post("/api/v1/seller/pos/transactions/", {
            "idempotency_key": "0c1d2e3f-4a5b-4c6d-8e7f-000000000001", "payment_method": "cash", "amount_tendered": "50",
            "lines": [{"variant_id": variant(top).pk, "quantity": 2, "unit_price": "13.00"}]}, format="json").json()
        summary = lambda: boss.get("/api/v1/manage/analytics/summary/", {"period": "7d"}).json()["totals"]  # noqa: E731
        self.assertEqual((summary()["pos_sales"]["value"], summary()["pos_units"]["value"]), (26.0, 2))
        res = signed_in(alice).post(f"/api/v1/seller/pos/transactions/{sale['number']}/reverse/",
                                    {"reason": "Wrong size", "stock": "restock", "confirm": True}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual((summary()["pos_sales"]["value"], summary()["pos_units"]["value"]), (0, 0), "a reversed till sale no longer counts")

        self.add(top)
        number = self.place(method="collect")["number"]
        self.assertEqual(self.confirm(number).status_code, 200)
        before = summary()
        self.assertEqual((before["online_sales"]["value"], before["markup_revenue"]["value"]), (13.0, 3.0))
        sub = SellerOrder.objects.get(order__number=number)
        line = sub.lines.get().pk
        res = signed_in(self.finance).post(f"/api/v1/manage/orders/{number}/shipments/{sub.number}/refund/",
                                           {"reason": "Customer changed their mind", "returns": {str(line): "sellable"}}, format="json")
        self.assertIn(res.status_code, (200, 201), res.content)
        after = summary()
        self.assertEqual(after["refunds"]["value"], 13.0)
        self.assertEqual(after["markup_revenue"]["value"], 0, "the markup is reversed in the ledger")
        self.assertEqual(after["online_sales"]["value"], 13.0, "gross sales stay as sold; the refund is shown beside them")
