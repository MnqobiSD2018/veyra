from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

User = get_user_model()


class UserModelTests(TestCase):
    def test_users_sign_in_with_email(self):
        user = User.objects.create_user("Ada@Example.com", "a-long-password")
        self.assertEqual(user.email, "ada@example.com")
        self.assertTrue(user.check_password("a-long-password"))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(User.USERNAME_FIELD, "email")

    def test_email_is_unique(self):
        User.objects.create_user("ada@example.com", "x")
        with self.assertRaises(IntegrityError):
            User.objects.create_user("ada@example.com", "y")

    def test_superuser_flags(self):
        admin = User.objects.create_superuser("root@example.com", "pw")
        self.assertTrue(admin.is_staff and admin.is_superuser)

    def test_email_required(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", "pw")


class RoleTests(TestCase):
    def test_createsuperuser_is_a_super_admin(self):
        from apps.accounts.roles import Capability

        admin = User.objects.create_superuser("boss@example.com", "pw")
        self.assertEqual(admin.account_type, "staff")
        self.assertEqual(admin.capabilities, Capability.all())
        self.assertTrue(admin.email_verified)

    def test_customers_and_sellers_have_no_capabilities(self):
        for kind in ("customer", "seller"):
            u = User.objects.create_user(f"{kind}@example.com", "pw", account_type=kind, staff_roles=["super_admin"])
            self.assertEqual(u.capabilities, frozenset(), "staff_roles must be ignored outside staff accounts")

    def test_role_boundaries_from_the_spec(self):
        from apps.accounts.roles import Capability as C

        def staff(*roles):
            return User.objects.create_user(f"{'-'.join(roles)}@example.com", "pw", account_type="staff", staff_roles=list(roles))

        mod = staff("product_moderator")
        self.assertTrue(mod.has_capability(C.PRODUCTS_MODERATE))
        self.assertFalse(mod.has_capability(C.FINANCE_VIEW))
        fin = staff("finance_admin")
        self.assertTrue(fin.has_capability(C.PAYOUTS_MANAGE))
        self.assertFalse(fin.has_capability(C.SETTINGS_MANAGE))
        support = staff("support_agent")
        self.assertTrue(support.has_capability(C.SUPPORT_HANDLE))
        self.assertFalse(support.has_capability(C.FINANCE_VIEW))
        mkt = staff("marketing_manager")
        self.assertTrue(mkt.has_capability(C.CONTENT_MANAGE))
        self.assertFalse(mkt.has_capability(C.PAYOUTS_MANAGE))
        both = staff("marketing_manager", "support_agent")
        self.assertTrue(both.has_capability(C.DEALS_MANAGE) and both.has_capability(C.SUPPORT_HANDLE))

    def test_suspended_staff_lose_capabilities(self):
        u = User.objects.create_user("s@example.com", "pw", account_type="staff", staff_roles=["admin_staff"], is_active=False)
        self.assertEqual(u.capabilities, frozenset())
