"""
One way to tell someone something. Callers describe the message once and this decides who gets it where:

    notify("order.paid", user=order.user, email=order.email, name=..., title=..., body=..., link=...)
    notify_staff("staff.dispute", title=..., body=..., link=...)

Rows are written inside the caller's transaction, so a change that rolls back never notifies anyone, and the email is
sent by the task queue after the commit, with retries. Email follows the recipient's preference for the category
(see registry.py); in-app notifications are always recorded for people with an account.
"""

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.tasks import enqueue

from . import registry
from .models import EmailStatus, Notification, Preference

log = logging.getLogger("veyra.notifications")


def email_wanted(user, category: registry.Category) -> bool:
    if not category.optional or user is None:
        return True
    pref = Preference.objects.filter(user=user, category=category.code).values_list("email", flat=True).first()
    return True if pref is None else pref


def notify(kind: str, *, user=None, email: str = "", name: str = "", title: str, body: str, link: str = "", action: str = "",
           send_email: bool = True) -> Notification | None:
    """Record a notification and queue its email. `email` overrides the account's address (orders keep their own)."""
    category = registry.category_of(kind)
    address = (email or (user.email if user else "")).strip()
    if user is None and not address:
        return None
    if not send_email or not address:
        status = EmailStatus.NONE
    elif email_wanted(user, category):
        status = EmailStatus.QUEUED
    else:
        status = EmailStatus.OFF
    n = Notification.objects.create(user=user, email=address, kind=kind, category=category.code, title=title[:200],
                                    body=body.strip(), name=(name or (user.first_name if user else ""))[:60], link=link[:500],
                                    action=action[:40], email_status=status)
    if status == EmailStatus.QUEUED:
        enqueue("notifications.email", max_attempts=4, notification_id=n.pk)
    return n


def staff_with(capability: str):
    from apps.accounts.models import User
    from apps.accounts.roles import AccountType

    return [u for u in User.objects.filter(account_type=AccountType.STAFF, is_active=True) if u.has_capability(capability)]


def notify_staff(kind: str, *, title: str, body: str, link: str = "", action: str = "Open", exclude=None) -> list[Notification]:
    """Everyone on the staff whose role covers this kind of alert. Operations' shared inbox gets a copy of the urgent ones."""
    category = registry.category_of(kind)
    out = [n for u in staff_with(category.capability) if u != exclude
           for n in [notify(kind, user=u, title=title, body=body, link=link, action=action)] if n]
    ops = getattr(settings, "OPERATIONS_EMAIL", "")
    if ops and category.code in {"staff_support", "staff_payments", "staff_system", "staff_security"}:
        out.append(notify(kind, email=ops, name="team", title=title, body=body, link=link, action=action))
    return out


def notify_seller(kind: str, seller, *, title: str, body: str, link: str = "", action: str = "") -> Notification | None:
    """The store owner. VEYRA's own products have no seller; those alerts go to staff instead."""
    if seller is None:
        return None
    return notify(kind, user=seller, title=title, body=body, link=link, action=action)


def send_now(kind: str, user, *, title: str, email_body: str, link: str, action: str, inbox_body: str) -> Notification:
    """For emails that carry a secret link (confirm email, reset password, store invitation). The link is never stored:
    the inbox keeps a plain summary and the email is sent straight after the commit instead of through the queue."""
    from . import email as mail

    n = Notification.objects.create(user=user, email=user.email, kind=kind, category=registry.category_of(kind).code,
                                    title=title, body=inbox_body, email_status=EmailStatus.QUEUED)

    def go():
        try:
            mail.send(n, body=email_body, link=link, action=action)
            Notification.objects.filter(pk=n.pk).update(email_status=EmailStatus.SENT, emailed_at=timezone.now())
        except Exception as exc:  # noqa: BLE001 - recorded, and the person can ask for another link
            log.exception("could not send %s to user %s", kind, user.pk)
            Notification.objects.filter(pk=n.pk).update(email_status=EmailStatus.FAILED, email_error=str(exc)[:500])

    transaction.on_commit(go)
    return n


def unread_count(user) -> int:
    return Notification.objects.filter(user=user, read_at__isnull=True).count()


def mark_read(user, ids=None) -> int:
    qs = Notification.objects.filter(user=user, read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(pk__in=ids)
    return qs.update(read_at=timezone.now())


def preferences(user) -> list[dict]:
    saved = dict(Preference.objects.filter(user=user).values_list("category", "email"))
    return [{"category": c.code, "label": c.label, "help": c.help, "audience": c.audience, "optional": c.optional,
             "email": saved.get(c.code, True) if c.optional else True} for c in registry.categories_for(user)]


@transaction.atomic
def set_preferences(user, changes: dict[str, bool]) -> list[dict]:
    allowed = {c.code: c for c in registry.categories_for(user)}
    for code, on in changes.items():
        c = allowed.get(code)
        if c is None or not c.optional:
            continue  # required emails can't be switched off; unknown categories are ignored
        Preference.objects.update_or_create(user=user, category=code, defaults={"email": bool(on)})
    return preferences(user)


def site(path: str = "") -> str:
    return path if path.startswith("http") else f"{settings.FRONTEND_URL.rstrip('/')}{path}"


def backend(path: str) -> str:
    """Staff alerts link to the Django admin until the staff dashboard (Step 14)."""
    return f"{settings.BACKEND_URL.rstrip('/')}{path}"


def send_to_address(address: str, *, title: str, body: str, link: str, action: str) -> None:
    """An email to someone without an account, carrying a secret link (newsletter confirmation). Nothing is stored:
    the link would be the secret."""
    from . import email as mail

    n = Notification(email=address, kind="newsletter", category="", title=title, body=body, link="", action=action)

    def go():
        try:
            mail.send(n, link=link, action=action)
        except Exception:  # noqa: BLE001
            log.exception("could not send %r", title)

    transaction.on_commit(go)
