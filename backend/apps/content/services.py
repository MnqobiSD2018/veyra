"""Reading the live content for the site, and the few rules about changing it."""

import hashlib
import secrets
from urllib.parse import urlencode

from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Announcement, Banner, CategoryTile, ContactDetails, Faq, Hero, Page, PageLayout, PageVersion, Subscriber

SITE_CACHE = "content:site"
SITE_SECONDS = 60


def _photo(value: str) -> str:
    return value.strip()


def site() -> dict:
    """Everything the shell and homepage need, in one small cached answer. Saving any content clears it."""
    data = cache.get(SITE_CACHE)
    if data is not None:
        return data
    now = timezone.now()
    hero = Hero.live(now).order_by(F("starts_at").desc(nulls_last=True), "-id").first()  # the newest scheduled one wins
    data = {
        "announcements": [{"text": a.text, "link": a.link} for a in Announcement.live(now)],
        "hero": hero and {"headline": [l.strip() for l in hero.headline.replace("/", "\n").splitlines() if l.strip()],
                          "subheading": hero.subheading, "photo": hero.photo, "photo_alt": hero.photo_alt, "focus": hero.focus,
                          "primary": {"label": hero.primary_label, "link": hero.primary_link},
                          "secondary": {"label": hero.secondary_label, "link": hero.secondary_link} if hero.secondary_label else None},
        "banners": [{"placement": b.placement, "headline": [l.strip() for l in b.headline.replace("/", "\n").splitlines() if l.strip()],
                     "text": b.text, "photo": b.photo, "photo_alt": b.photo_alt, "focus": b.focus,
                     "link_label": b.link_label, "link": b.link, "tone": b.tone} for b in Banner.live(now)],
        "tiles": [{"title": t.title, "link": t.link, "photo": t.photo, "focus": t.focus} for t in CategoryTile.objects.all()],
        "pages": [{"slug": p.slug, "title": p.title} for p in Page.objects.filter(is_published=True)],
    }
    # Schedules change on their own, so the cache never outlives the next start or end.
    cache.set(SITE_CACHE, data, SITE_SECONDS)
    return data


def clear() -> None:
    transaction.on_commit(lambda: cache.delete(SITE_CACHE))


def page(slug: str) -> dict | None:
    p = Page.objects.filter(slug=slug, is_published=True).first()
    if p is None:
        return None
    faqs = []
    if p.layout == PageLayout.FAQS:
        qs = Faq.objects.filter(is_published=True)
        if p.slug != "faqs":
            qs = qs.filter(on_support_page=True)
        faqs = [{"question": f.question, "answer": f.answer, "topic": f.get_topic_display()} for f in qs]
    contact = ContactDetails.current() if p.contact_form else None
    return {"slug": p.slug, "title": p.title, "intro": p.intro, "layout": p.layout, "sections": p.sections, "faqs": faqs,
            "photo": p.photo, "photo_alt": p.photo_alt, "contact_form": p.contact_form, "version": p.version, "updated_at": p.updated_at,
            "contact": contact and {k: getattr(contact, k) for k in ["email", "phone", "whatsapp", "address", "hours"]}}


def check_sections(sections) -> list[dict]:
    if not isinstance(sections, list):
        raise ValidationError({"sections": ["Give a list of sections."]})
    out = []
    for i, s in enumerate(sections):
        if not isinstance(s, dict) or not str(s.get("heading", "")).strip() or not str(s.get("text", "")).strip():
            raise ValidationError({"sections": [f"Section {i + 1} needs a heading and some text."]})
        out.append({"heading": str(s["heading"]).strip()[:120], "text": str(s["text"]).strip()[:4000]})
    return out


@transaction.atomic
def save_page(p: Page, user) -> Page:
    """Every save is a new numbered version; the earlier wording is kept, which matters for terms and privacy."""
    p.sections = check_sections(p.sections)
    if p.pk:
        p.version = (Page.objects.filter(pk=p.pk).values_list("version", flat=True).first() or 0) + 1
    p.updated_by = user
    p.save()
    PageVersion.objects.create(page=p, version=p.version, title=p.title, intro=p.intro, sections=p.sections, saved_by=user)
    clear()
    return p


# ---------------------------------------------------------------- newsletter

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@transaction.atomic
def subscribe(email: str, source: str = "footer") -> None:
    """Always answers the same way, so nobody can find out whether an address is on the list."""
    from apps.notifications.services import send_to_address

    email = email.strip().lower()
    sub = Subscriber.objects.select_for_update().filter(email=email).first()
    if sub and sub.confirmed_at and not sub.unsubscribed_at:
        return
    token = secrets.token_urlsafe(24)
    if sub is None:
        sub = Subscriber.objects.create(email=email, source=source[:20], token_hash=_hash(token))
    else:
        sub.token_hash, sub.unsubscribed_at, sub.confirmed_at = _hash(token), None, None
        sub.save(update_fields=["token_hash", "unsubscribed_at", "confirmed_at"])
    send_to_address(email, title="Confirm your VEYRA newsletter sign-up",
                    body="Someone (we hope you) asked to hear about new arrivals and edits from VEYRA. Confirm with the "
                         "button below. If it wasn’t you, ignore this email and nothing will be sent.",
                    link="/newsletter?" + urlencode({"email": email, "token": token}), action="Confirm")


@transaction.atomic
def confirm(email: str, token: str, *, unsubscribe: bool = False) -> bool:
    sub = Subscriber.objects.select_for_update().filter(email=email.strip().lower()).first()
    if sub is None or not secrets.compare_digest(sub.token_hash, _hash(token or "")):
        return False
    if unsubscribe:
        sub.unsubscribed_at = timezone.now()
    else:
        sub.confirmed_at, sub.unsubscribed_at = sub.confirmed_at or timezone.now(), None
    sub.save(update_fields=["confirmed_at", "unsubscribed_at"])
    return True
