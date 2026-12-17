"""Applying to sell, and VEYRA's decisions. A person becomes a seller (account type "seller") only on approval;
until then they stay a customer. Suspension keeps the account but takes the store off sale."""

import logging
import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from apps.accounts.roles import AccountType
from apps.core.storage import CONTENT_TYPES, sniff

from apps.notifications.services import backend, notify, notify_staff

from .models import BusinessType, DocumentKind, SellerDocument, SellerEvent, SellerProfile, SellerStatus

log = logging.getLogger("veyra.security")
S = SellerStatus

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
DOCUMENT_TYPES = {"pdf", "jpeg", "png"}
EDITABLE = {S.DRAFT, S.REJECTED}


class SellerRuleBroken(APIException):
    status_code = 409
    default_code = "seller_rule"


def approved(user) -> bool:
    """Whether this person may sell. VEYRA's own stock (no seller) is always allowed."""
    if user is None:
        return True
    p = getattr(user, "seller_profile", None)
    return bool(p and p.status == S.APPROVED and user.is_active)


def store_name(user) -> str:
    p = getattr(user, "seller_profile", None)
    return p.store_name if p else (user.get_full_name().strip() or "VEYRA seller")


def required_documents(profile: SellerProfile) -> list[str]:
    need = [DocumentKind.NATIONAL_ID]
    if profile.business_type == BusinessType.REGISTERED:
        need.append(DocumentKind.BUSINESS_REGISTRATION)
    return need


def missing(profile: SellerProfile) -> list[str]:
    """What the application still needs before it can be sent."""
    problems = []
    have = set(profile.documents.values_list("kind", flat=True))
    for kind in required_documents(profile):
        if kind not in have:
            problems.append(f"Upload your {DocumentKind(kind).label.lower()}.")
    if profile.business_type == BusinessType.REGISTERED and not (profile.business_name and profile.registration_number):
        problems.append("Enter the registered business name and registration number.")
    if not profile.user.email_verified:
        problems.append("Verify your email address first. We sent you a link when you signed up.")
    return problems


def _check_applicant(user) -> None:
    if user.account_type not in {AccountType.CUSTOMER, AccountType.SELLER}:
        raise PermissionDenied("Staff and store team accounts can’t apply to sell. Use a personal account.")


def _unique_slug(name: str, exclude: int | None) -> str:
    base = slugify(name)[:60] or "store"
    slug, n = base, 2
    while SellerProfile.objects.filter(slug=slug).exclude(pk=exclude).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


@transaction.atomic
def save_application(user, data: dict) -> SellerProfile:
    """Create or change an application that hasn't been sent, or one that wasn't approved."""
    _check_applicant(user)
    profile = SellerProfile.objects.select_for_update().filter(user=user).first()
    if profile and profile.status not in EDITABLE:
        raise SellerRuleBroken("Your application has been sent. You can change it if we ask you to.")
    name = data["store_name"].strip()
    clash = SellerProfile.objects.filter(store_name__iexact=name).exclude(user=user).exists()
    if clash:
        raise ValidationError({"store_name": ["Another store already uses that name."]})
    profile = profile or SellerProfile(user=user)
    for field in ("description", "phone", "business_type", "business_name", "registration_number", "tax_number", "city", "address"):
        setattr(profile, field, (data.get(field) or "").strip())
    if profile.business_type == BusinessType.INDIVIDUAL:
        profile.business_name = profile.registration_number = ""
    if profile.store_name != name or not profile.slug:
        profile.store_name, profile.slug = name, _unique_slug(name, profile.pk)
    profile.save()
    return profile


@transaction.atomic
def add_document(user, kind: str, upload) -> SellerDocument:
    profile = SellerProfile.objects.select_for_update().filter(user=user).first()
    if profile is None:
        raise SellerRuleBroken("Fill in your store details first.")
    if profile.status not in EDITABLE:
        raise SellerRuleBroken("Your application has been sent, so documents can’t be changed now.")
    if kind not in DocumentKind.values:
        raise ValidationError({"kind": ["Choose what this document is."]})
    if upload.size > MAX_DOCUMENT_BYTES:
        raise ValidationError({"file": ["That file is over 10 MB. Scan it at a lower resolution or as a PDF."]})
    real = sniff(upload)
    if real not in DOCUMENT_TYPES:
        raise ValidationError({"file": ["Upload a PDF, JPEG or PNG."]})
    if profile.documents.count() >= 10:
        raise ValidationError({"file": ["That’s the most documents we take. Remove one first."]})
    if kind != DocumentKind.OTHER:
        profile.documents.filter(kind=kind).delete()  # a new copy replaces the old one (files removed on commit below)
    doc = SellerDocument(profile=profile, kind=kind, token=secrets.token_hex(12), extension="jpg" if real == "jpeg" else real,
                         content_type=CONTENT_TYPES[real], original_name=(upload.name or "")[-200:], size=upload.size, uploaded_by=user)
    doc.file.save("upload", upload, save=False)
    doc.save()
    return doc


@transaction.atomic
def remove_document(user, doc_id: int) -> None:
    profile = SellerProfile.objects.select_for_update().filter(user=user).first()
    if profile is None or profile.status not in EDITABLE:
        raise SellerRuleBroken("Documents can’t be changed now.")
    doc = profile.documents.filter(pk=doc_id).first()
    if doc:
        name = doc.file.name
        doc.delete()
        transaction.on_commit(lambda: doc.file.storage.delete(name))


