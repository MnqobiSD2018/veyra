"""Settings shared by every environment. Secrets and hosts come from environment variables."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

APP_VERSION = "2.0.0-dev"

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
]
# Marketplace domains live under apps/. Each later build step adds its own app here.
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.catalogue",
    "apps.inventory",
    "apps.pricing",
    "apps.cart",
    "apps.wishlist",
    "apps.shipping",
    "apps.orders",
    "apps.payments",
    "apps.ledger",
    "apps.stores",
    "apps.pos",
    "apps.settlements",
    "apps.sellers",
    "apps.imaging",
    "apps.promotions",
    "apps.dollar_deals",
    "apps.reviews",
    "apps.notifications",
    "apps.support",
    "apps.content",
    "apps.audit",
    "apps.backoffice",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.audit.middleware.AuditMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# PostgreSQL only: money, stock locking and reporting rely on its behaviour.
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = False
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=60)

AUTH_USER_MODEL = "accounts.User"

# Sign-in uses Django's server-side sessions in an HttpOnly cookie, not tokens in browser storage.
# Sessions can be revoked instantly (logout, suspension, password change) and the browser's JavaScript
# can never read the cookie. The CSRF cookie is readable on purpose: the app echoes it in a header.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # "Keep me signed in": 30 days; otherwise until the browser closes
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = env("SESSION_COOKIE_SAMESITE", default="Lax")
CSRF_COOKIE_SAMESITE = env("CSRF_COOKIE_SAMESITE", default="Lax")
CSRF_COOKIE_HTTPONLY = False
SESSION_COOKIE_DOMAIN = env("SESSION_COOKIE_DOMAIN", default=None)
CSRF_COOKIE_DOMAIN = env("CSRF_COOKIE_DOMAIN", default=None)

# Links in emails (verify email, reset password) point at the storefront.
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5183").rstrip("/")
BACKEND_URL = env("BACKEND_URL", default="http://localhost:8000").rstrip("/")

DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="VEYRA <no-reply@veyra.local>")
# Where problems reported on shipments are emailed (empty: only logged).
OPERATIONS_EMAIL = env("OPERATIONS_EMAIL", default="")
# Fernet key that encrypts sellers' payout account numbers. Required in production; generate with
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
PAYOUT_DETAILS_KEY = env("PAYOUT_DETAILS_KEY", default="")
PASSWORD_RESET_TIMEOUT = 60 * 60 * 3  # reset and verification links expire after 3 hours

# Catalogue: a product with this many pieces or fewer left is shown as "Low stock".
LOW_STOCK_THRESHOLD = env.int("LOW_STOCK_THRESHOLD", default=5)
# How long an online order may hold stock while the customer pays.
STOCK_RESERVATION_MINUTES = env.int("STOCK_RESERVATION_MINUTES", default=30)
# Pricing: the markup proposed when no markup rule applies, and the margins (VEYRA's share of the retail price)
# flagged as unusually low or high for a second look.
PRICING_DEFAULT_MARKUP_PERCENT = env.int("PRICING_DEFAULT_MARKUP_PERCENT", default=30)
PRICING_LOW_MARGIN_PERCENT = env.int("PRICING_LOW_MARGIN_PERCENT", default=10)
PRICING_HIGH_MARGIN_PERCENT = env.int("PRICING_HIGH_MARGIN_PERCENT", default=60)
# Bank transfer: how long an unpaid order holds its stock, and the account customers pay into. Leave the details
# empty until VEYRA's account is confirmed: customers are then told the details will be emailed.
BANK_TRANSFER_HOURS = env.int("BANK_TRANSFER_HOURS", default=48)
BANK_TRANSFER_DETAILS = {
    "bank": env.str("BANK_TRANSFER_BANK", default=""),
    "account_name": env.str("BANK_TRANSFER_ACCOUNT_NAME", default=""),
    "account_number": env.str("BANK_TRANSFER_ACCOUNT_NUMBER", default=""),
    "branch": env.str("BANK_TRANSFER_BRANCH", default=""),
}

# Google sign-in (ID-token flow). Only the public client ID is needed; empty means "not configured".
GOOGLE_OAUTH_CLIENT_ID = env("GOOGLE_OAUTH_CLIENT_ID", default="")
# Argon2 (memory-hard, OWASP's first choice) for new passwords; older hashes still verify and are
# upgraded automatically the next time that user signs in.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Harare"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
# Original uploads and seller documents. Never served directly; views check who is asking.
PRIVATE_MEDIA_ROOT = env.path("PRIVATE_MEDIA_ROOT", default=BASE_DIR / "private_media")
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 30 * 1024 * 1024

# Background tasks (apps.core.tasks). In production run `manage.py run_tasks` as its own process.
TASKS_RUN_INLINE = env.bool("TASKS_RUN_INLINE", default=False)

# Product photo processing (apps.imaging). "local" crops, resizes and optimises with Pillow.
# "photoroom" is registered but not built until it can be tested with a key (see README).
IMAGE_PROCESSING_ENABLED = env.bool("IMAGE_PROCESSING_ENABLED", default=True)
IMAGE_PROVIDER = env("IMAGE_PROVIDER", default="local")
PHOTOROOM_API_KEY = env("PHOTOROOM_API_KEY", default="")
PHOTOROOM_API_URL = env("PHOTOROOM_API_URL", default="")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# The React app talks to this API. In development Vite proxies /api, so requests are same-origin;
# CORS is only needed when the frontend is hosted on a different domain.
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Secure by default: every endpoint needs a signed-in user unless it opts out.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 24,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="120/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        # Per-IP limits on sign-in endpoints, against password guessing and email flooding.
        "auth_login": env("THROTTLE_AUTH_LOGIN", default="10/min"),
        "auth_register": env("THROTTLE_AUTH_REGISTER", default="10/hour"),
        "auth_email": env("THROTTLE_AUTH_EMAIL", default="5/hour"),
        # Looking up an order by number and email, against guessing order numbers.
        "order_track": env("THROTTLE_ORDER_TRACK", default="20/hour"),
        # Contact and support messages, against spam.
        "support_contact": env("THROTTLE_SUPPORT_CONTACT", default="10/hour"),
        "newsletter": env("THROTTLE_NEWSLETTER", default="10/hour"),
        "checkout": env("THROTTLE_CHECKOUT", default="30/hour"),
    },
    "COERCE_DECIMAL_TO_STRING": True,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "VEYRA Marketplace API",
    "DESCRIPTION": "REST API for the VEYRA multi-vendor fashion marketplace.",
    "VERSION": APP_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    # Several models have a field called "status"; give each choice set its own name in the schema.
    "ENUM_NAME_OVERRIDES": {
        "OrderStatusEnum": "apps.orders.models.OrderStatus",
        "ShipmentStatusEnum": "apps.orders.models.SellerOrder.Status",
        "PaymentStatusEnum": "apps.payments.models.Payment.Status",
        "ProductStatusEnum": "apps.catalogue.models.ProductStatus",
        "PricingStatusEnum": "apps.pricing.models.PricingStatus",
        "PriceRequestStatusEnum": "apps.pricing.models.PriceRequest.Status",
        "SaleStatusEnum": "apps.pos.models.Sale.Status",
        "StockOnReversalEnum": "apps.pos.models.Sale.StockOnReversal",
        "SettlementStatusEnum": "apps.settlements.models.SettlementStatus",
        "SettlementKindEnum": "apps.settlements.models.Settlement.Kind",
        "PayoutStatusEnum": "apps.settlements.models.Payout.Status",
        "PayoutAccountStatusEnum": "apps.settlements.models.PayoutAccount.Status",
        "RefundStatusEnum": "apps.payments.models.Refund.Status",
        "IssueKindEnum": "apps.orders.models.ShipmentIssue.Kind",
        "IssueRaisedByEnum": "apps.orders.models.ShipmentIssue.By",
        "OrderEventKindEnum": "apps.orders.models.OrderEvent.Kind",
        "SellerStatusEnum": "apps.sellers.models.SellerStatus",
        "DocumentKindEnum": "apps.sellers.models.DocumentKind",
        "BusinessTypeEnum": "apps.sellers.models.BusinessType",
        "PhotoStatusEnum": "apps.imaging.models.PhotoStatus",
        "PhotoRejectionReasonEnum": "apps.imaging.models.RejectionReason",
        "DealStatusEnum": "apps.dollar_deals.models.DealStatus",
        "DealEventKindEnum": "apps.dollar_deals.models.DealEvent.Kind",
        "FundingEnum": "apps.promotions.models.Funding",
        "CampaignStatusEnum": "apps.promotions.models.CampaignStatus",
        "CampaignKindEnum": "apps.promotions.models.CampaignKind",
        "CouponKindEnum": "apps.promotions.models.CouponKind",
        "ReviewStatusEnum": "apps.reviews.models.ReviewStatus",
        "ReviewRejectionReasonEnum": "apps.reviews.models.RejectionReason",
        "TicketStatusEnum": "apps.support.models.TicketStatus",
        "TicketKindEnum": "apps.support.models.TicketKind",
        "TicketAudienceEnum": "apps.support.models.Audience",
        "TicketPriorityEnum": "apps.support.models.Priority",
        "BannerPlacementEnum": "apps.content.models.Placement",
        "BannerToneEnum": "apps.content.models.Tone",
        "FaqTopicEnum": "apps.content.models.FaqTopic",
        "PageLayoutEnum": "apps.content.models.PageLayout",
    },
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {"class": "logging.StreamHandler"},
        # Errors become in-app and email alerts for staff who manage settings (apps/notifications/alerts.py).
        "staff_alerts": {"class": "apps.notifications.alerts.StaffAlertHandler", "level": "ERROR"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        "django.request": {"handlers": ["staff_alerts"], "level": "ERROR", "propagate": True},
        "veyra": {"handlers": ["staff_alerts"], "propagate": True},
    },
}
