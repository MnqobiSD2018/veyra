"""Product photographs uploaded by sellers (or VEYRA staff): the untouched original, the processed versions shown in
the shop, what the checks found, and every decision. The original is never changed or deleted."""

from django.conf import settings
from django.db import models

from apps.catalogue.models import Product, ProductColour, ProductImage
from apps.core.models import TimeStampedModel
from apps.core.storage import private_storage


class PhotoStatus(models.TextChoices):
    PENDING_PROCESSING = "pending_processing", "Waiting to be processed"
    PROCESSING = "processing", "Processing"
    PROCESSED = "processed", "Processed"
    PENDING_MODERATION = "pending_moderation", "Waiting for review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    FAILED = "failed", "Couldn’t be processed: being checked by hand"
    REMOVED = "removed", "Removed"


class RejectionReason(models.TextChoices):
    UNSUPPORTED_TYPE = "unsupported_type", "Not a JPEG, PNG or WebP photograph"
    UNREADABLE = "unreadable", "The file couldn’t be opened"
    TOO_LARGE = "too_large", "The file is too large"
    LOW_RESOLUTION = "low_resolution", "Resolution too low"
    BAD_SHAPE = "bad_shape", "Too long and narrow to show the product well"
    BLURRY = "blurry", "Blurry or out of focus"
    LIGHTING = "lighting", "Too dark or too bright"
    COMPRESSION = "compression", "Too compressed: blocky or smeared detail"
    WATERMARK = "watermark", "Has a watermark, logo or text over the product"
    DUPLICATE = "duplicate", "The same photograph is already uploaded"
    WRONG_PRODUCT = "wrong_product", "Doesn’t show this product or colour"
    BACKGROUND = "background", "Cluttered background: shoot against a plain wall"
    INAPPROPRIATE = "inappropriate", "Not suitable for VEYRA"
    OTHER = "other", "Other"


def _original_path(photo, filename):
    return f"originals/{photo.product_id}/{photo.token}.{photo.extension}"


class ProductPhoto(TimeStampedModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="photos")
    colour = models.ForeignKey(ProductColour, on_delete=models.CASCADE, related_name="photos")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=20, choices=PhotoStatus.choices, default=PhotoStatus.PENDING_PROCESSING, db_index=True)
    position = models.PositiveSmallIntegerField(default=0)
    alt = models.CharField(max_length=200, blank=True)

    # The original, exactly as uploaded. Private: never served to the public.
    original = models.FileField(storage=private_storage, upload_to=_original_path, max_length=200, editable=False)
    token = models.CharField(max_length=32, editable=False)
    extension = models.CharField(max_length=5, editable=False)
    original_name = models.CharField(max_length=200, blank=True)
    size_bytes = models.PositiveIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    sha256 = models.CharField(max_length=64, db_index=True)
    dhash = models.CharField(max_length=16, blank=True, help_text="Perceptual fingerprint, for spotting re-uploads.")

    checks = models.JSONField(default=list, blank=True, help_text="What the quality checks found.")
    rejection_reason = models.CharField(max_length=20, choices=RejectionReason.choices, blank=True)
    rejection_note = models.TextField(blank=True)

    # Processing. Each run writes a new version; the one in the shop (published_key) stays until a newer one is approved.
    provider = models.CharField(max_length=20, blank=True)
    version = models.PositiveSmallIntegerField(default=0)
    processed_key = models.CharField(max_length=120, blank=True, help_text="Public path of the latest processed files, without width.")
    processed_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True, help_text="How the latest version was made.")
    published_key = models.CharField(max_length=120, blank=True)
    image = models.OneToOneField(ProductImage, null=True, blank=True, on_delete=models.SET_NULL, related_name="upload")

    moderated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    moderated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["colour__position", "position", "id"]

    def __str__(self):
        return f"Photo {self.pk} of {self.product.style_code} ({self.status})"

    @property
    def warnings(self) -> list[dict]:
        return [c for c in self.checks if c.get("level") == "warning"]


class PhotoEvent(models.Model):
    """What happened to a photograph. Never edited."""

    class Kind(models.TextChoices):
        UPLOADED = "uploaded", "Uploaded"
        REFUSED = "refused", "Refused by the checks"
        PROCESSED = "processed", "Processed"
        FAILED = "failed", "Processing failed"
        REPROCESS = "reprocess", "Sent for processing again"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REMOVED = "removed", "Removed"
        ORIGINAL_VIEWED = "original_viewed", "Original opened by staff"

    photo = models.ForeignKey(ProductPhoto, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    provider = models.CharField(max_length=20, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    note = models.TextField(blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["at", "id"]
