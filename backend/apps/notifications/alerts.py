"""
Alerts for VEYRA's staff that don't come from one business action:

- System errors: `StaffAlertHandler` is attached to Django's request logger and VEYRA's own loggers (see LOGGING in
  settings). Any ERROR becomes an alert to people who manage settings, at most once per kind of error every 15 minutes.
- Security alerts: `security()` for things worth a look (a suspended account trying to sign in, a full payout number
  revealed), and `failed_login()` which raises one alert when an account sees repeated wrong passwords.

Nothing here may break the request that triggered it, so every failure is swallowed (and printed to the console).
"""

import hashlib
import logging
import threading

from django.core.cache import cache

_busy = threading.local()
THROTTLE_SECONDS = 15 * 60
FAILED_LOGINS_BEFORE_ALERT = 5


def _once(key: str, seconds: int = THROTTLE_SECONDS) -> bool:
    """True the first time a key is seen in the window."""
    return cache.add(f"alert:{hashlib.sha1(key.encode()).hexdigest()}", 1, seconds)


def _send(kind: str, title: str, body: str, link: str = "") -> None:
    if getattr(_busy, "on", False):
        return  # an alert that itself logs an error must not alert again
    _busy.on = True
    try:
        from django.db import connection, transaction

        if connection.in_atomic_block and connection.needs_rollback:
            return  # the request's transaction is already broken; the console log still has it
        from .services import notify_staff

        with transaction.atomic():
            notify_staff(kind, title=title, body=body, link=link)
    except Exception:  # noqa: BLE001
        logging.getLogger("veyra.alerts.fallback").exception("could not raise a staff alert")
    finally:
        _busy.on = False


def security(title: str, body: str, *, key: str | None = None) -> None:
    if _once(f"security:{key or title}"):
        _send("staff.security", title, body)


def failed_login(email: str) -> None:
    key = f"failed-login:{email.lower()}"
    count = cache.get(key, 0) + 1
    cache.set(key, count, THROTTLE_SECONDS)
    if count == FAILED_LOGINS_BEFORE_ALERT:
        security("Repeated failed sign-ins", f"{count} wrong passwords for {email} in the last 15 minutes. "
                 "If this continues, consider suspending the account or contacting its owner.", key=key)


class StaffAlertHandler(logging.Handler):
    def __init__(self, level=logging.ERROR):
        super().__init__(level)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith("veyra.alerts") or record.name.startswith("veyra.notifications"):
            return
        try:
            summary = record.getMessage().splitlines()[0][:150]
        except Exception:  # noqa: BLE001
            summary = str(record.msg)[:150]
        if not _once(f"error:{record.name}:{record.msg}"):
            return
        where = getattr(record, "request", None)
        path = f" on {where.method} {where.path}" if where is not None and hasattr(where, "path") else ""
        _send("staff.system_error", f"Error{path}: {summary}"[:200],
              f"{record.levelname} from {record.name}{path}:\n\n{summary}\n\nThe full details are in the server log. "
              "Further errors like this are grouped for 15 minutes.")
