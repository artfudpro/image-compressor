"""Command-line interface for image-compressor.

Usage:
    python -m image_compressor.cli photos/ -o compressed/ --quality 75
    python -m image_compressor.cli photo.jpg -o out/ --format webp --max-width 1200
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import Options, print_report, run


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="image-compressor",
        description=(
            "Compress and resize images in bulk. Originals are never "
            "modified; outputs go to a separate folder."
        ),
    )
    parser.add_argument("input", type=Path, help="Image file or folder to compress")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("compressed"),
        help="Destination folder (default: ./compressed)",
    )
    parser.add_argument(
        "-q", "--quality", type=int, default=80,
        help="JPEG/WebP quality 1-100 (default: 80). Lower = smaller file.",
    )
    parser.add_argument("--max-width", type=int, default=None,
                        help="Maximum width in px (keeps aspect ratio, never upscales)")
    parser.add_argument("--max-height", type=int, default=None,
                        help="Maximum height in px (keeps aspect ratio, never upscales)")
    parser.add_argument(
        "--resize", metavar="WxH", default=None,
        help="Exact output size, e.g. --resize 800x600 (stretches if needed)",
    )
    parser.add_argument(
        "--format", choices=["jpeg", "png", "webp"], default=None,
        help="Convert every image to this format (default: keep original format)",
    )
    exif = parser.add_mutually_exclusive_group()
    exif.add_argument(
        "--keep-exif", dest="keep_exif", action="store_true", default=True,
        help="Keep JPEG EXIF metadata (default)",
    )
    exif.add_argument(
        "--strip-exif", dest="keep_exif", action="store_false",
        help="Remove EXIF metadata from JPEGs",
    )
    parser.add_argument(
        "-r", "--recursive", action="store_true",
        help="Process subfolders too (folder structure is mirrored in the output)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show the size report without writing any files",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if not 1 <= args.quality <= 100:
        print("error: --quality must be between 1 and 100", file=sys.stderr)
        return 2

    exact_w = exact_h = None
    if args.resize:
        try:
            w, h = args.resize.lower().split("x")
            exact_w, exact_h = int(w), int(h)
        except ValueError:
            print("error: --resize must look like 800x600", file=sys.stderr)
            return 2
        if exact_w <= 0 or exact_h <= 0:
            print("error: --resize dimensions must be positive", file=sys.stderr)
            return 2

    if not args.input.exists():
        print(f"error: input not found: {args.input}", file=sys.stderr)
        return 2

    if args.input.is_file() and args.input.suffix.lower() not in {
        ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif",
    }:
        print(f"error: unsupported image file: {args.input}", file=sys.stderr)
        return 2

    opts = Options(
        quality=args.quality,
        max_width=args.max_width,
        max_height=args.max_height,
        exact_width=exact_w,
        exact_height=exact_h,
        output_format=args.format,
        keep_exif=args.keep_exif,
        recursive=args.recursive,
        dry_run=args.dry_run,
    )

    try:
        report = run(args.input, args.output, opts)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if not report.results:
        print(f"No supported images found in {args.input}")
        return 0

    print_report(report, dry_run=args.dry_run)
    if not args.dry_run:
        print(f"Outputs written to: {args.output}")
    failed = [r for r in report.results if r.error]
    return 1 if failed and not report.processed else 0


if __name__ == "__main__":
    raise SystemExit(main())
