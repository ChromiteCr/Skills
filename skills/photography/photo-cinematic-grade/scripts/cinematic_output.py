"""Run the floating-point commands on a single protected source snapshot."""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform

import cv2
import numpy as np
import PIL
from PIL import Image

import cinematic as film
import cinematic_layout as layout
import cinematic_qa as qa
from cinegrade_lut import _write_bytes
from float_image_io import load_float_image
from image_io import InputError
from photo_analysis import analyze_pixels
from srgb16 import encode_png16, PROFILE, PROFILE_SHA256
from style_distinction import style_distinction_qa


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _image_bytes(image, jpeg=False):
    profile = PROFILE.read_bytes()
    if _digest(profile) != PROFILE_SHA256:
        raise InputError("bundled sRGB output profile integrity check failed")
    stream = io.BytesIO()
    if jpeg:
        image.save(stream, "JPEG", quality=95, subsampling=0, icc_profile=profile)
    else:
        image.save(stream, "PNG", compress_level=6, icc_profile=profile)
    return stream.getvalue()


def _prepare(args):
    if not 0 <= args.strength <= 100:
        raise InputError("strength must be an integer within 0..100")
    if not 0 <= getattr(args, "seed", 0) < 2**63:
        raise InputError("seed must be a nonnegative 63-bit integer")
    if args.command == "sheet":
        if not 1 <= args.max_edge <= 2048:
            raise InputError("max-edge must be within 1..2048")
        if args.looks and (
            len(args.looks) not in (2, 3)
            or len(set(args.looks)) != len(args.looks)
            or not set(args.looks).issubset(film.PRESETS)
        ):
            raise InputError("choose two or three different cinematic looks")
    elif args.look not in film.PRESETS:
        raise InputError("choose a cinematic look listed by presets")
    if args.command == "render" and args.format == "jpeg" and args.bit_depth == 16:
        raise InputError("JPEG is 8-bit only; use PNG for 16-bit output")
    if args.output.exists() or args.output.is_symlink():
        raise InputError("output already exists; choose a new directory")


def _preview(args, rgb, key, report):
    small = film.preview(rgb, args.max_edge)
    original = qa.quantize(small, 8)
    images = {"original": Image.fromarray(original)}
    styles, candidates = {}, []
    names = args.looks or [rec["look"] for rec in report["recommendations"]]
    for name in names:
        recipe = film.PRESETS[name]
        graded, mapped = film.grade(small, recipe, args.strength, key, args.seed)
        samples = qa.quantize(graded, 8, args.seed, 0.28 * args.strength / 100)
        checks = qa.output_qa(small, samples, key, mapped, qa.banding_qa(small, original, graded, samples))
        candidates.append(dict(look=name, recipe=recipe, qa=checks))
        images[name] = Image.fromarray(samples)
        styles[name] = samples / 255
        report["warnings"].extend(name + ":" + w for w in checks["warnings"])
    distinctions = style_distinction_qa(
        original / 255, styles, vivid_styles=[n for n in names if n != "quiet_neutral"]
    )
    canvas, panels = layout.sheet(images)
    report.update(
        preview={
            "dimensions": list(images["original"].size),
            "upscaled": False,
            "resampling": "area" if small is not rgb else "none",
        },
        panels=panels,
        candidates=candidates,
        qa={"style_distinction": distinctions},
        selection={"automatic_selection": False, "selected_look": None},
    )
    report["warnings"].extend(distinctions["warnings"])
    return {"sheet.png": _image_bytes(canvas)}


