"""Support conversations, disputes and refund requests (Parts 2, 11 and 14 of the specification)."""

import re

from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.orders.models import SellerOrder
from apps.settlements.tests.test_settlements import SettlementBase, client
from apps.orders.tests.test_checkout import seller, staff
from apps.support.models import Ticket

User = get_user_model()
TICKETS = "/api/v1/support/tickets/"
MANAGE = "/api/v1/manage/support/tickets/"


class SupportBase(SettlementBase):
    def setUp(self):
        super().setUp()
        self.agent = staff("agent@example.com", "support_agent")
        self.agent_api = client(self.agent)
        self.alice = seller("alice@example.com")
        self.top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=self.alice)
        self.customer = User.objects.create_user("tariro@example.com", "pw", first_name="Tariro", last_name="Moyo")
        self.api.force_login(self.customer)

    def open(self, api=None, url=TICKETS, **body):
        with self.captureOnCommitCallbacks(execute=True):
            return (api or self.api).post(url, {"kind": "question", "subject": "Sizing", "message": "Does it run small?", **body},
                                          format="json")

    def staff_do(self, number, action, api=None, **body):
        with self.captureOnCommitCallbacks(execute=True):
            res = (api or self.agent_api).post(f"{MANAGE}{number}/{action}/", body, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()


class GuestContactTests(SupportBase):
    def test_the_contact_form_opens_a_private_conversation(self):
        guest = APIClient()
        url = "/api/v1/support/contact/"
        self.assertEqual(self.open(guest, url).json()["error"]["fields"]["email"], ["Enter your email address so we can reply."])
        res = self.open(guest, url, name="Rufaro", email="Rufaro@Example.com")
        self.assertEqual(res.status_code, 201, res.content)
        number, link = res.json()["number"], res.json()["link"]
        key = re.search(r"key=([\w-]+)", link).group(1)
        self.assertIn(link, mail.outbox[0].alternatives[0][0], "the private link is emailed")
        self.assertEqual(mail.outbox[0].to, ["rufaro@example.com"])
        self.assertNotIn(key, Ticket.objects.get().access_key_hash, "only a hash is kept")
        self.assertTrue(self.agent.notifications.filter(kind="staff.ticket").exists(), "support staff are told")
        self.assertFalse(self.finance.notifications.filter(kind="staff.ticket").exists())

        self.assertEqual(guest.get(f"/api/v1/support/guest/{number}/?key=wrong").status_code, 404)
        page = guest.get(f"/api/v1/support/guest/{number}/?key={key}").json()
        self.assertEqual((page["status"], [m["body"] for m in page["messages"]]), ("open", ["Does it run small?"]))

        self.staff_do(number, "reply", body="Note: she bought before", internal=True)
        self.staff_do(number, "reply", body="It runs true to size.")
        page = guest.get(f"/api/v1/support/guest/{number}/?key={key}").json()
        self.assertEqual([m["body"] for m in page["messages"]], ["Does it run small?", "It runs true to size."], "notes stay internal")
        self.assertEqual(page["status"], "pending")
        reply_mail = mail.outbox[-1]
        self.assertEqual(reply_mail.subject, "VEYRA replied: Sizing")
        self.assertIn("private link in our first email", reply_mail.body)

        with self.captureOnCommitCallbacks(execute=True):
            res = guest.post(f"/api/v1/support/guest/{number}/?key={key}", {"body": "Thanks, ordering an M."}, format="json")
        self.assertEqual(res.json()["status"], "open")
        self.assertEqual(self.agent.notifications.filter(kind="staff.ticket_reply").count(), 1, "the person who replied hears back")

    def test_guests_cant_point_at_someone_elses_order(self):
        number = self.paid_order(self.top)
        res = self.open(APIClient(), "/api/v1/support/contact/", email="someone@example.com", order_number=number)
        self.assertEqual(res.status_code, 400)
        self.assertIn("order_number", res.json()["error"]["fields"])


class CustomerTicketTests(SupportBase):
    def test_a_signed_in_customer_follows_the_conversation_in_their_account(self):
        res = self.open()
        number = res.json()["number"]
        self.assertEqual(res.json()["link"], f"/account/support/{number}")
        mine = self.api.get(TICKETS).json()["results"]
        self.assertEqual([t["number"] for t in mine], [number])
        self.assertEqual(client(self.ops).get(f"{TICKETS}{number}/").status_code, 404, "nobody else's")
        self.assertEqual(self.api.get(MANAGE).status_code, 403, "customers can't see the support queue")

        self.staff_do(number, "assign", assigned_to="ops@example.com")
        self.assertTrue(self.ops.notifications.filter(kind="staff.ticket", title="Assigned to you: Sizing").exists())
        self.staff_do(number, "reply", api=client(self.ops), body="True to size.")
        self.assertEqual(self.customer.notifications.filter(kind="support.reply").count(), 1)
        done = self.staff_do(number, "resolve", resolution="Answered the sizing question.")
        self.assertEqual(done["status"], "resolved")
        self.assertEqual([e["kind"] for e in done["events"]], ["opened", "assigned", "replied", "resolved"])

        # Replying reopens it; closing ends it.
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.api.post(f"{TICKETS}{number}/reply/", {"body": "One more thing"}, format="json").json()["status"], "open")
        self.assertEqual(self.ops.notifications.filter(kind="staff.ticket_reply").count(), 1, "goes to the assignee")
        self.assertEqual(self.api.post(f"{TICKETS}{number}/close/").json()["status"], "closed")
        self.assertEqual(self.api.post(f"{TICKETS}{number}/reply/", {"body": "x"}, format="json").status_code, 409)

    def test_refund_requests_need_a_paid_order_of_their_own(self):
        self.add(self.top)
        unpaid = self.place()["number"]
        res = self.open(kind="refund", order_number=unpaid, message="Changed my mind")
        self.assertEqual(res.status_code, 409)
        self.assertIn("Only a paid order can be refunded", res.json()["error"]["message"])
        paid = self.paid_order(self.top)
        res = self.open(kind="refund", order_number=paid, message="Changed my mind")
        self.assertEqual(res.status_code, 201, res.content)
        t = Ticket.objects.get(number=res.json()["number"])
        self.assertEqual((t.priority, t.order.number, t.subject), ("high", paid, "Sizing"))

    def test_a_dispute_holds_the_sellers_payment_until_support_resolves_it(self):
        number = self.paid_order(self.top)
        sub = SellerOrder.objects.get(order__number=number).number
        self.details(self.alice)
        self.step(self.alice, sub, "accept")
        self.assertEqual(self.settlement(sub).status, "ready")

        res = self.open(kind="dispute", order_number=number, problem="damaged", subject="", message="The seam is torn")
        self.assertEqual(res.status_code, 201, res.content)
        t = Ticket.objects.get(number=res.json()["number"])
        self.assertEqual((t.kind, t.priority, t.issue.suborder.number, t.seller), ("dispute", "high", sub, self.alice))
        self.assertEqual(self.settlement(sub).status, "disputed")
        self.assertTrue(self.agent.notifications.filter(kind="staff.dispute").exists())
        self.assertEqual(client(self.agent).post(f"{MANAGE}{t.number}/close/").status_code, 409, "resolve it first")

        self.staff_do(t.number, "resolve", resolution="The seller is sending a replacement.")
        t.refresh_from_db()
        self.assertIsNotNone(t.issue.resolved_at)
        self.assertEqual(self.settlement(sub).status, "ready", "released for approval again")
        self.assertEqual(self.customer.notifications.filter(kind="support.update").latest("pk").title,
                         "Resolved: Arrived damaged or wrong – " + sub)

    def test_a_problem_reported_on_the_order_page_opens_a_ticket_too(self):
        number = self.paid_order(self.top)
        sub = SellerOrder.objects.get(order__number=number).number
        with self.captureOnCommitCallbacks(execute=True):
            self.api.post(f"/api/v1/orders/{number}/shipments/{sub}/report/", {"kind": "missing", "message": "Not here"}, format="json")
        t = Ticket.objects.get()
        self.assertEqual((t.kind, t.requester), ("dispute", self.customer))
        issue = client(self.ops).get("/api/v1/manage/issues/?open=1").json()["results"][0]
        client(self.ops).post(f"/api/v1/manage/issues/{issue['id']}/resolve/", {"resolution": "Found at the gate"}, format="json")
        t.refresh_from_db()
        self.assertEqual((t.status, t.resolution), ("resolved", "Found at the gate"), "resolving the problem resolves the ticket")


