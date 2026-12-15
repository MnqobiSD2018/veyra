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
