"""Product reviews from verified buyers. Every review is read by a person before it is shown."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TimeStampedModel


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Waiting for review"
    PUBLISHED = "published", "Published"
    REJECTED = "rejected", "Not published"
    HIDDEN = "hidden", "Hidden"


class RejectionReason(models.TextChoices):
    OFF_TOPIC = "off_topic", "Not about the product"
    PERSONAL_DATA = "personal_data", "Contains personal details"
    OFFENSIVE = "offensive", "Offensive or abusive"
    PROMOTIONAL = "promotional", "Advertising or links"
    DELIVERY = "delivery", "About delivery or service, not the product"
    OTHER = "other", "Other"


class Review(TimeStampedModel):
    product = models.ForeignKey("catalogue.Product", on_delete=models.CASCADE, related_name="reviews")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                               help_text="The product's seller when reviewed, for the seller's rating. Empty for VEYRA.")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    order_line = models.ForeignKey("orders.OrderLine", on_delete=models.PROTECT, related_name="+",
                                   help_text="The delivered purchase that makes this a verified review.")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=100, blank=True)
    body = models.TextField(max_length=2000)
    display_name = models.CharField(max_length=60, help_text="First name and initial, as shown.")
    colour = models.CharField(max_length=60, blank=True)
    size = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.PENDING, db_index=True)
    rejection_reason = models.CharField(max_length=20, choices=RejectionReason.choices, blank=True)
    moderation_note = models.CharField(max_length=300, blank=True)
    moderated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    moderated_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-published_at", "-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="one_review_per_customer_product")]

    def __str__(self):
        return f"{self.rating}★ {self.product}"
