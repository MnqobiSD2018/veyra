"""
Step 16 security review (Part 15), as tests that cover every route rather than a sample: the routes are read from the
URL configuration, so an endpoint added later is checked automatically.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.test import APIClient

from apps.catalogue.tests import factories as f
from apps.sellers.tests.factories import approved_seller

User = get_user_model()
DUMMY = {"int": "1", "slug": "x", "str": "x", "uuid": "00000000-0000-0000-0000-000000000001", "path": "x"}


SAMPLES = ["1", "x", "R-1", "VY-1", "VY-1-1", "submit"]


def sample(pattern: str) -> str:
    words = pattern.split("|")
    if all(re.fullmatch(r"[\w-]+", w) for w in words):
        return words[0]
    return next((v for v in SAMPLES if re.fullmatch(pattern, v)), "1")


def routes(prefix: str) -> list[str]:
    """Every concrete path under `prefix`, with made-up values for its parameters."""
    out: list[str] = []

    def walk(patterns, base):
        for p in patterns:
            text = base + str(p.pattern).lstrip("^").rstrip("$")
            if isinstance(p, URLResolver):
                walk(p.url_patterns, text)
            elif isinstance(p, URLPattern):
                # Each named group gets the first sample value its own pattern accepts.
                path = re.sub(r"\(\?P<\w+>((?:[^()]|\([^()]*\))*)\)", lambda m: sample(m.group(1)), text)
                path = re.sub(r"<(?:(\w+):)?(\w+)>", lambda m: DUMMY.get(m.group(1) or "str", "x"), path)
                if "(?" in path or "format" in path:
                    continue
                out.append("/" + path)

    walk(get_resolver().url_patterns, "")
    return sorted({r for r in out if r.startswith(prefix)})


class EveryPrivateRouteIsClosed(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user("tariro@example.com", "pw")
        self.signed_in = APIClient()
        self.signed_in.force_login(self.customer)

    def check(self, prefix: str, minimum: int):
        found = routes(prefix)
        self.assertGreater(len(found), minimum, f"found only {found}")
        for path in found:
            for who, client in (("public", APIClient()), ("customer", self.signed_in)):
                for method in ("get", "post"):
                    res = getattr(client, method)(path, {}, format="json") if method == "post" else client.get(path)
                    self.assertIn(res.status_code, (401, 403), f"{who} {method.upper()} {path} answered {res.status_code}")

    def test_staff_api_is_closed_to_the_public_and_to_customers(self):
        self.check("/api/v1/manage/", 120)

    def test_seller_api_is_closed_to_the_public_and_to_customers(self):
        self.check("/api/v1/seller/", 30)

    def test_django_admin_is_closed(self):
        res = self.signed_in.get("/django-admin/")
        self.assertEqual(res.status_code, 302, "customers are sent to the admin's own sign-in page")


class NobodyPromotesThemselves(TestCase):
    def test_profile_changes_cannot_grant_roles(self):
        user = User.objects.create_user("tariro@example.com", "pw", first_name="Tariro")
        api = APIClient()
        api.force_login(user)
        res = api.patch("/api/v1/auth/me/", {"first_name": "Tari", "account_type": "staff", "staff_roles": ["super_admin"],
                                            "is_staff": True, "is_superuser": True, "seller": {"status": "approved"}}, format="json")
        self.assertIn(res.status_code, (200, 400))
        user.refresh_from_db()
        self.assertEqual((user.account_type, user.staff_roles, user.is_staff, user.is_superuser), ("customer", [], False, False))

    def test_registration_cannot_create_staff(self):
        res = APIClient().post("/api/v1/auth/register/", {
            "first_name": "Eve", "last_name": "X", "email": "eve@example.com", "phone": "0771234567", "password": "Harare-Jacaranda-2026!",
            "password_confirm": "Harare-Jacaranda-2026!", "accept_terms": True, "account_type": "staff", "staff_roles": ["super_admin"]},
            format="json")
        self.assertEqual(res.status_code, 201, res.content)
        eve = User.objects.get(email="eve@example.com")
        self.assertEqual((eve.account_type, eve.staff_roles, eve.is_superuser), ("customer", [], False))


class SellersStayInTheirOwnStore(TestCase):
    def test_a_seller_cannot_read_or_change_another_sellers_listing(self):
        alice, bongi = approved_seller("alice@example.com"), approved_seller("bongi@example.com")
        theirs = f.product("Alice Top", price="20", supplier="15", seller=alice)
        api = APIClient()
        api.force_login(bongi)
        self.assertEqual(api.get(f"/api/v1/seller/listings/{theirs.pk}/").status_code, 404)
        self.assertEqual(api.put(f"/api/v1/seller/listings/{theirs.pk}/", {"name": "Mine now"}, format="json").status_code, 404)
        self.assertNotIn(theirs.pk, [p["id"] for p in api.get("/api/v1/seller/listings/").json()["results"]])
        theirs.refresh_from_db()
        self.assertEqual(theirs.name, "Alice Top")
