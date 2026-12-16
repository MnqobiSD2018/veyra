from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.dollar_deals import services as deals
from apps.ledger import services as ledger
from apps.ledger.models import Account
from apps.orders import services as orders
from apps.orders.models import Order, OrderLine, SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, staff
from apps.promotions import services
from apps.promotions.models import Campaign, Coupon
from apps.sellers.tests.factories import approved_seller

D = Decimal


def as_user(user) -> APIClient:
    api = APIClient()
    api.force_login(user)
    return api


class PromotionBase(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.marketing = as_user(staff("marketing@example.com", "marketing_manager"))
        self.dress = f.product("Silk Dress", price="60", stock=5)

    def coupon(self, **over):
        body = {"code": "welcome10", "description": "10% off", "kind": "percent", "value": "10", "max_discount": "5",
                "min_subtotal": "50", "starts_at": (timezone.now() - timedelta(hours=1)).isoformat(), **over}
        res = self.marketing.post("/api/v1/manage/coupons/", body, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()

    def quote_with(self, code, api=None):
        return (api or self.api).post("/api/v1/checkout/quote/", {"city": "Harare", "delivery_method": "standard",
                                                                  "coupon_code": code}, format="json").json()

    def place_with(self, code, api=None, **over):
        expected = self.quote_with(code, api)["total"]
        return self.checkout(api=api, expected=expected, coupon_code=code, **over)


class CouponTests(PromotionBase):
    def test_a_coupon_from_quote_to_ledger(self):
        made = self.coupon()
        self.assertEqual(made["code"], "WELCOME10", "codes are stored in capitals and matched without case")
        res = self.marketing.post("/api/v1/manage/coupons/", {**{k: made[k] for k in ("kind", "value", "starts_at")},
                                                               "code": "Welcome10"}, format="json")
        self.assertEqual(res.json()["error"]["fields"]["code"], ["That code is already in use."])

        self.add(self.dress)
        q = self.quote_with("welcome10")
        self.assertEqual((q["subtotal"], q["discount_total"], q["delivery_total"], q["total"], q["coupon"]["code"], q["coupon_error"]),
                         (60.0, 5.0, 8.0, 63.0, "WELCOME10", ""), "10% is $6, capped at $5")
        bad = self.quote_with("NOPE-123")
        self.assertEqual((bad["discount_total"], bad["total"], bad["coupon_error"]), (0.0, 68.0, "That code isn’t valid."))
        res = self.checkout(expected="63.00", coupon_code="NOPE-123")
        self.assertEqual(res.json()["error"]["fields"]["coupon_code"], ["That code isn’t valid."])

        res = self.place_with("WELCOME10")
        self.assertEqual(res.status_code, 201, res.content)
        order = res.json()["order"]
        self.assertEqual((order["discount_total"], order["coupon_code"], order["total"]), (5.0, "WELCOME10", 63.0))
        sub = SellerOrder.objects.get(order__number=order["number"])
        self.assertEqual((sub.coupon_discount, sub.seller_payable), (D("5.00"), D("46.15")), "VEYRA pays: the seller is paid in full")
        self.assertEqual(self.confirm(order["number"]).status_code, 200)
        b = ledger.balances(suborder_id=sub.pk)
        self.assertEqual((b[Account.DISCOUNTS], b[Account.MARKUP_REVENUE], b[Account.SELLER_PAYABLE]), (D("5.00"), D("13.85"), D("46.15")))
        self.assertEqual(ledger.balances(transaction__order__number=order["number"])[Account.CASH], D("63.00"))
        listed = self.marketing.get("/api/v1/manage/coupons/").json()["results"][0]
        self.assertEqual((listed["times_used"], listed["discount_given"]), (1, 5.0))

        # A refund gives back what was paid, discount and all.
        orders.refund_shipment(sub, self.ops, "Too small", {sub.lines.get().pk: "sellable"})
        b = ledger.balances(suborder_id=sub.pk)
        self.assertEqual((b[Account.DISCOUNTS], b[Account.REFUND_LIABILITY]), (D("0.00"), D("63.00")))

    def test_limits(self):
        self.coupon(per_customer_limit=1, usage_limit=2)
        self.add(self.dress)
        number = self.place_with("WELCOME10").json()["order"]["number"]
        self.add(self.dress)
        res = self.place_with("WELCOME10")
        self.assertEqual(res.json()["error"]["fields"]["coupon_code"], ["You’ve already used that code."], "checked by email for guests")
        # The first order lapses unpaid, so the use comes back.
        orders.expire_overdue(now=timezone.now() + timedelta(days=3))
        self.assertEqual(Order.objects.get(number=number).status, "expired")
        self.assertEqual(self.place_with("WELCOME10").status_code, 201)

        other = APIClient()
        self.add(self.dress, api=other)
        self.assertEqual(self.place_with("WELCOME10", api=other, email="rudo@example.com").status_code, 201)
        third = APIClient()
        self.add(self.dress, api=third)
        self.assertEqual(self.quote_with("WELCOME10", api=third)["coupon_error"], "That code has been fully used.")

    def test_rules(self):
        self.coupon()
        self.coupon(code="LATER", starts_at=(timezone.now() + timedelta(days=1)).isoformat())
        self.coupon(code="OLD", ends_at=(timezone.now() - timedelta(minutes=1)).isoformat(),
                    starts_at=(timezone.now() - timedelta(days=2)).isoformat())
        self.coupon(code="OFF", is_active=False)
        self.coupon(code="TEN", kind="fixed", value="10", max_discount=None, min_subtotal="0")
        self.coupon(code="FIRST", first_order_only=True, min_subtotal="0")
        cheap = f.product("Cotton Tee", price="20", stock=5)
        self.add(cheap)
        self.assertEqual(self.quote_with("later")["coupon_error"], "That code isn’t valid.")
        self.assertEqual(self.quote_with("old")["coupon_error"], "That code has expired.")
        self.assertEqual(self.quote_with("off")["coupon_error"], "That code isn’t valid.")
        self.assertEqual(self.quote_with("welcome10")["coupon_error"], "That code needs at least $50.00 of full-price pieces.")
        self.assertEqual(self.quote_with("TEN")["discount_total"], 10.0)
        self.place()
        self.add(cheap)
        self.assertEqual(self.place_with("FIRST").json()["error"]["fields"]["coupon_code"], ["That code is for a first order only."])

        res = self.marketing.post("/api/v1/manage/coupons/", {"code": "HUGE", "kind": "percent", "value": "95",
                                                               "starts_at": timezone.now().isoformat()}, format="json")
        self.assertEqual(res.json()["error"]["fields"]["value"], ["A percentage must be between 1 and 90."])
        self.assertEqual(as_user(self.finance).get("/api/v1/manage/coupons/").status_code, 403)

    def test_coupons_skip_pieces_already_on_a_promotional_price(self):
        self.coupon(code="TEN", kind="fixed", value="10", max_discount=None, min_subtotal="0")
        clutch = f.product("Raffia Clutch", price="30", stock=3)
        deals.add(clutch, self.ops, units=3)
        self.add(clutch)
        self.assertEqual(self.quote_with("TEN")["coupon_error"], "That code doesn’t apply to $2 Edit or sale pieces.")
        self.add(self.dress)
        q = self.quote_with("TEN")
        self.assertEqual((q["subtotal"], q["discount_total"]), (62.0, 10.0))
        number = self.place_with("TEN").json()["order"]["number"]
        lines = {l.product_name: l.coupon_discount for l in OrderLine.objects.filter(suborder__order__number=number)}
        self.assertEqual(lines, {"Raffia Clutch": D("0.00"), "Silk Dress": D("10.00")})

    def test_shares_add_up_to_the_cent(self):
        self.assertEqual(services_allocate(D("10.00"), [D("33.33"), D("33.33"), D("33.34")]), D("10.00"))


def services_allocate(amount, weights):
    from apps.promotions.coupons import allocate

    return sum(allocate(amount, weights), D("0"))


class FlashSaleTests(PromotionBase):
    def setUp(self):
        super().setUp()
        self.seller = approved_seller("lindiwe@example.com", store="Lindiwe Linen")
        self.shirt = f.product("Linen Shirt", price="40", supplier=D("30"), stock=4, seller=self.seller)
        now = timezone.now()
        res = self.marketing.post("/api/v1/manage/campaigns/", {
            "name": "Midweek Flash", "kind": "flash_sale", "headline": "Midweek flash sale", "subheading": "Until Thursday",
            "starts_at": (now - timedelta(minutes=5)).isoformat(), "ends_at": (now + timedelta(hours=6)).isoformat()}, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.campaign = res.json()

    def item(self, product, price):
        return self.marketing.post(f"/api/v1/manage/campaigns/{self.campaign['id']}/items/", {"product": product.pk,
                                                                                            "sale_price": price}, format="json")

    def test_a_flash_sale_from_schedule_to_ledger(self):
        res = self.item(self.shirt, "45")
        self.assertEqual(res.json()["error"]["fields"]["sale_price"], ["Choose a price below the current $40.00."])
        res = self.item(self.shirt, "28")
        self.assertEqual(res.json()["items"][0]["supplier_price"], 30.0, "staff can see it sells below what the seller is owed")
        self.assertIsNone(self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()["offer"], "drafts don't change prices")
        self.assertEqual(self.api.get("/api/v1/promotions/live/").json()["campaigns"], [])

        res = self.marketing.post(f"/api/v1/manage/campaigns/{self.campaign['id']}/schedule/")
        self.assertEqual((res.json()["status"], res.json()["running"]), ("scheduled", True))
        card = self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()
        self.assertEqual((card["price"], card["original_price"], card["offer"]["kind"]), (28.0, 40.0, "flash"))
        self.assertIn("Linen Shirt", [p["name"] for p in self.api.get("/api/v1/catalogue/products/?sale=1").json()["results"]])
        prices = [p["price"] for p in self.api.get("/api/v1/catalogue/products/?sort=price-asc&max_price=30").json()["results"]]
        self.assertEqual(prices, [28.0], "filters and sorting use the price shoppers pay")
        self.assertEqual(self.api.get("/api/v1/promotions/live/").json()["campaigns"][0]["headline"], "Midweek flash sale")

        self.add(self.shirt)
        number = self.place()["number"]
        line = OrderLine.objects.get(suborder__order__number=number)
        self.assertEqual((line.unit_retail_price, line.seller_payable, line.veyra_funded, line.offer_kind),
                         (D("28.00"), D("30.00"), D("12.00"), "flash"), "the seller is paid in full; VEYRA pays the $12")
        self.assertEqual(self.confirm(number).status_code, 200)
        self.assertEqual(ledger.balances(suborder_id=line.suborder_id)[Account.DISCOUNTS], D("12.00"))
        results = self.marketing.get(f"/api/v1/manage/campaigns/{self.campaign['id']}/").json()["results"]
        self.assertEqual((results["units_sold"], results["discounts_paid_by_veyra"]), (1, 12.0))

        # Cancelling stops it straight away; the order keeps its price.
        self.marketing.post(f"/api/v1/manage/campaigns/{self.campaign['id']}/cancel/")
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()["price"], 40.0)
        self.assertEqual(OrderLine.objects.get(pk=line.pk).unit_retail_price, D("28.00"))

    def test_one_sale_at_a_time_and_the_two_dollar_edit_comes_first(self):
        self.item(self.shirt, "28")
        self.marketing.post(f"/api/v1/manage/campaigns/{self.campaign['id']}/schedule/")
        now = timezone.now()
        other = self.marketing.post("/api/v1/manage/campaigns/", {"name": "Weekend", "kind": "flash_sale", "starts_at": now.isoformat(),
                                                                   "ends_at": (now + timedelta(days=1)).isoformat()}, format="json").json()
        res = self.marketing.post(f"/api/v1/manage/campaigns/{other['id']}/items/", {"product": self.shirt.pk, "sale_price": "20"},
                                  format="json")
        self.assertIn("already in “Midweek Flash”", res.json()["error"]["message"])
        deals.add(self.shirt, self.ops, units=2)
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()["offer"]["kind"], "deal")

    def test_sales_end_on_their_own(self):
        self.item(self.shirt, "28")
        self.marketing.post(f"/api/v1/manage/campaigns/{self.campaign['id']}/schedule/")
        Campaign.objects.filter(pk=self.campaign["id"]).update(ends_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()["price"], 40.0)
        services.expire()
        self.assertEqual(Campaign.objects.get(pk=self.campaign["id"]).status, "ended")
        res = self.marketing.patch(f"/api/v1/manage/campaigns/{self.campaign['id']}/", {"name": "Again"}, format="json")
        self.assertEqual(res.status_code, 400)
