"""
Upload → checks → background processing → review → in the shop.

A seller's photo is checked straight away. Unreadable files are refused outright; photos that open but can't be used
(too small, a silly shape) are kept and marked rejected with the reason. Everything else is queued for processing.
After processing a seller's photo always waits for a person; VEYRA staff uploading with image rights go straight
into the shop unless the checks flagged something. If processing fails the photo goes to a person instead of hanging.
Reprocessing starts again from the untouched original and leaves the current shop image in place until the new one
is approved.
"""

import logging
import secrets
import time

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Avg, Count, Max
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.roles import Capability
from apps.catalogue.models import ProductImage
from apps.core import tasks

from . import checks as qc
from . import providers
from .models import PhotoEvent, PhotoStatus, ProductPhoto, RejectionReason

log = logging.getLogger("veyra.imaging")
S = PhotoStatus

MAX_PER_COLOUR = 12
LIVE = {S.PENDING_PROCESSING, S.PROCESSING, S.PROCESSED, S.PENDING_MODERATION, S.APPROVED, S.FAILED}
WAITING_FOR_PERSON = {S.PENDING_MODERATION, S.FAILED}


class PhotoRuleBroken(APIException):
    status_code = 409
    default_code = "photo_rule"


def public_path(key: str, width: int) -> str:
    return f"{key}-{width}.webp"


def _storage_name(key: str, width: int) -> str:
    # key looks like /media/products/<token>-v<n>; storage names are relative to MEDIA_ROOT.
    return public_path(key, width).removeprefix("/media/")


def _delete_version(key: str) -> None:
    if key:
        for w in providers.base.WIDTHS:
            default_storage.delete(_storage_name(key, w))


def _event(photo, kind, user=None, **extra) -> None:
    PhotoEvent.objects.create(photo=photo, kind=kind, user=user, **extra)


# ---------------------------------------------------------------- uploading

@transaction.atomic
def upload(product, colour, f, user, *, trusted: bool = False) -> ProductPhoto:
    """`trusted`: VEYRA staff with image rights. Their photos skip review unless the checks flag something."""
    if colour.product_id != product.pk:
        raise ValidationError({"colour": ["That colour belongs to another product."]})
    if product.status == "archived":
        raise PhotoRuleBroken("This product is archived. Restore it before adding photos.")
    if ProductPhoto.objects.filter(colour=colour, status__in=LIVE).count() >= MAX_PER_COLOUR:
        raise ValidationError({"file": [f"A colour can have up to {MAX_PER_COLOUR} photos. Remove one first."]})

    result = qc.inspect(f, f.size)
    if result.reason in {"unsupported_type", "unreadable", "too_large"}:
        raise ValidationError({"file": [result.checks[-1]["message"]]})
    if ProductPhoto.objects.filter(colour=colour, sha256=result.sha256, status__in=LIVE).exists():
        raise ValidationError({"file": ["This exact photo is already uploaded for this colour."]})

    if result.ok:
        # A near-identical photo elsewhere in the store is worth a look (it may be the wrong product or colour).
        owner = product.seller_id
        others = (ProductPhoto.objects.filter(product__seller_id=owner, status__in=LIVE).exclude(dhash="")
                  .select_related("product", "colour").only("dhash", "product__name", "colour__name"))
        for other in others:
            if qc.distance(result.dhash, other.dhash) <= qc.DUPLICATE_DISTANCE:
                result.add("duplicate", "warning", f"Looks the same as a photo of {other.product.name} in {other.colour.name}.")
                break

    position = (ProductPhoto.objects.filter(colour=colour).aggregate(m=Max("position"))["m"] or 0) + 1
    photo = ProductPhoto(product=product, colour=colour, uploaded_by=user, position=position, token=secrets.token_hex(12),
                         extension=result.extension, original_name=(getattr(f, "name", "") or "")[-200:], size_bytes=f.size,
                         width=result.width, height=result.height, sha256=result.sha256, dhash=result.dhash, checks=result.checks,
                         metadata={"checks": result.metrics, "trusted": trusted})
    f.seek(0)
    photo.original.save("original", f, save=False)
    if result.ok:
        photo.status = S.PENDING_PROCESSING
        photo.save()
        _event(photo, PhotoEvent.Kind.UPLOADED, user)
        tasks.enqueue("imaging.process", photo_id=photo.pk)
    else:
        photo.status, photo.rejection_reason = S.REJECTED, result.reason
        photo.rejection_note = result.checks[-1]["message"]
        photo.save()
        _event(photo, PhotoEvent.Kind.REFUSED, user, note=photo.rejection_note)
    return photo


# ---------------------------------------------------------------- processing (background task)

