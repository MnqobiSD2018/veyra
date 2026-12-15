from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import path
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.accounts.models import Address
from apps.accounts.permissions import HasCapability, IsStaff
from apps.accounts.roles import Capability

User = get_user_model()

ADDRESS = {"label": "Home", "full_name": "Ada Moyo", "phone": "0771234567", "line1": "12 Jacaranda Rd", "suburb": "Avondale", "city": "Harare"}


class AddressTests(TestCase):
    def setUp(self):
        self.ada = User.objects.create_user("ada@example.com", "pw")
        self.client = APIClient()
        self.client.force_login(self.ada)

    def add(self, **extra):
        return self.client.post("/api/v1/account/addresses/", {**ADDRESS, **extra}, format="json")

    def test_first_address_is_default_and_phone_normalised(self):
        res = self.add(is_default=False)
        self.assertEqual(res.status_code, 201, res.content)
        self.assertTrue(res.json()["is_default"])
        self.assertEqual(res.json()["phone"], "+263771234567")

    def test_one_default_at_a_time(self):
        a = self.add().json()
        b = self.add(label="Work", is_default=True).json()
        self.assertTrue(b["is_default"])
        self.assertFalse(Address.objects.get(pk=a["id"]).is_default)
        self.client.post(f"/api/v1/account/addresses/{a['id']}/make-default/")
        self.assertEqual(list(Address.objects.filter(is_default=True).values_list("pk", flat=True)), [a["id"]])

    def test_removing_default_promotes_another(self):
        a = self.add().json()
        b = self.add(label="Work").json()
        self.assertEqual(self.client.delete(f"/api/v1/account/addresses/{a['id']}/").status_code, 204)
        self.assertTrue(Address.objects.get(pk=b["id"]).is_default)

    def test_edit(self):
        a = self.add().json()
        res = self.client.patch(f"/api/v1/account/addresses/{a['id']}/", {"line1": "  14 Jacaranda Rd "}, format="json")
        self.assertEqual(res.json()["line1"], "14 Jacaranda Rd")
        self.assertTrue(res.json()["is_default"])

    def test_validation(self):
        res = self.add(phone="+44 7700 900123", city="")
        self.assertEqual(res.status_code, 400)
        self.assertIn("phone", res.json()["error"]["fields"])
        self.assertIn("city", res.json()["error"]["fields"])

    def test_customers_cannot_see_or_touch_each_others_addresses(self):
        mine = self.add().json()
        other = APIClient()
        other.force_login(User.objects.create_user("eve@example.com", "pw"))
        self.assertEqual(other.get("/api/v1/account/addresses/").json(), [])
        self.assertEqual(other.patch(f"/api/v1/account/addresses/{mine['id']}/", {"city": "Bulawayo"}, format="json").status_code, 404)
        self.assertEqual(other.delete(f"/api/v1/account/addresses/{mine['id']}/").status_code, 404)
        self.assertEqual(other.post(f"/api/v1/account/addresses/{mine['id']}/make-default/").status_code, 404)
        self.assertEqual(Address.objects.get(pk=mine["id"]).city, "Harare")

    def test_signed_out_users_get_nothing(self):
        self.assertEqual(APIClient().get("/api/v1/account/addresses/").status_code, 403)


class _PayoutsProbe(APIView):
    permission_classes = [HasCapability(Capability.PAYOUTS_MANAGE)]

    def get(self, request):
        return Response({"ok": True})


class _StaffProbe(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response({"ok": True})


urlpatterns = [path("payouts/", _PayoutsProbe.as_view()), path("staff/", _StaffProbe.as_view())]


@override_settings(ROOT_URLCONF=__name__)
class PermissionClassTests(TestCase):
    def get(self, url, user=None):
        c = APIClient()
        if user:
            c.force_login(user)
        return c.get(url).status_code

    def test_capability_gate(self):
        finance = User.objects.create_user("f@example.com", "pw", account_type="staff", staff_roles=["finance_admin"])
        marketing = User.objects.create_user("m@example.com", "pw", account_type="staff", staff_roles=["marketing_manager"])
        customer = User.objects.create_user("c@example.com", "pw")
        self.assertEqual(self.get("/payouts/", finance), 200)
        self.assertEqual(self.get("/payouts/", marketing), 403)
        self.assertEqual(self.get("/payouts/", customer), 403)
        self.assertEqual(self.get("/payouts/"), 403)

    def test_staff_gate(self):
        staff = User.objects.create_user("s@example.com", "pw", account_type="staff", staff_roles=["support_agent"])
        no_roles = User.objects.create_user("n@example.com", "pw", account_type="staff")
        seller = User.objects.create_user("x@example.com", "pw", account_type="seller")
        self.assertEqual(self.get("/staff/", staff), 200)
        self.assertEqual(self.get("/staff/", no_roles), 403)
        self.assertEqual(self.get("/staff/", seller), 403)
