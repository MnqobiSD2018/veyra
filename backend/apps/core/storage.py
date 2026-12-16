"""Where files live. Public media (processed product photos) is served to everyone; private files (original uploads,
seller verification documents) are never served directly, only through views that check who is asking."""

from django.conf import settings
from django.core.files.storage import FileSystemStorage

_private = None


def private_storage():
    global _private
    if _private is None:
        _private = FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)
    return _private


# What a file's first bytes say it is. The browser's content type and the file name are never trusted.
SIGNATURES = {
    "pdf": [b"%PDF-"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"],  # followed by WEBP at offset 8, checked below
}
CONTENT_TYPES = {"pdf": "application/pdf", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def sniff(upload) -> str | None:
    """The real type of an uploaded file ("pdf", "jpeg", "png" or "webp"), or None."""
    pos = upload.tell() if hasattr(upload, "tell") else 0
    upload.seek(0)
    head = upload.read(16)
    upload.seek(pos)
    for kind, marks in SIGNATURES.items():
        if any(head.startswith(m) for m in marks):
            if kind == "webp" and head[8:12] != b"WEBP":
                continue
            return kind
    return None
