"""Tests for image-compressor (stdlib unittest, no extra dependencies).

Run from the repo root:
    python -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from image_compressor.core import Options, collect_inputs, run  # noqa: E402


def make_photo(path: Path, size=(1600, 1200), quality=95) -> None:
    """Photo-like JPEG: gradient + noise, so it actually compresses.

    Built with C-speed Pillow ops (small gradient resized up, blended
    with effect_noise) instead of per-pixel Python loops.
    """
    w, h = size
    grad = Image.new("RGB", (16, 12))
    grad.putdata([
        (x * 255 // 15, y * 255 // 11, (x + y) * 255 // 26)
        for y in range(12) for x in range(16)
    ])
    grad = grad.resize(size, Image.BICUBIC)
    noise = Image.effect_noise(size, 28).convert("RGB")
    img = Image.blend(grad, noise, 0.25)
    img.save(path, "JPEG", quality=quality)


def make_transparent_png(path: Path, size=(800, 600)) -> None:
    """RGBA PNG: horizontal colour gradient, left half semi-transparent."""
    w, h = size
    grad = Image.new("RGB", (16, 1))
    grad.putdata([(x * 255 // 15, 128, 255 - x * 255 // 15) for x in range(16)])
    rgb = grad.resize(size, Image.BICUBIC)
    alpha = Image.new("L", (2, 1))
    alpha.putdata([128, 255])
    alpha = alpha.resize(size, Image.NEAREST)
    img = Image.merge("RGBA", (*rgb.split(), alpha))
    img.save(path, "PNG")


class TestCompressor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.src = Path(cls.tmp.name) / "src"
        cls.out = Path(cls.tmp.name) / "out"
        cls.src.mkdir()
        make_photo(cls.src / "photo.jpg")
        make_transparent_png(cls.src / "alpha.png")
        make_photo(cls.src / "small.jpg", size=(200, 150))
        make_photo(cls.src / "large.jpg", size=(3000, 2000))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_jpeg_gets_smaller(self):
        report = run(self.src / "photo.jpg", self.out, Options(quality=70))
        (result,) = report.processed
        self.assertLess(result.new_bytes, result.original_bytes)
        self.assertGreater(result.saved_percent, 0)

    def test_png_stays_valid_and_keeps_transparency(self):
        report = run(self.src / "alpha.png", self.out, Options())
        (result,) = report.processed
        with Image.open(result.destination) as img:
            self.assertEqual(img.format, "PNG")
            self.assertEqual(img.mode, "RGBA")
            self.assertEqual(img.size, (800, 600))

    def test_resize_respects_max_dimensions_and_aspect_ratio(self):
        report = run(
            self.src / "large.jpg", self.out,
            Options(quality=80, max_width=800, max_height=800),
        )
        (result,) = report.processed
        self.assertEqual(result.new_size, (800, 533))  # 3000x2000 -> 800x533
        with Image.open(result.destination) as img:
            self.assertEqual(img.size, (800, 533))

    def test_no_upscale(self):
        report = run(
            self.src / "small.jpg", self.out,
            Options(max_width=2000, max_height=2000),
        )
        (result,) = report.processed
        self.assertEqual(result.new_size, (200, 150))

    def test_exact_resize(self):
        report = run(
            self.src / "photo.jpg", self.out,
            Options(exact_width=400, exact_height=300),
        )
        (result,) = report.processed
        self.assertEqual(result.new_size, (400, 300))

    def test_convert_to_webp(self):
        report = run(self.src / "photo.jpg", self.out, Options(output_format="webp"))
        (result,) = report.processed
        self.assertEqual(result.destination.suffix, ".webp")
        with Image.open(result.destination) as img:
            self.assertEqual(img.format, "WEBP")

    def test_dry_run_writes_nothing(self):
        fresh_out = Path(tempfile.mkdtemp()) / "out"
        report = run(self.src, fresh_out, Options(dry_run=True))
        self.assertEqual(len(report.processed), 4)
        self.assertFalse(fresh_out.exists())

    def test_originals_never_modified(self):
        before = {p.name: p.read_bytes() for p in self.src.iterdir() if p.is_file()}
        run(self.src, self.out, Options(quality=50, max_width=400))
        after = {p.name: p.read_bytes() for p in self.src.iterdir() if p.is_file()}
        self.assertEqual(before, after)

    def test_recursive_mirrors_subfolders(self):
        sub = self.src / "nested"
        sub.mkdir(exist_ok=True)
        make_photo(sub / "deep.jpg", size=(400, 300))
        report = run(self.src, self.out, Options(recursive=True))
        self.assertEqual(len(report.processed), 5)
        self.assertTrue((self.out / "nested" / "deep.jpg").exists())

    def test_non_recursive_skips_subfolders(self):
        sub = self.src / "nested"
        sub.mkdir(exist_ok=True)
        make_photo(sub / "deep.jpg", size=(400, 300))
        self.assertEqual(len(collect_inputs(self.src, recursive=False)), 4)

    def test_report_totals_match_disk(self):
        report = run(self.src, self.out, Options(quality=70))
        for r in report.processed:
            self.assertEqual(r.original_bytes, r.source.stat().st_size)
            self.assertEqual(r.new_bytes, r.destination.stat().st_size)
        self.assertEqual(report.total_original, sum(r.original_bytes for r in report.processed))
        self.assertEqual(report.total_new, sum(r.new_bytes for r in report.processed))

    def test_corrupt_file_reported_not_crash(self):
        bad = self.src / "broken.jpg"
        bad.write_bytes(b"this is not an image")
        try:
            report = run(self.src, self.out, Options())
            failed = [r for r in report.results if r.error]
            self.assertEqual(len(failed), 1)
            self.assertEqual(len(report.processed), 4)
        finally:
            bad.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
