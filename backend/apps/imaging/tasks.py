from django.conf import settings

from apps.core.tasks import task

from . import services


def _failed(photo_id: int, error: str = "") -> None:
    services.processing_failed(photo_id, error)


@task("imaging.process", on_failure=_failed)
def process(photo_id: int) -> None:
    if not settings.IMAGE_PROCESSING_ENABLED:
        raise RuntimeError("Image processing is switched off (IMAGE_PROCESSING_ENABLED).")
    services.process(photo_id)
