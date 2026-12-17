"""The audit log (Parts 4, 12 and 15): who did what, to what, and when. Entries are never changed or deleted; a database
trigger refuses both, so even a direct SQL session can't rewrite history."""

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models


class Category(models.TextChoices):
    CHANGE = "change", "Staff change"
    ACCESS = "access", "Sensitive record opened"
    SECURITY = "security", "Sign-in and security"


class AuditEntry(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    category = models.CharField(max_length=10, choices=Category.choices, db_index=True)
    # Kept if the account is later removed: the trigger lets this one column become empty, nothing else.
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    actor_email = models.CharField(max_length=254, blank=True)
    actor_roles = ArrayField(models.CharField(max_length=32), default=list, blank=True)
    action = models.CharField(max_length=80, db_index=True, help_text="e.g. seller.approve, staff.roles, auth.login_failed")
    area = models.CharField(max_length=40, db_index=True)
    summary = models.CharField(max_length=300)
    target_type = models.CharField(max_length=40, blank=True)
    target_id = models.CharField(max_length=60, blank=True, db_index=True)
    method = models.CharField(max_length=8, blank=True)
    path = models.CharField(max_length=300, blank=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    data = models.JSONField(default=dict, blank=True, help_text="What was sent, with secrets removed.")
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "audit entries"
        indexes = [models.Index(fields=["target_type", "target_id"])]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.actor_email or '-'} {self.action}"
