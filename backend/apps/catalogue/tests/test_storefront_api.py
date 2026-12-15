from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.inventory.models import InventoryRecord
from apps.catalogue.models import Collection, CollectionItem, MeasurementUnit, ProductMeasurement, ProductStatus, ProductVariant

from . import factories as f

User = get_user_model()
URL = "/api/v1/catalogue/products/"


class Base(TestCase):
    def setUp(self):
        self.api = APIClient()

    def get(self, url=URL, **params):
        res = self.api.get(url, params)
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()

    def names(self, **params):
        return [p["name"] for p in self.get(**params)["results"]]


class VisibilityTests(Base):
    """Only published products in active categories reach shoppers, by any route."""

    def setUp(self):
        super().setUp()
        self.live = f.product("Live Dress")
        self.hidden = {s: f.product(f"Hidden {s.label}", status=s) for s in ProductStatus if s != ProductStatus.PUBLISHED}

    def test_list_shows_only_published(self):
        self.assertEqual(self.names(), ["Live Dress"])

    def test_unpublished_detail_is_404_for_shoppers(self):
        for p in self.hidden.values():
            self.assertEqual(self.api.get(f"{URL}{p.slug}/").status_code, 404, p.status)
        self.assertEqual(self.api.get(f"{URL}{self.live.slug}/").status_code, 200)

    def test_unpublished_never_found_by_search_ids_or_collections(self):
        ids = ",".join(str(p.pk) for p in self.hidden.values())
        self.assertEqual(self.names(ids=ids), [])
        self.assertEqual(self.names(q="hidden"), [])
        c = Collection.objects.create(slug="edit", title="Edit")
        for i, p in enumerate([*self.hidden.values(), self.live]):
            CollectionItem.objects.create(collection=c, product=p, position=i)
        self.assertEqual(self.names(collection="edit"), ["Live Dress"])
        suggest = self.get("/api/v1/catalogue/search/suggest/", q="hidden")
        self.assertEqual((suggest["products"], suggest["terms"]), ([], []))

    def test_unpublished_never_recommended(self):
        other = f.product("Live Boot", cat=f.category("Boots", "shoes"), type="Boots")
        f.product("Hidden Heel", cat=f.category("Heels", "shoes"), type="Heels", status=ProductStatus.PENDING)
        rec = self.get(f"{URL}{self.live.slug}/recommendations/")
        self.assertEqual([p["name"] for p in rec["complete_the_look"]], [other.name])

    def test_inactive_category_hides_its_products(self):
        self.live.category.is_active = False
        self.live.category.save()
        self.assertEqual(self.names(), [])
        self.assertEqual(self.api.get(f"{URL}{self.live.slug}/").status_code, 404)

    def test_reviewers_can_preview_unpublished(self):
        draft = self.hidden[ProductStatus.PENDING]
        customer = User.objects.create_user("c@example.com", "pw")
        moderator = User.objects.create_user("m@example.com", "pw", account_type="staff", staff_roles=["product_moderator"])
        self.api.force_login(customer)
        self.assertEqual(self.api.get(f"{URL}{draft.slug}/").status_code, 404)
        self.api.force_login(moderator)
        self.assertEqual(self.api.get(f"{URL}{draft.slug}/").status_code, 200)
        self.assertEqual(self.names(), ["Live Dress"], "previews never leak into listings")


