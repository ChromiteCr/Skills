"""Six SDR looks. Point transforms are shared by renders and LUT baking."""

from __future__ import annotations

from pathlib import Path
import sys

import cv2
import numpy as np

import color_core as core

VERSION = "0.22.0"


# Pairs are (hue°, peak added chroma). Bands are (center°, half-width°, turn°, gain).
# These are original creative choices, not simulations of commercial stocks.
PRESETS = {
    "teal_orange": dict(
        label="青橙",
        contrast=1.25,
        black_floor=0,
        exposure_ev=0,
        saturation=1.08,
        density=0.24,
        shadow=(225, 0.062),
        light=(62, 0.034),
        balance=0.64,
        bands=[(260, 65, -22, 1.1), (142, 55, 25, 0.83)],
        bloom=0.035,
        halation=0.03,
        grain=0.019,
        vignette=0.12,
        midtone=0.063,
        bloom_blue=1.0,
    ),
    "neon_night": dict(
        label="霓虹夜",
        contrast=1.09,
        black_floor=0.015,
        exposure_ev=-0.25,
        saturation=1.18,
        density=0.3,
        shadow=(238, 0.059),
        light=(345, 0.067),
        balance=0.58,
        bands=[(280, 55, -15, 1.16), (25, 50, -14, 1.15)],
        bloom=0.16,
        halation=0.32,
        grain=0.025,
        vignette=0.19,
        midtone=-0.059,
        bloom_blue=1.0,
    ),
    "golden_hour": dict(
        label="金色时刻",
        contrast=1.02,
        black_floor=0.025,
        exposure_ev=0,
        saturation=1.04,
        density=0.12,
        shadow=(49, 0.032),
        light=(82, 0.054),
        balance=0.53,
        bands=[(75, 55, -5, 1.13), (147, 56, -21, 0.87)],
        bloom=0.19,
        halation=0.055,
        grain=0.016,
        vignette=0.1,
        midtone=0.038,
        bloom_blue=0.6,
    ),
    "print_film_rich": dict(
        label="拷贝片浓郁",
        contrast=1.16,
        black_floor=0.035,
        exposure_ev=0,
        saturation=1.15,
        density=0.6,
        shadow=(195, 0.032),
        light=(78, 0.024),
        balance=0.61,
        bands=[(30, 46, -8, 1.15), (150, 45, 7, 0.84)],
        bloom=0.04,
        halation=0.08,
        grain=0.036,
        vignette=0.16,
        midtone=-0.067,
        bloom_blue=1.0,
    ),
    "pastel_storybook": dict(
        label="粉彩童话",
        contrast=0.82,
        black_floor=0.08,
        exposure_ev=0,
        saturation=0.83,
        density=-0.55,
        shadow=(172, 0.038),
        light=(55, 0.04),
        balance=0.57,
        bands=[(20, 58, -18, 1.06), (145, 60, 17, 0.81)],
        bloom=0.105,
        halation=0.025,
        grain=0.018,
        vignette=0.045,
        midtone=0.037,
        bloom_blue=1.0,
    ),
    "quiet_neutral": dict(
        label="素净",
        contrast=1.065,
        black_floor=0.008,
        exposure_ev=0,
        saturation=0.975,
        density=0.16,
        shadow=(232, 0.009),
        light=(69, 0.008),
        balance=0.55,
        bands=[],
        bloom=0.015,
        halation=0,
        grain=0.012,
        vignette=0.045,
        midtone=0,
        bloom_blue=1.0,
    ),
}


