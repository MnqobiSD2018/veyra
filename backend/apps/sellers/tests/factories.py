from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.text import slugify

from apps.sellers.models import SellerProfile, SellerStatus

User = get_user_model()


def approved_seller(email: str, password: str = "pw", store: str | None = None, **fields):
    """A seller VEYRA has already approved, with their store profile."""
    user = User.objects.create_user(email, password, account_type="seller", **fields)
    name = store or (f"{user.first_name} {user.last_name}".strip() or email.split("@")[0]).title()
    SellerProfile.objects.create(user=user, status=SellerStatus.APPROVED, store_name=name, slug=slugify(name) or "store",
                                 phone="0771234567", city="Harare", address="1 Test Road", submitted_at=timezone.now(),
                                 approved_at=timezone.now())
    return user
