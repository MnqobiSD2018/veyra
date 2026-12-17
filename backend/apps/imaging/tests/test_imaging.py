"""The photo pipeline: upload → checks → processing (background task) → review → shop. Originals are never changed."""

import hashlib
import io
import random
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image, ImageDraw, ImageFilter
from rest_framework.test import APIClient

from apps.catalogue.models import ProductImage
from apps.catalogue.tests import factories as f
from apps.core import tasks
from apps.core.models import Task
from apps.notifications.models import Notification
from apps.imaging import services
from apps.imaging.models import PhotoEvent, ProductPhoto
from apps.orders.tests.test_checkout import staff
from apps.sellers.tests.factories import approved_seller
from apps.stores.models import StoreMember

User = get_user_model()


def garment(w=1500, h=2000, seed=1, bg=(236, 232, 225), colour=(150, 110, 70)):
    """A stand-in product photo: a textured garment on a plain wall."""
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    d.polygon([(w * .3, h * .15), (w * .7, h * .15), (w * .78, h * .85), (w * .22, h * .85)], fill=colour)
    for y in range(int(h * .15), int(h * .85), 6):
        d.line([(w * .2, y), (w * .8, y)], fill=(colour[0] - 20 + rnd.randint(0, 40), colour[1], colour[2]), width=2)
    for x in range(int(w * .3), int(w * .7), 40 + seed):
        d.line([(x, h * .2), (x, h * .8)], fill=(90, 60, 40), width=3)
    return im


def jpeg(im, name="photo.jpg", quality=92, **save):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, **save)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def client(user):
    c = APIClient()
    c.force_login(user)
    return c


class PhotoBase(TestCase):
    def setUp(self):
        cache.clear()
        self.seller = approved_seller("rudo@example.com", store="Rudo Store")
        self.me = client(self.seller)
        self.moderator = client(staff("mod@example.com", "product_moderator"))
        self.dress = f.product("Cassia Dress", seller=self.seller, colours=(("Camel", "#c19a6b"), ("Black", "#111111")))
        ProductImage.objects.filter(colour__product=self.dress).delete()  # start without the factory's stand-in photos
        self.camel, self.black = self.dress.colours.all()

    def upload(self, file, colour=None, product=None, api=None):
        product = product or self.dress
        return (api or self.me).post(f"/api/v1/seller/products/{product.pk}/upload/",
                                     {"colour": (colour or self.camel).pk, "file": file}, format="multipart")

    def uploaded(self, file=None, **kw):
        with self.captureOnCommitCallbacks(execute=True):
            res = self.upload(file or jpeg(garment()), **kw)
        self.assertEqual(res.status_code, 201, res.content)
        return ProductPhoto.objects.get(pk=res.json()["id"])

    def files(self, key):
        return [Path(settings.MEDIA_ROOT) / services._storage_name(key, w) for w in (480, 828, 1080, 1440)]


