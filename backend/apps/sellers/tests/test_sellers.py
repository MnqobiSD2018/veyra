"""Seller onboarding: apply with documents, then VEYRA approves, rejects or suspends. Only approved sellers sell."""

import io
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue import services as catalogue
from apps.catalogue.models import ProductStatus
from apps.catalogue.tests import factories as f
from apps.orders.tests.test_checkout import staff
from apps.sellers.models import SellerEvent, SellerProfile
from apps.stores.models import StoreMember

User = get_user_model()
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
DETAILS = {"store_name": "Mbare Threads", "description": "Hand-finished shirts.", "phone": "0771 234 567",
           "business_type": "individual", "city": "Harare", "address": "12 Fife Avenue"}


def client(user=None):
    c = APIClient()
    if user:
        c.force_login(user)  # a real session: the user is loaded fresh on every request
    return c


def pdf(name="id.pdf", data=PDF):
    return SimpleUploadedFile(name, data, content_type="application/pdf")


class ApplicationBase(TestCase):
    def setUp(self):
        cache.clear()
        self.applicant = User.objects.create_user("nyasha@example.com", "pw", first_name="Nyasha", email_verified_at=timezone.now())
        self.me = client(self.applicant)
        self.admin = staff("admin@example.com", "admin_staff")
        self.moderator = staff("mod@example.com", "product_moderator")

    def apply(self, user_client=None, **over):
        c = user_client or self.me
        res = c.put("/api/v1/seller-application/", {**DETAILS, **over}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()

    def upload(self, kind="national_id", file=None, user_client=None):
        return (user_client or self.me).post("/api/v1/seller-application/documents/", {"kind": kind, "file": file or pdf()},
                                             format="multipart")

    def applied(self):
        self.apply()
        self.assertEqual(self.upload().status_code, 201)
        res = self.me.post("/api/v1/seller-application/submit/")
        self.assertEqual(res.status_code, 200, res.content)
        return SellerProfile.objects.get(user=self.applicant)


class ApplicationTests(ApplicationBase):
    def test_apply_then_approved_opens_the_store(self):
        self.assertEqual(self.me.get("/api/v1/seller-application/").status_code, 204)
        draft = self.apply()
        self.assertEqual((draft["status"], draft["editable"]), ("draft", True))
        self.assertEqual(draft["missing"], ["Upload your national id or passport."])
        res = self.me.post("/api/v1/seller-application/submit/")
        self.assertEqual(res.status_code, 400, "documents are required")

        with self.captureOnCommitCallbacks(execute=True):
            profile = self.applied()
        self.assertEqual(profile.status, "pending")
        self.assertIn("We’ve received your application", [m.subject for m in mail.outbox])
        # VEYRA's team is told there is an application to review, in the app and by email.
        alert = self.admin.notifications.get(kind="staff.seller_application")
        self.assertEqual(alert.title, "New seller application: Mbare Threads")
        self.assertIn("admin@example.com", [m.to[0] for m in mail.outbox])
        self.assertFalse(self.moderator.notifications.exists(), "only staff who decide on sellers")
        self.assertEqual(self.me.put("/api/v1/seller-application/", DETAILS, format="json").status_code, 409, "locked while reviewed")
        me = self.me.get("/api/v1/auth/me/").json()["user"]
        self.assertEqual((me["account_type"], me["store"], me["seller"]["status"]), ("customer", None, "pending"))
        self.assertEqual(self.me.get("/api/v1/seller/products/").status_code, 403, "no store before approval")

        self.assertEqual(client(self.moderator).post(f"/api/v1/manage/sellers/{profile.pk}/approve/").status_code, 403)
        with self.captureOnCommitCallbacks(execute=True):
            res = client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/approve/", {}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["status"], "approved")
        self.applicant.refresh_from_db()
        self.assertEqual(self.applicant.account_type, "seller")
        self.assertEqual(mail.outbox[-1].subject, "You can now sell on VEYRA")
        self.assertEqual(self.applicant.notifications.get(kind="seller.approved").link, "/seller")
        me = client(self.applicant).get("/api/v1/auth/me/").json()["user"]
        self.assertEqual((me["store"]["name"], me["store"]["role"]), ("Mbare Threads", "owner"))
        self.assertEqual(client(self.applicant).get("/api/v1/seller/products/").status_code, 200)
        kinds = list(profile.events.values_list("kind", flat=True))
        self.assertEqual(kinds, ["submitted", "approved"])

    def test_rejected_with_reason_then_fixed_and_sent_again(self):
        profile = self.applied()
        self.assertEqual(client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/reject/", {}, format="json").status_code, 400,
                         "a reason is required")
        with self.captureOnCommitCallbacks(execute=True):
            client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/reject/", {"reason": "The ID photo is unreadable."}, format="json")
        self.assertIn("The ID photo is unreadable.", mail.outbox[-1].body)
        me = self.me.get("/api/v1/auth/me/").json()["user"]
        self.assertEqual((me["seller"]["status"], me["seller"]["note"]), ("rejected", "The ID photo is unreadable."))
        self.assertEqual(self.upload().status_code, 201, "a new copy replaces the old one")
        self.assertEqual(SellerProfile.objects.get(pk=profile.pk).documents.count(), 1)
        self.assertEqual(self.me.post("/api/v1/seller-application/submit/").json()["status"], "pending")

    def test_registered_business_needs_its_details_and_certificate(self):
        app = self.apply(business_type="registered")
        self.assertEqual(len(app["missing"]), 3)
        self.apply(business_type="registered", business_name="Mbare Threads (Pvt) Ltd", registration_number="1234/2020")
        self.upload()
        self.assertEqual(self.me.post("/api/v1/seller-application/submit/").status_code, 400)
        self.upload("business_registration")
        self.assertEqual(self.me.post("/api/v1/seller-application/submit/").json()["status"], "pending")

    def test_who_may_apply(self):
        unverified = User.objects.create_user("new@example.com", "pw")
        c = client(unverified)
        self.apply(c, store_name="New Shop")
        self.upload(user_client=c)
        res = c.post("/api/v1/seller-application/submit/")
        self.assertIn("Verify your email address first.", str(res.json()))
        for account in (self.admin, User.objects.create_user("till@example.com", "pw", account_type="store_staff")):
            res = client(account).put("/api/v1/seller-application/", {**DETAILS, "store_name": "Staff Shop"}, format="json")
            self.assertEqual(res.status_code, 403)
        self.apply()
        res = client(unverified).put("/api/v1/seller-application/", DETAILS, format="json")
        self.assertEqual(res.status_code, 400, "store names are unique, ignoring case")

    def test_documents_are_checked_and_private(self):
        self.apply()
        fake = pdf("id.pdf", b"MZ\x90\x00 this is a program, not a PDF")
        self.assertEqual(self.upload(file=fake).status_code, 400, "the content decides, not the name")
        big = pdf("big.pdf", PDF + b"0" * (10 * 1024 * 1024))
        self.assertEqual(self.upload(file=big).status_code, 400)
        res = self.upload()
        doc = res.json()["documents"][0]
        stored = SellerProfile.objects.get(user=self.applicant).documents.get()
        path = Path(stored.file.path)
        self.assertTrue(path.is_file())
        self.assertTrue(path.is_relative_to(Path(settings.PRIVATE_MEDIA_ROOT)), "never in public media")
        self.assertNotIn("id.pdf", stored.file.name, "the uploader's file name isn't used on disk")
        own = self.me.get(f"/api/v1/seller-application/documents/{doc['id']}/file/")
        self.assertEqual((own.status_code, b"".join(own.streaming_content)), (200, PDF))
        other = client(User.objects.create_user("other@example.com", "pw"))
        self.assertEqual(other.get(f"/api/v1/seller-application/documents/{doc['id']}/file/").status_code, 404)
        profile = self.applied()
        url = f"/api/v1/manage/sellers/{profile.pk}/documents/{doc['id'] + 1}/"
        res = client(self.admin).get(url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Cache-Control"], "private, no-store")
        self.assertTrue(profile.events.filter(kind=SellerEvent.Kind.DOCUMENT_VIEWED).exists(), "staff openings are recorded")
        self.assertEqual(client(self.moderator).get(url).status_code, 403)


class SuspensionTests(ApplicationBase):
    def test_suspended_store_is_off_sale_and_closed_until_reinstated(self):
        profile = self.applied()
        client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/approve/", {}, format="json")
        piece = f.product("Seller Shirt", supplier="20", seller=self.applicant)
        cashier = User.objects.create_user("till@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(user=cashier, store=self.applicant, role="cashier", added_by=self.applicant)
        names = lambda: [p["name"] for p in client().get("/api/v1/catalogue/products/").json()["results"]]  # noqa: E731
        self.assertIn("Seller Shirt", names())
        self.assertIsNotNone(client(cashier).get("/api/v1/auth/me/").json()["user"]["store"])

        self.assertEqual(client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/suspend/", {}, format="json").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            res = client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/suspend/", {"reason": "Counterfeit goods reported."},
                                          format="json")
        self.assertEqual(res.json()["status"], "suspended")
        self.assertEqual(mail.outbox[-1].subject, "Your VEYRA store is suspended")
        self.assertNotIn("Seller Shirt", names(), "off sale")
        self.assertEqual(client().get(f"/api/v1/catalogue/products/{piece.slug}/").status_code, 404)
        add = client().post("/api/v1/cart/items/", {"product_id": str(piece.pk), "colour": "Black", "size": "M", "quantity": 1}, format="json")
        self.assertNotEqual(add.status_code, 201, "can't be bought")
        self.assertEqual(client(self.applicant).get("/api/v1/seller/pos/setup/").status_code, 403, "till closed")
        self.assertIsNone(client(cashier).get("/api/v1/auth/me/").json()["user"]["store"], "and for the store's staff")
        me = client(self.applicant).get("/api/v1/auth/me/").json()["user"]
        self.assertEqual((me["seller"]["status"], me["seller"]["note"]), ("suspended", "Counterfeit goods reported."))
        piece.status = ProductStatus.APPROVED
        piece.save()
        with self.assertRaises(catalogue.IncompleteProduct):
            catalogue.transition(piece, "publish", self.admin)

        client(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/reinstate/", {}, format="json")
        catalogue.transition(piece, "publish", self.admin)
        self.assertIn("Seller Shirt", names())
        self.assertEqual(client(self.applicant).get("/api/v1/seller/pos/setup/").status_code, 200)

    def test_staff_list_and_counts(self):
        self.applied()
        res = client(self.admin).get("/api/v1/manage/sellers/?status=pending").json()
        self.assertEqual([r["store_name"] for r in res["results"]], ["Mbare Threads"])
        self.assertEqual(res["counts"], {"pending": 1})
        row = res["results"][0]
        self.assertEqual((row["email"], row["email_verified"], len(row["documents"])), ("nyasha@example.com", True, 1))
