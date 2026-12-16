"""Saved products. A guest's list joins the customer's own at sign-in."""

from django.db import IntegrityError, transaction

from apps.cart.services import guest_token

from .models import WishlistItem


def owner(request, create: bool = False) -> dict | None:
    """The filter that selects this shopper's list: their account, or their browser session as a guest."""
    if request.user.is_authenticated:
        return {"user": request.user}
    token = guest_token(request, create)
    return {"guest_token": token} if token else None


def items(request):
    who = owner(request)
    return WishlistItem.objects.filter(**who) if who else WishlistItem.objects.none()


def save(request, product) -> bool:
    """Returns False if it was already saved."""
    try:
        with transaction.atomic():
            WishlistItem.objects.create(product=product, **owner(request, create=True))
        return True
    except IntegrityError:
        return False


def remove(request, product_id: int) -> bool:
    return items(request).filter(product_id=product_id).delete()[0] > 0


def merge_guest_into_user(sender, request, user, **kwargs):
    token = guest_token(request) if request is not None and hasattr(request, "session") else None
    if token is None:
        return
    mine = set(WishlistItem.objects.filter(user=user).values_list("product_id", flat=True))
    guest = WishlistItem.objects.filter(guest_token=token)
    WishlistItem.objects.bulk_create([WishlistItem(user=user, product_id=g.product_id) for g in guest if g.product_id not in mine],
                                     ignore_conflicts=True)
    guest.delete()
