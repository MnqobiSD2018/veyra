"""A shopper's bag, kept on the server. Signed-in customers own one; a guest's is tied to their browser session.

It holds variants from any number of sellers. It stores what the shopper chose and the price they last saw, never
the price they will pay: that is read from pricing each time, and fixed only when an order is placed (Step 7).
"""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel


class Cart(TimeStampedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="cart")
    guest_token = models.UUIDField(null=True, blank=True, unique=True, help_text="Ties a guest's bag to their browser session.")

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(user__isnull=False) ^ Q(guest_token__isnull=False), name="cart_has_one_owner")]

    def __str__(self):
        return f"Bag of {self.user or 'a guest'}"


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalogue.ProductVariant", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveSmallIntegerField()
    price_seen = models.DecimalField(max_digits=10, decimal_places=2, null=True,
                                     help_text="The price last shown to the shopper, so a change can be pointed out. Not charged.")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["cart", "variant"], name="one_line_per_variant"),
            models.CheckConstraint(condition=Q(quantity__gte=1), name="cart_quantity_positive"),
        ]


def new_guest_token() -> uuid.UUID:
    return uuid.uuid4()
