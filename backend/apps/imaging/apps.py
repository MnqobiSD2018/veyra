from django.apps import AppConfig


class ImagingConfig(AppConfig):
    name = "apps.imaging"
    label = "imaging"
    verbose_name = "Product photos"

    def ready(self):
        from . import tasks  # noqa: F401 - registers the background tasks