@transaction.atomic
def submit(user) -> SellerProfile:
    profile = SellerProfile.objects.select_for_update().filter(user=user).first()
    if profile is None:
        raise SellerRuleBroken("Fill in your store details first.")
    if profile.status not in EDITABLE:
        raise SellerRuleBroken("This application has already been sent.")
    problems = missing(profile)
    if problems:
        raise ValidationError({"application": problems})
    profile.status, profile.submitted_at, profile.decision_note = S.PENDING, timezone.now(), ""
    profile.save(update_fields=["status", "submitted_at", "decision_note", "updated_at"])
    SellerEvent.objects.create(profile=profile, kind=SellerEvent.Kind.SUBMITTED, user=user)
    _email(profile, "seller.application", "We’ve received your application",
           f"Thanks for applying to sell on VEYRA as {profile.store_name}. We check every application by hand and "
           "will email you when we’ve decided, usually within two working days.", "/sell")
    notify_staff("staff.seller_application", title=f"New seller application: {profile.store_name}",
                 body=f"{profile.store_name} ({user.email}) has applied to sell on VEYRA. Check the documents and decide.",
                 link=backend(f"/django-admin/sellers/sellerprofile/{profile.pk}/change/"), action="Review the application")
    return profile


# ---------------------------------------------------------------- VEYRA's decisions

def _decide(profile_id: int, staff, sources: set[str]) -> SellerProfile:
    profile = SellerProfile.objects.select_for_update().select_related("user").get(pk=profile_id)
    if profile.status not in sources:
        raise SellerRuleBroken(f"This seller is {profile.get_status_display().lower()}.")
    if profile.user_id == staff.pk:
        raise PermissionDenied("You can’t decide on your own store.")
    return profile


@transaction.atomic
def approve(profile: SellerProfile, staff, note: str = "") -> SellerProfile:
    profile = _decide(profile.pk, staff, {S.PENDING})
    if missing(profile):
        raise SellerRuleBroken("This application is missing something: " + " ".join(missing(profile)))
    now = timezone.now()
    profile.status, profile.reviewed_at, profile.reviewed_by, profile.approved_at = S.APPROVED, now, staff, now
    profile.decision_note = ""
    profile.save()
    user = profile.user
    user.account_type = AccountType.SELLER
    user.save(update_fields=["account_type"])
    SellerEvent.objects.create(profile=profile, kind=SellerEvent.Kind.APPROVED, user=staff, note=note.strip())
    log.info("seller %s approved by user %s", profile.pk, staff.pk)
    _email(profile, "seller.approved", "You can now sell on VEYRA",
           f"Good news: {profile.store_name} has been approved. Your store is ready at {_site()}/seller.\n\n"
           "Add your payout details under Payouts so we can pay you for online orders.", "/seller")
    return profile


@transaction.atomic
def reject(profile: SellerProfile, staff, reason: str) -> SellerProfile:
    if not reason.strip():
        raise ValidationError({"reason": ["Say why, so the applicant knows what to fix."]})
    profile = _decide(profile.pk, staff, {S.PENDING})
    profile.status, profile.reviewed_at, profile.reviewed_by, profile.decision_note = S.REJECTED, timezone.now(), staff, reason.strip()
    profile.save()
    SellerEvent.objects.create(profile=profile, kind=SellerEvent.Kind.REJECTED, user=staff, note=reason.strip())
    _email(profile, "seller.rejected", "About your VEYRA application",
           f"Thank you for applying to sell on VEYRA. We can’t approve {profile.store_name} yet:\n\n{reason.strip()}\n\n"
           f"You can change your application and send it again: {_site()}/sell", "/sell")
    return profile


@transaction.atomic
def suspend(profile: SellerProfile, staff, reason: str) -> SellerProfile:
    """Take the store off sale: its products leave the shop and its till, orders and payouts close. Orders already
    paid are still handled by VEYRA staff, and nothing the seller earned is lost."""
    if not reason.strip():
        raise ValidationError({"reason": ["Say why the store is suspended. The seller will see it."]})
    profile = _decide(profile.pk, staff, {S.APPROVED})
    profile.status, profile.decision_note = S.SUSPENDED, reason.strip()
    profile.save(update_fields=["status", "decision_note", "updated_at"])
    SellerEvent.objects.create(profile=profile, kind=SellerEvent.Kind.SUSPENDED, user=staff, note=reason.strip())
    log.info("seller %s suspended by user %s", profile.pk, staff.pk)
    _email(profile, "seller.suspended", "Your VEYRA store is suspended",
           f"{profile.store_name} has been suspended and its products are no longer for sale:\n\n{reason.strip()}\n\n"
           "Reply to this email or contact support if you think this is a mistake.")
    return profile


@transaction.atomic
def reinstate(profile: SellerProfile, staff, note: str = "") -> SellerProfile:
    profile = _decide(profile.pk, staff, {S.SUSPENDED})
    profile.status, profile.decision_note = S.APPROVED, ""
    profile.save(update_fields=["status", "decision_note", "updated_at"])
    SellerEvent.objects.create(profile=profile, kind=SellerEvent.Kind.REINSTATED, user=staff, note=note.strip())
    _email(profile, "seller.reinstated", "Your VEYRA store is open again", f"{profile.store_name} is open again and its products are back on sale.",
           "/seller")
    return profile


def record_document_view(doc: SellerDocument, staff) -> None:
    SellerEvent.objects.create(profile=doc.profile, kind=SellerEvent.Kind.DOCUMENT_VIEWED, user=staff,
                               note=doc.get_kind_display())
    log.info("seller document %s opened by user %s", doc.pk, staff.pk)


def _site() -> str:
    return settings.FRONTEND_URL.rstrip("/")


def _email(profile: SellerProfile, kind: str, title: str, body: str, link: str = "") -> None:
    notify(kind, user=profile.user, title=title, body=body, link=link)
