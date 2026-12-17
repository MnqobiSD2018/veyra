"""Content VEYRA's team edits without touching the React code, and what the site reads."""

import io
import re
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from apps.content.models import Announcement, Hero, Page, Subscriber

User = get_user_model()
SITE = "/api/v1/content/site/"


def client(user=None) -> APIClient:
    api = APIClient()
    if user:
        api.force_login(user)
    return api


def staff(email, *roles):
    return User.objects.create_user(email, "pw", account_type="staff", staff_roles=list(roles))


def photo(width=1600, height=1000, fmt="JPEG") -> SimpleUploadedFile:
    out = io.BytesIO()
    Image.new("RGB", (width, height), (200, 180, 150)).save(out, fmt)
    return SimpleUploadedFile("hero.jpg", out.getvalue(), content_type="image/jpeg")


class ContentBase(TestCase):
    def setUp(self):
        cache.clear()
        self.marketing = client(staff("marketing@example.com", "marketing_manager"))
        self.support = client(staff("agent@example.com", "support_agent"))


class SiteTests(ContentBase):
    def test_the_site_starts_with_what_it_shipped_with(self):
        site = client().get(SITE).json()
        self.assertEqual(site["hero"]["headline"], ["FASHION,", "REDEFINED."])
        self.assertEqual(site["hero"]["primary"], {"label": "Shop now", "link": "/shop"})
        self.assertEqual([t["title"] for t in site["tiles"]], ["Women", "Men", "Shoes", "Bags", "Watches", "Jewellery", "Accessories"])
        self.assertEqual(len(site["announcements"]), 3)
        self.assertEqual(site["banners"][0]["headline"], ["THE ART OF", "EVERYDAY STYLE."])
        self.assertIn({"slug": "terms", "title": "Terms and Conditions"}, site["pages"])

    def test_an_edit_appears_on_the_site(self):
        client().get(SITE)  # cached
        hero = Hero.objects.get()
        with self.captureOnCommitCallbacks(execute=True):
            res = self.marketing.patch(f"/api/v1/manage/content/heroes/{hero.pk}/", {"headline": "NEW SEASON,\nNEW EDIT.",
                                                                                     "subheading": "Linen for the heat."}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(client().get(SITE).json()["hero"]["headline"], ["NEW SEASON,", "NEW EDIT."], "the cache is cleared on save")
        self.assertEqual(self.support.patch(f"/api/v1/manage/content/heroes/{hero.pk}/", {"name": "x"}, format="json").status_code, 403,
                         "content.manage only")

    def test_scheduled_content_shows_only_in_its_window(self):
        now = timezone.now()
        res = self.marketing.post("/api/v1/manage/content/announcements/", {"text": "Free delivery this weekend", "position": 0,
                                                                              "starts_at": (now + timedelta(days=1)).isoformat()}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        Announcement.objects.filter(text__startswith="Discover").update(ends_at=now - timedelta(minutes=1))
        cache.clear()
        texts = [a["text"] for a in client().get(SITE).json()["announcements"]]
        self.assertNotIn("Free delivery this weekend", texts, "not started yet")
        self.assertNotIn("Discover the latest arrivals.", texts, "ended")
        Announcement.objects.filter(text__startswith="Free").update(starts_at=now - timedelta(minutes=1))
        cache.clear()
        self.assertEqual(client().get(SITE).json()["announcements"][0]["text"], "Free delivery this weekend")

    def test_a_newer_live_hero_replaces_the_old_one_until_it_ends(self):
        now = timezone.now()
        Hero.objects.create(name="Sale", headline="SALE", photo="/media/content/abc", photo_alt="Rails of linen",
                            starts_at=now - timedelta(hours=1), ends_at=now + timedelta(hours=1))
        self.assertEqual(client().get(SITE).json()["hero"]["headline"], ["SALE"])
        Hero.objects.filter(name="Sale").update(ends_at=now - timedelta(seconds=1))
        cache.clear()
        self.assertEqual(client().get(SITE).json()["hero"]["headline"], ["FASHION,", "REDEFINED."])


class PageTests(ContentBase):
    def test_pages_and_faqs(self):
        terms = client().get("/api/v1/content/pages/terms/").json()
        self.assertEqual((terms["title"], terms["layout"], terms["version"]), ("Terms and Conditions", "sections", 1))
        faqs = client().get("/api/v1/content/pages/faqs/").json()
        self.assertIn("Which currency are prices in?", [q["question"] for q in faqs["faqs"]])
        support = client().get("/api/v1/content/pages/support/").json()
        self.assertEqual([q["question"] for q in support["faqs"]], ["Where is my order?", "Can I change or cancel an order?",
                                                                    "Something arrived damaged"])
        contact = client().get("/api/v1/content/pages/contact/").json()
        self.assertTrue(contact["contact_form"])
        self.assertIsNotNone(contact["contact"])
        self.assertEqual(client().get("/api/v1/content/pages/nope/").status_code, 404)

    def test_every_save_keeps_the_earlier_wording(self):
        url = "/api/v1/manage/content/pages/terms/"
        bad = self.marketing.patch(url, {"sections": [{"heading": "Payment", "text": ""}]}, format="json")
        self.assertEqual(bad.status_code, 400)
        res = self.marketing.patch(url, {"intro": "The rules for buying on VEYRA.",
                                         "sections": [{"heading": "Payment", "text": "Pay by bank transfer within 48 hours."}]},
                                   format="json")
        self.assertEqual((res.status_code, res.json()["version"]), (200, 2), res.content)
        with self.captureOnCommitCallbacks(execute=True):
            pass
        live = client().get("/api/v1/content/pages/terms/").json()
        self.assertEqual((live["intro"], live["version"]), ("The rules for buying on VEYRA.", 2))
        versions = self.marketing.get(url + "versions/").json()
        self.assertEqual([(v["version"], v["saved_by"]) for v in versions], [(2, "marketing@example.com"), (1, None)])
        self.assertEqual(versions[1]["intro"], "The short version, for a prototype.")

    def test_unpublished_pages_are_hidden(self):
        Page.objects.filter(slug="about").update(is_published=False)
        self.assertEqual(client().get("/api/v1/content/pages/about/").status_code, 404)
        self.assertNotIn("about", [p["slug"] for p in client().get(SITE).json()["pages"]])

    def test_contact_details(self):
        res = self.marketing.put("/api/v1/manage/content/contact/", {"email": "hello@veyra.example", "hours": "Mon–Fri, 8–5"},
                                 format="json")
        self.assertEqual(res.status_code, 200, res.content)
        contact = client().get("/api/v1/content/pages/contact/").json()["contact"]
        self.assertEqual((contact["email"], contact["hours"]), ("hello@veyra.example", "Mon–Fri, 8–5"))


class ImageTests(ContentBase):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)

    def test_photos_are_checked_and_saved_at_every_width(self):
        with override_settings(MEDIA_ROOT=self.media):
            url = "/api/v1/manage/content/images/"
            small = self.marketing.post(url, {"image": photo(800, 600)}, format="multipart")
            self.assertEqual(small.json()["error"]["fields"]["image"], ["Use a photo at least 1200 pixels wide; this one is 800."])
            fake = SimpleUploadedFile("x.jpg", b"<html>not a photo</html>", content_type="image/jpeg")
            self.assertEqual(self.marketing.post(url, {"image": fake}, format="multipart").status_code, 400)
            res = self.marketing.post(url, {"image": photo(), "alt": "Linen on a rail"}, format="multipart")
            self.assertEqual(res.status_code, 201, res.content)
            key = res.json()["key"]
            self.assertRegex(key, r"^/media/content/[0-9a-f]{16}$")
            for w, expected in [(640, 640), (1080, 1080), (1440, 1440), (1920, 1600)]:
                with Image.open(f"{self.media}/{key.removeprefix('/media/')}-{w}.webp") as img:
                    self.assertEqual((img.format, img.width), ("WEBP", expected), "never enlarged")
                    self.assertNotIn("exif", img.info)
            self.assertEqual(self.support.post(url, {"image": photo()}, format="multipart").status_code, 403)


class NewsletterTests(ContentBase):
    def test_double_opt_in_and_unsubscribe(self):
        with self.captureOnCommitCallbacks(execute=True):
            res = client().post("/api/v1/newsletter/", {"email": "Ada@Example.com"}, format="json")
        self.assertEqual(res.status_code, 202)
        sub = Subscriber.objects.get()
        self.assertIsNone(sub.confirmed_at, "not on the list until confirmed")
        token = re.search(r"token=([\w-]+)", mail.outbox[0].body).group(1)
        self.assertNotIn(token, sub.token_hash)
        url = "/api/v1/newsletter/confirm/"
        self.assertEqual(client().post(url, {"email": "ada@example.com", "token": "wrong"}, format="json").status_code, 404)
        self.assertEqual(client().post(url, {"email": "ada@example.com", "token": token}, format="json").status_code, 200)
        sub.refresh_from_db()
        self.assertIsNotNone(sub.confirmed_at)
        # Signing up again changes nothing and says nothing about whether the address is on the list.
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(client().post("/api/v1/newsletter/", {"email": "ada@example.com"}, format="json").status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        client().post(url, {"email": "ada@example.com", "token": token, "unsubscribe": True}, format="json")
        sub.refresh_from_db()
        self.assertIsNotNone(sub.unsubscribed_at)
