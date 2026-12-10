"""Bulk image compression and resizing.

Compress JPEGs (quality setting), optimise PNGs, optionally convert to
WebP, resize while keeping the aspect ratio, and print a before/after
size report. Originals are never modified: outputs always go to a
separate destination folder.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"}

# Pillow format names keyed by output extension.
FORMAT_BY_EXTENSION = {
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".png": "PNG",
    ".webp": "WEBP",
    ".bmp": "BMP",
    ".tiff": "TIFF",
    ".tif": "TIFF",
}


@dataclass
class Options:
    """All knobs for a compression run."""

    quality: int = 80
    max_width: int | None = None
    max_height: int | None = None
    exact_width: int | None = None
    exact_height: int | None = None
    output_format: str | None = None  # None = keep the source format
    keep_exif: bool = True            # EXIF is kept by default for JPEG
    recursive: bool = False
    dry_run: bool = False


@dataclass
class FileResult:
    """Outcome for one processed file."""

    source: Path
    destination: Path | None = None
    original_bytes: int = 0
    new_bytes: int = 0
    original_size: tuple[int, int] = (0, 0)
    new_size: tuple[int, int] = (0, 0)
    skipped: bool = False
    error: str | None = None

    @property
    def saved_bytes(self) -> int:
        return self.original_bytes - self.new_bytes

    @property
    def saved_percent(self) -> float:
        if self.original_bytes == 0:
            return 0.0
        return 100.0 * self.saved_bytes / self.original_bytes


@dataclass
class RunReport:
    """Totals for a whole run."""

    results: list[FileResult] = field(default_factory=list)

    @property
    def processed(self) -> list[FileResult]:
        return [r for r in self.results if not r.skipped and r.error is None]

    @property
    def total_original(self) -> int:
        return sum(r.original_bytes for r in self.processed)

    @property
    def total_new(self) -> int:
        return sum(r.new_bytes for r in self.processed)

    @property
    def total_saved_percent(self) -> float:
        if self.total_original == 0:
            return 0.0
        return 100.0 * (self.total_original - self.total_new) / self.total_original


def _output_extension(source: Path, output_format: str | None) -> str:
    if output_format:
        return "." + output_format.lower().replace("jpg", "jpeg")
    return source.suffix.lower()


def _target_size(
    width: int, height: int, opts: Options
) -> tuple[int, int]:
    """Compute the output dimensions.

    Exact resize wins over max dimensions. Max dimensions fit the image
    inside the box, keep the aspect ratio, and never upscale.
    """
    if opts.exact_width and opts.exact_height:
        return opts.exact_width, opts.exact_height
    if opts.max_width is None and opts.max_height is None:
        return width, height
    scale = 1.0
    if opts.max_width is not None and width > opts.max_width:
        scale = min(scale, opts.max_width / width)
    if opts.max_height is not None and height > opts.max_height:
        scale = min(scale, opts.max_height / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def _save_kwargs(img: Image.Image, fmt: str, opts: Options, exif: bytes | None) -> dict:
    kwargs: dict = {}
    if fmt == "JPEG":
        kwargs["quality"] = opts.quality
        kwargs["optimize"] = True
        kwargs["progressive"] = True
        if exif is not None and opts.keep_exif:
            kwargs["exif"] = exif
    elif fmt == "PNG":
        kwargs["optimize"] = True
        kwargs["compress_level"] = 9
    elif fmt == "WEBP":
        kwargs["quality"] = opts.quality
        kwargs["method"] = 6
    return kwargs


def compress_bytes(source: Path, opts: Options) -> tuple[bytes, tuple[int, int], tuple[int, int]]:
    """Compress one image in memory.

    Returns (output bytes, original dimensions, new dimensions).
    Raises ValueError / OSError for unreadable or unsupported files.
    """
    with Image.open(source) as img:
        img.load()
        original_size = img.size
        exif = img.info.get("exif")
        fmt = FORMAT_BY_EXTENSION.get(
            _output_extension(source, opts.output_format),
            img.format or "JPEG",
        )
        # JPEG has no alpha channel: flatten transparency onto white.
        if fmt == "JPEG" and img.mode in ("RGBA", "LA", "PA"):
            background = Image.new("RGB", img.size, (255, 255, 255))
            alpha = img.convert("RGBA").split()[3]
            background.paste(img.convert("RGBA"), mask=alpha)
            img = background
        elif fmt == "JPEG" and img.mode != "RGB":
            img = img.convert("RGB")
        elif fmt == "PNG" and img.mode == "P":
            img = img.convert("RGBA")

        new_size = _target_size(img.width, img.height, opts)
        if new_size != img.size:
            img = img.resize(new_size, Image.LANCZOS)

        buffer = io.BytesIO()
        img.save(buffer, format=fmt, **_save_kwargs(img, fmt, opts, exif))
        return buffer.getvalue(), original_size, new_size


def destination_for(source: Path, input_root: Path, output_dir: Path, opts: Options) -> Path:
    """Mirror the input's relative layout under the output folder."""
    try:
        rel = source.relative_to(input_root)
    except ValueError:
        rel = Path(source.name)
    ext = _output_extension(source, opts.output_format)
    return output_dir / rel.with_suffix(ext)


