"""Verified-purchase reviews: who may write one, writing it, moderating it and the ratings shown."""

from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from apps.accounts.models import AccountType

from .models import RejectionReason, Review, ReviewStatus


class ReviewRuleBroken(APIException):
    status_code = 400
    default_code = "invalid_review"


def delivered_purchase(user, product):
    """The customer's delivered, unrefunded purchase of this product (the most recent), or None."""
    from apps.orders.models import OrderLine, SellerOrder

    if not (user and user.is_authenticated):
        return None
    return (OrderLine.objects.filter(product=product, suborder__order__user=user, suborder__status=SellerOrder.Status.DELIVERED,
                                     suborder__refunded_at__isnull=True)
            .select_related("suborder").order_by("-suborder__delivered_at", "-id").first())


def eligibility(user, product) -> dict:
    """Whether this shopper may review this product, and if not, why (in words they can act on)."""
    if not (user and user.is_authenticated):
        return {"can_review": False, "reason": "Sign in to review a piece you’ve bought."}
    existing = Review.objects.filter(user=user, product=product).first()
    if existing:
        return {"can_review": False, "reason": "You’ve already reviewed this piece.", "review": existing}
    if user.account_type != AccountType.CUSTOMER:
        return {"can_review": False, "reason": "Reviews are written by customers."}
    if delivered_purchase(user, product) is None:
        return {"can_review": False, "reason": "You can review this once you’ve received it."}
    return {"can_review": True, "reason": ""}


def _display_name(user) -> str:
    first = (user.first_name or "").strip() or "A VEYRA customer"
    last = (user.last_name or "").strip()
    return f"{first} {last[0]}." if last else first


@transaction.atomic
def write(user, product, *, rating: int, title: str, body: str) -> Review:
    e = eligibility(user, product)
    if not e["can_review"]:
        raise PermissionDenied(e["reason"])
    if not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ValidationError({"rating": ["Choose 1 to 5 stars."]})
    body = (body or "").strip()
    if len(body) < 20:
        raise ValidationError({"body": ["Tell us a little more: at least 20 characters."]})
    line = delivered_purchase(user, product)
    try:
        with transaction.atomic():
            return Review.objects.create(product=product, seller_id=product.seller_id, user=user, order_line=line, rating=rating,
                                         title=(title or "").strip()[:100], body=body[:2000], display_name=_display_name(user),
                                         colour=line.colour, size="" if line.size == "One size" else line.size)
    except IntegrityError:
        raise ReviewRuleBroken("You’ve already reviewed this piece.")


def _lock(review) -> Review:
    return Review.objects.select_for_update().get(pk=review.pk)


@transaction.atomic
def publish(review, by) -> Review:
    review = _lock(review)
    if review.status not in {ReviewStatus.PENDING, ReviewStatus.HIDDEN}:
        raise ReviewRuleBroken("Only a waiting or hidden review can be published.")
    now = timezone.now()
    review.status, review.moderated_by, review.moderated_at = ReviewStatus.PUBLISHED, by, now
    review.published_at = review.published_at or now
    review.rejection_reason = review.moderation_note = ""
    review.save()
    if review.seller_id:
        from apps.notifications.services import notify_seller

        stars = "★" * review.rating + "☆" * (5 - review.rating)
        notify_seller("seller.review", review.seller, title=f"New review of {review.product.name}",
                      body=f"{stars}  {review.title or ''}\n\n“{review.body[:300]}”\n\n{review.display_name}, verified buyer.".replace("  \n", "\n"),
                      link=f"/product/{review.product.slug}#reviews", action="Read it")
    return review


@transaction.atomic
def reject(review, by, reason: str, note: str = "") -> Review:
    review = _lock(review)
    if review.status != ReviewStatus.PENDING:
        raise ReviewRuleBroken("Only a waiting review can be turned down. Hide a published one instead.")
    if reason not in RejectionReason.values:
        raise ValidationError({"reason": ["Choose a reason."]})
    if reason == RejectionReason.OTHER and not note.strip():
        raise ValidationError({"note": ["Say what was wrong."]})
    review.status, review.rejection_reason, review.moderation_note = ReviewStatus.REJECTED, reason, note.strip()[:300]
    review.moderated_by, review.moderated_at = by, timezone.now()
    review.save()
    return review


@transaction.atomic
def hide(review, by, note: str) -> Review:
    review = _lock(review)
    if review.status != ReviewStatus.PUBLISHED:
        raise ReviewRuleBroken("Only a published review can be hidden.")
    if not note.strip():
        raise ValidationError({"note": ["Say why it is being hidden."]})
    review.status, review.moderation_note, review.moderated_by, review.moderated_at = ReviewStatus.HIDDEN, note.strip()[:300], by, timezone.now()
    review.save()
    return review


def summary(reviews) -> dict:
    """Average and count of published reviews, with how many gave each number of stars."""
    published = reviews.filter(status=ReviewStatus.PUBLISHED)
    agg = published.aggregate(average=Avg("rating"), count=Count("pk"),
                              **{f"s{n}": Count("pk", filter=Q(rating=n)) for n in range(1, 6)})
    return {"average": round(float(agg["average"]), 1) if agg["average"] is not None else None, "count": agg["count"],
            "stars": {str(n): agg[f"s{n}"] for n in range(5, 0, -1)}}


def product_rating(product) -> dict:
    return summary(Review.objects.filter(product=product))


def seller_rating(seller) -> dict:
    return summary(Review.objects.filter(seller=seller))
