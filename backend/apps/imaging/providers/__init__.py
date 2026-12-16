"""Image processing providers. VEYRA asks a provider to turn an original into its standard 3:4 shop images; which
provider is used is a setting (IMAGE_PROVIDER), so another can be added without touching the rest of the marketplace."""

from django.conf import settings

from .base import Output, Provider, ProviderUnavailable, rule_for  # noqa: F401
from .local import LocalProvider
from .photoroom import PhotoroomProvider

REGISTRY: dict[str, Provider] = {p.name: p for p in (LocalProvider(), PhotoroomProvider())}


def current() -> Provider:
    provider = REGISTRY.get(settings.IMAGE_PROVIDER)
    if provider is None:
        raise ProviderUnavailable(f"Unknown image provider “{settings.IMAGE_PROVIDER}”.")
    if not provider.available():
        raise ProviderUnavailable(provider.unavailable_reason)
    return provider
