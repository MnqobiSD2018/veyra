"""Local development."""

from .base import *  # noqa: F401,F403
from .base import env

DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])
# Any *.localhost name is this computer. Allowing them lets you sign in as two people at once while testing
# (e.g. a seller at http://pos.localhost:5183 and a customer at http://localhost:5183), as cookies are per host.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, ".localhost"]
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
# No separate worker needed while developing: background tasks run straight after each request.
TASKS_RUN_INLINE = env.bool("TASKS_RUN_INLINE", default=True)

# runserver starts a thread per request, and each thread would keep its own connection open for
# CONN_MAX_AGE seconds: a busy dashboard soon uses up PostgreSQL's connection slots. Close after each request.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DATABASE_CONN_MAX_AGE", default=0)  # noqa: F405
