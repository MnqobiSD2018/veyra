from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalogue.models import ProductStatus
from apps.catalogue.tests import factories as f
from apps.inventory import services as inventory
from apps.inventory.models import InventoryRecord
from apps.pricing import services as pricing
from apps.cart.models import Cart, CartItem
from apps.wishlist.models import WishlistItem

User = get_user_model()
PASSWORD = "a-long-test-passphrase-42"


def record(product, size="M"):
    return InventoryRecord.objects.get(variant__product=product, variant__size=size)


class CartApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.dress = f.product("Silk Dress", price="120", sizes=("S", "M"), stock=3)

    def add(self, product=None, size="M", quantity=1, colour="Black", api=None):
        return (api or self.api).post("/api/v1/cart/items/", {"product_id": str((product or self.dress).pk), "colour": colour,
                                                              "size": size, "quantity": quantity}, format="json")

    def test_guest_bag_lives_on_the_server(self):
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 0)
        res = self.add(quantity=2)
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual((body["added"], body["count"], body["subtotal"]), (2, 2, 240.0))
        line = body["lines"][0]
        self.assertEqual((line["colour"], line["size"], line["unit_price"], line["line_total"], line["available"]),
                         ("Black", "M", 120.0, 240.0, 3))
        self.assertEqual(line["product"]["name"], "Silk Dress")
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 2, "kept between requests")
        self.assertEqual(Cart.objects.filter(user=None).count(), 1)

    def test_prices_from_the_browser_are_ignored(self):
        self.api.post("/api/v1/cart/items/", {"product_id": str(self.dress.pk), "colour": "Black", "size": "M",
                                              "unit_price": "1.00", "price": "1.00"}, format="json")
        self.assertEqual(self.api.get("/api/v1/cart/").json()["subtotal"], 120.0)

    def test_cannot_add_more_than_is_in_stock(self):
        self.assertEqual(self.add(quantity=5).json()["added"], 3)
        res = self.add()
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "out_of_stock"))
        self.assertIn("already in your bag", res.json()["error"]["message"])
        inventory.sell_in_store(record(self.dress, "S"), 3, "POS-1", None)
        res = self.add(size="S")
        self.assertEqual(res.json()["error"]["message"], "Silk Dress in Black, size S is sold out.")

    def test_quantity_changes_are_capped_and_zero_removes(self):
        line = self.add().json()["lines"][0]["id"]
        res = self.api.patch(f"/api/v1/cart/items/{line}/", {"quantity": 9}, format="json").json()
        self.assertEqual(res["lines"][0]["quantity"], 3)
        res = self.api.patch(f"/api/v1/cart/items/{line}/", {"quantity": 0}, format="json").json()
        self.assertEqual(res["count"], 0)
        self.assertEqual(self.api.delete(f"/api/v1/cart/items/{line}/").status_code, 404)

    def test_unknown_or_unavailable_pieces_are_refused(self):
        self.assertEqual(self.add(colour="Pink").status_code, 400)
        draft = f.product("Draft", status=ProductStatus.DRAFT)
        self.assertEqual(self.add(product=draft).status_code, 404)
        self.assertEqual(self.api.post("/api/v1/cart/items/", {"product_id": "../1", "colour": "Black", "size": "M"},
                                       format="json").status_code, 404)

    def test_style_codes_from_old_browser_bags_still_work(self):
        res = self.api.post("/api/v1/cart/items/", {"product_id": self.dress.style_code.lower(), "colour": "Black", "size": "S"},
                            format="json")
        self.assertEqual(res.status_code, 201)

    def test_stale_bags_are_corrected_and_explained_once(self):
        self.add(quantity=3)
        self.add(size="S")
        top = f.product("Linen Top", price="40", sizes=("M",), stock=2)
        self.add(product=top)
        # Meanwhile the till sells two dresses and every small one, and the price of the top goes up.
        inventory.sell_in_store(record(self.dress), 2, "POS-2", None)
        pricing.set_price(top, "35", "45")
        inventory.sell_in_store(record(self.dress, "S"), 3, "POS-3", None)
        body = self.api.get("/api/v1/cart/").json()
        self.assertEqual(sorted(body["notices"]), sorted([
            "Only 1 of Silk Dress in Black, size M is left, so we changed your bag to 1.",
            "Silk Dress in Black, size S has sold out, so we took it out of your bag.",
            "The price of Linen Top has gone up from $40.00 to $45.00.",
        ]))
        self.assertEqual(body["subtotal"], 165.0)
        self.assertEqual(self.api.get("/api/v1/cart/").json()["notices"], [], "each change is told only once")
        pricing.suspend(top, None, "Checking the supplier price")
        body = self.api.get("/api/v1/cart/").json()
        self.assertEqual(body["notices"], ["Linen Top in Black, size M is no longer available, so we took it out of your bag."])

    def test_one_bag_holds_several_sellers(self):
        a = User.objects.create_user("a@example.com", "pw", account_type="seller")
        b = User.objects.create_user("b@example.com", "pw", account_type="seller")
        self.add(product=f.product("From A", seller=a))
        self.add(product=f.product("From B", seller=b))
        self.add()
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 3)

    def test_guest_bag_and_wishlist_merge_at_sign_in(self):
        user = User.objects.create_user("tariro@example.com", PASSWORD)
        member = APIClient()
        member.force_login(user)
        self.add(quantity=2, api=member)  # already in the account's bag
        self.add(quantity=2)              # and in the guest bag
        self.add(size="S")
        self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")
        self.api.get("/api/v1/auth/me/")  # CSRF cookie, as the app does
        res = self.api.post("/api/v1/auth/login/", {"email": "tariro@example.com", "password": PASSWORD}, format="json",
                            HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value)
        self.assertEqual(res.status_code, 200, res.content)
        body = self.api.get("/api/v1/cart/").json()
        self.assertEqual(sorted((l["size"], l["quantity"]) for l in body["lines"]), [("M", 3), ("S", 1)], "summed within stock")
        self.assertFalse(Cart.objects.filter(user=None).exists())
        self.assertEqual(self.api.get("/api/v1/wishlist/").json()["ids"], [str(self.dress.pk)])
        self.assertFalse(WishlistItem.objects.filter(user=None).exists())
        # Signing out leaves an empty guest bag; the account keeps its own.
        self.api.post("/api/v1/auth/logout/", HTTP_X_CSRFTOKEN=self.api.cookies["csrftoken"].value)
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 0)
        self.assertEqual(CartItem.objects.filter(cart__user=user).count(), 2)

    def test_bags_are_private(self):
        line = self.add().json()["lines"][0]["id"]
        other = APIClient()
        self.assertEqual(other.get("/api/v1/cart/").json()["count"], 0)
        self.assertEqual(other.patch(f"/api/v1/cart/items/{line}/", {"quantity": 2}, format="json").status_code, 404)
        self.add(api=other)
        self.assertEqual(other.delete(f"/api/v1/cart/items/{line}/").status_code, 404)
        self.assertEqual(self.api.get("/api/v1/cart/").json()["count"], 1)

    def test_guest_changes_need_the_csrf_token(self):
        strict = APIClient(enforce_csrf_checks=True)
        res = strict.post("/api/v1/cart/items/", {"product_id": str(self.dress.pk), "colour": "Black", "size": "M"}, format="json")
        self.assertEqual(res.status_code, 403)
        strict.get("/api/v1/auth/me/")
        res = strict.post("/api/v1/cart/items/", {"product_id": str(self.dress.pk), "colour": "Black", "size": "M"}, format="json",
                          HTTP_X_CSRFTOKEN=strict.cookies["csrftoken"].value)
        self.assertEqual(res.status_code, 201)

    def test_clear(self):
        self.add()
        self.assertEqual(self.api.delete("/api/v1/cart/").json()["count"], 0)


class WishlistApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.dress = f.product("Silk Dress", price="120", sizes=("S", "M"), stock=3)

    def test_save_list_remove(self):
        res = self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")
        self.assertEqual(res.status_code, 201)
        self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")  # twice is fine
        body = self.api.get("/api/v1/wishlist/").json()
        self.assertEqual((body["ids"], [p["name"] for p in body["products"]]), ([str(self.dress.pk)], ["Silk Dress"]))
        self.assertEqual(self.api.delete(f"/api/v1/wishlist/{self.dress.pk}/").json()["ids"], [])
        self.assertEqual(self.api.delete(f"/api/v1/wishlist/{self.dress.pk}/").status_code, 404)

    def test_pieces_off_sale_stay_saved_but_are_not_shown(self):
        self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")
        pricing.suspend(self.dress, None, "Price review")
        body = self.api.get("/api/v1/wishlist/").json()
        self.assertEqual((body["ids"], body["products"]), ([str(self.dress.pk)], []))
        pricing.reinstate(self.dress, None)
        self.assertEqual(len(self.api.get("/api/v1/wishlist/").json()["products"]), 1)

    def test_move_to_bag(self):
        self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")
        res = self.api.post(f"/api/v1/wishlist/{self.dress.pk}/move-to-bag/", {"colour": "Black", "size": "S"}, format="json")
        self.assertEqual((res.status_code, res.json()["added"], res.json()["count"]), (201, 1, 1))
        self.assertEqual(self.api.get("/api/v1/wishlist/").json()["ids"], [])
        inventory.sell_in_store(record(self.dress), 3, "POS-4", None)
        self.api.post("/api/v1/wishlist/", {"product_id": str(self.dress.pk)}, format="json")
        res = self.api.post(f"/api/v1/wishlist/{self.dress.pk}/move-to-bag/", {"colour": "Black", "size": "M"}, format="json")
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.api.get("/api/v1/wishlist/").json()["ids"], [str(self.dress.pk)], "kept when it could not be added")
