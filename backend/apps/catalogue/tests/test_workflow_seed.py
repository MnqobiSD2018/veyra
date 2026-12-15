import json
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Sum
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalogue.management.commands.seed_catalogue import SEED_FILE
from apps.inventory.models import InventoryMovement, InventoryRecord
from apps.pricing.models import PriceHistory
from apps.catalogue.models import Brand, Category, Collection, Product, ProductColour, ProductStatus, ProductVariant, SizeChart

from . import factories as f

User = get_user_model()
S = ProductStatus


def staff(email, *roles):
    return User.objects.create_user(email, "pw", account_type="staff", staff_roles=list(roles))


class WorkflowTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_login(staff("mod@example.com", "product_moderator"))
        self.p = f.product(status=S.DRAFT)

    def act(self, action, note=None, product=None):
        body = {"note": note} if note is not None else {}
        return self.api.post(f"/api/v1/manage/catalogue/products/{(product or self.p).pk}/{action}/", body, format="json")

    def status(self):
        self.p.refresh_from_db()
        return self.p.status

    def test_full_life(self):
        for action, expected in [("submit", S.PENDING), ("approve", S.APPROVED), ("publish", S.PUBLISHED), ("archive", S.ARCHIVED)]:
            res = self.act(action)
            self.assertEqual(res.status_code, 200, res.content)
            self.assertEqual(self.status(), expected)
        self.assertIsNotNone(self.p.published_at)
        self.assertEqual(self.p.reviewed_by.email, "mod@example.com")
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/?ids={self.p.pk}").json()["count"], 0, "archived is hidden")

    def test_rejection_needs_a_reason_and_can_be_resubmitted(self):
        self.act("submit")
        res = self.act("reject", note="  ")
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (400, "incomplete_product"))
        self.assertEqual(self.act("reject", note="Photos are blurry.").json()["review_note"], "Photos are blurry.")
        self.assertEqual(self.status(), S.REJECTED)
        res = self.act("submit")
        self.assertEqual((res.json()["status"], res.json()["review_note"]), (S.PENDING, ""))

    def test_steps_cannot_be_skipped(self):
        res = self.act("publish")
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "transition_not_allowed"))
        self.assertEqual(self.act("approve").status_code, 409)
        self.assertEqual(self.act("teleport").status_code, 409)
        self.assertEqual(self.status(), S.DRAFT)

    def test_incomplete_product_cannot_be_submitted(self):
        bare = f.product(status=S.DRAFT, colours=())
        res = self.act("submit", product=bare)
        self.assertEqual(res.status_code, 400)
        self.assertIn("colour", res.json()["error"]["message"])

    def test_queue_lists_every_status_with_its_next_actions(self):
        f.product(status=S.PENDING)
        rows = self.api.get("/api/v1/manage/catalogue/products/", {"status": "pending"}).json()["results"]
        self.assertEqual([r["actions"] for r in rows], [["approve", "reject"]])

    def test_only_moderators(self):
        for who in [User.objects.create_user("c@example.com", "pw"), staff("mk@example.com", "marketing_manager")]:
            self.api.force_login(who)
            self.assertEqual(self.act("submit").status_code, 403)
        self.api.logout()
        self.assertEqual(self.act("submit").status_code, 403)
        self.assertEqual(self.status(), S.DRAFT)


class CategoryManagementTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_login(staff("admin@example.com", "admin_staff"))
        self.url = "/api/v1/manage/catalogue/categories/"

    def test_create_tree_with_attributes(self):
        root = self.api.post(self.url, {"name": "Clothing", "slug": "clothing", "group": "clothing"}, format="json")
        self.assertEqual(root.status_code, 201, root.content)
        child = self.api.post(self.url, {"name": "Knitwear", "slug": "knitwear", "group": "clothing", "parent": "clothing",
                                         "attributes": ["Fit", "Gauge"]}, format="json")
        self.assertEqual(child.status_code, 201, child.content)
        tree = self.api.get("/api/v1/catalogue/categories/").json()
        self.assertEqual(tree[0]["children"][0]["attributes"], ["Fit", "Gauge"])

    def test_rules(self):
        self.api.post(self.url, {"name": "Shoes", "slug": "shoes", "group": "shoes"}, format="json")
        res = self.api.post(self.url, {"name": "Dresses", "slug": "dresses", "group": "clothing", "parent": "shoes"}, format="json")
        self.assertEqual(res.status_code, 400)
        root = Category.objects.get(slug="shoes")
        child = f.category("Boots", "shoes", parent=root)
        res = self.api.patch(f"{self.url}{root.pk}/", {"parent": "boots"}, format="json")
        self.assertEqual(res.status_code, 400, "no loops")
        f.product(cat=child)
        res = self.api.delete(f"{self.url}{child.pk}/")
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "in_use"))

    def test_size_chart_rows_must_fit_columns(self):
        url = "/api/v1/manage/catalogue/size-charts/"
        bad = self.api.post(url, {"name": "Kids", "slug": "kids", "columns": ["Age", "Height"], "rows": [["4"]]}, format="json")
        self.assertEqual(bad.status_code, 400)
        good = self.api.post(url, {"name": "Kids", "slug": "kids", "columns": ["Age", "Height"], "rows": [["4", "104"]]}, format="json")
        self.assertEqual(good.status_code, 201, good.content)

    def test_needs_the_capability(self):
        self.api.force_login(staff("sup@example.com", "support_agent"))
        self.assertEqual(self.api.post(self.url, {"name": "X", "slug": "x", "group": "bags"}, format="json").status_code, 403)


class SeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_catalogue", stdout=StringIO())
        call_command("seed_catalogue", stdout=StringIO())  # a second run changes nothing
        cls.data = json.loads(SEED_FILE.read_text(encoding="utf-8"))

    def test_everything_loaded_once_and_marked(self):
        self.assertEqual(Product.objects.count(), len(self.data["products"]))
        self.assertFalse(Product.objects.filter(is_seed=False).exists())
        self.assertEqual(Product.objects.filter(status=S.PUBLISHED).count(), 81)
        self.assertEqual(SizeChart.objects.count(), 6)
        self.assertEqual(Collection.objects.filter(is_listed=True).count(), 5)

    def test_stock_and_sold_out_sizes_preserved(self):
        for item in self.data["products"]:
            p = Product.objects.get(style_code=item["style_code"])
            self.assertEqual((p.pricing.status, p.price), ("approved", Decimal(str(item["price"]))), p.name)
            records = InventoryRecord.objects.filter(variant__product=p)
            self.assertEqual(records.aggregate(n=Sum("on_hand"))["n"], item["stock"], p.name)
            for size in item["sold_out_sizes"]:
                self.assertFalse(records.filter(variant__size=size, on_hand__gt=0).exists(), (p.name, size))
            self.assertEqual(p.variants.count(), len(item["sizes"]) * len(item["colours"]))

    def test_remove(self):
        mine = f.product("Not Seed")
        call_command("seed_catalogue", "--remove", stdout=StringIO())
        self.assertEqual(list(Product.objects.values_list("name", flat=True)), ["Not Seed"])
        self.assertFalse(ProductColour.objects.exclude(product=mine).exists())
        self.assertFalse(Collection.objects.exists())
        self.assertTrue(Category.objects.exists(), "categories stay")
        self.assertFalse(Brand.objects.filter(is_seed=True).exists())
        self.assertFalse(ProductVariant.objects.exclude(product=mine).exists())
        self.assertFalse(InventoryMovement.objects.exclude(product=mine).exists(), "seed stock history goes with the seed")
        self.assertFalse(PriceHistory.objects.exclude(product=mine).exists(), "seed price history goes with the seed")
        self.assertTrue(PriceHistory.objects.filter(product=mine).exists())
        self.assertTrue(InventoryMovement.objects.filter(product=mine).exists(), "everyone else's history stays")


class AdminPageTests(TestCase):
    """The Django admin is the editing tool until the staff dashboard (Step 14), so its pages must open."""

    def test_catalogue_admin_pages_open(self):
        p = f.product()
        admin = User.objects.create_superuser("root@example.com", "pw")
        self.client.force_login(admin)
        for url in ["/django-admin/catalogue/product/", f"/django-admin/catalogue/product/{p.pk}/change/",
                    "/django-admin/catalogue/product/add/", "/django-admin/catalogue/category/", "/django-admin/catalogue/sizechart/",
                    "/django-admin/catalogue/collection/add/", "/django-admin/inventory/inventoryrecord/",
                    "/django-admin/inventory/inventorymovement/", "/django-admin/inventory/inventorylocation/", "/django-admin/pricing/productpricing/", "/django-admin/pricing/pricerequest/",
                    "/django-admin/pricing/pricehistory/", "/django-admin/pricing/markuprule/", f"/django-admin/catalogue/productcolour/{p.colours.first().pk}/change/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_admin_action_uses_the_workflow(self):
        p = f.product(status=S.DRAFT)
        self.client.force_login(User.objects.create_superuser("root@example.com", "pw"))
        self.client.post("/django-admin/catalogue/product/", {"action": "submit_selected", "_selected_action": [p.pk]})
        p.refresh_from_db()
        self.assertEqual(p.status, S.PENDING)
