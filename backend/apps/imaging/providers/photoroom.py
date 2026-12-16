"""
Photoroom (background removal and replacement). Registered so it can be chosen with IMAGE_PROVIDER=photoroom, but it
is not built yet: it will be written against Photoroom's current API documentation and tested with a real key before
it is switched on, as with Paynow. Until then VEYRA uses the local provider and nothing pretends otherwise.
"""

from django.conf import settings

from .base import Provider, ProviderUnavailable


class PhotoroomProvider(Provider):
    name = "photoroom"
    label = "Photoroom"

    @property
    def unavailable_reason(self) -> str:
        if not settings.PHOTOROOM_API_KEY:
            return "Photoroom isn’t set up: PHOTOROOM_API_KEY is empty."
        return "Photoroom isn’t built yet. It will be added and tested once a key is available. Use IMAGE_PROVIDER=local."

    def available(self) -> bool:
        return False

    def process(self, im, rule):
        raise ProviderUnavailable(self.unavailable_reason)