class PipelineTests(PhotoBase):
    def test_upload_process_review_publish(self):
        original = jpeg(garment())
        raw = original.read()
        original.seek(0)
        photo = self.uploaded(original)
        self.assertEqual(photo.status, "pending_moderation", "a seller's photo always waits for a person")
        self.assertEqual((photo.provider, photo.version), ("local", 1))
        self.assertTrue(all(p.is_file() for p in self.files(photo.processed_key)))
        big = Image.open(self.files(photo.processed_key)[-1])
        self.assertEqual((big.format, big.size), ("WEBP", (1440, 1920)), "3:4, optimised WebP")
        self.assertEqual(Image.open(self.files(photo.processed_key)[0]).size, (480, 640))
        self.assertEqual(Path(photo.original.path).read_bytes(), raw, "the original is kept exactly as uploaded")
        self.assertTrue(Path(photo.original.path).is_relative_to(Path(settings.PRIVATE_MEDIA_ROOT)))
        self.assertFalse(self.camel.images.exists(), "not in the shop before review")
        self.assertEqual([e.kind for e in photo.events.all()], ["uploaded", "processed"])
        self.assertEqual(Task.objects.get(name__startswith="imaging.").status, "done")
        self.assertTrue(Notification.objects.filter(user__email="mod@example.com", kind="staff.photo_review").exists(),
                        "moderators are told there is a photo to review")

        queue = self.moderator.get("/api/v1/manage/photos/").json()
        self.assertEqual([p["id"] for p in queue["results"]], [photo.pk])
        self.assertEqual(queue["results"][0]["store"], "Rudo Store")
        res = self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/approve/")
        self.assertEqual(res.json()["status"], "approved")
        self.assertTrue(self.seller.notifications.filter(kind="seller.photo_approved").exists(), "the seller is told")
        image = self.camel.images.get()
        self.assertEqual(image.photo_id, photo.processed_key)
        self.assertTrue(image.photo_id.startswith("/media/products/"))
        mine = self.me.get("/api/v1/seller/products/").json()[0]
        self.assertEqual((mine["photos_in_shop"], mine["colours_without_photos"], mine["cover"]), (1, 1, photo.processed_key))

    def test_reprocessing_keeps_the_original_and_the_live_photo_until_approved(self):
        photo = self.uploaded()
        self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/approve/")
        before = hashlib.sha256(Path(photo.original.path).read_bytes()).hexdigest()
        v1 = photo.processed_key
        with self.captureOnCommitCallbacks(execute=True):
            res = self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/reprocess/")
        self.assertEqual(res.status_code, 200)
        photo.refresh_from_db()
        self.assertEqual((photo.version, photo.status), (2, "pending_moderation"))
        self.assertNotEqual(photo.processed_key, v1)
        self.assertEqual(self.camel.images.get().photo_id, v1, "the shop keeps the approved version meanwhile")
        self.assertTrue(all(p.is_file() for p in self.files(v1)))
        with self.captureOnCommitCallbacks(execute=True):
            self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/approve/")
        self.assertEqual(self.camel.images.get().photo_id, photo.processed_key)
        self.assertFalse(any(p.exists() for p in self.files(v1)), "the replaced version is cleaned up")
        self.assertEqual(hashlib.sha256(Path(photo.original.path).read_bytes()).hexdigest(), before, "original untouched")
        res = self.moderator.get(f"/api/v1/manage/photos/{photo.pk}/original/")
        self.assertEqual(hashlib.sha256(b"".join(res.streaming_content)).hexdigest(), before)
        self.assertTrue(photo.events.filter(kind=PhotoEvent.Kind.ORIGINAL_VIEWED).exists())
        self.assertEqual(self.me.get(f"/api/v1/manage/photos/{photo.pk}/original/").status_code, 403)

    def test_rejected_with_a_reason_the_seller_sees(self):
        photo = self.uploaded()
        self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/approve/")
        res = self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/reject/", {"reason": "other"}, format="json")
        self.assertEqual(res.status_code, 400, "'other' needs an explanation")
        self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/reject/", {"reason": "watermark"}, format="json")
        self.assertFalse(self.camel.images.exists(), "taken out of the shop")
        seen = self.me.get(f"/api/v1/seller/products/{self.dress.pk}/").json()["colours"][0]["photos"][0]
        self.assertEqual((seen["status"], seen["rejection_label"]), ("rejected", "Has a watermark, logo or text over the product"))

    def test_staff_with_image_rights_skip_review_unless_flagged(self):
        own = f.product("VEYRA Tee")
        colour = own.colours.get()
        api = self.moderator
        with self.captureOnCommitCallbacks(execute=True):
            res = api.post(f"/api/v1/manage/product-photos/{own.pk}/upload/", {"colour": colour.pk, "file": jpeg(garment(seed=3))},
                           format="multipart")
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(ProductPhoto.objects.get(pk=res.json()["id"]).status, "approved")
        blurred = jpeg(garment(seed=4).filter(ImageFilter.GaussianBlur(4)), "soft.jpg")
        with self.captureOnCommitCallbacks(execute=True):
            res = api.post(f"/api/v1/manage/product-photos/{own.pk}/upload/", {"colour": colour.pk, "file": blurred}, format="multipart")
        self.assertEqual(ProductPhoto.objects.get(pk=res.json()["id"]).status, "pending_moderation")


