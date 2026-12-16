from django.conf import settings
from django.db import models
from django.db.models import Q


class WishlistItem(models.Model):
    """A saved product. Signed-in customers keep theirs; a guest's is tied to their browser session until they sign in."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="wishlist")
    guest_token = models.UUIDField(null=True, blank=True, db_index=True)
    product = models.ForeignKey("catalogue.Product", on_delete=models.CASCADE, related_name="+")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(user__isnull=False) ^ Q(guest_token__isnull=False), name="wishlist_has_one_owner"),
            models.UniqueConstraint(fields=["user", "product"], name="wishlist_once_per_user"),
            models.UniqueConstraint(fields=["guest_token", "product"], name="wishlist_once_per_guest"),
        ]