def process_file(source: Path, input_root: Path, output_dir: Path, opts: Options) -> FileResult:
    """Compress one file (or simulate it for --dry-run)."""
    result = FileResult(source=source, original_bytes=source.stat().st_size)
    try:
        data, original_size, new_size = compress_bytes(source, opts)
    except Exception as exc:  # unreadable / corrupt / unsupported
        result.error = str(exc)
        return result
    result.original_size = original_size
    result.new_size = new_size
    result.new_bytes = len(data)
    result.destination = destination_for(source, input_root, output_dir, opts)
    if not opts.dry_run:
        result.destination.parent.mkdir(parents=True, exist_ok=True)
        result.destination.write_bytes(data)
    return result


def collect_inputs(path: Path, recursive: bool) -> list[Path]:
    """Files to process: one file, or every supported image in a folder."""
    if path.is_file():
        return [path] if path.suffix.lower() in SUPPORTED_EXTENSIONS else []
    if not path.is_dir():
        raise FileNotFoundError(f"Input not found: {path}")
    pattern = "**/*" if recursive else "*"
    return sorted(
        p for p in path.glob(pattern)
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def run(input_path: Path, output_dir: Path, opts: Options) -> RunReport:
    """Process a file or folder; returns the full report."""
    if input_path.is_file():
        input_root = input_path.parent
    else:
        input_root = input_path
    report = RunReport()
    for source in collect_inputs(input_path, opts.recursive):
        report.results.append(process_file(source, input_root, output_dir, opts))
    return report


def format_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} GB"


def print_report(report: RunReport, dry_run: bool = False) -> None:
    for r in report.results:
        if r.error:
            print(f"  FAIL  {r.source.name}: {r.error}")
        elif r.skipped:
            print(f"  SKIP  {r.source.name}")
        else:
            flag = " (dry run)" if dry_run else ""
            # Negative % = file got smaller; positive % = it grew.
            print(
                f"  {r.source.name}: {r.original_size[0]}x{r.original_size[1]}"
                f" -> {r.new_size[0]}x{r.new_size[1]}"
                f"  {format_bytes(r.original_bytes)} -> {format_bytes(r.new_bytes)}"
                f"  ({-r.saved_percent:+.1f}%){flag}"
            )
    print(
        f"\nTotal: {len(report.processed)} file(s), "
        f"{format_bytes(report.total_original)} -> {format_bytes(report.total_new)} "
        f"({-report.total_saved_percent:+.1f}% saved)"
    )
    failed = [r for r in report.results if r.error]
    if failed:
        print(f"Failed: {len(failed)} file(s)")
