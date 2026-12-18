"""
Step 16: production settings. They read the environment when imported, so each case loads them in a fresh process
with made-up values. Nothing here contacts a bucket: these check the wiring, not a live account.
"""

import base64
import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

BACKEND = Path(__file__).resolve().parents[2]
PROBE = """
import json, django
django.setup()
from django.conf import settings
from django.core.files.storage import default_storage, storages
print(json.dumps({
    "debug": settings.DEBUG,
    "media": type(storages["default"]).__name__,
    "url": default_storage.url("products/abc-v1-480.webp"),
    "static": type(storages["staticfiles"]).__name__,
    "whitenoise": "whitenoise.middleware.WhiteNoiseMiddleware" in settings.MIDDLEWARE,
    "cookies": [settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, settings.SESSION_COOKIE_HTTPONLY],
    "ssl": settings.SECURE_SSL_REDIRECT,
    "docs": settings.SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"],
    "cache": settings.CACHES["default"]["BACKEND"],
}))
"""


def prod_env(**extra) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "MEDIA_", "DATABASE_"))}
    env.update({
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DJANGO_ALLOWED_HOSTS": "api.example.com",
        "DATABASE_URL": "postgres://u:p@127.0.0.1:5432/none",
        "PAYOUT_DETAILS_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
        "PRIVATE_MEDIA_ROOT": tempfile.mkdtemp(prefix="veyra-private-"),
        **extra,
    })
    return env


def run(args, **extra):
    return subprocess.run([sys.executable, *args], cwd=BACKEND, env=prod_env(**extra), capture_output=True, text=True, timeout=120)


class ProductionSettings(SimpleTestCase):
    def probe(self, **extra) -> dict:
        res = run(["-c", PROBE], **extra)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout.strip().splitlines()[-1])

    def test_local_disk_media_by_default(self):
        got = self.probe()
        self.assertEqual((got["debug"], got["media"], got["url"]), (False, "FileSystemStorage", "/media/products/abc-v1-480.webp"))
        self.assertEqual((got["static"], got["whitenoise"]), ("CompressedManifestStaticFilesStorage", True))
        self.assertEqual((got["cookies"], got["ssl"]), ([True, True, True], True))
        self.assertEqual(got["docs"], ["rest_framework.permissions.IsAdminUser"], "API docs are staff-only in production")
        self.assertEqual(got["cache"], "django.core.cache.backends.db.DatabaseCache", "rate limits are shared by every worker")

    def test_bucket_media_uses_plain_public_links(self):
        got = self.probe(MEDIA_BUCKET="veyra-media", MEDIA_ACCESS_KEY_ID="test-id", MEDIA_SECRET_ACCESS_KEY="test-secret",
                         MEDIA_ENDPOINT_URL="https://acct.r2.cloudflarestorage.com", MEDIA_PUBLIC_URL="https://media.example.com/")
        self.assertEqual(got["media"], "S3Storage")
        self.assertEqual(got["url"], "https://media.example.com/products/abc-v1-480.webp",
                         "the same path the storefront builds from VITE_MEDIA_BASE_URL, with no signature")

    def test_a_bucket_without_its_public_address_is_refused(self):
        res = run(["-c", PROBE], MEDIA_BUCKET="veyra-media", MEDIA_ACCESS_KEY_ID="x", MEDIA_SECRET_ACCESS_KEY="y")
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("MEDIA_PUBLIC_URL", res.stderr)

    def test_missing_secrets_stop_the_app(self):
        env = prod_env()
        env.pop("PAYOUT_DETAILS_KEY")
        res = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("PAYOUT_DETAILS_KEY", res.stderr)

    def test_deploy_checks_pass(self):
        res = run(["manage.py", "check", "--deploy", "--fail-level", "WARNING"])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
