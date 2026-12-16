"""Seller applications and store profiles. Someone becomes a seller only when VEYRA approves their application."""

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TimeStampedModel
from apps.core.storage import private_storage


class SellerStatus(models.TextChoices):
    DRAFT = "draft", "Not submitted"
    PENDING = "pending", "Waiting for review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Not approved"
    SUSPENDED = "suspended", "Suspended"


class BusinessType(models.TextChoices):
    INDIVIDUAL = "individual", "Individual or sole trader"
    REGISTERED = "registered", "Registered business"


class SellerProfile(TimeStampedModel):
    """A seller's application and, once approved, their store. One per person."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="seller_profile")
    status = models.CharField(max_length=10, choices=SellerStatus.choices, default=SellerStatus.DRAFT, db_index=True)

    store_name = models.CharField(max_length=60)
    slug = models.SlugField(max_length=70, unique=True)
    description = models.TextField(max_length=1000, blank=True)
    phone = models.CharField(max_length=32)

    business_type = models.CharField(max_length=12, choices=BusinessType.choices, default=BusinessType.INDIVIDUAL)
    business_name = models.CharField(max_length=120, blank=True, help_text="The registered name, for registered businesses.")
    registration_number = models.CharField(max_length=40, blank=True)
    tax_number = models.CharField("tax number (BP)", max_length=40, blank=True)

    city = models.CharField(max_length=60)
    address = models.CharField(max_length=200, help_text="Where the store or stock is. Not shown to customers.")

    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True, help_text="Why it was not approved, or why the store is suspended. Shown to the seller.")

    class Meta:
        ordering = ["-submitted_at", "-id"]
        constraints = [models.UniqueConstraint(Lower("store_name"), name="unique_store_name")]

    def __str__(self):
        return f"{self.store_name} ({self.get_status_display()})"

    @property
    def is_approved(self) -> bool:
        return self.status == SellerStatus.APPROVED


class DocumentKind(models.TextChoices):
    NATIONAL_ID = "national_id", "National ID or passport"
    BUSINESS_REGISTRATION = "business_registration", "Certificate of incorporation or business registration"
    TAX_CLEARANCE = "tax_clearance", "Tax clearance (ITF263)"
    PROOF_OF_ADDRESS = "proof_of_address", "Proof of address"
    OTHER = "other", "Other"


def _document_path(doc, filename):
    # The stored name never uses what the uploader called the file.
    return f"seller-documents/{doc.profile_id}/{doc.kind}-{doc.token}.{doc.extension}"


class SellerDocument(models.Model):
    """A verification document. Kept in private storage; only the seller and staff who manage sellers can open it."""

    profile = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name="documents")
    kind = models.CharField(max_length=24, choices=DocumentKind.choices)
    file = models.FileField(storage=private_storage, upload_to=_document_path, max_length=200)
    token = models.CharField(max_length=32, editable=False)
    extension = models.CharField(max_length=5, editable=False)
    content_type = models.CharField(max_length=40)
    original_name = models.CharField(max_length=200)
    size = models.PositiveIntegerField()
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "uploaded_at"]


class SellerEvent(models.Model):
    """What happened to an application or store, and who did it. Never edited."""

    class Kind(models.TextChoices):
        SUBMITTED = "submitted", "Application submitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Not approved"
        SUSPENDED = "suspended", "Suspended"
        REINSTATED = "reinstated", "Reinstated"
        DOCUMENT_VIEWED = "document_viewed", "Document opened by staff"

    profile = models.ForeignKey(SellerProfile, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    note = models.TextField(blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