class FilterTests(Base):
    def setUp(self):
        super().setUp()
        shoes = f.category("Sneakers", "shoes")
        self.dress = f.product("Black Dress", price="80", colours=(("Black", "#111111"),), brand_name="Onde")
        self.sale = f.product("Ivory Blouse", price="60", was="90", type="Tops", colours=(("Ivory", "#f3eee3"),))
        self.shirt = f.product("Linen Shirt", price="120", department="men", type="Shirts", cat=f.category("Men's Clothing"))
        self.sneaker = f.product("Court Sneaker", price="150", cat=shoes, type="Sneakers", department="unisex", sizes=("40", "41"), is_new=True)
        # Size M of the dress is sold out; the sneaker is sold out altogether.
        InventoryRecord.objects.filter(variant__product=self.dress, variant__size="M").update(on_hand=0)
        self.empty = f.product("Sold Out Sneaker", price="140", cat=shoes, type="Sneakers", department="unisex", sizes=("40",), stock=0)

    def test_scope_filters(self):
        self.assertCountEqual(self.names(department="women"), ["Black Dress", "Ivory Blouse"])
        self.assertCountEqual(self.names(group="shoes"), ["Court Sneaker", "Sold Out Sneaker"])
        self.assertCountEqual(self.names(group="shoes,clothing", department="men"), ["Linen Shirt"])
        self.assertEqual(self.names(sale=1), ["Ivory Blouse"])
        self.assertEqual(self.names(new=1), ["Court Sneaker"])
        self.assertCountEqual(self.names(category="sneakers"), ["Court Sneaker", "Sold Out Sneaker"])

    def test_shopper_filters(self):
        self.assertCountEqual(self.names(type=["Tops", "Shirts"]), ["Ivory Blouse", "Linen Shirt"])
        self.assertEqual(self.names(colour="Ivory"), ["Ivory Blouse"])
        self.assertEqual(self.names(brand="Onde"), ["Black Dress"])
        self.assertCountEqual(self.names(min_price=70, max_price=130), ["Black Dress", "Linen Shirt"])
        self.assertNotIn("Sold Out Sneaker", self.names(in_stock=1))

    def test_size_filter_means_available_in_that_size(self):
        self.assertNotIn("Black Dress", self.names(size="M"))
        self.assertIn("Black Dress", self.names(size="S"))
        self.assertEqual(self.names(size="40"), ["Court Sneaker"])

    def test_nonsense_values_are_ignored_not_errors(self):
        self.assertEqual(len(self.names(min_price="abc", max_price="-5", sort="cheapest", in_stock="maybe")), 5)
        self.assertEqual(self.names(ids="1;drop"), [], "ids that are not numbers or style codes match nothing")
        self.assertEqual(self.names(ids=self.dress.style_code.lower()), ["Black Dress"], "style codes work too")

    def test_facets_describe_the_page_not_the_filters(self):
        data = self.get(department="women", colour="Ivory", facets=1)
        self.assertEqual([p["name"] for p in data["results"]], ["Ivory Blouse"])
        self.assertEqual(data["facets"]["type"], ["Dresses", "Tops"])
        self.assertEqual(data["facets"]["colour"], [{"name": "Black", "hex": "#111111"}, {"name": "Ivory", "hex": "#f3eee3"}])
        self.assertEqual(data["facets"]["size"], ["S", "M"])
        self.assertEqual(data["facets"]["price"], [60, 80])

    def test_sorting(self):
        self.assertEqual(self.names(sort="price-asc")[:2], ["Ivory Blouse", "Black Dress"])
        self.assertEqual(self.names(sort="price-desc")[0], "Court Sneaker")
        self.assertEqual(self.names()[-1], "Sold Out Sneaker", "recommended puts sold-out pieces last")

    def test_pagination(self):
        data = self.get(page_size=2)
        self.assertEqual((data["count"], len(data["results"])), (5, 2))
        self.assertIsNotNone(data["next"])
        self.assertEqual(len(self.get(page_size=2, page=3)["results"]), 1)

    def test_card_shape(self):
        card = next(p for p in self.get()["results"] if p["name"] == "Black Dress")
        self.assertEqual(card["price"], 80.0)
        self.assertIsNone(card["original_price"])
        self.assertEqual((card["sizes"], card["sold_out_sizes"], card["stock"], card["stock_status"]), (["S", "M"], ["M"], 4, "low-stock"))
        self.assertEqual(card["colours"][0]["images"], [{"id": card["colours"][0]["images"][0]["id"]}])
        self.assertEqual(card["group"], "clothing")
        blouse = next(p for p in self.get()["results"] if p["name"] == "Ivory Blouse")
        self.assertEqual(blouse["original_price"], 90.0)


