"""
The local provider: Pillow only. It crops or pads to 3:4, resizes and writes optimised WebP. It never changes the
product itself: no colour, retouching or generated content. Without background removal it keeps the seller's own
background; padding uses the colour already at the photo's edges so the frame looks continuous.
"""

import io
import time

from PIL import Image, ImageOps, ImageStat

from .base import RATIO, WIDTHS, Output, Provider, Rule

MAX_WIDTH = WIDTHS[-1]
#: If a cover crop would cut away more than this share of the photo's width or height, pad instead.
MAX_CROP_LOSS = 0.30


def edge_colour(im: Image.Image) -> tuple[int, int, int]:
    """The typical colour around the photo's edges (median of a thin border), for padding that blends in."""
    small = im.copy()
    small.thumbnail((400, 400))
    w, h = small.size
    b = max(2, min(w, h) // 50)
    pixels = []
    for box in ((0, 0, w, b), (0, h - b, w, h), (0, 0, b, h), (w - b, 0, w, h)):
        pixels.extend(small.crop(box).getdata())
    strip = Image.new("RGB", (len(pixels), 1))
    strip.putdata(pixels)
    return tuple(int(v) for v in ImageStat.Stat(strip).median)


def flatten(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    return im.convert("RGB")


class LocalProvider(Provider):
    name = "local"
    label = "VEYRA (Pillow)"

    def process(self, im: Image.Image, rule: Rule) -> Output:
        started = time.perf_counter()
        im = flatten(ImageOps.exif_transpose(im))
        w, h = im.size
        target = RATIO[0] / RATIO[1]
        fit, note = rule.fit, ""
        if fit == "cover":
            loss = 1 - min(w, h * target) / w if w / h > target else 1 - min(h, w / target) / h
            if loss > MAX_CROP_LOSS:
                fit, note = "contain", "Padded instead of cropped, so the product isn’t cut off."
        meta = {"rule": rule.label, "source": [w, h]}

        if fit == "cover":
            if w / h > target:  # too wide: trim the sides
                cw, ch = round(h * target), h
                box = ((w - cw) // 2, 0, (w - cw) // 2 + cw, h)
            else:  # too tall: trim top and bottom around the anchor
                cw, ch = w, round(w / target)
                top = min(max(0, round((h - ch) * rule.anchor_y)), h - ch)
                box = (0, top, w, top + ch)
            framed = im.crop(box)
            meta["crop"] = list(box)
        else:
            colour = edge_colour(im)
            pad = max(rule.padding, 0.0)
            inner_w, inner_h = 1 - 2 * pad, 1 - 2 * pad
            canvas_w = max(w / inner_w, (h / inner_h) * target)
            canvas_h = canvas_w / target
            canvas = Image.new("RGB", (round(canvas_w), round(canvas_h)), colour)
            canvas.paste(im, ((canvas.width - w) // 2, (canvas.height - h) // 2))
            framed = canvas
            meta["padding"] = pad
            meta["background"] = "#%02x%02x%02x" % colour
        if note:
            meta["note"] = note
        meta["fit"] = fit

        files = {}
        for width in WIDTHS:
            out_w = min(width, framed.width)
            out_h = round(out_w / target)
            resized = framed.resize((out_w, out_h), Image.Resampling.LANCZOS) if (out_w, out_h) != framed.size else framed
            buf = io.BytesIO()
            resized.save(buf, "WEBP", quality=82, method=6)  # no EXIF: camera and location data are dropped
            files[width] = buf.getvalue()
        meta["output"] = [min(MAX_WIDTH, framed.width), round(min(MAX_WIDTH, framed.width) / target)]
        meta["ms"] = round((time.perf_counter() - started) * 1000)
        return Output(files=files, metadata=meta)
