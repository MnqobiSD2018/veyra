"""Webhook handling, tested with a stand-in provider (no real provider is configured yet)."""

from decimal import Decimal
from unittest import mock

from rest_framework.test import APIClient

from apps.ledger.models import Account, LedgerEntry
from apps.orders.models import Order
from apps.orders.tests.test_checkout import CheckoutBase
from apps.catalogue.tests import factories as f
from apps.payments import providers
from apps.payments.models import Payment, WebhookEvent


class FakeGateway(providers.Provider):
    """Signs notifications with a shared secret and answers status checks from `self.ledger`."""

    code = "fakepay"
    name = "Test gateway"
    secret = "test-signing-secret"

    def __init__(self):
        self.ledger: dict[str, Decimal] = {}

    def is_configured(self):
        return True

    def start(self, payment):
        return {"kind": "redirect", "message": "Pay on the gateway's page."}

    def parse_notification(self, request):
        if request.headers.get("X-Signature") != self.secret:
            raise providers.BadNotification()
        d = request.data
        return providers.Notice(dedupe_key=d["event_id"], payment_reference=d["reference"], claims_paid=d["status"] == "paid",
                                amount=Decimal(d["amount"]), provider_reference=d.get("txn", ""), payload=dict(d))

    def confirm(self, payment):
        paid = payment.reference in self.ledger
        return providers.Confirmation(paid=paid, amount=self.ledger.get(payment.reference), provider_reference="TXN-1")


class WebhookTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.gateway = FakeGateway()
        patcher = mock.patch.dict(providers.REGISTRY, {"fakepay": self.gateway})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.add(f.product("Silk Dress", price="60", stock=5))
        self.number = self.place(payment_method="fakepay")["number"]
        self.payment = Payment.objects.get()

    def notify(self, event_id="evt-1", status="paid", amount=None, signature=FakeGateway.secret):
        return APIClient().post("/api/v1/payments/webhooks/fakepay/", {
            "event_id": event_id, "reference": self.payment.reference, "status": status,
            "amount": str(amount or self.payment.amount)}, format="json", HTTP_X_SIGNATURE=signature)

    def test_unsigned_notifications_are_refused(self):
        self.assertEqual(self.notify(signature="forged").status_code, 400)
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_a_notification_alone_never_marks_an_order_paid(self):
        res = self.notify()
        self.assertEqual(res.json()["outcome"], "provider says not paid")
        self.assertEqual(Order.objects.get().status, "awaiting_payment")

    def test_verified_payment_and_replay(self):
        self.gateway.ledger[self.payment.reference] = self.payment.amount
        self.assertEqual(self.notify().json()["outcome"], "verified")
        self.assertEqual(Order.objects.get().status, "paid")
        # The same event again is recognised and ignored.
        self.assertEqual(self.notify().json()["outcome"], "duplicate: already processed")
        # A new event for an already-verified payment changes nothing either.
        self.assertEqual(self.notify(event_id="evt-2").json()["outcome"], "already verified")
        self.assertEqual(LedgerEntry.objects.filter(account=Account.CASH).count(), 1)
        self.assertEqual(WebhookEvent.objects.count(), 2)

    def test_amount_mismatch_is_flagged_not_accepted(self):
        self.gateway.ledger[self.payment.reference] = Decimal("1.00")
        self.assertIn("amount mismatch", self.notify().json()["outcome"])
        self.assertEqual(Order.objects.get().status, "awaiting_payment")

    def test_manual_confirmation_is_refused_for_automatic_providers(self):
        res = self.confirm(self.number)
        self.assertEqual(res.status_code, 400)

    def test_unknown_or_unconfigured_provider(self):
        res = APIClient().post("/api/v1/payments/webhooks/paynow/", {}, format="json")
        self.assertEqual(res.json()["error"]["code"], "payment_method_unavailable")
