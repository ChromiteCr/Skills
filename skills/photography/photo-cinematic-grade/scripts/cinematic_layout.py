"""Compose native-resolution film stills and labelled proof sheets."""

from hashlib import sha256
from pathlib import Path
import unicodedata

from PIL import Image, ImageDraw, ImageFont

from image_io import InputError


def _font(text, size, explicit=None):
    if not explicit and text.isascii():
        return ImageFont.load_default(size=size)
    from fontTools.ttLib import TTFont, TTLibError

    fonts = (
        [explicit]
        if explicit
        else [
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "C:/Windows/Fonts/msyh.ttc",
        ]
    )
    for path in fonts:
        if not Path(path).is_file():
            continue
        try:
            with TTFont(path, fontNumber=0, lazy=True) as face:
                cmap = face.getBestCmap() or {}
                if not all(ord(c) in cmap for c in text if not c.isspace()):
                    continue
            return ImageFont.truetype(str(path), size)
        except (TTLibError, ValueError, OSError):
            continue
    raise InputError("no font covers this text; supply a suitable local --font")


def _caption(draw, text, center, width, size, ink, path):
    # Track CJK titles, keep shaping and pair kerning intact for Latin lines.
    tracked = all(unicodedata.east_asian_width(c) in ("F", "W") for c in text)
    units = list(text) if tracked else [text]
    while size >= 10:
        font = _font(text, size, path)
        boxes = [draw.textbbox((0, 0), u, font=font) for u in units]
        gap = round(0.17 * size)
        span = sum(r - left for left, _, r, _ in boxes) + gap * (len(boxes) - 1)
        if span <= width:
            x = round(center[0] - span / 2)
            top = min(b[1] for b in boxes)
            bottom = max(b[3] for b in boxes)
            y = round(center[1] - (top + bottom) / 2)
            if bottom - top <= size * 1.35:
                for unit, (left, _, r, _) in zip(units, boxes):
                    draw.text((x - left, y), unit, font=font, fill=ink)
                    x += r - left + gap
                return {"font": " ".join(font.getname()), "size_px": size}
        size -= 1
    raise InputError("text does not fit at a readable size; shorten it or use a larger image")


def card(image, position, title, subtitle, font):
    if not 0 <= position <= 1:
        raise InputError("crop-position must be in 0..1")
    for text, limit in ((title, 24), (subtitle, 60)):
        if text and (not text.strip() or len(text) > limit or not text.isprintable()):
            raise InputError("use one printable line, max 24 title / 60 subtitle characters")
    w, h = image.size
    cw = min(w, round(h * 2.39))
    ch = min(h, max(1, round(w / 2.39)))
    if cw < 12 or ch < 5:
        raise InputError("source too small for a 2.39:1 still")
    x, y = round((w - cw) * position), round((h - ch) * position)
    matte = max(1, round(cw * 0.058))
    footer = max(60, round(cw * 0.123)) if title or subtitle else matte
    canvas = Image.new("RGB", (cw, matte + ch + footer), "#101113")
    canvas.paste(image.crop((x, y, x + cw, y + ch)), (0, matte))
    info = {
        "source_box_xywh": [x, y, cw, ch],
        "picture_box_xywh": [0, matte, cw, ch],
        "position": position,
        "ratio": "2.39:1 picture inside dark matte",
    }
    draw = ImageDraw.Draw(canvas)
    for name, text, dy, size, ink in (
        ("title", title, 0.36, 0.036, "#F7F4EB"),
        ("subtitle", subtitle, 0.72, 0.017, "#B3B7BA"),
    ):
        if text:
            center = (cw / 2, matte + ch + footer * (dy if title and subtitle else 0.5))
            info[name] = _caption(draw, text, center, cw * 0.87, max(11, round(cw * size)), ink, font)
    return canvas, info


def panel(name, img, x, y):
    return {"look": name, "box_xywh": [x, y, *img.size], "pixel_sha256": sha256(img.tobytes()).hexdigest()}


def sheet(images):
    w, h = next(iter(images.values())).size
    cols = 2 if len(images) == 4 else 3
    gap = max(8, round(max(w, h) * 0.025))
    label = max(12, round(max(w, h) * 0.023))
    # Extra label room on narrow portrait proofs never scales the photograph.
    cell = max(w, label * 12)
    row = h + 3 * label + gap
    canvas = Image.new(
        "RGB", ((cell + gap) * cols + gap, row * ((len(images) + cols - 1) // cols) + gap), "#111214"
    )
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=label)
    panels = []
    for i, (name, img) in enumerate(images.items()):
        left, y = gap + (i % cols) * (cell + gap), gap + (i // cols) * row
        x = left + (cell - w) // 2
        canvas.paste(img, (x, y))
        panels.append(panel(name, img, x, y))
        draw.text((left, y + h + label * 0.65), f"{i:02d}", fill="#CDAC75", font=font)
        draw.text(
            (left + label * 2, y + h + label * 0.65),
            name.replace("_", " ").upper(),
            fill="#F6F4EF",
            font=font,
        )
    return canvas, panels