class CheckTests(PhotoBase):
    def test_files_that_are_not_photos_are_refused(self):
        for f_ in (SimpleUploadedFile("x.jpg", b"not an image at all", content_type="image/jpeg"),
                   SimpleUploadedFile("x.gif", self._gif(), content_type="image/gif")):
            res = self.upload(f_)
            self.assertEqual(res.status_code, 400, res.content)
        self.assertFalse(ProductPhoto.objects.exists(), "nothing stored")

    @staticmethod
    def _gif():
        buf = io.BytesIO()
        garment(900, 1200).save(buf, "GIF")
        return buf.getvalue()

    def test_unusable_photos_are_kept_as_rejected_with_the_reason(self):
        small = self.uploaded(jpeg(garment(600, 800), "small.jpg"))
        self.assertEqual((small.status, small.rejection_reason), ("rejected", "low_resolution"))
        self.assertIn("600 × 800", small.rejection_note)
        strip = self.uploaded(jpeg(garment(3300, 1000), "strip.jpg"))
        self.assertEqual(strip.rejection_reason, "bad_shape")
        self.assertFalse(Task.objects.filter(name__startswith="imaging.").exists(), "not processed")

    def test_soft_problems_are_flagged_for_the_reviewer(self):
        blurry = self.uploaded(jpeg(garment().filter(ImageFilter.GaussianBlur(4)), "blurry.jpg"))
        dark = self.uploaded(jpeg(garment(bg=(20, 20, 22), colour=(40, 30, 25)), "dark.jpg"), colour=self.black)
        crushed = self.uploaded(jpeg(garment(seed=5), "crushed.jpg", quality=25))
        keys = lambda p: {c["key"] for c in p.warnings}  # noqa: E731
        self.assertIn("blur", keys(blurry))
        self.assertIn("lighting", keys(dark))
        self.assertIn("compression", keys(crushed))
        self.assertEqual({p.status for p in (blurry, dark, crushed)}, {"pending_moderation"}, "flagged, not refused")
        sharp = self.uploaded(jpeg(garment(seed=9), "sharp.jpg"), colour=self.black)
        self.assertNotIn("blur", keys(sharp))

    def test_duplicates(self):
        first = jpeg(garment(seed=7), "a.jpg")
        data = first.read()
        self.uploaded(SimpleUploadedFile("a.jpg", data, content_type="image/jpeg"))
        res = self.upload(SimpleUploadedFile("again.jpg", data, content_type="image/jpeg"))
        self.assertEqual(res.status_code, 400, "the exact file twice on one colour")
        other = f.product("Other Dress", seller=self.seller)
        near = self.uploaded(jpeg(garment(seed=7), "resaved.jpg", quality=85), colour=other.colours.get(), product=other)
        self.assertIn("Cassia Dress", next(c["message"] for c in near.warnings if c["key"] == "duplicate"))

    def test_location_data_is_not_published(self):
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"
        exif[0x8825] = {2: (17.0, 49.0, 0.0)}  # GPS latitude
        photo = self.uploaded(jpeg(garment(), "gps.jpg", exif=exif.tobytes()))
        out = Image.open(self.files(photo.processed_key)[-1])
        self.assertFalse(out.getexif(), "no camera or location data in shop images")
        self.assertTrue(Image.open(photo.original.path).getexif(), "the original keeps everything")


class FramingTests(PhotoBase):
    def framed(self, product, w, h):
        photo = self.uploaded(jpeg(garment(w, h)), colour=product.colours.get(), product=product)
        return photo, photo.metadata["processing"]

    def test_rules_by_kind_of_product(self):
        portrait = f.product("Long Dress", seller=self.seller)
        _, meta = self.framed(portrait, 1200, 1800)
        self.assertEqual(meta["fit"], "cover", "clothing fills the frame")
        self.assertEqual(meta["crop"], [0, 90, 1200, 1690], "trimmed a little more from the bottom than the top")

        shoes = f.product("Loafer", seller=self.seller, cat=f.category("Shoes", group="shoes"))
        photo, meta = self.framed(shoes, 2000, 1500)
        self.assertEqual((meta["fit"], meta["padding"]), ("contain", 0.10), "the whole pair, with room around it")
        out = Image.open(self.files(photo.processed_key)[-1])
        self.assertEqual(out.size, (1440, 1920))
        for corner in ((5, 5), (5, 1900), (1430, 960)):
            self.assertTrue(all(abs(a - b) <= 3 for a, b in zip(out.getpixel(corner)[:3], (236, 232, 225))),
                            "padding matches the photo's own background")

        wide = f.product("Wide Shot Dress", seller=self.seller)
        _, meta = self.framed(wide, 2400, 1400)
        self.assertEqual(meta["fit"], "contain", "never cut a garment in half to force 3:4")
        self.assertIn("isn’t cut off", meta["note"])