def _render(args, rgb, key, report):
    recipe = film.PRESETS[args.look]
    graded, mapped = film.grade(rgb, recipe, args.strength, key, args.seed)
    files = {}
    command = args.command
    jpeg = command == "deliver" or (
        command == "render" and (args.format == "jpeg" or (args.format is None and args.bit_depth is None))
    )
    png16 = command in ("deliver", "render") and args.bit_depth == 16
    if png16:
        samples16 = qa.quantize(graded, 16)
        files["render.png"] = encode_png16(samples16)
        checks16 = qa.output_qa(rgb, samples16, key, mapped)
        checks16["scope"] = "render.png / RGB16"
        if not jpeg:
            report["qa"] = checks16
            return files
        report["png16_qa"] = checks16
        report["warnings"].extend("render.png:" + w for w in checks16["warnings"])
    before8 = qa.quantize(rgb, 8)
    after8 = qa.quantize(graded, 8, args.seed, 0.28 * args.strength / 100)
    banding = qa.banding_qa(rgb, before8, graded, after8)
    image = Image.fromarray(after8)
    if jpeg:
        files["render.jpg"] = _image_bytes(image, jpeg=True)
        with Image.open(io.BytesIO(files["render.jpg"])) as decoded:
            report["qa"] = qa.output_qa(rgb, np.asarray(decoded), key, mapped, banding)
        report["qa"]["scope"] = "render.jpg / decoded JPEG 95 4:4:4"
    else:
        report["qa"] = qa.output_qa(rgb, after8, key, mapped, banding)
        report["qa"]["scope"] = "full_resolution_rgb8_before_crop_or_layout"
        if command == "render":
            files["render.png"] = _image_bytes(image)
    if command in ("compare", "deliver"):
        original = Image.fromarray(before8)
        canvas = Image.new("RGB", (image.width * 2, image.height))
        canvas.paste(original)
        canvas.paste(image, (image.width, 0))
        files["compare.png"] = _image_bytes(canvas)
        report["panels"] = [
            layout.panel("original", original, 0, 0),
            layout.panel(args.look, image, image.width, 0),
        ]
    if command in ("card", "deliver"):
        card, report["card"] = layout.card(image, args.crop_position, args.title, args.subtitle, args.font)
        files["card.png"] = _image_bytes(card)
    return files


def _publish(target, files, report, rgb, key):
    try:
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
    except OSError:
        raise InputError("output must be a new directory under an existing writable parent") from None
    for name, data in files.items():
        _write_bytes(target / name, data)
        info = {"file": name, "sha256": _digest(data)}
        if name == "grade.cube":
            readback = (target / name).read_bytes()
            if readback != data:
                raise InputError("cube differs from disk readback; preserve partial output")
            grade = report["grade"]
            checks = qa.cube_qa(readback, rgb, grade["recipe"], grade["strength_percent"] / 100, key)
            report["lut_qa"] = checks
            if not checks["pass"]:
                report["status"] = "qa_failed"
                report["warnings"].append("lut_roundtrip_failed")
        else:
            with Image.open(io.BytesIO(data)) as image:
                info["dimensions"] = list(image.size)
            info["bit_depth"] = data[24] if name.endswith(".png") else 8
        report["outputs"].append(info)
    receipt = (
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    ).encode()
    pending = target / ".report.pending"
    _write_bytes(pending, receipt)
    os.link(pending, target / "report.json")
    try:
        pending.unlink()
    except OSError:
        pass  # A published receipt is complete even if the private alias remains.


def _execute(args):
    if args.command == "presets":
        return film.PRESETS
    if args.command != "analyze":
        _prepare(args)
    loaded = load_float_image(args.source, assume_srgb=args.assume_srgb)
    rgb = loaded.encoded_srgb
    if args.command == "analyze":
        return analyze_pixels(rgb, loaded.provenance)
    key = film.skin_key(rgb)
    scene, picks, warnings = film.inspect_scene(rgb, key)
    warnings = loaded.provenance["warnings"] + warnings
    report = dict(
        schema="photo-cinematic-grade/1",
        status="complete",
        skill_version=film.VERSION,
        command=args.command,
        input=loaded.provenance,
        scene=scene,
        recommendations=picks,
        outputs=[],
        warnings=warnings,
        output_icc_sha256=PROFILE_SHA256,
        grade={"strength_percent": args.strength, "seed": getattr(args, "seed", None)},
        environment={
            "python": platform.python_version(),
            "pillow": PIL.__version__,
            "opencv": cv2.__version__,
            "numpy": np.__version__,
        },
    )
    if args.command == "sheet":
        files = _preview(args, rgb, key, report)
    else:
        recipe = film.PRESETS[args.look]
        report["grade"].update(look=args.look, recipe=recipe, algorithm="linear-oklch-film-v1")
        files = {}
        if args.command != "lut":
            files = _render(args, rgb, key, report)
            warnings.extend(report["qa"]["warnings"])
        if args.command in ("lut", "deliver"):
            files["grade.cube"] = qa.cube(recipe, args.strength / 100, key)
    _publish(args.output, files, report, rgb, key)
    return {k: report[k] for k in ("status", "command", "outputs", "warnings")}


def execute(args):
    try:
        return _execute(args)
    except cv2.error:
        raise InputError("OpenCV could not process these image dimensions") from None
