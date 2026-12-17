"""Account emails. Links that carry a secret (confirm email, reset password) are sent straight after the commit and
never stored: the inbox keeps only a summary (see notifications.services.send_now). Everything else goes through
the notifications app like any other message."""

from django.conf import settings

from apps.notifications.services import notify, send_now

from .tokens import email_verification_token, encode_uid, password_reset_token


def send_verification_email(user):
    link = f"{settings.FRONTEND_URL}/verify-email?uid={encode_uid(user)}&token={email_verification_token.make_token(user)}"
    send_now("account.verify_email", user, title="Confirm your email for VEYRA", link=link, action="Confirm email",
             email_body="Please confirm your email address with the button below.\n\n"
                        "The link expires in 3 hours. If you didn't create a VEYRA account, you can ignore this email.",
             inbox_body="We sent you a link to confirm your email address. It expires in 3 hours.")


def send_password_reset_email(user):
    link = f"{settings.FRONTEND_URL}/reset-password?uid={encode_uid(user)}&token={password_reset_token.make_token(user)}"
    send_now("account.password_reset", user, title="Reset your VEYRA password", link=link, action="Choose a new password",
             email_body="Someone asked to reset the password for this account. To choose a new one, use the button below.\n\n"
                        "The link expires in 3 hours and works once. If this wasn't you, ignore this email; your password has not changed.",
             inbox_body="Someone asked to reset your password. If it wasn't you, you can ignore it; your password has not changed.")


def send_welcome(user):
    notify("account.welcome", user=user, title="Welcome to VEYRA", link="/shop", action="Start shopping",
           body="Your account is ready. Save pieces to your wishlist, keep your addresses for a faster checkout and follow "
                "every order in one place.")
