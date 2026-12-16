from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel

from .roles import StoreRole


class StoreMember(TimeStampedModel):
    """A person working in a seller's store. The seller (the owner) is not a member: they own the store."""

    ROLE_CHOICES = [(v, l) for v, l in StoreRole.choices if v != StoreRole.OWNER]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="store_membership")
    store = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="store_members",
                              help_text="The seller whose store this is.")
    role = models.CharField(max_length=24, choices=ROLE_CHOICES)
    is_active = models.BooleanField(default=True)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["store_id", "role", "user__first_name"]
        constraints = [models.CheckConstraint(condition=~models.Q(user=models.F("store")), name="member_is_not_owner")]

    def __str__(self):
        return f"{self.user} ({self.get_role_display()})"
