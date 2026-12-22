"""End-to-end tests for the six cinematic looks. All fixtures are synthetic."""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, JpegImagePlugin

from float_image_io import load_float_image
from srgb16 import encode_png16, PROFILE_SHA256


LOOKS = ("teal_orange", "neon_night", "golden_hour", "print_film_rich", "pastel_storybook", "quiet_neutral")
CLI = Path(__file__).resolve().with_name("cinegrade.py")


class CinematicTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "private-shoot.png"
        self.photo = np.full((80, 160, 3), [23, 32, 48], np.uint8)
        self.photo[20:40, 30:60] = [190, 131, 100]
        self.photo[20:27, 110:120] = [255, 118, 50]
        self.photo[:3] = 255
        self.photo[-3:] = 0
        exif = Image.Exif()
        exif[34855], exif[315], exif[42033] = 640, "PRIVATE_ARTIST", "PRIVATE_SERIAL"
        Image.fromarray(self.photo).save(self.source, exif=exif)

    def cli(self, *args, code=0):
        p = subprocess.run(
            [sys.executable, "-B", str(CLI), *map(str, args)], capture_output=True, text=True, timeout=45
        )
        self.assertEqual(p.returncode, code, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        for private in (str(self.root), "PRIVATE_", self.source.name):
            self.assertNotIn(private, p.stdout + p.stderr)
        return json.loads(p.stdout) if p.stdout else None

    def run_grade(self, command, *args, name="out", code=0):
        target = self.root / name
        original = self.source.read_bytes()
        result = self.cli(command, self.source, "--assume-srgb", "--output", target, *args, code=code)
        self.assertEqual(original, self.source.read_bytes())
        if code == 2:
            self.assertFalse((target / "report.json").exists())
            return
        raw = (target / "report.json").read_text()
        for private in (str(self.root), self.source.name, "PRIVATE_"):
            self.assertNotIn(private, raw)
        report = json.loads(raw)
        self.assertEqual(report["status"], result["status"])
        self.assertEqual(report["input"]["source_sha256"], hashlib.sha256(original).hexdigest())
        for output in report["outputs"]:
            data = (target / output["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), output["sha256"])
            if output["file"].endswith((".png", ".jpg")):
                with Image.open(io.BytesIO(data)) as im:
                    self.assertFalse(im.getexif())
                    self.assertEqual(hashlib.sha256(im.info["icc_profile"]).hexdigest(), PROFILE_SHA256)
                    self.assertEqual(list(im.size), output["dimensions"])
        return report

    def test_presets_are_distinct_color_transforms(self):
        presets = self.cli("presets")
        self.assertEqual(set(presets), set(LOOKS))
        colors = set()
        for look in LOOKS:
            receipt = self.run_grade("render", "--look", look, "--format", "png", name=look)
            self.assertEqual(receipt["grade"]["recipe"], presets[look])
            self.assertEqual(receipt["input"]["technical_exif"]["iso"], 640)
            with Image.open(self.root / look / "render.png") as im:
                self.assertEqual(im.size, (160, 80))
                colors.add(im.getpixel((60, 50)))
            qa = receipt["qa"]
            self.assertEqual(qa["pixels"], 12800)
            self.assertAlmostEqual(qa["highlight_fraction_before"], 550 / 12800)
            self.assertEqual(qa["skin"]["pixels"], 600)
            self.assertLessEqual(qa["skin"]["mean_hue_drift_deg"], 6)
            self.assertLessEqual(qa["skin"]["chroma_ratio"], 1.15)
            self.assertIn("increase_lsb", qa["banding"])
            self.assertTrue(0 <= qa["gamut_mapped_fraction"] <= 1)
        self.assertEqual(len(colors), 6)

    def test_scene_recommendations_change_and_keep_photographer_in_control(self):
        night = self.cli("analyze", self.source, "--assume-srgb")
        self.assertEqual(night["scene"]["brightness"], "low")
        self.assertEqual(night["recommendations"][0]["look"], "neon_night")
        self.assertIn("short_edge_below_1000", night["warnings"])
        self.assertIn("source_highlights_clipped", night["warnings"])
        self.assertAlmostEqual(night["scene"]["skin_candidate_fraction"], 600 / 12800)
        self.assertFalse(night["selection"]["automatic_selection"])
        Image.new("RGB", (20, 30), (205, 117, 25)).save(self.source)
        warm = self.cli("analyze", self.source, "--assume-srgb")
        self.assertEqual(warm["recommendations"][0]["look"], "print_film_rich")
        self.assertNotIn("neon_night", [r["look"] for r in warm["recommendations"]])
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_float_input_zero_and_sub_byte_precision(self):
        ramp = np.arange(128, dtype=np.uint16) + 27000
        rgb = np.broadcast_to(ramp[None, :, None], (4, 128, 3))
        self.source.write_bytes(encode_png16(rgb))
        for value in ("0", "100"):
            self.run_grade(
                "render", "--look", "pastel_storybook", "--strength", value, "--bit-depth", 16, name=value
            )
            reread = load_float_image(self.root / value / "render.png")
            codes = np.rint(reread.encoded_srgb * 65535).astype(np.uint16)
            if value == "0":
                np.testing.assert_array_equal(codes, rgb)
            else:
                self.assertTrue(np.any(codes % 257))
                self.assertGreater(len(np.unique(codes)), 20)

    def test_zero_is_identity_and_png_is_seeded_across_processes(self):
        files = []
        for name, seed, strength in (("a", 70, 90), ("b", 70, 90), ("c", 71, 90), ("zero", 0, 0)):
            self.run_grade(
                "render",
                "--look",
                "print_film_rich",
                "--seed",
                seed,
                "--strength",
                strength,
                "--format",
                "png",
                name=name,
            )
            files.append((self.root / name / "render.png").read_bytes())
        self.assertEqual(files[0], files[1])
        self.assertNotEqual(files[0], files[2])
        with Image.open(io.BytesIO(files[3])) as im:
            np.testing.assert_array_equal(np.asarray(im), self.photo)

    def test_sheet_uses_common_input_and_measures_actual_panels(self):
        report = self.run_grade("sheet", "--max-edge", 120)
        self.assertEqual(report["preview"]["dimensions"], [120, 60])
        pairs = report["qa"]["style_distinction"]["pairwise_comparisons"]
        self.assertEqual(len(pairs), 3)
        self.assertIsNone(report["selection"]["selected_look"])
        with Image.open(self.root / "out/sheet.png") as im:
            for panel in report["panels"]:
                x, y, w, h = panel["box_xywh"]
                self.assertEqual((w, h), (120, 60))
                pixels = im.crop((x, y, x + w, y + h)).tobytes()
                self.assertEqual(hashlib.sha256(pixels).hexdigest(), panel["pixel_sha256"])

    def test_delivery_files_and_full_resolution_crop_correspond(self):
        report = self.run_grade(
            "deliver", "--look", "teal_orange", "--strength", 80, "--crop-position", 1, "--bit-depth", 16
        )
        out = self.root / "out"
        self.assertEqual(
            {p.name for p in out.iterdir()},
            {"render.jpg", "render.png", "card.png", "compare.png", "grade.cube", "report.json"},
        )
        with Image.open(out / "render.jpg") as im:
            self.assertEqual(JpegImagePlugin.get_sampling(im), 0)
            self.assertAlmostEqual(
                report["qa"]["highlight_fraction_after"], (np.asarray(im).max(axis=2) >= 254).mean()
            )
        with Image.open(out / "compare.png") as both, Image.open(out / "card.png") as card:
            self.assertEqual(both.size, (320, 80))
            np.testing.assert_array_equal(np.asarray(both)[:, :160], self.photo)
            x, y, w, h = report["card"]["source_box_xywh"]
            self.assertEqual((x, y, w, h), (0, 13, 160, 67))
            dx, dy, dw, dh = report["card"]["picture_box_xywh"]
            self.assertEqual((w, h), (dw, dh))
            self.assertEqual(
                card.crop((dx, dy, dx + w, dy + h)).tobytes(), both.crop((160, 13, 320, 80)).tobytes()
            )
        self.assertLess(report["lut_qa"]["p99"], 0.02)
        self.assertEqual(report["lut_qa"]["pixels_evaluated"], 12800)

    def test_dark_pastel_cube_and_black(self):
        ramp = np.arange(32, dtype=np.uint8)
        Image.fromarray(np.broadcast_to(ramp[None, :, None], (5, 32, 3))).save(self.source)
        result = self.run_grade("lut", "--look", "pastel_storybook", "--strength", 100)
        self.assertLess(result["lut_qa"]["p99"], 0.02)
        self.assertIn(b"LUT_3D_SIZE 33", (self.root / "out/grade.cube").read_bytes())

    def test_light_skin_and_saturated_highlights_retain_headroom(self):
        # Pale neutrals and orange highlights below 254 should not collapse
        # into solid white or red when a warm highlight tint is added.
        ramp = np.arange(210, 254, dtype=np.uint8)
        stripe = np.stack((ramp, ramp - 24, ramp - 40), axis=-1)
        orange = np.stack((ramp, ramp - 142, ramp - 170), axis=-1)
        stripes = np.concatenate((stripe, orange))
        Image.fromarray(np.broadcast_to(stripes, (64, len(stripes), 3))).save(self.source)
        result = self.run_grade("render", "--look", "teal_orange", "--format", "png")
        self.assertLessEqual(result["qa"]["highlight_fraction_after"], 0.005)

    def test_card_title_and_explicit_crop(self):
        Image.new("RGB", (640, 360), (120, 90, 40)).save(self.source)
        report = self.run_grade(
            "card",
            "--look",
            "golden_hour",
            "--strength",
            80,
            "--title",
            "Evening",
            "--subtitle",
            "After the rain",
            "--crop-position",
            0,
        )
        self.assertEqual(report["card"]["source_box_xywh"], [0, 0, 640, 268])
        with Image.open(self.root / "out/card.png") as im:
            self.assertGreater(len(im.crop((0, im.height - 60, im.width, im.height)).getcolors(65536)), 2)

    def test_fractional_area_resize_keeps_white_in_gamut(self):
        from cinematic import preview

        white = preview(np.ones((427, 640, 3), dtype=float), 530)
        self.assertLessEqual(white.max(), 1.0)
        self.assertGreaterEqual(white.min(), 0.999999)
        self.assertEqual(white.shape[1], 530)

    def test_manual_sheet_rejects_unknown_look(self):
        self.run_grade("sheet", "--looks", "neon_night", "made_up", code=2)

    def test_incomplete_bundle_has_no_success_receipt(self):
        import cinegrade

        with patch("cinematic_output.os.link", side_effect=OSError("test: full disk")):
            with patch("sys.stderr", new=io.StringIO()):
                code = cinegrade.main(
                    [
                        "compare",
                        str(self.source),
                        "--assume-srgb",
                        "--look",
                        "teal_orange",
                        "--strength",
                        "70",
                        "--output",
                        str(self.root / "partial"),
                    ]
                )
        self.assertEqual(code, 2)
        self.assertTrue((self.root / "partial/compare.png").is_file())
        self.assertFalse((self.root / "partial/report.json").exists())

    def test_bad_color_transform_fails_real_cube_readback(self):
        import cinegrade
        from cinegrade_lut import encode_cube, identity_table

        wrong = encode_cube(1 - identity_table())
        with patch("cinematic_qa.cube", return_value=wrong), patch("sys.stdout", new=io.StringIO()):
            code = cinegrade.main(
                [
                    "lut",
                    str(self.source),
                    "--assume-srgb",
                    "--look",
                    "quiet_neutral",
                    "--strength",
                    "80",
                    "--output",
                    str(self.root / "bad"),
                ]
            )
        self.assertEqual(code, 1)
        report = json.loads((self.root / "bad/report.json").read_bytes())
        self.assertEqual(report["status"], "qa_failed")
        self.assertGreater(report["lut_qa"]["p99"], 0.02)

    def test_compare_matches_png_across_seeds(self):
        opts = ["--look", "golden_hour", "--seed", 700, "--strength", 55]
        self.run_grade("compare", *opts, name="both")
        self.run_grade("render", *opts, "--format", "png", name="png")
        with (
            Image.open(self.root / "both/compare.png") as both,
            Image.open(self.root / "png/render.png") as single,
        ):
            self.assertEqual(both.crop((160, 0, 320, 80)).tobytes(), single.tobytes())

    def test_overlapping_strips_use_contiguous_grain(self):
        from color_core import grain_linear_srgb

        frame = np.full((96, 16, 3), 0.5)
        opts = dict(amount=0.07, sigma_fraction=0.05, truncate=3.0, strength=0.82, seed=937)
        entire, _ = grain_linear_srgb(frame, **opts)
        part, _ = grain_linear_srgb(frame[30:70], sample_offset=30 * 16, **opts)
        np.testing.assert_array_equal(part[4:-4], entire[34:66])

    def test_heic_has_no_automatic_conversion_or_output(self):
        self.source = self.root / "phone.heic"
        self.source.write_bytes(b"\0\0\0\x18ftypheic")
        p = subprocess.run(
            [sys.executable, "-B", str(CLI), "sheet", str(self.source), "--output", str(self.root / "out")],
            capture_output=True,
            text=True,
        )
        self.assertEqual(p.returncode, 2)
        self.assertIn("HEIC", p.stderr)
        self.assertFalse((self.root / "out").exists())

    def test_reject_invalid_requests_without_output(self):
        for command, opts in [
            ("sheet", ["--max-edge", 0]),
            ("sheet", ["--looks", "neon_night", "neon_night"]),
            ("card", ["--crop-position", "nan"]),
            ("card", ["--title", "one\ntwo"]),
            ("render", ["--format", "jpeg", "--bit-depth", 16]),
            ("render", ["--seed", -1]),
            ("render", ["--strength", 101]),
        ]:
            with self.subTest(command=command, options=opts):
                grade = [] if command == "sheet" else ["--look", "neon_night", "--strength", 70]
                self.run_grade(command, *grade, *opts, code=2)
        self.run_grade("render", "--look", "teal_orange", name=self.source.name, code=2)
        self.cli("sheet", self.source, "--output", self.root / "out", code=2)
        self.assertFalse((self.root / "out").exists())


if __name__ == "__main__":
    unittest.main()
