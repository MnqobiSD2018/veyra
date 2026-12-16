"""Encryption for sensitive payout details (account and mobile money numbers).

The key comes from `PAYOUT_DETAILS_KEY` (a Fernet key). Development and tests fall back to a key derived from the
Django secret key; production refuses to start without its own key (see settings/prod.py).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet() -> Fernet:
    key = getattr(settings, "PAYOUT_DETAILS_KEY", "") or base64.urlsafe_b64encode(
        hashlib.sha256(f"payout-details:{settings.SECRET_KEY}".encode()).digest()).decode()
    return Fernet(key.encode())


def seal(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode() if value else ""


def unseal(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""


def mask(value: str) -> str:
    """Only the last four characters are ever shown outside finance."""
    value = value.replace(" ", "")
    return f"•••• {value[-4:]}" if len(value) > 4 else "••••"
