"""Staff accounts and customer restrictions (Parts 11, 12 and 15). Every change here is also written to the audit log by
the audit middleware; these functions add the safeguards around privileged accounts."""

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.accounts.roles import AccountType, StaffRole
from apps.accounts.tokens import encode_uid, password_reset_token
from apps.notifications.services import notify, send_now


def active_super_admins():
    return User.objects.filter(account_type=AccountType.STAFF, is_active=True).filter(
        Q(is_superuser=True) | Q(staff_roles__contains=[StaffRole.SUPER_ADMIN]))


def _is_super(user) -> bool:
    return user.is_superuser or StaffRole.SUPER_ADMIN in (user.staff_roles or [])


def _guard_last_super_admin(member: User, *, losing: bool) -> None:
    if losing and _is_super(member) and member.is_active and not active_super_admins().exclude(pk=member.pk).exists():
        raise ValidationError({"detail": "VEYRA must always have at least one active Super Admin."})


def _clean_roles(roles) -> list[str]:
    roles = sorted(set(roles or []))
    if not roles:
        raise ValidationError({"roles": ["Choose at least one role."]})
    bad = [r for r in roles if r not in StaffRole.values]
    if bad:
        raise ValidationError({"roles": [f"Unknown role: {', '.join(bad)}."]})
    return roles


def send_invitation(user: User, by: User) -> None:
    link = f"{settings.FRONTEND_URL}/reset-password?uid={encode_uid(user)}&token={password_reset_token.make_token(user)}"
    transaction.on_commit(lambda: send_now(
        "account.staff_invite", user, title="You’ve been added to the VEYRA team", link=link, action="Choose your password",
        email_body=f"{by.full_name or 'A VEYRA administrator'} has given you a staff account on VEYRA.\n\n"
                   "Choose your password with the button below, then sign in. The link expires in 3 hours; after that, use "
                   "“Forgot password” on the sign-in page.",
        inbox_body="You were added to the VEYRA team. Choose a password from the link we emailed you."))


@transaction.atomic
def invite(by: User, email: str, first_name: str, last_name: str, roles) -> User:
    """A staff account with no password: the person chooses their own from the emailed link, so nobody else knows it."""
    roles = _clean_roles(roles)
    email = email.strip().lower()
    if User.objects.filter(email__iexact=email).exists():
        raise ValidationError({"email": ["That email already has a VEYRA account. Staff need their own work email."]})
    user = User(email=email, first_name=first_name.strip(), last_name=last_name.strip(), account_type=AccountType.STAFF,
                staff_roles=roles)
    user.set_unusable_password()
    user.save()
    send_invitation(user, by)
    return user


@transaction.atomic
def set_roles(by: User, member: User, roles) -> User:
    member = User.objects.select_for_update().get(pk=member.pk)
    if member.pk == by.pk:
        raise PermissionDenied("You can’t change your own roles. Ask another Super Admin.")
    roles = _clean_roles(roles)
    _guard_last_super_admin(member, losing=StaffRole.SUPER_ADMIN not in roles and not member.is_superuser)
    member.staff_roles = roles
    member.save(update_fields=["staff_roles"])
    return member


@transaction.atomic
def suspend(by: User, member: User, reason: str) -> User:
    member = User.objects.select_for_update().get(pk=member.pk)
    if member.pk == by.pk:
        raise PermissionDenied("You can’t suspend your own account.")
    _guard_last_super_admin(member, losing=True)
    member.is_active = False  # ends every session at once: Django re-checks this on each request
    member.suspended_at = timezone.now()
    member.suspension_reason = reason.strip()
    member.save(update_fields=["is_active", "suspended_at", "suspension_reason"])
    return member


@transaction.atomic
def reactivate(member: User) -> User:
    member = User.objects.select_for_update().get(pk=member.pk)
    member.is_active, member.suspended_at, member.suspension_reason = True, None, ""
    member.save(update_fields=["is_active", "suspended_at", "suspension_reason"])
    return member


@transaction.atomic
def restrict_customer(member: User, reason: str) -> User:
    member = User.objects.select_for_update().get(pk=member.pk)
    if member.account_type != AccountType.CUSTOMER:
        raise ValidationError({"detail": "Only customer accounts can be restricted here. Sellers are suspended from Seller management."})
    if not member.is_active:
        raise ValidationError({"detail": "This account is already restricted."})
    member.is_active, member.suspended_at, member.suspension_reason = False, timezone.now(), reason.strip()
    member.save(update_fields=["is_active", "suspended_at", "suspension_reason"])
    notify("account.restricted", user=member, title="Your VEYRA account is restricted", link="/info/contact", action="Contact us",
           body=f"We’ve restricted your account, so you can’t sign in for now.\n\nReason: {member.suspension_reason}\n\n"
                "If you think this is a mistake, contact us and we’ll look at it again. Orders already paid for are not affected.")
    return member


@transaction.atomic
def restore_customer(member: User) -> User:
    member = User.objects.select_for_update().get(pk=member.pk)
    if member.account_type != AccountType.CUSTOMER:
        raise ValidationError({"detail": "Only customer accounts are managed here."})
    member.is_active, member.suspended_at, member.suspension_reason = True, None, ""
    member.save(update_fields=["is_active", "suspended_at", "suspension_reason"])
    notify("account.restored", user=member, title="Your VEYRA account is open again", link="/login", action="Sign in",
           body="The restriction on your account has been lifted. You can sign in again.")
    return member
