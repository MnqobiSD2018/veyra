"""Account business logic, kept out of the views so other apps (sellers, staff management) can reuse it."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import exceptions

from .models import Address, GoogleAccount

User = get_user_model()


class GoogleNotConfigured(exceptions.APIException):
    status_code = 503
    default_code = "google_not_configured"
    default_detail = "Google sign-in isn't set up yet. Please use your email and password."


class AccountSuspended(exceptions.PermissionDenied):
    default_code = "account_suspended"
    default_detail = "This account is suspended. Please contact VEYRA support."


def verify_google_credential(credential: str) -> dict:
    """Check a Google ID token's signature, audience, issuer and expiry with Google's own library."""
    client_id = settings.GOOGLE_OAUTH_CLIENT_ID
    if not client_id:
        raise GoogleNotConfigured()
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    try:
        info = id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)
    except ValueError as exc:
        raise exceptions.AuthenticationFailed("Google sign-in failed. Please try again.", code="google_invalid") from exc
    if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise exceptions.AuthenticationFailed("Google sign-in failed. Please try again.", code="google_invalid")
    if not info.get("email") or not info.get("email_verified"):
        raise exceptions.AuthenticationFailed("Your Google account's email isn't verified.", code="google_unverified")
    return info


@transaction.atomic
def user_from_google(info: dict) -> tuple[User, bool]:
    """Find, link or create the VEYRA user for a verified Google identity. Returns (user, created).

    1. A Google account already linked: that user.
    2. A VEYRA account with the same email: link it. Google has verified the address, which proves
       ownership, so the email also counts as verified.
    3. Otherwise a new customer account with no password (they can set one later in Settings).
    """
    subject, email = info["sub"], info["email"].strip().lower()
    link = GoogleAccount.objects.select_related("user").filter(subject=subject).first()
    if link:
        user = link.user
        created = False
    else:
        user = User.objects.select_for_update().filter(email__iexact=email).first()
        created = user is None
        if created:
            user = User.objects.create_user(
                email=email,
                password=None,  # unusable password
                first_name=info.get("given_name", "")[:150],
                last_name=info.get("family_name", "")[:150],
                terms_accepted_at=timezone.now(),  # the Google button states the terms apply
            )
        GoogleAccount.objects.create(user=user, subject=subject, email=email)
    if not user.is_active:
        raise AccountSuspended()
    if user.email.lower() == email and not user.email_verified_at:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
    return user, created


@transaction.atomic
def save_address(serializer, user) -> Address:
    """Create or update an address, keeping exactly one default. A user's only address is always the default."""
    User.objects.select_for_update().only("pk").get(pk=user.pk)  # serialise concurrent edits for this user
    instance = serializer.instance
    others = Address.objects.filter(user=user)
    if instance:
        others = others.exclude(pk=instance.pk)
    requested = serializer.validated_data.get("is_default")
    if not others.exists() or requested is True:
        is_default = True
    elif instance and instance.is_default:
        is_default = True  # to move the default, make another address the default instead
    else:
        is_default = False
    if is_default:
        others.filter(is_default=True).update(is_default=False)
    return serializer.save(user=user, is_default=is_default)


@transaction.atomic
def make_default_address(address: Address) -> Address:
    Address.objects.filter(user=address.user, is_default=True).exclude(pk=address.pk).update(is_default=False)
    address.is_default = True
    address.save(update_fields=["is_default", "updated_at"])
    return address


@transaction.atomic
def delete_address(address: Address):
    """Removing the default promotes the oldest remaining address."""
    user, was_default = address.user, address.is_default
    address.delete()
    if was_default:
        nxt = Address.objects.filter(user=user).order_by("created_at").first()
        if nxt:
            nxt.is_default = True
            nxt.save(update_fields=["is_default", "updated_at"])
