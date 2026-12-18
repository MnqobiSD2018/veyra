"""Production. Run behind HTTPS; every secret comes from the environment."""

from .base import *  # noqa: F401,F403
from .base import MIDDLEWARE, env

DEBUG = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 30)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"

EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)

# API docs are for staff only in production.
SPECTACULAR_SETTINGS = {
    **SPECTACULAR_SETTINGS,  # noqa: F405
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAdminUser"],
}

# HSTS preload is a long-term commitment for the whole domain; opt in deliberately once HTTPS is settled.
SILENCED_SYSTEM_CHECKS = ["security.W021"]

# Sellers' payout numbers are encrypted with this key; never fall back to one derived from the secret key here.
PAYOUT_DETAILS_KEY = env("PAYOUT_DETAILS_KEY")

# --- Static files: collected by `manage.py collectstatic` and served by the app itself (WhiteNoise), with hashed,
# compressed names so browsers can cache them for good.
MIDDLEWARE = [MIDDLEWARE[0], "whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE[1:]]

# --- Public media (processed product and site photos). Two choices:
#   * Object storage (recommended): any S3-compatible bucket (Amazon S3, Cloudflare R2, DigitalOcean Spaces,
#     Backblaze B2). Set MEDIA_BUCKET and its keys; set MEDIA_PUBLIC_URL to the bucket's public or CDN address.
#   * Local disk: leave MEDIA_BUCKET empty; the web server (e.g. nginx) must serve MEDIA_ROOT at /media/.
# Private files (original uploads, seller documents) always stay on PRIVATE_MEDIA_ROOT and are never public.
MEDIA_BUCKET = env("MEDIA_BUCKET", default="")
if MEDIA_BUCKET:
    MEDIA_PUBLIC_URL = env("MEDIA_PUBLIC_URL").rstrip("/")  # e.g. https://media.your-domain.com, required with a bucket
    MEDIA_URL = f"{MEDIA_PUBLIC_URL}/"
    _media = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": MEDIA_BUCKET,
            "access_key": env("MEDIA_ACCESS_KEY_ID"),
            "secret_key": env("MEDIA_SECRET_ACCESS_KEY"),
            "endpoint_url": env("MEDIA_ENDPOINT_URL", default=None),  # leave empty for Amazon S3
            "region_name": env("MEDIA_REGION", default=None),
            "custom_domain": MEDIA_PUBLIC_URL.split("://", 1)[-1],
            "url_protocol": "https:" if MEDIA_PUBLIC_URL.startswith("https") else "http:",
            "querystring_auth": False,  # public photos: plain, cacheable links
            "default_acl": None,  # access is the bucket's policy, not per file
            "file_overwrite": True,
            # Every file name carries a random token and a version, so a name never changes content: cache for a year.
            "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
        },
    }
else:
    _media = {"BACKEND": "django.core.files.storage.FileSystemStorage"}
STORAGES = {
    "default": _media,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --- Shared cache. Rate limits (sign-in, sign-up, password reset, checkout, order tracking) count in the cache, so every
# worker and server must share one: the default per-process memory cache would give each worker its own allowance.
# The database cache needs no extra service; create its table once with `manage.py createcachetable`.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "veyra_cache"}}
