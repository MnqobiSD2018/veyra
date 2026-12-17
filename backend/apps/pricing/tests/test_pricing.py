from apps.sellers.tests.factories import approved_seller
from datetime import timedelta
from decimal import Decimal as D

from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue import services as catalogue
from apps.catalogue.models import Product, ProductStatus
from apps.catalogue.tests import factories as f
from apps.pricing import services as s
from apps.pricing.models import MarkupRule, PriceHistory, PriceRequest, PricingStatus, ProductPricing

User = get_user_model()


def staff(email, *roles):
    return User.objects.create_user(email, "pw", account_type="staff", staff_roles=list(roles))


class ArithmeticTests(TestCase):
    def test_spec_examples(self):
        self.assertEqual(s.calculate("10", "percent", 30).retail_price, D("13.00"))
        self.assertEqual(s.calculate("10", "fixed", "4").retail_price, D("14.00"))
        q = s.calculate(D("10"), "percent", 30)
        self.assertEqual((q.markup_amount, q.margin_percent), (D("3.00"), D("23.1")))

    def test_rounds_half_up_to_the_cent(self):
        self.assertEqual(s.calculate("10.05", "percent", "15").retail_price, D("11.56"))  # 11.5575
        self.assertEqual(s.calculate("0.07", "percent", "50").retail_price, D("0.11"))    # 0.105
        self.assertEqual(s.calculate("33.33", "percent", "0").retail_price, D("33.33"))
        self.assertEqual(s.money("10.005"), D("10.01"))

    def test_refuses_floats_and_nonsense(self):
        with self.assertRaises(TypeError):
            s.money(10.1)
        for bad in ["abc", "NaN", "Infinity"]:
            with self.assertRaises(s.PriceRuleBroken):
                s.money(bad)
        with self.assertRaises(s.PriceRuleBroken):
            s.calculate("10", "percent", "-5")
        with self.assertRaises(s.PriceRuleBroken):
            s.calculate("10", "double", "5")

    def test_proposed_markup_follows_the_category_tree(self):
        parent = f.category("Women's Clothing")
        child = f.category("Dresses", parent=parent, slug="dresses")
        self.assertEqual(s.proposed_markup(child), ("percent", D("30")))  # the standard rule the migration adds
        MarkupRule.objects.filter(category=None).update(value=D("25"))
        self.assertEqual(s.proposed_markup(child)[1], D("25"))
        MarkupRule.objects.filter(category=None).update(is_active=False)
        self.assertEqual(s.proposed_markup(child)[1], D("30"))  # no active rule: the setting
        MarkupRule.objects.create(name="Clothing", category=parent, markup_type="fixed", value=D("6"))
        self.assertEqual(s.proposed_markup(child), ("fixed", D("6")))


