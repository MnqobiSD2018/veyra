"""Writes a notification as an email: plain text plus a simple HTML version in VEYRA's colours (ink, ivory, champagne).
Inline styles only, because most mail apps ignore style sheets."""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from . import registry
from .services import site


def render(n, *, body: str | None = None, link: str | None = None, action: str | None = None) -> tuple[str, str, str]:
    body = (body if body is not None else n.body).strip()
    link = link if link is not None else n.link
    url = site(link) if link else ""
    action = action if action is not None else (n.action or "View")
    category = registry.CATEGORIES.get(n.category)
    settings_url = site("/account/settings#notifications") if category and category.optional and n.user_id else ""
    greeting = f"Hello {n.name}," if n.name else "Hello,"
    text = "\n\n".join(p for p in [greeting, body, f"{action}: {url}" if url else "",
                                   f"You can switch these emails off in your settings: {settings_url}" if settings_url else "", "VEYRA"] if p)
    html = render_to_string("notifications/email.html", {
        "title": n.title, "greeting": greeting, "paragraphs": [p.strip() for p in body.split("\n\n") if p.strip()],
        "url": url, "action": action, "settings_url": settings_url, "home": site("/"),
    })
    return n.title, text, html


def send(n, **overrides) -> None:
    subject, text, html = render(n, **overrides)
    msg = EmailMultiAlternatives(subject, text, settings.DEFAULT_FROM_EMAIL, [n.email])
    msg.attach_alternative(html, "text/html")
    msg.send()