class FailureAndQueueTests(PhotoBase):
    def test_a_photo_that_cant_be_processed_goes_to_a_person(self):
        with mock.patch("apps.imaging.providers.local.LocalProvider.process", side_effect=RuntimeError("boom")):
            photo = self.uploaded()
        self.assertEqual(photo.status, "failed")
        self.assertEqual(Task.objects.get(name__startswith="imaging.").attempts, 3, "retried before giving up")
        self.assertIn(photo.pk, [p["id"] for p in self.moderator.get("/api/v1/manage/photos/").json()["results"]])
        self.assertEqual(self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/approve/").status_code, 409, "nothing processed to approve")
        with self.captureOnCommitCallbacks(execute=True):
            self.moderator.post(f"/api/v1/manage/photos/{photo.pk}/reprocess/")
        photo.refresh_from_db()
        self.assertEqual(photo.status, "pending_moderation")
        usage = self.moderator.get("/api/v1/manage/photos/usage/").json()
        self.assertEqual(usage[0] | {"average_ms": 0}, {"month": usage[0]["month"], "provider": "local", "processed": 1, "failed": 1,
                                                       "average_ms": 0})

    @override_settings(IMAGE_PROVIDER="photoroom", PHOTOROOM_API_KEY="")
    def test_photoroom_is_not_pretended(self):
        photo = self.uploaded()
        self.assertEqual(photo.status, "failed")
        self.assertIn("PHOTOROOM_API_KEY", Task.objects.get(name__startswith="imaging.").last_error)

    @override_settings(TASKS_RUN_INLINE=False)
    def test_the_worker_takes_queued_tasks(self):
        photo = self.uploaded()
        self.assertEqual(photo.status, "pending_processing", "waits for the worker")
        while tasks.run_next():  # the photo, then any notification emails it caused
            pass
        photo.refresh_from_db()
        self.assertEqual(photo.status, "pending_moderation")
        self.assertFalse(Task.objects.filter(status="queued").exists(), "nothing left")


class AccessTests(PhotoBase):
    def test_only_the_store_and_roles_with_product_rights(self):
        other = approved_seller("other@example.com", store="Other Store")
        res = self.upload(jpeg(garment()), api=client(other))
        self.assertEqual(res.status_code, 404, "another store's product")
        cashier = User.objects.create_user("till@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(user=cashier, store=self.seller, role="cashier", added_by=self.seller)
        self.assertEqual(client(cashier).get("/api/v1/seller/products/").status_code, 403)
        manager = User.objects.create_user("mgr@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(user=manager, store=self.seller, role="manager", added_by=self.seller)
        self.assertEqual(self.upload(jpeg(garment()), api=client(manager)).status_code, 201)
        self.assertEqual(self.me.get("/api/v1/manage/photos/").status_code, 403)

    def test_removing_and_reordering(self):
        a = self.uploaded(jpeg(garment(seed=11)))
        b = self.uploaded(jpeg(garment(seed=12)))
        for p in (a, b):
            self.moderator.post(f"/api/v1/manage/photos/{p.pk}/approve/")
        res = self.me.post(f"/api/v1/seller/products/{self.dress.pk}/reorder/", {"colour": self.camel.pk, "order": [b.pk, a.pk]}, format="json")
        self.assertEqual([p["id"] for p in res.json()["colours"][0]["photos"]], [b.pk, a.pk])
        self.assertEqual(list(self.camel.images.values_list("photo_id", flat=True)), [b.processed_key, a.processed_key])
        a.refresh_from_db()
        with self.captureOnCommitCallbacks(execute=True):
            self.me.post(f"/api/v1/seller/products/{self.dress.pk}/photos/{a.pk}/remove/")
        a.refresh_from_db()
        self.assertEqual(a.status, "removed")
        self.assertEqual(self.camel.images.count(), 1)
        self.assertTrue(Path(a.original.path).is_file(), "the original stays on record")