class SellerTicketTests(SupportBase):
    def test_sellers_write_from_the_seller_area_about_their_own_shipments(self):
        number = self.paid_order(self.top)
        sub = SellerOrder.objects.get(order__number=number).number
        me = client(self.alice)
        url = f"{TICKETS}?audience=seller"
        self.assertEqual(self.open(url=url, kind="payouts").status_code, 400, "a customer can't write as a seller")
        res = self.open(me, url, kind="order", order_number=number, shipment_number=sub, message="Courier lost it")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["link"], f"/seller/support/{res.json()['number']}")
        self.assertEqual(me.get(url).json()["count"], 1)
        self.assertEqual(me.get(TICKETS).json()["count"], 0, "kept apart from their own shopping")

        other = seller("bongi@example.com")
        res = self.open(client(other), url, kind="order", order_number=number, shipment_number=sub)
        self.assertEqual(res.status_code, 400, "not their shipment")

        n = res = me.get(url).json()["results"][0]["number"]
        self.staff_do(n, "reply", body="We’re tracing it with the courier.")
        self.assertEqual(self.alice.notifications.get(kind="seller.support_reply", title__startswith="VEYRA replied").link,
                         f"/seller/support/{n}")

    def test_the_queue_filters_and_counts(self):
        self.open()
        self.open(subject="Delivery", kind="account")
        q = self.agent_api.get(f"{MANAGE}?q=delivery").json()
        self.assertEqual(([t["subject"] for t in q["results"]], q["counts"]["open"]), (["Delivery"], 2))
        self.assertEqual(self.agent_api.get(f"{MANAGE}?mine=1").json()["count"], 0)
        self.assertEqual(client(self.finance).get(MANAGE).status_code, 403)