class WorkflowTests(TestCase):
    def setUp(self):
        self.seller = approved_seller("seller@example.com")
        self.admin = staff("pricing@example.com", "admin_staff")
        self.product = f.product("Linen Shirt", status=ProductStatus.DRAFT, price=None, seller=self.seller)

    def pricing(self):
        return ProductPricing.objects.get(product=self.product)

    def test_scenario_d(self):
        """$10 supplier price + 30% markup = $13 for the customer, the POS and the seller's view."""
        req = s.submit_supplier_price(self.product, "10.00", self.seller, note="Minimum order 10")
        self.assertEqual(self.pricing().status, PricingStatus.AWAITING)
        catalogue.transition(self.product, "submit", self.seller)
        catalogue.transition(self.product, "approve", self.admin)
        with self.assertRaises(catalogue.IncompleteProduct):
            catalogue.transition(self.product, "publish", self.admin)  # pricing is reviewed separately

        s.approve(req, self.admin, "percent", "30")  # both reviews done: a seller's product goes on sale by itself
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, "published")
        self.assertEqual(self.product.price, D("13.00"))

        card = self.client.get(f"/api/v1/catalogue/products/?ids={self.product.pk}").json()["results"][0]
        self.assertEqual(card["price"], 13.0)
        self.assertNotIn("supplier_price", str(card))
        line = s.price_line(self.product, 2)  # what checkout and the POS use
        self.assertEqual((line.unit_retail_price, line.line_total, line.seller_payable, line.markup_total),
                         (D("13.00"), D("26.00"), D("20.00"), D("6.00")))

        api = APIClient()
        api.force_login(self.seller)
        mine = api.get(f"/api/v1/seller/products/{self.product.pk}/pricing/").json()
        self.assertEqual((mine["supplier_price"], mine["retail_price"], mine["payable_per_unit"], mine["status"]),
                         (10.0, 13.0, 10.0, "approved"))
        self.assertNotIn("markup", str(mine))

    def test_seller_cannot_set_the_retail_price(self):
        api = APIClient()
        api.force_login(self.seller)
        url = f"/api/v1/seller/products/{self.product.pk}/pricing/"
        res = api.post(url, {"supplier_price": "10.00", "retail_price": "1.00", "markup_value": "0"}, format="json")
        self.assertEqual(res.status_code, 201)
        req = PriceRequest.objects.get(product=self.product)
        self.assertEqual((req.supplier_price, req.final_retail, req.markup_value), (D("10.00"), None, None))
        # None of the staff pricing tools are open to a seller.
        for method, path in [("get", "requests/"), ("post", f"requests/{req.pk}/approve/"), ("get", "products/"),
                             ("post", f"products/{self.product.pk}/suspend/"), ("get", "markup-rules/")]:
            self.assertEqual(getattr(api, method)(f"/api/v1/manage/pricing/{path}", {}, format="json").status_code, 403, path)
        # The catalogue staff API and the admin cannot write a price either.
        self.assertIn("price", __import__("apps.catalogue.admin", fromlist=["ProductAdmin"]).ProductAdmin.readonly_fields)

    def test_sellers_only_see_their_own_products(self):
        other = approved_seller("other@example.com")
        api = APIClient()
        api.force_login(other)
        url = f"/api/v1/seller/products/{self.product.pk}/pricing/"
        self.assertEqual(api.get(url).status_code, 404)
        self.assertEqual(api.post(url, {"supplier_price": "1.00"}, format="json").status_code, 404)
        api.force_login(User.objects.create_user("shopper@example.com", "pw"))
        self.assertEqual(api.get(url).status_code, 403)

    def test_override_needs_a_reason_and_cannot_go_below_supplier_price(self):
        req = s.submit_supplier_price(self.product, "10.00", self.seller)
        with self.assertRaises(s.PriceRuleBroken):
            s.approve(req, self.admin, "percent", "30", final_retail="12.99")
        with self.assertRaises(s.PriceRuleBroken):
            s.approve(req, self.admin, "percent", "30", final_retail="9.99", override_reason="Clearance")
        with self.assertRaises(s.PriceRuleBroken):
            s.approve(req, self.admin, "percent", "30", compare_at_price="13.00")
        s.approve(req, self.admin, "percent", "30", final_retail="12.99", override_reason="Price point", compare_at_price="18")
        req.refresh_from_db()
        self.assertEqual((req.calculated_retail, req.final_retail, req.override_reason), (D("13.00"), D("12.99"), "Price point"))
        p = self.pricing()
        self.assertEqual((p.retail_price, p.markup_amount, p.compare_at_price), (D("12.99"), D("2.99"), D("18.00")))

    def test_price_change_keeps_the_old_price_until_approved(self):
        s.approve(s.submit_supplier_price(self.product, "10.00", self.seller), self.admin, "percent", "30")
        change = s.submit_supplier_price(self.product, "12.00", self.seller, note="Cotton costs went up")
        self.assertEqual(self.pricing().retail_price, D("13.00"), "old price stays in force while the change is reviewed")
        newer = s.submit_supplier_price(self.product, "11.00", self.seller)
        change.refresh_from_db()
        self.assertEqual(change.status, PriceRequest.Status.SUPERSEDED)
        with self.assertRaises(s.PriceRuleBroken):
            s.approve(change, self.admin, "percent", "30")
        s.approve(newer, self.admin, "fixed", "4")
        self.assertEqual(self.pricing().retail_price, D("15.00"))
        events = list(PriceHistory.objects.filter(product=self.product).order_by("id").values_list("event", "supplier_price", "retail_price"))
        self.assertEqual(events, [("approved", D("10.00"), D("13.00")), ("approved", D("11.00"), D("15.00"))])

    def test_reject_needs_a_note_and_leaves_the_price_alone(self):
        req = s.submit_supplier_price(self.product, "10.00", self.seller)
        with self.assertRaises(s.PriceRuleBroken):
            s.reject(req, self.admin, " ")
        s.reject(req, self.admin, "Too high for this category")
        self.assertEqual(self.pricing().status, PricingStatus.AWAITING)
        self.assertIsNone(Product.objects.get(pk=self.product.pk).price)

    def test_scheduled_price_starts_on_its_date(self):
        s.approve(s.submit_supplier_price(self.product, "10.00", self.seller), self.admin, "percent", "30")
        later = timezone.now() + timedelta(days=2)
        req = s.approve(s.submit_supplier_price(self.product, "20.00", self.seller), self.admin, "percent", "30", effective_at=later)
        self.assertEqual(req.status, PriceRequest.Status.SCHEDULED)
        self.assertEqual(s.apply_scheduled(), 0)
        self.assertEqual(self.pricing().retail_price, D("13.00"))
        self.assertEqual(s.apply_scheduled(now=later + timedelta(minutes=1)), 1)
        self.assertEqual((self.pricing().retail_price, Product.objects.get(pk=self.product.pk).price), (D("26.00"), D("26.00")))

    def test_suspended_products_leave_the_shop_and_cannot_be_priced_for_sale(self):
        live = f.product("Live Piece", price="50")
        url = f"/api/v1/catalogue/products/?ids={live.pk}"
        self.assertEqual(self.client.get(url).json()["count"], 1)
        with self.assertRaises(s.PriceRuleBroken):
            s.suspend(live, self.admin, "")
        s.suspend(live, self.admin, "Supplier price disputed")
        self.assertEqual(self.client.get(url).json()["count"], 0)
        self.assertEqual(self.client.get(f"/api/v1/catalogue/products/{live.slug}/").status_code, 404)
        with self.assertRaises(s.PriceUnavailable):
            s.price_line(live, 1)
        s.reinstate(live, self.admin)
        self.assertEqual(s.price_line(live, 1).unit_retail_price, D("50.00"))
        self.assertEqual(list(PriceHistory.objects.filter(product=live).order_by("id").values_list("event", flat=True)),
                         ["approved", "suspended", "reinstated"])

    def test_history_cannot_be_changed(self):
        s.approve(s.submit_supplier_price(self.product, "10.00", self.seller), self.admin, "percent", "30")
        h = PriceHistory.objects.get(product=self.product)
        with self.assertRaises(ValueError):
            h.save()
        with self.assertRaises(ValueError):
            h.delete()
        for sql in ["UPDATE pricing_pricehistory SET retail_price = 1", "DELETE FROM pricing_pricehistory"]:
            with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as c:
                c.execute(sql)

    def test_supplier_price_validation(self):
        for bad in ["0", "-1", "100000.01"]:
            with self.assertRaises(s.PriceRuleBroken, msg=bad):
                s.submit_supplier_price(self.product, bad, self.seller)
        with self.assertRaises(s.PriceRuleBroken):
            s.submit_supplier_price(self.product, "10", self.seller, currency="EUR")


