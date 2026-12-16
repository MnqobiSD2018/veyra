"""
Quality checks on an uploaded photograph, with Pillow. Hard problems (not an image, too small, absurd shape) refuse
the photo with a clear reason. Softer ones (blur, lighting, heavy compression, a likely duplicate) don't block it but
are flagged for the person who reviews it. Watermarks and unsuitable content can't be detected reliably this way, so
every seller photo is looked at by a person before it goes on sale.
"""

import hashlib
from dataclasses import dataclass, field

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

# Refuse "decompression bombs": tiny files that expand to enormous images.
Image.MAX_IMAGE_PIXELS = 60_000_000

FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
MAX_BYTES = 20 * 1024 * 1024
MIN_SHORT_SIDE = 800
RECOMMENDED_SHORT_SIDE = 1200
MAX_RATIO = 3.0
BLUR_THRESHOLD = 300.0  # variance of the Laplacian over the busiest part of the frame; lower means soft focus
DARK_MEAN = 55
FLAT_STDDEV = 18
LOW_JPEG_QUALITY = 60
DUPLICATE_DISTANCE = 6  # differing bits out of 64 in the perceptual fingerprint


@dataclass
class Inspection:
    ok: bool
    checks: list[dict] = field(default_factory=list)
    reason: str = ""  # a RejectionReason when not ok
    format: str = ""
    extension: str = ""
    width: int = 0
    height: int = 0
    sha256: str = ""
    dhash: str = ""
    metrics: dict = field(default_factory=dict)

    def add(self, key: str, level: str, message: str):
        self.checks.append({"key": key, "level": level, "message": message})

    def refuse(self, reason: str, key: str, message: str):
        self.ok, self.reason = False, reason
        self.add(key, "error", message)
        return self


def open_upright(f) -> Image.Image:
    f.seek(0)
    im = Image.open(f)
    im.load()
    return ImageOps.exif_transpose(im)


def dhash(im: Image.Image) -> str:
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return f"{bits:016x}"


def distance(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def sharpness(im: Image.Image) -> float:
    """How in focus the most detailed part of the photo is. Product shots often have a lot of plain background, so
    the photo is split into a grid and the busiest cells are measured, not the whole frame."""
    g = im.convert("L")
    g.thumbnail((720, 720))
    lap = g.filter(ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128))
    w, h = lap.size
    cells = []
    for i in range(4):
        for j in range(4):
            box = (w * i // 4, h * j // 4, w * (i + 1) // 4, h * (j + 1) // 4)
            cells.append(ImageStat.Stat(lap.crop(box)).var[0])
    cells.sort(reverse=True)
    return sum(cells[:4]) / 4


def jpeg_quality(im: Image.Image) -> int | None:
    """Estimate the JPEG quality setting from the file's quantisation table (libjpeg's scaling, reversed)."""
    tables = getattr(im, "quantization", None)
    if not tables or 0 not in tables:
        return None
    avg = sum(tables[0]) / len(tables[0])
    scale = avg / 57.625 * 100  # 57.625 is the average of the standard luminance table at quality 50
    q = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return max(1, min(100, round(q)))


def inspect(f, size: int) -> Inspection:
    r = Inspection(ok=True)
    if size > MAX_BYTES:
        return r.refuse("too_large", "size", "This file is over 20 MB. Export it at a smaller size, around 3 MB is plenty.")
    f.seek(0)
    digest = hashlib.sha256()
    for chunk in iter(lambda: f.read(1024 * 1024), b""):
        digest.update(chunk)
    r.sha256 = digest.hexdigest()
    try:
        f.seek(0)
        probe = Image.open(f)
        r.format = probe.format or ""
        if r.format not in FORMATS:
            return r.refuse("unsupported_type", "type", "Upload a JPEG, PNG or WebP photograph. HEIC photos from iPhones "
                            "can be exported as JPEG (Settings › Camera › Formats › Most Compatible).")
        probe.verify()  # catches truncated and damaged files
        f.seek(0)
        raw = Image.open(f)
        q = jpeg_quality(raw) if r.format == "JPEG" else None  # read before rotating: the copy loses the tables
        im = open_upright(f)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return r.refuse("unreadable", "type", "This file couldn’t be opened as a photograph. It may be damaged; try exporting it again.")
    r.extension = FORMATS[r.format]
    r.width, r.height = im.size
    short, long = min(im.size), max(im.size)

    if short < MIN_SHORT_SIDE:
        return r.refuse("low_resolution", "resolution", f"This photo is {r.width} × {r.height} pixels. VEYRA needs at least "
                        f"{MIN_SHORT_SIDE} pixels on the short side so products look sharp. Use the original from the camera.")
    if long / short > MAX_RATIO:
        return r.refuse("bad_shape", "shape", "This photo is too long and narrow to show the product well. Crop it closer to the product.")

    if short < RECOMMENDED_SHORT_SIDE:
        r.add("resolution", "warning", f"{r.width} × {r.height} pixels is lower than the {RECOMMENDED_SHORT_SIDE} we recommend. It may look soft on large screens.")
    else:
        r.add("resolution", "ok", f"{r.width} × {r.height} pixels.")
    ratio = r.width / r.height
    if abs(ratio - 0.75) > 0.02:
        r.add("shape", "info", "Not 3:4, so VEYRA will crop or pad it to 3:4 without changing the product.")

    focus = sharpness(im)
    if focus < BLUR_THRESHOLD:
        r.add("blur", "warning", "Looks blurry or out of focus.")
    else:
        r.add("blur", "ok", "In focus.")

    stat = ImageStat.Stat(im.convert("L"))
    mean, stddev = stat.mean[0], stat.stddev[0]
    if mean < DARK_MEAN:
        r.add("lighting", "warning", "Looks too dark. Shoot in daylight or brighter light.")
    elif stddev < FLAT_STDDEV:
        r.add("lighting", "warning", "Looks washed out or flat, with little contrast.")
    else:
        r.add("lighting", "ok", "Lighting looks fine.")

    if q is not None and q < LOW_JPEG_QUALITY:
        r.add("compression", "warning", f"Heavily compressed (about quality {q}). Detail may look blocky. Upload the original file.")

    r.dhash = dhash(im)
    r.add("review", "info", "Watermarks, logos and suitability are checked by a person.")
    r.metrics = {"sharpness": round(focus, 1), "brightness": round(mean, 1), "contrast": round(stddev, 1), "jpeg_quality": q}
    return r
