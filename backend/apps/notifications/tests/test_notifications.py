"""Notifications fire at each order and approval step, follow people's email preferences, and reach the right staff."""

import logging

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.catalogue import services as catalogue
from apps.catalogue.models import ProductStatus
from apps.catalogue.tests import factories as f
from apps.notifications import alerts, services
from apps.notifications.models import Notification
from apps.orders.models import SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, seller, staff

User = get_user_model()


def client(user) -> APIClient:
    api = APIClient()
    api.force_login(user)
    return api


def kinds(user) -> list[str]:
    return list(user.notifications.order_by("pk").values_list("kind", flat=True))


class OrderJourneyTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.customer = User.objects.create_user("tariro@example.com", "pw", first_name="Tariro")
        self.api.force_login(self.customer)
        self.alice = seller("alice@example.com")
        self.top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=5, seller=self.alice)

    def step(self, sub, action, **body):
        with self.captureOnCommitCallbacks(execute=True):
            res = client(self.alice).post(f"/api/v1/seller/orders/{sub}/{action}/", body, format="json")
        self.assertEqual(res.status_code, 200, res.content)

    def test_every_order_step_tells_the_right_people(self):
        self.add(self.top, quantity=2)
        with self.captureOnCommitCallbacks(execute=True):
            number = self.place()["number"]
        placed = self.customer.notifications.get(kind="order.placed")
        self.assertEqual((placed.title, placed.link), (f"We’ve got your order {number}", f"/account/orders/{number}"))
        self.assertIn("Quote VYP-", placed.body, "how to pay is in the confirmation")
        self.assertEqual(mail.outbox[-1].to, ["tariro@example.com"])
        self.assertIn(f"/account/orders/{number}", mail.outbox[-1].alternatives[0][0], "the HTML email links to the order")
        # Two of five sold leaves three: the seller hears that the piece is running low.
        self.assertEqual(kinds(self.alice), ["seller.price_approved", "seller.low_stock"])

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.confirm(number).status_code, 200)
        self.assertIn("order.paid", kinds(self.customer))
        sub = SellerOrder.objects.get().number
        new = self.alice.notifications.get(kind="seller.new_order")
        self.assertEqual(new.link, f"/seller/orders/{sub}")
        self.assertNotIn("tariro", new.body.lower(), "the inbox doesn't repeat the customer's details")

        self.step(sub, "accept")
        self.step(sub, "dispatch", courier="Courier Guy", tracking_reference="CG-1")
        self.step(sub, "deliver", received_by="Gate guard")
        self.assertEqual(kinds(self.customer), ["order.placed", "order.paid", "order.dispatched", "order.delivered"])
        self.assertIn("CG-1", self.customer.notifications.get(kind="order.dispatched").body)

        line = SellerOrder.objects.get().lines.get()
        with self.captureOnCommitCallbacks(execute=True):
            res = client(self.finance).post(f"/api/v1/manage/orders/{number}/shipments/{sub}/refund/",
                                            {"reason": "Wrong size", "returns": {str(line.pk): "sellable"}}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(kinds(self.customer)[-1], "order.refund")

        # Every email went out through the queue and is marked sent.
        self.assertFalse(Notification.objects.exclude(kind__contains="price").exclude(email_status__in=["sent", "none"]).exists(),
                         list(Notification.objects.values_list("kind", "email_status")))

    def test_a_failed_payment_tells_the_customer_and_finance(self):
        self.add(self.top)
        number = self.place()["number"]
        payment = self.customer.orders.get(number=number).payments.get()
        with self.captureOnCommitCallbacks(execute=True):
            res = client(self.finance).post(f"/api/v1/manage/payments/{payment.pk}/fail/", {"reason": "No money arrived"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertIn("order.payment_failed", kinds(self.customer))
        self.assertTrue(self.finance.notifications.filter(kind="staff.payment_failed").exists())
        self.assertFalse(self.ops.notifications.filter(kind="staff.payment_failed").exists(), "only people who handle payments")

    def test_guests_are_emailed_without_an_inbox(self):
        self.api.logout()
        self.add(self.top)
        with self.captureOnCommitCallbacks(execute=True):
            self.place()
        n = Notification.objects.get(kind="order.placed")
        self.assertEqual((n.user, n.email, n.email_status), (None, "tariro@example.com", "sent"))


class ApprovalTests(CheckoutBase):
    def test_product_review_goes_to_moderators_and_back_to_the_seller(self):
        alice = seller("alice@example.com")
        mod = staff("mod@example.com", "product_moderator")
        dress = f.product("Silk Dress", status=ProductStatus.DRAFT, seller=alice)
        catalogue.transition(dress, "submit", alice)
        self.assertEqual(mod.notifications.filter(kind="staff.product_review").count(), 1)
        self.assertFalse(self.finance.notifications.exists())
        catalogue.transition(dress, "reject", mod, note="The back view is missing.")
        n = alice.notifications.get(kind="seller.product_rejected")
        self.assertIn("The back view is missing.", n.body)
        catalogue.transition(dress, "submit", alice)
        catalogue.transition(dress, "approve", mod)
        self.assertEqual(kinds(alice), ["seller.price_approved", "seller.product_rejected", "seller.product_approved"])


class InboxTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("ada@example.com", "pw", first_name="Ada")
        self.me = client(self.user)

    def test_list_unread_and_mark_read(self):
        for i in range(3):
            services.notify("order.paid", user=self.user, title=f"Paid {i}", body="Thanks.")
        services.notify("order.paid", user=self.ops, title="Not yours", body="x")
        page = self.me.get("/api/v1/account/notifications/").json()
        self.assertEqual(([n["title"] for n in page["results"]], page["unread"]), (["Paid 2", "Paid 1", "Paid 0"], 3))
        first = page["results"][0]["id"]
        self.assertEqual(self.me.post("/api/v1/account/notifications/read/", {"ids": [first]}, format="json").json(), {"unread": 2})
        self.assertEqual(len(self.me.get("/api/v1/account/notifications/?unread=1").json()["results"]), 2)
        self.assertEqual(self.me.post("/api/v1/account/notifications/read/", {}, format="json").json(), {"unread": 0})
        self.assertEqual(self.ops.notifications.get().read_at, None, "someone else's stay unread")
        self.assertEqual(APIClient().get("/api/v1/account/notifications/").status_code, 403)

    def test_preferences_switch_off_optional_email_only(self):
        prefs = {p["category"]: p for p in self.me.get("/api/v1/account/notification-preferences/").json()}
        self.assertEqual(set(prefs), {"account", "orders", "delivery", "support"}, "a customer sees customer categories only")
        self.assertFalse(prefs["orders"]["optional"])
        res = self.me.put("/api/v1/account/notification-preferences/", {"changes": {"delivery": False, "orders": False,
                                                                                    "staff_security": False}}, format="json")
        saved = {p["category"]: p["email"] for p in res.json()}
        self.assertEqual((saved["delivery"], saved["orders"]), (False, True), "orders can't be switched off")
        with self.captureOnCommitCallbacks(execute=True):
            services.notify("order.dispatched", user=self.user, title="On its way", body="x")
            services.notify("order.paid", user=self.user, title="Paid", body="x")
        self.assertEqual([m.subject for m in mail.outbox], ["Paid"])
        self.assertEqual(self.user.notifications.get(kind="order.dispatched").email_status, "off", "still in the inbox")

    def test_staff_see_the_categories_their_role_covers(self):
        cats = {p["category"] for p in client(self.finance).get("/api/v1/account/notification-preferences/").json()}
        self.assertTrue({"staff_payouts", "staff_payments"} <= cats)
        self.assertNotIn("staff_security", cats, "security alerts are for super admins")
        self.assertNotIn("staff_sellers", cats)

    def test_secret_links_are_emailed_but_never_stored(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post("/api/v1/auth/password/reset/", {"email": "ada@example.com"}, content_type="application/json")
        self.assertIn("/reset-password", mail.outbox[0].body)
        n = self.user.notifications.get(kind="account.password_reset")
        self.assertEqual(n.link, "")
        self.assertNotIn("reset-password", n.body)


class AlertTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.boss = staff("boss@example.com", "super_admin")

    def test_repeated_wrong_passwords_raise_one_security_alert(self):
        User.objects.create_user("ada@example.com", "right-pw")
        for _ in range(7):
            res = self.api.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": "wrong"}, format="json")
            if res.status_code == 429:
                break
        self.assertEqual(self.boss.notifications.filter(kind="staff.security").count(), 1)
        self.assertFalse(self.ops.notifications.filter(kind="staff.security").exists(), "super admins only")

    @override_settings(OPERATIONS_EMAIL="ops-inbox@example.com")
    def test_errors_become_one_system_alert(self):
        log = logging.getLogger("veyra.test")
        with self.captureOnCommitCallbacks(execute=True):
            for _ in range(3):
                log.error("Paynow refused the request")
        alerts_ = Notification.objects.filter(kind="staff.system_error")
        self.assertEqual(alerts_.filter(user=self.boss).count(), 1, "grouped, not one per error")
        self.assertTrue(alerts_.filter(user=None, email="ops-inbox@example.com").exists(), "operations get a copy")
        self.assertIn("Paynow refused the request", alerts_.first().title)

    def test_alerts_never_break_the_caller(self):
        alerts.security("x", "y")
        with self.assertLogs("veyra.alerts.fallback", "ERROR"):
            alerts._send("staff.unknown", "t", "b")  # an unknown kind is logged, not raised
