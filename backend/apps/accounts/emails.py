"""Account emails. Sent after the database transaction commits, so a rollback never sends a stray email.

In development they are printed to the backend console; production uses SMTP (see .env.example).
Branded HTML templates arrive with the notifications app in Step 12.
"""

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .tokens import email_verification_token, encode_uid, password_reset_token


def _send(to: str, subject: str, body: str):
    transaction.on_commit(lambda: send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to], fail_silently=False))


def send_verification_email(user):
    link = f"{settings.FRONTEND_URL}/verify-email?uid={encode_uid(user)}&token={email_verification_token.make_token(user)}"
    _send(
        user.email,
        "Confirm your email for VEYRA",
        f"Hello {user.first_name or 'there'},\n\n"
        f"Please confirm your email address by opening this link:\n{link}\n\n"
        "The link expires in 3 hours. If you didn't create a VEYRA account, you can ignore this email.\n\nVEYRA",
    )


def send_password_reset_email(user):
    link = f"{settings.FRONTEND_URL}/reset-password?uid={encode_uid(user)}&token={password_reset_token.make_token(user)}"
    _send(
        user.email,
        "Reset your VEYRA password",
        f"Hello {user.first_name or 'there'},\n\n"
        f"Someone asked to reset the password for this account. To choose a new one, open:\n{link}\n\n"
        "The link expires in 3 hours and works once. If this wasn't you, ignore this email; "
        "your password has not changed.\n\nVEYRA",
    )