def process(photo_id: int) -> None:
    with transaction.atomic():
        photo = ProductPhoto.objects.select_for_update().select_related("product__category").filter(pk=photo_id).first()
        if photo is None or photo.status not in {S.PENDING_PROCESSING, S.PROCESSING}:
            return
        photo.status = S.PROCESSING
        photo.save(update_fields=["status", "updated_at"])
    provider = providers.current()
    rule = providers.rule_for(photo.product.category.group)
    started = time.perf_counter()
    with photo.original.open("rb") as f:
        im = qc.open_upright(f)
        output = provider.process(im, rule)
    version = photo.version + 1
    key = f"/media/products/{photo.token}-v{version}"
    for width, data in output.files.items():
        name = _storage_name(key, width)
        default_storage.delete(name)
        default_storage.save(name, ContentFile(data))
    ms = round((time.perf_counter() - started) * 1000)

    with transaction.atomic():
        photo = ProductPhoto.objects.select_for_update().get(pk=photo_id)
        if photo.status != S.PROCESSING:  # removed while we worked
            transaction.on_commit(lambda: _delete_version(key))
            return
        old = photo.processed_key
        photo.version, photo.processed_key, photo.processed_at, photo.provider = version, key, timezone.now(), provider.name
        photo.metadata = {**photo.metadata, "processing": output.metadata}
        photo.status = S.PROCESSED
        photo.save()
        _event(photo, PhotoEvent.Kind.PROCESSED, provider=provider.name, duration_ms=ms)
        if old and old != photo.published_key:
            transaction.on_commit(lambda: _delete_version(old))  # an unpublished earlier version is no longer needed
        if photo.metadata.get("trusted") and not photo.warnings:
            _publish(photo, photo.uploaded_by)
        else:
            photo.status = S.PENDING_MODERATION
            photo.save(update_fields=["status", "updated_at"])
            _tell_staff(photo, failed=False)


def processing_failed(photo_id: int, error: str = "") -> None:
    with transaction.atomic():
        photo = ProductPhoto.objects.select_for_update().filter(pk=photo_id).first()
        if photo is None or photo.status not in {S.PENDING_PROCESSING, S.PROCESSING}:
            return
        photo.status = S.FAILED
        photo.checks = [c for c in photo.checks if c["key"] != "processing"] + [
            {"key": "processing", "level": "warning", "message": "We couldn’t process this photo automatically, so a person will check it."}]
        photo.save(update_fields=["status", "checks", "updated_at"])
        _event(photo, PhotoEvent.Kind.FAILED, provider=settings.IMAGE_PROVIDER, note=error[:500])
        _tell_staff(photo, failed=True, error=error)
    log.warning("photo %s failed processing: %s", photo_id, error)


def _tell_staff(photo, *, failed: bool, error: str = "") -> None:
    """One alert per product an hour, however many of its photos arrive."""
    from django.core.cache import cache

    from apps.notifications.services import backend, notify_staff

    if not cache.add(f"photo-alert:{failed}:{photo.product_id}", 1, 3600):
        return
    product = photo.product
    if failed:
        notify_staff("staff.photo_failed", title=f"A photo of {product.name} couldn’t be processed",
                     body=f"A photo of {product.name} ({product.style_code}) failed processing and needs a person to check it."
                          + (f"\n\n{error[:300]}" if error else ""),
                     link=backend(f"/django-admin/imaging/productphoto/{photo.pk}/change/"))
    else:
        notify_staff("staff.photo_review", title=f"Photos to review: {product.name}",
                     body=f"New photos of {product.name} ({product.style_code}) are waiting for review.",
                     link=backend(f"/django-admin/imaging/productphoto/{photo.pk}/change/"))


# ---------------------------------------------------------------- review

def _locked(photo) -> ProductPhoto:
    return ProductPhoto.objects.select_for_update().select_related("colour", "product").get(pk=photo.pk)


def _publish(photo: ProductPhoto, user) -> None:
    """Put the latest processed version in the shop, replacing the version that was there."""
    old = photo.published_key
    image = photo.image or ProductImage(colour=photo.colour)
    image.photo_id, image.position, image.alt = photo.processed_key, photo.position, photo.alt
    image.save()
    photo.image, photo.published_key = image, photo.processed_key
    photo.status, photo.moderated_by, photo.moderated_at = S.APPROVED, user, timezone.now()
    photo.rejection_reason = photo.rejection_note = ""
    photo.save()
    _event(photo, PhotoEvent.Kind.APPROVED, user)
    if old and old != photo.published_key:
        transaction.on_commit(lambda: _delete_version(old))


def _unpublish(photo: ProductPhoto) -> None:
    key = photo.published_key
    if photo.image_id:
        ProductImage.objects.filter(pk=photo.image_id).delete()
    photo.image, photo.published_key = None, ""
    if key and key != photo.processed_key:
        transaction.on_commit(lambda: _delete_version(key))


