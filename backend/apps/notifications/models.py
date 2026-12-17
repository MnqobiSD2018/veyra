from django.conf import settings
from django.db import models


class EmailStatus(models.TextChoices):
    QUEUED = "queued", "Queued"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"
    OFF = "off", "Switched off by the recipient"
    NONE = "none", "In-app only"


class Notification(models.Model):
    """One message to one person: shown in their inbox when they have an account, and emailed unless they switched
    that category off. Guests (orders without an account) get the email only; the row is kept as a record of it."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="notifications")
    email = models.EmailField(blank=True)
    kind = models.CharField(max_length=40, db_index=True)
    category = models.CharField(max_length=24)
    title = models.CharField(max_length=200)
    body = models.TextField()
    name = models.CharField(max_length=60, blank=True, help_text="Who the email greets.")
    link = models.CharField(max_length=500, blank=True, help_text="A page on the site (/account/orders/…) or a full address.")
    action = models.CharField(max_length=40, blank=True, help_text="The email button's label.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    email_status = models.CharField(max_length=8, choices=EmailStatus.choices, default=EmailStatus.NONE)
    emailed_at = models.DateTimeField(null=True, blank=True)
    email_error = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.kind} to {self.user or self.email}"


class Preference(models.Model):
    """Email on or off for one category. No row means the default (on)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_preferences")
    category = models.CharField(max_length=24)
    email = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "category"], name="one_preference_per_category")]
