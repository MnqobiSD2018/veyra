import re
from unittest import mock

import google.oauth2.id_token  # noqa: F401 - loaded so the tests can patch it

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import GoogleAccount
from apps.accounts.tokens import email_verification_token, encode_uid, password_reset_token

User = get_user_model()
PASSWORD = "Saffron-Linen-42"

REGISTRATION = {
    "first_name": "Tariro", "last_name": "Moyo", "email": "Tariro@Example.com", "phone": "077 123 4567",
    "password": PASSWORD, "password_confirm": PASSWORD, "accept_terms": True,
}


def link_parts(body: str):
    m = re.search(r"uid=([^&\s]+)&token=([^\s]+)", body)
    return {"uid": m.group(1), "token": m.group(2)}


class AuthTestCase(TestCase):
    def setUp(self):
        cache.clear()  # throttle counters
        self.client = APIClient()

    def register(self, **overrides):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post("/api/v1/auth/register/", {**REGISTRATION, **overrides}, format="json")

    def make_user(self, email="ada@example.com", password=PASSWORD, **extra):
        return User.objects.create_user(email, password, first_name="Ada", **extra)


class RegistrationTests(AuthTestCase):
    def test_register_creates_signed_in_customer_and_sends_verification(self):
        res = self.register()
        self.assertEqual(res.status_code, 201, res.content)
        user = res.json()["user"]
        self.assertEqual(user["email"], "tariro@example.com")
        self.assertEqual(user["account_type"], "customer")
        self.assertEqual(user["phone"], "+263771234567")
        self.assertFalse(user["email_verified"])
        self.assertEqual(user["capabilities"], [])
        self.assertNotIn("password", user)
        self.assertEqual([m.subject for m in mail.outbox], ["Confirm your email for VEYRA", "Welcome to VEYRA"])
        self.assertIn("/verify-email?uid=", mail.outbox[0].body)
        # The secret link is emailed but never kept in the inbox.
        self.assertNotIn("token", User.objects.get(email="tariro@example.com").notifications.get(kind="account.verify_email").body)
        # Signed in: the session cookie is HttpOnly.
        self.assertTrue(self.client.cookies["sessionid"]["httponly"])
        self.assertEqual(self.client.get("/api/v1/auth/me/").json()["user"]["email"], "tariro@example.com")
        self.assertIsNotNone(User.objects.get(email="tariro@example.com").terms_accepted_at)

    def test_password_is_hashed(self):
        self.register()
        stored = User.objects.get(email="tariro@example.com").password
        self.assertNotIn(PASSWORD, stored)

    def test_cannot_register_as_staff_or_seller(self):
        res = self.register(account_type="staff", staff_roles=["super_admin"], is_superuser=True, is_staff=True)
        self.assertEqual(res.status_code, 201)
        u = User.objects.get(email="tariro@example.com")
        self.assertEqual((u.account_type, u.staff_roles, u.is_superuser, u.is_staff), ("customer", [], False, False))

    def test_validation_errors(self):
        cases = {
            "email": {"email": "not-an-email"},
            "password_confirm": {"password_confirm": "Different-123"},
            "accept_terms": {"accept_terms": False},
            "phone": {"phone": "12"},
        }
        for field, bad in cases.items():
            res = self.register(**bad)
            self.assertEqual(res.status_code, 400, field)
            self.assertEqual(res.json()["error"]["code"], "validation_error")
            self.assertIn(field, res.json()["error"]["fields"], field)

    def test_weak_password_rejected(self):
        res = self.register(password="password", password_confirm="password")
        self.assertIn("password", res.json()["error"]["fields"])

    def test_duplicate_email_rejected_case_insensitively(self):
        self.make_user(email="tariro@example.com")
        res = self.register(email="TARIRO@example.com")
        self.assertEqual(res.status_code, 400)
        self.assertIn("email", res.json()["error"]["fields"])


