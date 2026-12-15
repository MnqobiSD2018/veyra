"""Permission classes for every app's views. Ask for a capability (see roles.py), never a role name."""

from rest_framework.permissions import BasePermission

from .roles import AccountType


class IsCustomer(BasePermission):
    message = "This is only available to customer accounts."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.account_type == AccountType.CUSTOMER)


class IsSeller(BasePermission):
    message = "This is only available to seller accounts."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.account_type == AccountType.SELLER)


class IsStaff(BasePermission):
    message = "This is only available to VEYRA staff."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.account_type == AccountType.STAFF and u.capabilities)


def HasCapability(*capabilities: str):  # noqa: N802 - reads like a class at the call site
    """`permission_classes = [HasCapability(Capability.PAYOUTS_MANAGE)]`: the user needs every listed capability."""

    class _HasCapability(BasePermission):
        message = "Your role does not allow this action."

        def has_permission(self, request, view):
            u = request.user
            return bool(u and u.is_authenticated and all(u.has_capability(c) for c in capabilities))

    _HasCapability.__name__ = f"HasCapability({', '.join(capabilities)})"
    return _HasCapability
