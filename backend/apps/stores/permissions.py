from rest_framework.permissions import BasePermission

from .services import access_for


def HasStoreCapability(*capabilities: str):  # noqa: N802 - reads like a class at the call site
    """For a seller's store tools: the seller themself, or their staff whose role allows every listed capability."""

    class _HasStoreCapability(BasePermission):
        message = "Your role in this store doesn’t allow this."

        def has_permission(self, request, view):
            access = access_for(request.user)
            if access is None:
                self.message = "This is only for sellers and their store staff."
                return False
            request.store = access
            return all(access.can(c) for c in capabilities)

    _HasStoreCapability.__name__ = f"HasStoreCapability({', '.join(capabilities)})"
    return _HasStoreCapability
