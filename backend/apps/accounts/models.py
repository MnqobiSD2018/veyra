"""Users, their sign-in links and their saved delivery addresses."""

from django.contrib.auth.models import AbstractUser
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import TimeStampedModel

from .managers import UserManager
from .roles import AccountType, StaffRole, capabilities_for


class User(AbstractUser):
    username = None
    email = models.EmailField("email address", unique=True)
    phone = models.CharField(max_length=32, blank=True)

    account_type = models.CharField(max_length=16, choices=AccountType.choices, default=AccountType.CUSTOMER, db_index=True)
    staff_roles = ArrayField(models.CharField(max_length=32, choices=StaffRole.choices), default=list, blank=True)

    email_verified_at = models.DateTimeField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)

    # Suspension also sets is_active=False, which Django's auth checks on every request.
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspension_reason = models.TextField(blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ["-date_joined"]
        indexes = [models.Index(fields=["account_type", "is_active"])]

    def __str__(self):
        return self.email

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    @property
    def is_suspended(self) -> bool:
        return self.suspended_at is not None

    @property
    def capabilities(self) -> frozenset[str]:
        if self.account_type != AccountType.STAFF or not self.is_active:
            return frozenset()
        roles = list(self.staff_roles)
        if self.is_superuser:
            roles.append(StaffRole.SUPER_ADMIN)
        return capabilities_for(roles)

    def has_capability(self, capability: str) -> bool:
        return capability in self.capabilities

    def mark_email_verified(self):
        if not self.email_verified_at:
            self.email_verified_at = timezone.now()
            self.save(update_fields=["email_verified_at"])


class GoogleAccount(TimeStampedModel):
    """A Google identity linked to a VEYRA user. `subject` is Google's permanent user ID."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="google_accounts")
    subject = models.CharField(max_length=255, unique=True)
    email = models.EmailField()

    def __str__(self):
        return f"{self.email} (Google)"


class Address(TimeStampedModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=40)
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=32)
    line1 = models.CharField("street address", max_length=200)
    suburb = models.CharField(max_length=120)
    city = models.CharField(max_length=80)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user"], condition=Q(is_default=True), name="one_default_address_per_user"),
        ]

    def __str__(self):
        return f"{self.label}: {self.line1}, {self.city}"
