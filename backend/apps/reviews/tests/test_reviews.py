from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.orders.models import SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, staff
from apps.reviews import services
from apps.reviews.models import Review
from apps.sellers.tests.factories import approved_seller

User = get_user_model()
TEXT = "Beautiful weight of silk, true to size and the colour is exactly as pictured."


def as_user(user) -> APIClient:
    api = APIClient()
    api.force_login(user)
    return api


class ReviewTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.seller = approved_seller("lindiwe@example.com", store="Lindiwe Linen")
        self.dress = f.product("Silk Dress", price="60", stock=5, seller=self.seller)
        self.tariro = User.objects.create_user("tariro@example.com", "pw", first_name="Tariro", last_name="Moyo")
        self.customer = as_user(self.tariro)
        self.moderator = as_user(staff("mod@example.com", "product_moderator"))

    def buy(self, deliver=True):
        self.add(self.dress, api=self.customer)
        number = self.place(api=self.customer)["number"]
        self.assertEqual(self.confirm(number).status_code, 200)
        if deliver:
            SellerOrder.objects.filter(order__number=number).update(status="delivered", delivered_at=timezone.now())
        return number

    def can(self, api=None):
        return (api or self.customer).get(f"/api/v1/account/review-eligibility/?product={self.dress.slug}").json()

    def write(self, api=None, **over):
        body = {"product": self.dress.slug, "rating": 5, "title": "Lovely", "body": TEXT, **over}
        return (api or self.customer).post("/api/v1/account/reviews/", body, format="json")

    def test_only_a_delivered_purchase_can_be_reviewed(self):
        self.assertEqual(self.can(APIClient())["reason"], "Sign in to review a piece you’ve bought.")
        self.assertEqual(self.can()["reason"], "You can review this once you’ve received it.")
        self.assertEqual(self.write().status_code, 403)
        self.buy(deliver=False)
        self.assertFalse(self.can()["can_review"], "paid but not yet delivered")
        SellerOrder.objects.filter(order__user=self.tariro).update(status="delivered", delivered_at=timezone.now())
        self.assertTrue(self.can()["can_review"])
        self.assertEqual(self.write(body="Nice").json()["error"]["fields"]["body"], ["Tell us a little more: at least 20 characters."])

        res = self.write()
        self.assertEqual((res.status_code, res.json()["status"]), (201, "pending"))
        self.assertEqual(self.can()["reason"], "You’ve already reviewed this piece.")
        self.assertEqual(self.write().status_code, 403)
        staffer = as_user(staff("ops2@example.com", "admin_staff"))
        self.assertEqual(self.write(api=staffer).status_code, 403)

    def test_refunded_purchases_dont_count(self):
        number = self.buy()
        SellerOrder.objects.filter(order__number=number).update(refunded_at=timezone.now())
        self.assertFalse(self.can()["can_review"])

    def test_moderation_and_ratings(self):
        self.buy()
        review = self.write().json()
        public = f"/api/v1/catalogue/products/{self.dress.slug}/reviews/"
        self.assertEqual(self.api.get(public).json()["summary"]["count"], 0, "nothing is shown before a person reads it")
        self.assertEqual(self.customer.get("/api/v1/manage/reviews/").status_code, 403)
        queue = self.moderator.get("/api/v1/manage/reviews/").json()
        self.assertEqual((queue["count"], queue["results"][0]["order_number"], queue["counts"]), (1, Review.objects.get().order_line.suborder.order.number, {"pending": 1}))

        res = self.moderator.post(f"/api/v1/manage/reviews/{review['id']}/publish/")
        self.assertEqual(res.json()["status"], "published")
        body = self.api.get(public).json()
        self.assertEqual((body["summary"]["average"], body["summary"]["count"], body["summary"]["stars"]["5"]), (5.0, 1, 1))
        shown = body["results"][0]
        self.assertEqual((shown["name"], shown["colour"], shown["size"], shown["verified"]), ("Tariro M.", "Black", "M", True))
        self.assertNotIn("tariro@example.com", str(body), "the public never sees who wrote it")
        self.assertEqual(services.seller_rating(self.seller)["average"], 5.0)
        self.assertEqual(self.seller.notifications.get(kind="seller.review").title, "New review of Silk Dress")

        res = self.moderator.post(f"/api/v1/manage/reviews/{review['id']}/hide/", {}, format="json")
        self.assertEqual(res.json()["error"]["fields"]["note"], ["Say why it is being hidden."])
        self.moderator.post(f"/api/v1/manage/reviews/{review['id']}/hide/", {"note": "Customer asked"}, format="json")
        self.assertEqual(self.api.get(public).json()["summary"]["count"], 0)
        mine = self.customer.get("/api/v1/account/reviews/").json()
        self.assertEqual(mine[0]["status"], "hidden")

    def test_turning_a_review_down_needs_a_reason(self):
        self.buy()
        review = self.write(rating=2).json()
        res = self.moderator.post(f"/api/v1/manage/reviews/{review['id']}/reject/", {"reason": "other"}, format="json")
        self.assertEqual(res.json()["error"]["fields"]["note"], ["Say what was wrong."])
        res = self.moderator.post(f"/api/v1/manage/reviews/{review['id']}/reject/", {"reason": "personal_data"}, format="json")
        self.assertEqual((res.json()["status"], res.json()["rejection_reason_label"]), ("rejected", "Contains personal details"))
