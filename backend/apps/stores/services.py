"""Who belongs to which store, and adding people to it."""

import logging
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.roles import AccountType
from apps.accounts.tokens import encode_uid, password_reset_token

from .models import StoreMember
from .roles import MANAGEABLE_BY, STORE_ROLE_CAPABILITIES, StoreRole

User = get_user_model()
log = logging.getLogger("veyra.security")


@dataclass(frozen=True)
class StoreAccess:
    store: "User"  # the seller who owns the store
    role: str
    capabilities: frozenset[str]

    def can(self, capability: str) -> bool:
        return capability in self.capabilities

    @property
    def store_name(self) -> str:
        return store_name(self.store)


def store_name(seller) -> str:
    from apps.sellers.services import store_name as name
    return name(seller)


def access_for(user) -> StoreAccess | None:
    """The store this person works in, and what they may do there. None for everyone else."""
    if not (user and user.is_authenticated and user.is_active):
        return None
    # A store opens only once VEYRA has approved the seller, and closes while it is suspended.
    from apps.sellers.services import approved
    if user.account_type == AccountType.SELLER:
        return StoreAccess(user, StoreRole.OWNER, STORE_ROLE_CAPABILITIES[StoreRole.OWNER]) if approved(user) else None
    if user.account_type == AccountType.STORE_STAFF:
        m = getattr(user, "store_membership", None)
        if m and m.is_active and m.store.account_type == AccountType.SELLER and approved(m.store):
            return StoreAccess(m.store, m.role, STORE_ROLE_CAPABILITIES[m.role])
    return None


def _check_may_manage(access: StoreAccess, role: str) -> None:
    if role not in MANAGEABLE_BY.get(access.role, frozenset()):
        raise PermissionDenied("Your role can’t add or change people in that role.")


@transaction.atomic
def invite(access: StoreAccess, email: str, first_name: str, last_name: str, role: str, by) -> StoreMember:
    """
    Create a store staff account. It has no password: the new person sets their own from the emailed link,
    so the seller never knows it. An email that already has a VEYRA account can't be added, so nobody can
    pull an existing account (a customer's, or another store's employee) into a store.
    """
    _check_may_manage(access, role)
    email = email.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError({"email": ["That email already has a VEYRA account. Use a different email for work."]})
    user = User(email=email, first_name=first_name.strip(), last_name=last_name.strip(),
                account_type=AccountType.STORE_STAFF)
    user.set_unusable_password()
    user.save()
    member = StoreMember.objects.create(user=user, store=access.store, role=role, added_by=by)
    _send_invitation(user, access.store_name)
    log.info("store %s: %s added %s as %s", access.store.pk, by.pk, user.pk, role)
    return member


def _send_invitation(user, store: str) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password?uid={encode_uid(user)}&token={password_reset_token.make_token(user)}"
    body = (f"Hello {user.first_name or 'there'},\n\n{store} has added you to their store on VEYRA.\n\n"
            f"Choose your password here to sign in:\n{link}\n\n"
            "The link expires in 3 hours. If it has expired, use “Forgot password” on the sign-in page.\n\nVEYRA")
    transaction.on_commit(lambda: send_mail(f"You’ve been added to {store} on VEYRA", body, settings.DEFAULT_FROM_EMAIL, [user.email]))


@transaction.atomic
def update_member(access: StoreAccess, member: StoreMember, by, role: str | None = None, is_active: bool | None = None) -> StoreMember:
    member = StoreMember.objects.select_for_update().select_related("user").get(pk=member.pk, store=access.store)
    _check_may_manage(access, member.role)
    if role is not None and role != member.role:
        _check_may_manage(access, role)
        member.role = role
    if is_active is not None:
        member.is_active = is_active
        # Switching someone off ends their access at once, including any open session.
        User.objects.filter(pk=member.user_id).update(is_active=is_active)
    member.save()
    log.info("store %s: %s changed member %s (role %s, active %s)", access.store.pk, by.pk, member.user_id, member.role, member.is_active)
    return member