class StaffApiTests(TestCase):
    URL = "/api/v1/manage/pricing/"

    def setUp(self):
        self.api = APIClient()
        self.api.force_login(staff("finance@example.com", "finance_admin"))
        self.product = f.product("Wool Coat", status=ProductStatus.PENDING, price=None)

    def test_review_flow_over_the_api(self):
        res = self.api.post(f"{self.URL}products/{self.product.pk}/supplier-price/", {"supplier_price": "10.00"}, format="json")
        self.assertEqual(res.status_code, 201)
        pending = self.api.get(self.URL + "requests/", {"status": "pending"}).json()["results"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["proposed"]["retail_price"], 13.0)
        quote = self.api.post(self.URL + "requests/preview/", {"supplier_price": "10", "markup_type": "fixed", "markup_value": "4"},
                              format="json").json()
        self.assertEqual((quote["retail_price"], quote["margin_percent"]), (14.0, 28.6))
        bad = self.api.post(f"{self.URL}requests/{pending[0]['id']}/approve/", {"markup_type": "percent", "markup_value": "30",
                                                                               "final_retail": "12"}, format="json")
        self.assertEqual((bad.status_code, bad.json()["error"]["code"]), (400, "invalid_price"))
        ok = self.api.post(f"{self.URL}requests/{pending[0]['id']}/approve/", {"markup_type": "percent", "markup_value": "30"}, format="json")
        self.assertEqual((ok.json()["status"], ok.json()["final_retail"]), ("approved", 13.0))
        row = self.api.get(f"{self.URL}products/{self.product.pk}/").json()
        self.assertEqual((row["retail_price"], row["markup_amount"], row["margin_percent"]), (13.0, 3.0, 23.1))
        self.assertEqual(len(self.api.get(f"{self.URL}products/{self.product.pk}/history/").json()["results"]), 1)

    def test_unusual_margins(self):
        thin = f.product("Thin", price="10", supplier="9.50")
        fat = f.product("Fat", price="100", supplier="20")
        f.product("Normal", price="13", supplier="10")
        names = lambda m: [r["product"] for r in self.api.get(self.URL + "products/", {"margin": m}).json()["results"]]
        self.assertEqual((names("low"), names("high")), ([thin.name], [fat.name]))

    def test_markup_rules(self):
        rules = self.api.get(self.URL + "markup-rules/").json()
        self.assertEqual([(r["name"], r["category"], r["value"]) for r in rules], [("VEYRA standard markup", None, 30.0)])
        dup = self.api.post(self.URL + "markup-rules/", {"name": "Again", "markup_type": "fixed", "value": "3"}, format="json")
        self.assertEqual(dup.status_code, 400)
        cat = self.product.category
        res = self.api.post(self.URL + "markup-rules/", {"name": "Dresses", "category": cat.pk, "markup_type": "fixed", "value": "6"},
                            format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(self.api.post(self.URL + "markup-rules/", {"name": "x", "markup_type": "percent", "value": "5000",
                                                                    "category": cat.pk}, format="json").status_code, 400)

    def test_who_can_manage_prices(self):
        url = self.URL + "requests/"
        for role, code in [("super_admin", 200), ("admin_staff", 200), ("finance_admin", 200),
                           ("product_moderator", 403), ("order_manager", 403), ("marketing_manager", 403)]:
            self.api.force_login(staff(f"{role}@example.com", role))
            self.assertEqual(self.api.get(url).status_code, code, role)

    def test_moderators_never_see_margins(self):
        self.api.force_login(staff("mod@example.com", "product_moderator"))
        row = self.api.get("/api/v1/manage/catalogue/products/").json()["results"][0]
        self.assertEqual(row["pricing_status"], "awaiting")
        self.assertFalse({"supplier_price", "markup_amount", "margin_percent"} & set(row))
