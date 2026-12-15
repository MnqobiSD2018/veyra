from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.inventory.models import InventoryMovement, InventoryRecord

User = get_user_model()
URL = "/api/v1/manage/inventory/"


def staff(email, *roles):
    return User.objects.create_user(email, "pw", account_type="staff", staff_roles=list(roles))


class InventoryApiTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.admin = staff("ops@example.com", "admin_staff")
        self.api.force_login(self.admin)
        self.r = InventoryRecord.objects.get(variant__product=f.product("Linen Shirt", sizes=("M",), stock=15))

    def post(self, path, body):
        return self.api.post(f"{URL}{self.r.pk}/{path}/", body, format="json")

    def test_list_and_low_stock_filter(self):
        f.product("Plenty", sizes=("M",), stock=40)
        rows = self.api.get(URL).json()["results"]
        self.assertEqual({r["product"] for r in rows}, {"Linen Shirt", "Plenty"})
        self.post("adjust", {"quantity_change": -13, "reason": "lost"})
        low = self.api.get(URL, {"low": 1}).json()["results"]
        self.assertEqual([(r["product"], r["available"], r["low_stock"]) for r in low], [("Linen Shirt", 2, True)])

    def test_restock_adjust_return_and_ledger(self):
        res = self.post("restock", {"quantity": 20, "reference": "DN-1"})
        self.assertEqual((res.status_code, res.json()["on_hand"]), (200, 35))
        self.assertEqual(self.post("adjust", {"quantity_change": -1, "reason": "damaged"}).json()["damaged"], 1)
        r = self.post("returns", {"quantity": 2, "condition": "awaiting_inspection", "source": "online", "reference": "ORDER-1"}).json()
        self.assertEqual((r["on_hand"], r["awaiting_inspection"]), (34, 2))
        ret = self.api.get(f"{URL}returns/", {"awaiting": 1}).json()["results"][0]
        self.assertEqual(ret["left_to_inspect"], 2)
        done = self.api.post(f"{URL}returns/{ret['id']}/inspect/", {"quantity": 2, "outcome": "sellable"}, format="json").json()
        self.assertEqual(done["left_to_inspect"], 0)
        self.r.refresh_from_db()
        self.assertEqual(self.r.on_hand, 36)
        ledger = self.api.get(f"{URL}movements/", {"record": self.r.pk}).json()["results"]
        self.assertEqual(ledger[-1]["type"], "initial")
        self.assertEqual(ledger[0]["user"], "ops@example.com")
        self.assertEqual(len(ledger), InventoryMovement.objects.filter(record=self.r).count())

    def test_quantities_cannot_be_edited_directly(self):
        res = self.api.patch(f"{URL}{self.r.pk}/", {"on_hand": 999, "reorder_threshold": 5}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual((res.json()["on_hand"], res.json()["reorder_threshold"]), (15, 5))
        self.assertEqual(self.api.delete(f"{URL}{self.r.pk}/").status_code, 405)
        self.assertEqual(self.api.post(f"{URL}movements/", {}, format="json").status_code, 405)

    def test_bad_requests_are_explained(self):
        res = self.post("adjust", {"quantity_change": -99, "reason": "lost"})
        self.assertEqual((res.status_code, res.json()["error"]["code"]), (409, "out_of_stock"))
        res = self.post("adjust", {"quantity_change": -1, "reason": "other"})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.post("restock", {"quantity": 0}).status_code, 400)
        self.assertEqual(self.post("returns", {"quantity": 1, "condition": "fine", "source": "online"}).status_code, 400)

    def test_who_can_do_what(self):
        moderator = staff("mod@example.com", "product_moderator")  # can look, cannot change
        self.api.force_login(moderator)
        self.assertEqual(self.api.get(URL).status_code, 200)
        self.assertEqual(self.post("restock", {"quantity": 1}).status_code, 403)
        for who in [User.objects.create_user("c@example.com", "pw"), staff("mk@example.com", "marketing_manager")]:
            self.api.force_login(who)
            self.assertEqual(self.api.get(URL).status_code, 403)
        self.r.refresh_from_db()
        self.assertEqual(self.r.on_hand, 15)

    def test_staff_cannot_change_a_sellers_stock(self):
        seller = User.objects.create_user("shop@example.com", "pw", account_type="seller")
        theirs = InventoryRecord.objects.get(variant__product=f.product("Seller Tee", sizes=("M",), stock=5, seller=seller))
        self.assertEqual(theirs.location.owner, seller, "a seller's stock sits at the seller's own location")
        self.assertEqual(self.api.get(f"{URL}{theirs.pk}/").status_code, 200)
        res = self.api.post(f"{URL}{theirs.pk}/restock/", {"quantity": 5}, format="json")
        self.assertEqual(res.status_code, 403)

    def test_locations(self):
        res = self.api.get(f"{URL}locations/").json()
        self.assertEqual([(l["name"], l["is_default"]) for l in res], [("VEYRA warehouse", True)])
        self.assertEqual(self.api.post(f"{URL}locations/", {"name": "Harare showroom"}, format="json").status_code, 201)
        self.assertEqual(self.api.post(f"{URL}locations/", {"name": "harare showroom"}, format="json").status_code, 400)