@transaction.atomic
def approve(photo: ProductPhoto, staff) -> ProductPhoto:
    photo = _locked(photo)
    if photo.status not in WAITING_FOR_PERSON:
        raise PhotoRuleBroken(f"This photo is {photo.get_status_display().lower()}, not waiting for review.")
    if not photo.processed_key:
        raise PhotoRuleBroken("There is no processed version to approve. Process it again first.")
    _publish(photo, staff)
    if photo.uploaded_by_id != staff.pk and photo.product.seller_id:
        from apps.notifications.services import notify_seller

        notify_seller("seller.photo_approved", photo.product.seller, title=f"Photo approved for {photo.product.name}",
                      body=f"Your photo of {photo.product.name} in {photo.colour.name} is approved and now in the shop.",
                      link=f"/seller/products/{photo.product_id}")
    return photo


@transaction.atomic
def reject(photo: ProductPhoto, staff, reason: str, note: str = "") -> ProductPhoto:
    if reason not in RejectionReason.values:
        raise ValidationError({"reason": ["Choose a reason the seller will understand."]})
    if reason == RejectionReason.OTHER and not note.strip():
        raise ValidationError({"note": ["Say what’s wrong, so the seller can fix it."]})
    photo = _locked(photo)
    if photo.status in {S.REMOVED, S.REJECTED}:
        raise PhotoRuleBroken("This photo is already out of the shop.")
    _unpublish(photo)
    photo.status, photo.rejection_reason, photo.rejection_note = S.REJECTED, reason, note.strip()
    photo.moderated_by, photo.moderated_at = staff, timezone.now()
    photo.save()
    _event(photo, PhotoEvent.Kind.REJECTED, staff, note=f"{RejectionReason(reason).label}. {note}".strip())
    if photo.product.seller_id:
        from apps.notifications.services import notify_seller

        notify_seller("seller.photo_rejected", photo.product.seller, title=f"Photo not approved for {photo.product.name}",
                      body=f"Your photo of {photo.product.name} in {photo.colour.name} wasn’t approved: "
                           f"{RejectionReason(reason).label}.{(chr(10) * 2 + note.strip()) if note.strip() else ''}\n\nPlease upload a new one.",
                      link=f"/seller/products/{photo.product_id}")
    return photo


@transaction.atomic
def reprocess(photo: ProductPhoto, staff) -> ProductPhoto:
    """Process again from the original (for example after the provider or the rules change)."""
    photo = _locked(photo)
    if photo.status in {S.REMOVED, S.PENDING_PROCESSING, S.PROCESSING}:
        raise PhotoRuleBroken(f"This photo is {photo.get_status_display().lower()}.")
    if photo.rejection_reason in {"low_resolution", "bad_shape"}:
        raise PhotoRuleBroken("This photo can’t be used at all. Ask the seller for a new one.")
    photo.status = S.PENDING_PROCESSING
    photo.rejection_reason = photo.rejection_note = ""
    photo.save()
    _event(photo, PhotoEvent.Kind.REPROCESS, staff)
    tasks.enqueue("imaging.process", photo_id=photo.pk)
    return photo


@transaction.atomic
def remove(photo: ProductPhoto, user) -> None:
    """Take a photo off the product. The original stays in private storage for the record."""
    photo = _locked(photo)
    if photo.status == S.REMOVED:
        return
    _unpublish(photo)
    key = photo.processed_key
    photo.status, photo.processed_key = S.REMOVED, ""
    photo.save()
    _event(photo, PhotoEvent.Kind.REMOVED, user)
    transaction.on_commit(lambda: _delete_version(key))


@transaction.atomic
def reorder(colour, photo_ids: list[int], user) -> None:
    photos = {p.pk: p for p in ProductPhoto.objects.select_for_update().filter(colour=colour).exclude(status=S.REMOVED)}
    if set(photo_ids) != set(photos):
        raise ValidationError({"order": ["List every photo of this colour once."]})
    for n, pk in enumerate(photo_ids, start=1):
        p = photos[pk]
        if p.position != n:
            p.position = n
            p.save(update_fields=["position", "updated_at"])
            if p.image_id:
                ProductImage.objects.filter(pk=p.image_id).update(position=n)


def original_viewed(photo: ProductPhoto, staff) -> None:
    _event(photo, PhotoEvent.Kind.ORIGINAL_VIEWED, staff)


def usage() -> list[dict]:
    """Processing per provider and month, for watching provider costs and failure rates."""
    rows = (PhotoEvent.objects.filter(kind__in=[PhotoEvent.Kind.PROCESSED, PhotoEvent.Kind.FAILED])
            .annotate(month=TruncMonth("at")).values("month", "provider", "kind")
            .annotate(n=Count("id"), avg_ms=Avg("duration_ms")).order_by("-month", "provider"))
    out: dict = {}
    for r in rows:
        k = (r["month"].date().isoformat()[:7], r["provider"] or "unknown")
        entry = out.setdefault(k, {"month": k[0], "provider": k[1], "processed": 0, "failed": 0, "average_ms": None})
        if r["kind"] == PhotoEvent.Kind.PROCESSED:
            entry["processed"], entry["average_ms"] = r["n"], round(r["avg_ms"] or 0)
        else:
            entry["failed"] = r["n"]
    return list(out.values())


def trusted(user) -> bool:
    return bool(user and user.has_capability(Capability.IMAGES_MODERATE))
