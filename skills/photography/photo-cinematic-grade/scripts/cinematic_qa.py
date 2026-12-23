"""Measure actual rendered pixels and the point-only 3D LUT separately."""

import numpy as np

from banding_qa import quantization_banding_qa
from cinematic import lab, point, rows, skin_weight
import cinegrade_lut as lut
import color_core as core


def quantize(rgb, depth, seed=0, amplitude=0):
    from srgb16 import quantize_srgb16

    result = np.empty(rgb.shape, dtype=np.uint16 if depth == 16 else np.uint8)
    for sl in rows(rgb):
        if depth == 16:
            result[sl] = quantize_srgb16(rgb[sl])
        else:
            result[sl] = core.quantize_srgb8(rgb[sl], amplitude_lsb=amplitude, seed=seed + sl.start)
    return result


def output_qa(rgb, samples, key, mapped, banding=None):
    """Compare the decoded output or exact lossless samples to the same input."""
    white0 = white1 = black0 = black1 = selected = 0
    hue_drift = chroma0 = chroma1 = distance = 0.0
    total = rgb.shape[0] * rgb.shape[1]
    for sl in rows(rgb):
        src = rgb[sl]
        out = samples[sl] / np.iinfo(samples.dtype).max
        before, after = lab(src), lab(out)
        white0 += int((src.max(axis=-1) >= 254 / 255).sum())
        white1 += int((out.max(axis=-1) >= 254 / 255).sum())
        black0 += int((before[..., 0] < 0.05).sum())
        black1 += int((after[..., 0] < 0.05).sum())
        distance += float(np.linalg.norm(after - before, axis=-1).sum())
        lch = core.oklab_to_oklch(before)
        mask = skin_weight(lch, key["hue_deg"]) >= 0.999
        if mask.any():
            old, new = lch[mask], core.oklab_to_oklch(after[mask])
            selected += len(old)
            hue_drift += float(np.abs((new[:, 2] - old[:, 2] + 180) % 360 - 180).sum())
            chroma0 += float(old[:, 1].sum())
            chroma1 += float(new[:, 1].sum())
    warnings = [] if banding is None else banding["warnings"].copy()
    if selected and hue_drift / selected > 6:
        warnings.append("skin_candidate_mean_hue_drift_above_6_degrees")
    if selected and chroma1 / chroma0 > 1.15:
        warnings.append("skin_candidate_chroma_ratio_above_1_15")
    if (white1 - white0) * 200 > total:
        warnings.append("highlight_increase_above_0_5_percentage_points")
    if (black1 - black0) * 100 > total:
        warnings.append("dead_black_increase_above_1_percentage_point")
    if mapped * 10 > total:
        warnings.append("gamut_mapped_fraction_above_10_percent")
    return dict(
        pixels=total,
        highlight_fraction_before=white0 / total,
        highlight_fraction_after=white1 / total,
        black_fraction_before=black0 / total,
        black_fraction_after=black1 / total,
        gamut_mapped_fraction=mapped / total,
        mean_delta_e_ok=distance / total,
        banding=banding,
        warnings=warnings,
        skin=dict(
            pixels=selected,
            mean_hue_drift_deg=hue_drift / selected if selected else None,
            chroma_ratio=chroma1 / chroma0 if selected else None,
        ),
        visual_acceptance="not_evaluated",
    )


def banding_qa(rgb, before8, graded, after8):
    patch = min(32, *rgb.shape[:2])
    if patch < 2:
        return None
    qa = quantization_banding_qa(rgb, before8, graded, after8, patch_size=patch)
    qa["scope"] = "rgb8_quantization_before_any_jpeg_compression"
    return qa


def cube(recipe, amount, key):
    table, _ = point(lut.identity_table(), recipe, amount, key)
    return lut.encode_cube(table)


def cube_qa(readback, rgb, recipe, amount, key):
    table = lut.decode_cube(readback)
    flat = rgb.reshape(-1, 3)
    errors = np.empty(len(flat))
    for start in range(0, len(flat), lut.QA_BATCH):
        sample = flat[start : start + lut.QA_BATCH]
        direct, _ = point(sample, recipe, amount, key)
        via_cube = lut.tetrahedral(table, sample)
        errors[start : start + len(sample)] = np.linalg.norm(lab(direct) - lab(via_cube), axis=-1)
    return dict(
        **lut.summarize_errors(errors),
        interpolation="tetrahedral",
        scope="every_source_pixel_before_spatial_effects_and_quantization",
        readback="disk_bytes_verified_before_QA",
        input_output="encoded_sRGB",
        excluded=["ICC", "bloom", "halation", "grain", "vignette", "dither"],
    )
