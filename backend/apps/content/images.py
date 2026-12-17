"""Photographs for site content (hero, banners, tiles, pages). Checked by their bytes, turned upright, stripped of
camera and location data and saved as WebP at fixed widths, without cropping: the site frames them with CSS."""

import io
import secrets

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from apps.core.storage import sniff

from .models import ContentImage

WIDTHS = [640, 1080, 1440, 1920]  # frontend/src/utils/image.ts reads the same list
MAX_BYTES = 15 * 1024 * 1024
MIN_WIDTH = 1200
Image.MAX_IMAGE_PIXELS = 60_000_000


def save(upload, user, alt: str = "") -> ContentImage:
    if upload.size > MAX_BYTES:
        raise ValidationError({"image": ["Use a photo under 15 MB."]})
    if sniff(upload) not in {"jpeg", "png", "webp"}:
        raise ValidationError({"image": ["Use a JPEG, PNG or WebP photo."]})
    try:
        upload.seek(0)
        img = Image.open(upload)
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError({"image": ["That file can’t be opened as a photo."]})
    img = ImageOps.exif_transpose(img)
    if img.mode not in {"RGB", "RGBA"}:
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    if img.width < MIN_WIDTH:
        raise ValidationError({"image": [f"Use a photo at least {MIN_WIDTH} pixels wide; this one is {img.width}."]})
    key = f"/media/content/{secrets.token_hex(8)}"
    for w in WIDTHS:
        size = (min(w, img.width), round(img.height * min(w, img.width) / img.width))
        out = io.BytesIO()
        img.resize(size, Image.Resampling.LANCZOS).save(out, "WEBP", quality=82, method=5)  # no exif: metadata is dropped
        default_storage.save(f"{key.removeprefix('/media/')}-{w}.webp", ContentFile(out.getvalue()))
    return ContentImage.objects.create(key=key, alt=alt[:200], width=img.width, height=img.height, uploaded_by=user)
