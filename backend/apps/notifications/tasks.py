from django.utils import timezone

from apps.core.tasks import task

from .models import EmailStatus, Notification


def _failed(notification_id: int, error: str = "") -> None:
    Notification.objects.filter(pk=notification_id).update(email_status=EmailStatus.FAILED, email_error=error[:500])


@task("notifications.email", on_failure=_failed)
def send_email(notification_id: int) -> None:
    from . import email

    n = Notification.objects.filter(pk=notification_id, email_status=EmailStatus.QUEUED).first()
    if n is None:
        return
    email.send(n)
    Notification.objects.filter(pk=n.pk).update(email_status=EmailStatus.SENT, emailed_at=timezone.now(), email_error="")