class SearchTests(Base):
    def setUp(self):
        super().setUp()
        f.product("Noor Column Dress", type="Dresses")
        f.product("Fold Hoops", type="Earrings", cat=f.category("Jewellery", "jewellery"), colours=(("Gold", "#c9a253"),), sizes=("One size",))
        f.product("Plain Tee", type="T-Shirts", description="Pairs well with a column dress.")
        f.product("Café Crème Scarf", type="Scarves", cat=f.category("Accessories", "accessories"))

    def test_plural_and_prefix(self):
        self.assertEqual(self.names(q="dresses")[0], "Noor Column Dress")
        self.assertEqual(self.names(q="earr"), ["Fold Hoops"])
        self.assertEqual(self.names(q="cafe"), ["Café Crème Scarf"])

    def test_every_word_must_match(self):
        self.assertEqual(self.names(q="gold ear"), ["Fold Hoops"])
        self.assertEqual(self.names(q="gold dress"), [])

    def test_name_outranks_description(self):
        self.assertEqual(self.names(q="column"), ["Noor Column Dress", "Plain Tee"])

    def test_empty_or_symbol_query_finds_nothing(self):
        self.assertEqual(self.names(q=""), [])
        self.assertEqual(self.names(q="&|!:*"), [])

    def test_suggestions(self):
        data = self.get("/api/v1/catalogue/search/suggest/", q="ear")
        self.assertEqual(data["terms"], ["Earrings"])
        self.assertEqual([p["name"] for p in data["products"]], ["Fold Hoops"])


class DetailTests(Base):
    def test_size_chart_falls_back_to_category(self):
        women = f.category()
        women.size_chart = f.chart("women")
        women.save()
        p = f.product(cat=women)
        self.assertEqual(self.get(f"{URL}{p.slug}/")["size_chart"]["slug"], "women")
        p.size_chart = f.chart("denim")
        p.save()
        self.assertEqual(self.get(f"{URL}{p.slug}/")["size_chart"]["slug"], "denim")

    def test_measurements_optional_and_converted(self):
        p = f.product()
        self.assertIsNone(self.get(f"{URL}{p.slug}/")["measurements"])
        ProductMeasurement.objects.create(product=p, size="M", name="Chest", value_cm=Decimal("101.6"))
        ProductMeasurement.objects.create(product=p, size="S", name="Chest", value_cm=Decimal("96.5"))
        self.assertEqual(self.get(f"{URL}{p.slug}/")["measurements"], {"unit": "cm", "columns": ["Chest"], "rows": [["S", "96.5"], ["M", "101.6"]]})
        p.measurement_unit = MeasurementUnit.INCH
        p.save()
        self.assertEqual(self.get(f"{URL}{p.slug}/")["measurements"]["rows"], [["S", "38"], ["M", "40"]])

    def test_validation_rules(self):
        p = f.product(price="100")
        p.compare_at_price = Decimal("90")
        with self.assertRaises(ValidationError):
            p.full_clean()
        c = f.category("Knits", attributes=["Fit"])
        p.compare_at_price, p.category, p.attributes = None, c, {"Colourway": "x"}
        with self.assertRaises(ValidationError):
            p.full_clean()

    def test_home_rows(self):
        a, b = f.product("Trend", is_new=True), f.product("Fresh", is_new=True)
        c = Collection.objects.create(slug="trending-now", title="Trending", is_listed=False)
        CollectionItem.objects.create(collection=c, product=a)
        data = self.get("/api/v1/catalogue/home/")
        self.assertEqual([p["name"] for p in data["trending"]], ["Trend"])
        self.assertEqual([p["name"] for p in data["new_arrivals"]], ["Fresh"], "nothing repeats across rows")
        self.assertEqual(self.get("/api/v1/catalogue/collections/"), [], "unlisted collections stay off the list")