class LoginTests(AuthTestCase):
    def test_login_and_logout(self):
        self.make_user()
        res = self.client.post("/api/v1/auth/login/", {"email": "ADA@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["user"]["email"], "ada@example.com")
        self.assertEqual(self.client.post("/api/v1/auth/logout/").status_code, 204)
        self.assertIsNone(self.client.get("/api/v1/auth/me/").json()["user"])

    def test_remember_me_controls_session_length(self):
        self.make_user()
        self.client.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(self.client.session.get_expire_at_browser_close(), True)
        self.client.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": PASSWORD, "remember": True}, format="json")
        self.assertEqual(self.client.session.get_expire_at_browser_close(), False)

    def test_wrong_password_and_unknown_email_look_the_same(self):
        self.make_user()
        a = self.client.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": "nope"}, format="json")
        b = self.client.post("/api/v1/auth/login/", {"email": "who@example.com", "password": "nope"}, format="json")
        # DRF answers 403 rather than 401 for session-based APIs (there is no WWW-Authenticate scheme).
        self.assertEqual(a.status_code, 403)
        self.assertEqual(a.json(), b.json())
        self.assertEqual(a.json()["error"]["code"], "invalid_credentials")

    def test_suspended_account_refused(self):
        self.make_user(is_active=False)
        res = self.client.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "account_suspended")

    def test_suspension_ends_existing_sessions(self):
        user = self.make_user()
        self.client.force_login(user)
        User.objects.filter(pk=user.pk).update(is_active=False)
        self.assertIsNone(self.client.get("/api/v1/auth/me/").json()["user"])

    def test_login_is_rate_limited(self):
        self.make_user()
        codes = [self.client.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": "x"}, format="json").status_code for _ in range(11)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.client.post("/api/v1/auth/login/", {"email": "a@b.co", "password": "x"}, format="json").json()["error"]["code"], "throttled")

    def test_login_requires_csrf_token(self):
        self.make_user()
        strict = APIClient(enforce_csrf_checks=True)
        res = strict.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 403)
        strict.get("/api/v1/auth/me/")  # sets the csrftoken cookie
        token = strict.cookies["csrftoken"].value
        res = strict.post("/api/v1/auth/login/", {"email": "ada@example.com", "password": PASSWORD}, format="json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(res.status_code, 200)

    def test_signed_out_me_is_null_not_an_error(self):
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.json()["user"])
        self.assertIn("csrftoken", res.cookies)


class ProfileTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user(email_verified_at="2026-01-01T00:00Z")
        self.client.force_login(self.user)

    def test_update_name_and_phone(self):
        res = self.client.patch("/api/v1/auth/me/", {"first_name": "Ada ", "phone": "+44 7700 900123"}, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()["user"]["first_name"], "Ada")
        self.assertEqual(res.json()["user"]["phone"], "+447700900123")

    def test_cannot_change_role_through_profile(self):
        self.client.patch("/api/v1/auth/me/", {"account_type": "staff", "staff_roles": ["super_admin"], "is_superuser": True}, format="json")
        self.user.refresh_from_db()
        self.assertEqual((self.user.account_type, self.user.staff_roles, self.user.is_superuser), ("customer", [], False))

    def test_changing_email_needs_password_and_reverification(self):
        res = self.client.patch("/api/v1/auth/me/", {"email": "new@example.com"}, format="json")
        self.assertIn("current_password", res.json()["error"]["fields"])
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.patch("/api/v1/auth/me/", {"email": "new@example.com", "current_password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["user"]["email_verified"])
        self.assertEqual(mail.outbox[-1].to, ["new@example.com"])

    def test_change_password_keeps_this_session(self):
        res = self.client.post("/api/v1/auth/password/change/", {"current_password": "wrong", "new_password": "Another-Pass-99"}, format="json")
        self.assertIn("current_password", res.json()["error"]["fields"])
        res = self.client.post("/api/v1/auth/password/change/", {"current_password": PASSWORD, "new_password": "Another-Pass-99"}, format="json")
        self.assertEqual(res.status_code, 204)
        self.assertEqual(self.client.get("/api/v1/auth/me/").json()["user"]["email"], "ada@example.com")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Another-Pass-99"))

    def test_profile_needs_sign_in(self):
        self.client.logout()
        res = self.client.patch("/api/v1/auth/me/", {"first_name": "X"}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "not_authenticated")


class EmailVerificationTests(AuthTestCase):
    def test_link_verifies_once_then_expires(self):
        self.register()
        parts = link_parts(mail.outbox[0].body)
        res = self.client.post("/api/v1/auth/email/verify/", parts, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["user"]["email_verified"])
        self.assertEqual(self.client.post("/api/v1/auth/email/verify/", parts, format="json").status_code, 400)

    def test_tampered_link_rejected(self):
        user = self.make_user()
        res = self.client.post("/api/v1/auth/email/verify/", {"uid": encode_uid(user), "token": "abc-123"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("token", res.json()["error"]["fields"])

    def test_resend(self):
        user = self.make_user()
        self.client.force_login(user)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post("/api/v1/auth/email/verify/resend/").status_code, 202)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(email_verification_token.check_token(user, link_parts(mail.outbox[0].body)["token"]))


class PasswordResetTests(AuthTestCase):
    def request_reset(self, email):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post("/api/v1/auth/password/reset/", {"email": email}, format="json")

    def test_reset_flow(self):
        user = self.make_user()
        self.client.force_login(user)  # an existing session elsewhere
        other = APIClient()
        self.assertEqual(self.request_reset("ADA@example.com").status_code, 202)
        parts = link_parts(mail.outbox[0].body)
        res = other.post("/api/v1/auth/password/reset/confirm/", {**parts, "password": "Brand-New-77", "password_confirm": "Brand-New-77"}, format="json")
        self.assertEqual(res.status_code, 204, res.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Brand-New-77"))
        self.assertTrue(user.email_verified)
        # The link works once, and old sessions are signed out.
        again = other.post("/api/v1/auth/password/reset/confirm/", {**parts, "password": "Brand-New-88", "password_confirm": "Brand-New-88"}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertIsNone(self.client.get("/api/v1/auth/me/").json()["user"])

    def test_unknown_email_gets_same_answer_and_no_email(self):
        self.assertEqual(self.request_reset("nobody@example.com").status_code, 202)
        self.assertEqual(len(mail.outbox), 0)

    def test_weak_new_password_rejected(self):
        user = self.make_user()
        parts = {"uid": encode_uid(user), "token": password_reset_token.make_token(user)}
        res = self.client.post("/api/v1/auth/password/reset/confirm/", {**parts, "password": "123", "password_confirm": "123"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.json()["error"]["fields"])


GOOGLE_INFO = {"iss": "https://accounts.google.com", "sub": "g-123", "email": "Rudo@Gmail.com", "email_verified": True,
               "given_name": "Rudo", "family_name": "Chikore"}


class GoogleSignInTests(AuthTestCase):
    def google(self, info=GOOGLE_INFO):
        with mock.patch("google.oauth2.id_token.verify_oauth2_token", return_value=dict(info)) as verify:
            res = self.client.post("/api/v1/auth/google/", {"credential": "header.payload.sig"}, format="json")
        return res, verify

    def test_not_configured_is_explained(self):
        res = self.client.post("/api/v1/auth/google/", {"credential": "x"}, format="json")
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.json()["error"]["code"], "google_not_configured")
        self.assertIsNone(self.client.get("/api/v1/auth/config/").json()["google_client_id"])

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="test-client.apps.googleusercontent.com")
    def test_new_google_user_becomes_verified_customer(self):
        res, verify = self.google()
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(verify.call_args.args[2], "test-client.apps.googleusercontent.com")  # audience is checked
        user = res.json()["user"]
        self.assertEqual((user["email"], user["first_name"], user["account_type"]), ("rudo@gmail.com", "Rudo", "customer"))
        self.assertTrue(user["email_verified"])
        self.assertFalse(user["has_password"])
        self.assertEqual(self.client.get("/api/v1/auth/config/").json()["google_client_id"], "test-client.apps.googleusercontent.com")

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="test-client")
    def test_existing_email_is_linked_not_duplicated(self):
        existing = self.make_user(email="rudo@gmail.com")
        res, _ = self.google()
        self.assertEqual(res.status_code, 200)
        self.assertEqual(User.objects.filter(email__iexact="rudo@gmail.com").count(), 1)
        self.assertTrue(GoogleAccount.objects.filter(user=existing, subject="g-123").exists())
        self.client.logout()
        res, _ = self.google()  # second time: found by Google ID
        self.assertEqual(res.json()["user"]["id"], existing.pk)

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="test-client")
    def test_unverified_google_email_rejected(self):
        res, _ = self.google({**GOOGLE_INFO, "email_verified": False})
        self.assertEqual(res.json()["error"]["code"], "google_unverified")
        self.assertFalse(User.objects.exists())

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="test-client")
    def test_invalid_token_rejected(self):
        with mock.patch("google.oauth2.id_token.verify_oauth2_token", side_effect=ValueError("bad signature")):
            res = self.client.post("/api/v1/auth/google/", {"credential": "forged"}, format="json")
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.json()["error"]["code"], "google_invalid")

    @override_settings(GOOGLE_OAUTH_CLIENT_ID="test-client")
    def test_suspended_user_cannot_use_google(self):
        self.make_user(email="rudo@gmail.com", is_active=False)
        res, _ = self.google()
        self.assertEqual(res.status_code, 403)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.Argon2PasswordHasher", "django.contrib.auth.hashers.MD5PasswordHasher"])
class HashUpgradeTests(AuthTestCase):
    def test_email_change_with_old_hash_keeps_session(self):
        from django.contrib.auth.hashers import make_password

        user = self.make_user()
        user.password = make_password(PASSWORD, hasher="md5")  # an older algorithm, upgraded on next check
        user.save()
        self.client.force_login(user)
        res = self.client.patch("/api/v1/auth/me/", {"email": "new@example.com", "current_password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.password.startswith("argon2"))
        self.assertEqual(self.client.get("/api/v1/auth/me/").json()["user"]["email"], "new@example.com")
