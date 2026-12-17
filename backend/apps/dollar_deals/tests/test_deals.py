"""The $2 Edit, including the $2 Deals journey from Part 21 of the specification:

Seller selects product → Submits deal → Admin approves → Product appears in $2 Edit → Customer purchases →
Backend validates price and stock → Order is created → Seller sees the order.
"""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.dollar_deals import services
from apps.dollar_deals.models import Deal, DealStatus
from apps.ledger import services as ledger
from apps.ledger.models import Account
from apps.orders import services as orders
from apps.orders.models import Order, OrderLine, SellerOrder
from apps.orders.tests.test_checkout import CheckoutBase, staff
from apps.sellers.tests.factories import approved_seller
from apps.stores.models import StoreMember

User = get_user_model()
D = Decimal
EDIT = "/api/v1/catalogue/products/?collection=the-2-edit"


def as_user(user) -> APIClient:
    api = APIClient()
    api.force_login(user)
    return api


class DealBase(CheckoutBase):
    def setUp(self):
        super().setUp()
        self.owner = approved_seller("lindiwe@example.com", first_name="Lindiwe", store="Lindiwe Linen")
        self.marketing = staff("marketing@example.com", "marketing_manager")
        self.boss = staff("boss@example.com", "super_admin")
        # $20, of which the seller is owed $15 and VEYRA's markup is $5.
        self.shirt = f.product("Linen Shirt", price="20", supplier=D("15"), stock=6, seller=self.owner)

    def offer(self, product=None, units=5, **over):
        body = {"product": (product or self.shirt).pk, "units": units, "price": "2.00", "agree": True, **over}
        return as_user(self.owner).post("/api/v1/seller/deals/", body, format="json")

    def approve(self, deal_id, user=None):
        res = as_user(user or self.marketing).post(f"/api/v1/manage/deals/{deal_id}/approve/", {}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        return res.json()

    def edit(self):
        return [p["name"] for p in self.api.get(EDIT).json()["results"]]


class DealJourneyTests(DealBase):
    def test_the_two_dollar_deals_journey(self):
        # Super Admins choose how deals are paid for; marketing can read it but not change it.
        self.assertEqual(as_user(self.marketing).put("/api/v1/manage/deal-settings/", {"funding": "seller"}, format="json").status_code, 403)
        res = as_user(self.boss).put("/api/v1/manage/deal-settings/", {"funding": "shared", "seller_share_percent": 50,
                                                                         "per_order_limit": 2, "max_days": 14}, format="json")
        self.assertEqual(res.status_code, 200, res.content)

        # 1. The seller picks a piece and sees what it earns at $2 before offering it.
        options = as_user(self.owner).get("/api/v1/seller/deals/options/").json()
        terms = next(p for p in options["products"] if p["product"]["id"] == self.shirt.pk)["terms"]
        self.assertEqual((terms["regular_price"], terms["discount"], terms["seller_contribution"], terms["seller_unit_payable"],
                          terms["veyra_contribution"], terms["usual_markup"]), (20.0, 18.0, 9.0, 6.0, 9.0, 5.0))
        self.assertEqual(options["funding"], "shared")

        # 2. Submitting: the price must be exactly $2.00 and confirmed.
        res = self.offer(price="2.50")
        self.assertEqual(res.json()["error"]["fields"]["price"], ["Every piece in the $2 Edit sells for exactly $2.00."])
        self.assertEqual(self.offer(agree=False).status_code, 400)
        self.assertEqual(self.offer(units=13).json()["error"]["fields"]["units"], ["You have 12 in stock, so you can offer up to 12."])
        res = self.offer()
        self.assertEqual(res.status_code, 201, res.content)
        deal = res.json()
        self.assertEqual((deal["status"], deal["state"], deal["seller_unit_payable"], deal["funding"]), ("submitted", "submitted", 6.0, "shared"))
        self.assertEqual(self.offer().status_code, 400, "one open deal per piece")
        self.assertEqual(self.edit(), [], "nothing is in the $2 Edit until VEYRA approves it")

        # 3. VEYRA approves it.
        self.assertEqual(as_user(self.owner).post(f"/api/v1/manage/deals/{deal['id']}/approve/").status_code, 403)
        approved = self.approve(deal["id"])
        self.assertEqual(self.owner.notifications.get(kind="seller.deal_approved").link, "/seller/deals")
        self.assertEqual((approved["status"], approved["state"], approved["seller"]), ("approved", "live", "Lindiwe Linen"))

        # 4. It appears in the $2 Edit at $2, with its regular price struck through.
        card = self.api.get(EDIT).json()["results"][0]
        self.assertEqual((card["name"], card["price"], card["original_price"]), ("Linen Shirt", 2.0, 20.0))
        self.assertEqual((card["offer"]["kind"], card["offer"]["units_left"], card["offer"]["per_order_limit"]), ("deal", 5, 2))
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/{self.shirt.slug}/").json()["price"], 2.0)
        self.assertNotIn("Linen Shirt", [p["name"] for p in self.api.get("/api/v1/catalogue/products/?sale=1").json()["results"]],
                         "the $2 Edit has its own page, not the sale")

        # 5. A customer buys it: at most two per order, priced on the server.
        res = self.api.post("/api/v1/cart/items/", {"product_id": str(self.shirt.pk), "colour": "Black", "size": "M", "quantity": 3},
                            format="json")
        self.assertEqual((res.status_code, res.json()["added"]), (201, 2))
        res = self.api.post("/api/v1/cart/items/", {"product_id": str(self.shirt.pk), "colour": "Black", "size": "S"}, format="json")
        self.assertEqual(res.json()["error"]["message"], "You can buy up to 2 of Linen Shirt at $2.00 in one order.")
        q = self.quote().json()
        self.assertEqual((q["subtotal"], q["delivery_total"], q["total"], q["promotion_savings"]), (4.0, 8.0, 12.0, 36.0))
        self.assertEqual(self.checkout(expected="40.00").status_code, 409, "the regular price is never charged by mistake")
        order = self.place()
        line = order["shipments"][0]["lines"][0]
        self.assertEqual((line["unit_price"], line["regular_price"], line["offer_kind"], line["quantity"]), (2.0, 20.0, "deal", 2))

        # 6. Who is owed what: the seller agreed to $6 a unit; VEYRA pays its half of the discount, on the record.
        db = OrderLine.objects.get(suborder__order__number=order["number"])
        self.assertEqual((db.seller_payable, db.markup_total, db.veyra_funded, db.seller_funded, db.discount_total, db.deal_id),
                         (D("12.00"), D("10.00"), D("18.00"), D("18.00"), D("36.00"), deal["id"]))
        self.assertEqual(Deal.objects.get(pk=deal["id"]).units_claimed, 2)
        self.assertEqual(self.confirm(order["number"]).status_code, 200)
        sub = SellerOrder.objects.get(order__number=order["number"])
        b = ledger.balances(suborder_id=sub.pk)
        self.assertEqual((b[Account.DISCOUNTS], b[Account.SELLER_PAYABLE], b[Account.MARKUP_REVENUE], b[Account.DELIVERY_FEES]),
                         (D("18.00"), D("12.00"), D("10.00"), D("8.00")))
        self.assertEqual(ledger.balances(transaction__order__number=order["number"])[Account.CASH], D("12.00"))

        # 7. The seller sees the order and what they're owed.
        mine = as_user(self.owner).get("/api/v1/seller/orders/").json()["results"]
        self.assertEqual((mine[0]["order_number"], mine[0]["seller_payable"]), (order["number"], 12.0))

        # 8. Staff see how the deal is doing and who paid for the discount.
        perf = as_user(self.marketing).get("/api/v1/manage/deals/performance/").json()
        self.assertEqual((perf["live"], perf["units_sold"], perf["revenue"], perf["veyra_funded"], perf["seller_funded"]),
                         (1, 2, 4.0, 18.0, 18.0))
        listed = as_user(self.marketing).get("/api/v1/manage/deals/").json()
        self.assertEqual((listed["results"][0]["sales"]["units_sold"], listed["counts"]), (2, {"approved": 1}))


class DealRuleTests(DealBase):
    def test_terms_under_each_kind_of_funding(self):
        veyra = services.terms_for(self.shirt, "veyra")
        self.assertEqual((veyra.seller_unit_payable, veyra.veyra_unit_keeps), (D("15.00"), D("-13.00")))
        cheap = f.product("Cotton Tee", price="10", supplier=D("8"), seller=self.owner)
        seller = services.terms_for(cheap, "seller")
        self.assertEqual((seller.seller_contribution, seller.seller_unit_payable, seller.veyra_unit_keeps), (D("8.00"), D("0.00"), D("2.00")))
        with self.assertRaisesMessage(services.DealRuleBroken, "would be more than"):
            services.terms_for(self.shirt, "seller")  # the seller would owe $3 on every one sold
        two = f.product("Hair Tie", price="2", supplier=D("1.50"), seller=self.owner)
        with self.assertRaisesMessage(services.DealRuleBroken, "already costs $2.00"):
            services.terms_for(two)

    def test_only_the_store_owner_offers_deals_and_only_their_own_pieces(self):
        manager = User.objects.create_user("thabo@example.com", "pw", account_type="store_staff")
        StoreMember.objects.create(user=manager, store=self.owner, role="manager", added_by=self.owner)
        res = as_user(manager).post("/api/v1/seller/deals/", {"product": self.shirt.pk, "units": 1, "price": "2.00", "agree": True},
                                    format="json")
        self.assertEqual(res.status_code, 403, "deals change what the store earns, so only the owner offers them")
        other = approved_seller("other@example.com", store="Other Shop")
        res = as_user(other).post("/api/v1/seller/deals/", {"product": self.shirt.pk, "units": 1, "price": "2.00", "agree": True},
                                  format="json")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(as_user(self.owner).get("/api/v1/manage/deals/").status_code, 403)

    def test_refused_and_withdrawn(self):
        deal = self.offer().json()
        res = as_user(self.marketing).post(f"/api/v1/manage/deals/{deal['id']}/reject/", {}, format="json")
        self.assertEqual(res.json()["error"]["fields"]["reason"], ["Say why, so the seller knows."])
        res = as_user(self.marketing).post(f"/api/v1/manage/deals/{deal['id']}/reject/", {"reason": "Photos first"}, format="json")
        self.assertEqual((res.json()["status"], res.json()["decision_note"]), ("rejected", "Photos first"))
        again = self.offer().json()
        self.assertEqual(again["status"], "submitted", "a refused piece can be offered again")
        res = as_user(self.owner).post(f"/api/v1/seller/deals/{again['id']}/withdraw/")
        self.assertEqual(res.json()["status"], "withdrawn")

    def test_a_price_change_before_approval_needs_a_new_offer(self):
        from apps.pricing import services as pricing

        deal = self.offer().json()
        pricing.set_price(self.shirt, D("18"), D("24"))
        res = as_user(self.marketing).post(f"/api/v1/manage/deals/{deal['id']}/approve/")
        self.assertIn("price has changed", res.json()["error"]["message"])


class DealStockAndTimeTests(DealBase):
    def setUp(self):
        super().setUp()
        # VEYRA adds one of its own pieces: one unit, for a day.
        self.bag = f.product("Raffia Clutch", price="30", stock=3)
        res = as_user(self.marketing).post("/api/v1/manage/deals/", {"product": self.bag.pk, "units": 1,
                                                                      "ends_at": (timezone.now() + timedelta(days=1)).isoformat()},
                                           format="json")
        self.assertEqual(res.status_code, 201, res.content)
        self.deal = Deal.objects.get(pk=res.json()["id"])
        self.assertEqual((self.deal.status, self.deal.funding, self.deal.seller_unit_payable), ("approved", "veyra", D("23.08")))

    def add_bag(self, api):
        res = api.post("/api/v1/cart/items/", {"product_id": str(self.bag.pk), "colour": "Black", "size": "M"}, format="json")
        self.assertEqual(res.status_code, 201, res.content)

    def test_sold_out_deals_leave_the_edit_and_come_back_if_an_order_lapses(self):
        other = APIClient()
        self.add_bag(other)  # another shopper has it in their bag at $2
        self.add_bag(self.api)
        order = self.place()
        self.assertEqual(Deal.objects.get(pk=self.deal.pk).units_claimed, 1)
        self.assertEqual(self.edit(), [], "sold out at $2, so it leaves the $2 Edit")
        bag = other.get("/api/v1/cart/").json()
        self.assertEqual(bag["lines"][0]["unit_price"], 30.0)
        self.assertEqual(bag["notices"], ["The price of Raffia Clutch has gone up from $2.00 to $30.00."])

        # The first order isn't paid in time: its unit goes back into the deal.
        orders.expire_overdue(now=timezone.now() + timedelta(days=3))
        self.assertEqual(Order.objects.get(number=order["number"]).status, "expired")
        self.assertEqual(Deal.objects.get(pk=self.deal.pk).units_claimed, 0)
        self.assertEqual(self.edit(), ["Raffia Clutch"])

    def test_the_last_unit_goes_to_one_shopper_only(self):
        other = APIClient()
        self.add_bag(other)
        self.add_bag(self.api)
        expected = self.quote(api=other).json()["total"]
        self.place()
        res = self.checkout(api=other, expected=expected)
        self.assertEqual(res.status_code, 409, "the second shopper's bag changed: the $2 price is gone")
        self.assertEqual(Deal.objects.get(pk=self.deal.pk).units_claimed, 1)

    def test_deals_end_on_time(self):
        later = timezone.now() + timedelta(days=2)
        Deal.objects.filter(pk=self.deal.pk).update(ends_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.edit(), [], "an expired deal stops at its end time, before anything tidies up")
        self.assertEqual(self.api.get(f"/api/v1/catalogue/products/{self.bag.slug}/").json()["price"], 30.0)
        self.assertEqual(services.end_due(later), 1)
        deal = Deal.objects.get(pk=self.deal.pk)
        self.assertEqual((deal.status, deal.events.last().kind), (DealStatus.ENDED, "ended"))

    def test_removed_deals_stop_and_placed_orders_keep_their_price(self):
        self.add_bag(self.api)
        number = self.place()["number"]
        res = as_user(self.marketing).post(f"/api/v1/manage/deals/{self.deal.pk}/remove/", {"reason": "Wrong piece"}, format="json")
        self.assertEqual(res.json()["status"], "removed")
        self.assertEqual(OrderLine.objects.get(suborder__order__number=number).unit_retail_price, D("2.00"))

    def test_a_refund_reverses_the_discount_too(self):
        self.add_bag(self.api)
        number = self.place()["number"]
        self.assertEqual(self.confirm(number).status_code, 200)
        sub = SellerOrder.objects.get(order__number=number)
        self.assertEqual(sub.promo_discount, D("28.00"))
        line = sub.lines.get()
        orders.refund_shipment(sub, self.ops, "Changed their mind", {line.pk: "sellable"})
        b = ledger.balances(suborder_id=sub.pk)
        self.assertEqual((b[Account.DISCOUNTS], b[Account.MARKUP_REVENUE], b[Account.REFUND_LIABILITY]),
                         (D("0.00"), D("0.00"), D("10.00")), "the customer gets back what they paid: $2 and $8 delivery")
