"""The seller dashboard (Parts 5 and 32) and the seller journey from Part 21:
register → apply → approved → create listing → upload photos → sizes and measurements → submit → approved →
receive an order → fulfil → view earnings."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.catalogue.models import ListingRules, Product, ProductStatus
from apps.catalogue.tests import factories as f
from apps.imaging.models import ProductPhoto
from apps.imaging.tests.test_imaging import garment, jpeg
from apps.inventory.models import InventoryRecord
from apps.orders.models import SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, seller, staff
from apps.accounts.tests.test_auth_api import REGISTRATION
from apps.pos.tests.test_pos import variant
from apps.pricing.models import PriceRequest
from apps.sellers.models import SellerProfile
from apps.sellers.tests.test_sellers import DETAILS, pdf
from apps.stores.models import StoreMember

User = get_user_model()
D = Decimal


def api(user):
    from rest_framework.test import APIClient

    c = APIClient()
    c.force_login(user)
    return c


def listing_body(cat, **over) -> dict:
    body = {
        "name": "Marula Wrap Dress", "category": cat.pk, "brand": "", "department": "women", "product_type": "Dresses",
        "description": "A wrap dress in washed linen.", "material": "100% linen", "tags": ["Linen", "summer", "linen"],
        "supplier_price": "20.00", "cost_price": "9.50",
        "colours": [
            {"name": "Black", "hex": "#111111", "sizes": [{"size": "S", "stock": 5}, {"size": "M", "stock": 8}, {"size": "L", "stock": 4}]},
            {"name": "Red", "hex": "#a3262a", "sizes": [{"size": "S", "stock": 3}, {"size": "M", "stock": 6}, {"size": "L", "stock": 2}]},
        ],
        "measurement_unit": "in",
        "measurements": [{"size": "S", "name": "Bust", "value": "33"}, {"size": "M", "name": "Bust", "value": "35"}],
        "size_chart": {"mode": "custom", "columns": ["Size", "Bust (in)"], "rows": [["S", "33"], ["M", "35"], ["L", "37"]]},
        "weight_g": 450, "package_length_cm": "30", "package_width_cm": "22", "package_height_cm": "4", "dispatch_days": 2,
    }
    body.update(over)
    return body


class SellerJourney(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.admin = staff("admin@example.com", "admin_staff")
        self.moderator = staff("mod@example.com", "product_moderator")
        self.pricer = staff("pricer@example.com", "super_admin")
        self.dresses = f.category("Dresses", group="clothing")

    def test_seller_journey(self):
        # Register → submit application → admin approves.
        res = self.api.post("/api/v1/auth/register/", {**REGISTRATION, "email": "chipo@example.com", "first_name": "Chipo"}, format="json")
        self.assertIn(res.status_code, (200, 201), res.content)
        chipo = User.objects.get(email="chipo@example.com")
        chipo.email_verified_at = timezone.now()
        chipo.save(update_fields=["email_verified_at"])
        me = api(chipo)
        self.assertEqual(me.get("/api/v1/seller/overview/").status_code, 403, "no dashboard before approval")
        self.assertEqual(me.put("/api/v1/seller-application/", DETAILS, format="json").status_code, 200)
        self.assertEqual(me.post("/api/v1/seller-application/documents/", {"kind": "national_id", "file": pdf()}, format="multipart").status_code, 201)
        self.assertEqual(me.post("/api/v1/seller-application/submit/").status_code, 200)
        profile = SellerProfile.objects.get(user=chipo)
        self.assertEqual(api(self.admin).post(f"/api/v1/manage/sellers/{profile.pk}/approve/", {}, format="json").status_code, 200)

        # Seller logs in: the store exists, empty.
        me = api(User.objects.get(pk=chipo.pk))
        overview = me.get("/api/v1/seller/overview/").json()
        self.assertEqual((overview["store"], overview["products"]["total"], overview["online"]["orders"]), ("Mbare Threads", 0, 0))

        # Upload product: the listing form, with sizes, stock per colour and size, and measurements in inches.
        opts = me.get("/api/v1/seller/listings/options/").json()
        self.assertIn("XXXL", opts["size_presets"]["clothing"][0]["sizes"])
        self.assertIn("Inseam", opts["measurements"]["clothing"])
        res = me.post("/api/v1/seller/listings/", listing_body(self.dresses), format="json")
        self.assertEqual(res.status_code, 201, res.content)
        draft = res.json()
        pid = draft["id"]
        self.assertEqual((draft["status"], draft["fresh"], draft["tags"]), ("draft", True, ["linen", "summer"]))
        self.assertEqual(draft["brand"], "Mbare Threads", "no brand means the store's own")
        self.assertEqual([[s["stock"] for s in c["sizes"]] for c in draft["colours"]], [[5, 8, 4], [3, 6, 2]])
        self.assertEqual(draft["measurements"][0]["value"], 33.0, "shown back in the seller's unit")
        product = Product.objects.get(pk=pid)
        self.assertEqual(product.seller, chipo)
        self.assertEqual(product.measurements.get(size="S").value_cm, D("83.8"), "stored in centimetres")
        self.assertEqual(product.size_chart.owner, chipo)
        self.assertEqual(InventoryRecord.objects.filter(variant__product=product).count(), 0, "a draft's stock isn't in inventory yet")
        self.assertFalse(PriceRequest.objects.filter(product=product).exists(), "nor its price in review")
        self.assertIn("Every colour needs at least one photograph.", draft["missing"])
        self.assertEqual(me.post(f"/api/v1/seller/listings/{pid}/submit/").status_code, 400, "photos first")

        # Enhance images: one photo per colour, processed by the pipeline.
        black, red = product.colours.order_by("position")
        for colour, seed in [(black, 1), (red, 2)]:
            with self.captureOnCommitCallbacks(execute=True):
                up = me.post(f"/api/v1/seller/products/{pid}/upload/", {"colour": colour.pk, "file": jpeg(garment(seed=seed))}, format="multipart")
            self.assertEqual(up.status_code, 201, up.content)
        self.assertEqual(set(ProductPhoto.objects.filter(product=product).values_list("status", flat=True)), {"pending_moderation"})

        # Submit: stock goes into inventory and the supplier price into review.
        sent = me.post(f"/api/v1/seller/listings/{pid}/submit/").json()
        self.assertEqual(sent["status"], "pending")
        rec = InventoryRecord.objects.get(variant__product=product, variant__colour=black, variant__size="M")
        self.assertEqual((rec.on_hand, rec.location.owner), (8, chipo))
        req = PriceRequest.objects.get(product=product)
        self.assertEqual((req.supplier_price, req.status), (D("20.00"), "pending"))
        row = me.get("/api/v1/seller/listings/").json()["results"][0]
        self.assertEqual((row["pricing"]["status"], row["pricing"]["submitted_supplier_price"], row["pricing"]["retail_price"]),
                         ("pending", 20.0, None))
        self.assertEqual((row["stock"]["on_hand"], row["photos_waiting"]), (28, 2))

        # Admin approves the photos, the product and the price: it goes on sale by itself.
        mod = api(self.moderator)
        for photo in ProductPhoto.objects.filter(product=product):
            self.assertEqual(mod.post(f"/api/v1/manage/photos/{photo.pk}/approve/").status_code, 200)
        self.assertEqual(mod.post(f"/api/v1/manage/catalogue/products/{pid}/approve/", {}, format="json").status_code, 200)
        product.refresh_from_db()
        self.assertEqual(product.status, "approved", "waiting for its price")
        ok = api(self.pricer).post(f"/api/v1/manage/pricing/requests/{req.pk}/approve/", {"markup_type": "percent", "markup_value": "30"},
                                   format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        product.refresh_from_db()
        self.assertEqual((product.status, product.price), ("published", D("26.00")))
        row = me.get("/api/v1/seller/listings/").json()["results"][0]
        self.assertEqual((row["pricing"]["retail_price"], row["pricing"]["payable_per_unit"], row["status"]), (26.0, 20.0, "published"))
        self.assertNotIn("markup", str(row))

        # Receive order: a customer buys two Black M.
        self.add(product, size="M", quantity=2)
        number = self.place(method="collect")["number"]
        self.assertEqual(self.confirm(number).status_code, 200)
        sub = SellerOrder.objects.get(order__number=number, seller=chipo).number
        overview = me.get("/api/v1/seller/overview/").json()
        self.assertEqual((overview["online"]["orders"], overview["online"]["awaiting_action"], overview["online"]["units"]), (1, 1, 2))
        self.assertEqual(overview["recent_orders"][0]["number"], sub)

        # Fulfil order.
        for step, body in [("confirm_stock", {}), ("accept", {}), ("ready", {}), ("deliver", {"received_by": "Tariro Moyo"})]:
            res = me.post(f"/api/v1/seller/orders/{sub}/{step}/", body, format="json")
            self.assertEqual(res.status_code, 200, (step, res.content))

        # View earnings: online money (collected by VEYRA) apart from till takings (collected by the seller).
        e = me.get("/api/v1/seller/earnings/").json()
        self.assertEqual((e["online_units"], e["online_supplier_earnings"], e["pos_units"], e["pos_turnover"]), (2, 40.0, 0, 0.0))
        self.assertEqual(e["awaiting_settlement"], 40.0)
        a = me.get("/api/v1/seller/analytics/", {"period": "7d"}).json()
        self.assertEqual(len(a["series"]), 7)
        self.assertEqual((a["online"]["units"], a["top_products"][0]["online_units"], a["top_products"][0]["cost_of_units"]),
                         (2, 2, 19.0))
        overview = me.get("/api/v1/seller/overview/").json()
        self.assertEqual((overview["online"]["completed"], overview["online"]["awaiting_action"]), (1, 0))


class DashboardTests(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.alice = seller("alice@example.com")
        self.bob = seller("bob@example.com")
        self.me = api(self.alice)
        self.dresses = f.category("Dresses", group="clothing")

    def created(self, **over):
        res = self.me.post("/api/v1/seller/listings/", listing_body(self.dresses, **over), format="json")
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def test_validation_speaks_the_forms_language(self):
        bad = [
            ({"name": " "}, "name"), ({"category": 0}, "category"), ({"supplier_price": "0"}, "supplier_price"),
            ({"colours": []}, "colours"), ({"colours": [{"name": "Black", "hex": "black", "sizes": [{"size": "S"}]}]}, "colours.0.hex"),
            ({"colours": [{"name": "Black", "hex": "#111111", "sizes": [{"size": "S"}, {"size": "s"}]}]}, "colours.0.sizes.1.size"),
            ({"colours": [{"name": "Black", "hex": "#111111", "sizes": [{"size": "S", "stock": -1}]}]}, "colours.0.sizes.0.stock"),
            ({"measurements": [{"size": "XXL", "name": "Bust", "value": "30"}]}, "measurements.0.size"),
            ({"size_chart": {"mode": "custom", "columns": ["Size"], "rows": []}}, "size_chart"),
        ]
        for over, field in bad:
            res = self.me.post("/api/v1/seller/listings/", listing_body(self.dresses, **over), format="json")
            self.assertEqual(res.status_code, 400, over)
            self.assertIn(field, res.json()["error"]["fields"], over)
        # Measurements are optional; a seller can publish without them.
        self.created(measurements=[], size_chart={"mode": "default"}, measurement_unit="cm")

    def test_sellers_only_see_their_own(self):
        mine = self.created()
        theirs = f.product("Bob Shirt", seller=self.bob)
        bob = api(self.bob)
        self.assertEqual(bob.get(f"/api/v1/seller/listings/{mine['id']}/").status_code, 404)
        self.assertEqual(bob.put(f"/api/v1/seller/listings/{mine['id']}/", listing_body(self.dresses), format="json").status_code, 404)
        self.assertEqual([r["id"] for r in bob.get("/api/v1/seller/listings/").json()["results"]], [theirs.pk])
        self.assertEqual(bob.get("/api/v1/seller/overview/").json()["products"]["total"], 1)
        # A colour id from someone else's product is refused.
        body = listing_body(self.dresses)
        body["colours"][0]["id"] = theirs.colours.first().pk
        self.assertEqual(self.me.put(f"/api/v1/seller/listings/{mine['id']}/", body, format="json").status_code, 400)
        self.assertEqual(api(self.alice).get("/api/v1/seller/reviews/").json()["results"], [])

    def test_editing_a_draft_and_a_live_product(self):
        d = self.created()
        body = listing_body(self.dresses)
        body["colours"] = [{**d["colours"][0], "sizes": [*d["colours"][0]["sizes"][:2], {"size": "XL", "stock": 1}]}]
        res = self.me.put(f"/api/v1/seller/listings/{d['id']}/", body, format="json").json()
        self.assertEqual([(c["name"], [s["size"] for s in c["sizes"]]) for c in res["colours"]], [("Black", ["S", "M", "XL"])],
                         "a draft's colours and sizes change freely")

        live = f.product("Live Dress", seller=self.alice, cat=self.dresses, sizes=("S", "M"))
        self.assertEqual(live.status, "published")
        detail = self.me.get(f"/api/v1/seller/listings/{live.pk}/").json()
        self.assertFalse(detail["fresh"])
        edit = {**listing_body(self.dresses, name="Live Dress", brand=live.brand.name, product_type=live.product_type,
                               description="Now with pockets.", supplier_price=None),
                "colours": [{"id": c["id"], "name": c["name"], "hex": c["hex"], "sizes": c["sizes"]} for c in detail["colours"]],
                "measurements": [], "size_chart": {"mode": "default"}, "measurement_unit": "cm"}
        res = self.me.put(f"/api/v1/seller/listings/{live.pk}/", edit, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["status"], "published", "a description change is low-risk by default")
        rules = ListingRules.current()
        rules.review_low_risk = ["description"]
        rules.save()
        res = self.me.put(f"/api/v1/seller/listings/{live.pk}/", {**edit, "description": "Pockets, and a belt."}, format="json")
        self.assertEqual(res.json()["status"], "pending", "the admin chose to review description changes")
        live.refresh_from_db()
        self.assertEqual(live.status, ProductStatus.PENDING)

        # A size with stock history can't be deleted; stock on a live product moves only through Inventory.
        live.status = ProductStatus.PUBLISHED
        live.save()
        detail = self.me.get(f"/api/v1/seller/listings/{live.pk}/").json()
        one = {**edit, "colours": [{**detail["colours"][0], "sizes": detail["colours"][0]["sizes"][:1]}]}
        res = self.me.put(f"/api/v1/seller/listings/{live.pk}/", one, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("stock history", str(res.json()))
        before = InventoryRecord.objects.get(variant__product=live, variant__size="S").on_hand
        more = {**edit, "colours": [{**detail["colours"][0], "sizes": [{**detail["colours"][0]["sizes"][0], "stock": 99},
                                                                         *detail["colours"][0]["sizes"][1:]]}]}
        self.me.put(f"/api/v1/seller/listings/{live.pk}/", more, format="json")
        self.assertEqual(InventoryRecord.objects.get(variant__product=live, variant__size="S").on_hand, before)

    def test_archive_and_restore(self):
        live = f.product("Live Dress", seller=self.alice, cat=self.dresses)
        res = self.me.post(f"/api/v1/seller/listings/{live.pk}/archive/").json()
        self.assertEqual((res["status"], res["actions"]), ("archived", ["return_to_draft", "publish"]))
        self.assertEqual(self.me.post(f"/api/v1/seller/listings/{live.pk}/publish/").json()["status"], "published")
        d = self.created()
        self.assertEqual(self.me.post(f"/api/v1/seller/listings/{d['id']}/archive/").status_code, 409)
        self.assertEqual(self.me.post(f"/api/v1/seller/listings/{d['id']}/approve/").status_code, 404, "sellers can't approve")

    def test_online_and_in_store_figures_are_separate(self):
        top = f.product("Linen Top", price="13", supplier="10", sizes=("M",), stock=10, seller=self.alice)
        self.add(top)
        number = self.place(method="collect")["number"]
        self.confirm(number)
        sale = self.me.post("/api/v1/seller/pos/transactions/", {
            "idempotency_key": "6f1c2f9e-7a6b-4a39-9d1e-3c2b1a0f9e8d", "payment_method": "cash", "amount_tendered": "100",
            "lines": [{"variant_id": variant(top).pk, "quantity": 3, "unit_price": "13.00"}]}, format="json")
        self.assertEqual(sale.status_code, 201, sale.content)
        o = self.me.get("/api/v1/seller/overview/").json()
        self.assertEqual((o["online"]["units"], o["online"]["supplier_earnings"]), (1, 10.0))
        self.assertEqual((o["in_store"]["units"], o["in_store"]["turnover"]), (3, 39.0))
        self.assertNotIn("total_sales", str(o), "never one combined sales number")
        self.assertEqual(o["stock"]["on_hand"], 6)
        e = self.me.get("/api/v1/seller/earnings/").json()
        self.assertEqual((e["online_supplier_earnings"], e["pos_turnover"]), (10.0, 39.0))

    def test_roles(self):
        cashier = User.objects.create_user("cash@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(store=self.alice, user=cashier, role="cashier", added_by=self.alice)
        manager = User.objects.create_user("man@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(store=self.alice, user=manager, role="manager", added_by=self.alice)
        c, m = api(cashier), api(manager)
        self.assertEqual(set(c.get("/api/v1/seller/overview/").json()), {"store", "role"}, "a cashier sees no figures")
        mo = m.get("/api/v1/seller/overview/").json()
        self.assertIn("stock", mo)
        self.assertNotIn("money", mo)
        self.assertNotIn("supplier_earnings", mo["online"])
        for path in ["earnings/", "analytics/", "settings/"]:
            self.assertEqual(m.get(f"/api/v1/seller/{path}").status_code, 403, path)
        self.assertEqual(c.get("/api/v1/seller/listings/").status_code, 403)
        self.assertEqual(m.get("/api/v1/seller/listings/").status_code, 200)

    def test_store_settings(self):
        s = self.me.get("/api/v1/seller/settings/").json()
        self.assertEqual(s["city"], "Harare")
        res = self.me.put("/api/v1/seller/settings/", {"description": "Linen, made in Harare.", "phone": "nope", "city": "Bulawayo",
                                                       "address": "4 Main St"}, format="json")
        self.assertEqual(res.status_code, 400)
        res = self.me.put("/api/v1/seller/settings/", {"description": "Linen, made in Harare.", "phone": "0772 000 111",
                                                       "city": "Bulawayo", "address": "4 Main St", "store_name": "Renamed"}, format="json")
        self.assertEqual((res.json()["city"], res.json()["store_name"]), ("Bulawayo", "Alice"), "the name changes through support")

