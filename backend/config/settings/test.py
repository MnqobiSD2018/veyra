"""Test runs: fast hashing, no throttling, emails kept in memory."""

from .base import *  # noqa: F401,F403
from .base import REST_FRAMEWORK

DEBUG = False
ALLOWED_HOSTS = ["testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}
TESTING = True
TASKS_RUN_INLINE = True
# Uploaded files go to throwaway folders, never the real media folders.
import tempfile as _tempfile  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

MEDIA_ROOT = _Path(_tempfile.mkdtemp(prefix="veyra-media-"))
PRIVATE_MEDIA_ROOT = _Path(_tempfile.mkdtemp(prefix="veyra-private-"))