def rows(rgb, budget=196608):
    step = max(1, budget // rgb.shape[1])
    for y in range(0, len(rgb), step):
        yield slice(y, min(y + step, len(rgb)))


def lab(rgb):
    return core.linear_srgb_to_oklab(core.srgb_to_linear(rgb))


def _smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def skin_weight(lch, center):
    """A feathered colour key, not an assertion that any pixel is human skin."""
    lightness, c, h = np.moveaxis(lch, -1, 0)
    distance = np.abs((h - center + 180) % 360 - 180)
    return (
        (1 - _smooth(distance, 18, 39))
        * _smooth(lightness, 0.20, 0.35)
        * (1 - _smooth(lightness, 0.88, 0.97))
        * _smooth(c, 0.015, 0.04)
        * (1 - _smooth(c, 0.13, 0.175))
    )


def preview(rgb, edge):
    h, w = rgb.shape[:2]
    if max(h, w) <= edge:
        return rgb
    size = tuple(max(1, (d * edge + max(h, w) // 2) // max(h, w)) for d in (w, h))
    # An area mean must lie in the input range. OpenCV uses float32 weights
    # even on float64 images, so exact white can come back as 1.00000003.
    small = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA)
    return np.clip(small, 0, 1, out=small)


def skin_key(rgb):
    """Use only locally installed cascades. No face crops or boxes in reports."""
    fallback = {"hue_deg": 50.0, "method": "generic_color_key"}
    thumb = preview(rgb, 640)
    if min(thumb.shape[:2]) < 32:
        return fallback
    folder = getattr(getattr(cv2, "data", None), "haarcascades", None)
    base = Path(folder) if folder else Path(sys.prefix) / "share/opencv4/haarcascades"
    model = base / "haarcascade_frontalface_default.xml"
    if not model.is_file():
        return fallback
    try:
        detector = cv2.CascadeClassifier(str(model))
        if detector.empty():
            return fallback
        gray = cv2.cvtColor(np.rint(thumb * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY)
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
    except cv2.error:
        return fallback
    hues = []
    for x, y, w, h in faces:
        patch = thumb[y + h // 4 : y + 4 * h // 5, x + w // 5 : x + 4 * w // 5]
        lch = core.oklab_to_oklch(lab(patch))
        plausible = skin_weight(lch, 50) > 0.65
        if plausible.mean() >= 0.28:
            hues.append(float(np.median(lch[..., 2][plausible])))
    if not hues:
        return fallback
    return {
        "hue_deg": round(float(np.clip(np.median(hues), 38, 61)), 2),
        "method": "frontal_face_sampled_color_key",
    }


def inspect_scene(rgb, key):
    hist = np.zeros(1001, np.int64)
    skin = lights = highlights = black = warm = colors = 0
    for sl in rows(rgb):
        pixels = rgb[sl]
        lch = core.oklab_to_oklch(lab(pixels))
        lightness, c, h = np.moveaxis(lch, -1, 0)
        peak = pixels.max(axis=-1)
        hist += np.bincount(np.rint(lightness * 1000).astype(int).ravel(), minlength=len(hist))
        skin += int((skin_weight(lch, key["hue_deg"]) >= 0.999).sum())
        highlights += int((peak >= 254 / 255).sum())
        black += int((lightness < 0.05).sum())
        lights += int(((peak > 0.75) & (c > 0.07)).sum())
        colors += int((c > 0.03).sum())
        warm += int(((c > 0.03) & ((h < 100) | (h > 350))).sum())
    total = int(hist.sum())
    lo, median, hi = np.searchsorted(hist.cumsum(), total * np.array([0.01, 0.5, 0.99])) / 1000
    brightness = "low" if median < 0.46 else "high" if median > 0.72 else "mid"
    warnings = []
    if min(rgb.shape[:2]) < 1000:
        warnings.append("short_edge_below_1000")
    if highlights / total > 0.01:
        warnings.append("source_highlights_clipped")
    if black / total > 0.1 or hi < 0.3:
        warnings.append("very_dark_source_check_lost_detail")
    thumb = preview(rgb, 640)
    sharpness = float(cv2.Laplacian(thumb.mean(axis=2) * 255, cv2.CV_64F).var())
    if sharpness < 12:
        warnings.append("low_edge_detail_check_focus_or_smooth_scene")
    scene = dict(
        brightness=brightness,
        oklab_l_p01_p50_p99=[lo, median, hi],
        dynamic_range_l_p99_minus_p01=hi - lo,
        highlight_fraction=highlights / total,
        black_fraction=black / total,
        colored_light_fraction=lights / total,
        skin_key=key,
        skin_candidate_fraction=skin / total,
        warm_share_of_chromatic=warm / colors if colors else None,
        laplacian_variance_preview=sharpness,
    )
    suggestions = []
    if brightness == "low" and lights / total >= 0.0005:
        suggestions.append(("neon_night", "低调画面里有明亮彩色光源，可试青蓝暗部和品红光晕。"))
    if key["method"] != "generic_color_key":
        suggestions.append(("teal_orange", "检测到可能的正脸暖色区域，适合先看冷暗部与暖主体的分离。"))
    if colors and warm / colors > 0.90:
        suggestions.append(("print_film_rich", "暖色已占九成以上，先增加红棕密度，减少额外黄染。"))
    elif brightness == "high":
        suggestions.append(("pastel_storybook", "中间调偏亮，可试低反差的薄荷暗部和柔和高光。"))
    else:
        suggestions.append(("teal_orange", "试试偏青的阴影与暖色高光，检查中性色是否过冷。"))
    if brightness != "low" and (not colors or warm / colors <= 0.90):
        suggestions.append(("golden_hour", "试暖色高光和柔光，检查中性物体是否偏黄。"))
    suggestions.extend(
        [
            ("print_film_rich", "增加彩色区域的密度，观察深红与暗部细节。"),
            ("quiet_neutral", "轻调反差，保留原来的颜色关系。"),
        ]
    )
    unique = {}
    for look, reason in suggestions:
        unique.setdefault(look, reason)
    picks = [{"look": name, "reason": reason} for name, reason in list(unique.items())[:3]]
    return scene, picks, warnings


def point(rgb, recipe, amount, key):
    """Pure encoded-sRGB to encoded-sRGB transform, with frozen skin key."""
    if not amount:
        return rgb.copy(), 0
    source = core.oklab_to_oklch(lab(rgb))
    lch = source.copy()
    lightness = lch[..., 0]
    lightness *= 2 ** (recipe["exposure_ev"] / 3)
    curve = core.lightness_curve(lightness, contrast=recipe["contrast"])
    floor = recipe["black_floor"]
    # Blend into a linear toe as L approaches zero so a 33-cube can sample it.
    toe = np.cbrt(floor**3 + (1 - floor**3) * lightness**3)
    body = floor + (1 - floor) * curve
    lightness[:] = toe + _smooth(lightness, 0.04, 0.27) * (body - toe)
    lightness += recipe["midtone"] * (4 * lightness * (1 - lightness)) ** 2
    lch[..., 1] *= recipe["saturation"]
    for center, width, turn, gain in recipe["bands"]:
        lch = core.hue_band_adjust_oklch(
            lch, center=center, width=width, hue_shift=turn, chroma_scale=gain, strength=1
        )
    lch = core.subtractive_density_oklch(lch, density=recipe["density"], strength=1)
    sh, sc = recipe["shadow"]
    hh, hc = recipe["light"]
    base = core.oklch_to_oklab(lch)
    toned = core.split_tone_oklab(
        base,
        shadow_hue=sh,
        shadow_chroma=sc,
        highlight_hue=hh,
        highlight_chroma=hc,
        balance=recipe["balance"],
        strength=1,
    )
    # Protect warm saturated subjects from a cyan cast. Fade the tint at
    # black to avoid discontinuities at the corner of the LUT.
    weight = skin_weight(source, key["hue_deg"])
    toned = base + (toned - base) * ((1 - 0.75 * weight) * _smooth(source[..., 0], 0, 0.22))[..., None]
    toned = core.highlight_rolloff_oklab(toned, start=0.76, strength=0.9)
    protected, _ = core.protect_skin_oklch(source, core.oklab_to_oklch(toned), weight > 0)
    # Reserve margin for gamut mapping, spatial texture and final quantization.
    protected[..., 1:] += 0.32 * (source[..., 1:] - protected[..., 1:])
    toned += (core.oklch_to_oklab(protected) - toned) * weight[..., None]
    original = core.oklch_to_oklab(source)
    linear = core.oklab_to_linear_srgb(original + amount * (toned - original))
    # Matrix roundoff can put neutral white just outside the cube.
    # Keep the original white anchor except where intentional EV was applied.
    if recipe["exposure_ev"] == 0:
        linear[(rgb == 1).all(axis=-1)] = 1
    mapped, stats = core.gamut_map_linear_srgb(linear)
    # Reserve headroom in bright saturated channels before adding light or
    # compressing to JPEG. Fade this shoulder out toward genuine neutral white.
    peak = mapped.max(axis=-1)
    shoulder = _smooth(peak, 0.74, 1) * (1 - _smooth(rgb.min(axis=-1), 0.90, 1))
    mapped *= (1 - amount * 0.052 * shoulder)[..., None]
    return core.linear_to_srgb(mapped), stats["pixels_mapped"]


def grade(rgb, recipe, strength, key, seed):
    """Process the point operation in strips, then spatial effects with overlap."""
    amount = strength / 100
    if not amount:
        return rgb.copy(), 0
    height, width = rgb.shape[:2]
    linear = np.empty_like(rgb)
    mapped = 0
    for sl in rows(rgb):
        encoded, count = point(rgb[sl], recipe, amount, key)
        mapped += count
        linear[sl] = core.srgb_to_linear(encoded)
    short = min(height, width)
    pad = int(np.ceil(0.012 * short * 3))
    output = np.empty_like(rgb)
    x2 = np.linspace(-1, 1, width) ** 2 if width > 1 else np.zeros(1)
    for sl in rows(rgb, 400000):
        top, bottom = max(0, sl.start - pad), min(height, sl.stop + pad)
        block = linear[top:bottom]
        crop = slice(sl.start - top, sl.stop - top)
        scale = short / min(block.shape[:2])
        bloom, _ = core.bloom_linear_srgb(
            block, threshold=0.5, sigma_fraction=0.012 * scale, truncate=3, strength=amount * recipe["bloom"]
        )
        halo, _ = core.halation_linear_srgb(
            block,
            threshold=0.42,
            sigma_fraction=0.006 * scale,
            truncate=3,
            strength=amount * recipe["halation"],
            tint_linear_rgb=(1, 0.10, 0.18),
        )
        grain, _ = core.grain_linear_srgb(
            block,
            amount=recipe["grain"],
            sigma_fraction=0.00023 * scale,
            truncate=3,
            strength=amount,
            seed=seed,
            sample_offset=top * width,
        )
        # Added light consumes the available headroom. A soft shoulder keeps
        # texture near white without hard clipping overshoots.
        base = block[crop]
        light = bloom[crop] - base + (halo[crop] - base)
        blue = recipe["bloom_blue"]
        light *= (1, (1 + blue) / 2, blue)
        result = base + (grain[crop] - base) * (1 - base) + light * (1 - base)
        y = np.arange(sl.start, sl.stop) * 2 / (height - 1) - 1 if height > 1 else np.zeros(1)
        r2 = (x2[None, :] + y[:, None] ** 2) * 0.5
        result *= (1 - amount * recipe["vignette"] * r2**2)[..., None]
        output[sl] = core.linear_to_srgb(result)
    return output, mapped
