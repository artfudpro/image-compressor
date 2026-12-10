# image-compressor

Bulk image compression and resizing from the command line. Point it at a
folder of photos and it shrinks them — lower JPEG quality, optimised PNGs,
optional WebP conversion, optional resizing — and prints a before/after
size report so you can see exactly what you saved.

## The problem it solves

Photos straight from a camera or phone are often several megabytes each.
That is fine on your own disk, but it slows down websites, eats storage
and bandwidth, and makes sharing painful. Manually opening every image in
an editor to re-export it is slow and error-prone. This tool does the
whole folder in one command, **without ever touching your originals**:
outputs always go to a separate destination folder with the same
filenames (and the same subfolder layout with `--recursive`).

## Install

Requires Python 3.9+.

```bash
git clone https://github.com/artfudpro/image-compressor.git
cd image-compressor
pip install -r requirements.txt
```

No other dependencies — just [Pillow](https://pillow.readthedocs.io/).

## Usage

```bash
# Compress a whole folder (JPEG quality 80, original formats kept)
python -m image_compressor.cli photos/ -o compressed/

# One file, lower quality, resize to fit within 1200×1200
python -m image_compressor.cli photo.jpg -o out/ --quality 70 --max-width 1200 --max-height 1200

# Convert everything to WebP
python -m image_compressor.cli photos/ -o webp/ --format webp --quality 75

# Include subfolders, keeping their layout in the output
python -m image_compressor.cli photos/ -o compressed/ --recursive

# See what you would save, without writing anything
python -m image_compressor.cli photos/ -o compressed/ --dry-run

# Exact dimensions (stretches if the aspect ratio differs)
python -m image_compressor.cli photo.jpg -o out/ --resize 800x600

# Strip EXIF metadata (e.g. GPS location) from JPEGs
python -m image_compressor.cli photos/ -o compressed/ --strip-exif
```

Example output:

```
  photo.jpg: 1600x1200 -> 1200x900  1.2 MB -> 214.3 KB  (-82.1%)
  logo.png: 800x600 -> 800x600  96.4 KB -> 88.1 KB  (-8.6%)

Total: 2 file(s), 1.3 MB -> 302.4 KB (-77.4% saved)
Outputs written to: compressed
```

## Options

| Option | Default | What it does |
| --- | --- | --- |
| `-o, --output` | `./compressed` | Destination folder (originals are never overwritten) |
| `-q, --quality` | `80` | JPEG/WebP quality, 1–100. Lower = smaller file, more artefacts |
| `--max-width` / `--max-height` | — | Fit inside this box, keeping aspect ratio; never upscales |
| `--resize WxH` | — | Exact output size, e.g. `800x600` (stretches if needed) |
| `--format jpeg\|png\|webp` | keep original | Convert every image to this format |
| `--keep-exif` / `--strip-exif` | **keep** | Keep or remove JPEG EXIF metadata (see below) |
| `-r, --recursive` | off | Process subfolders, mirroring their layout in the output |
| `--dry-run` | off | Print the size report without writing any files |

Supported inputs: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`.
Files that are not images are skipped; corrupt files are reported
(`FAIL ...`) instead of crashing the run.

## Format & quality guidance

- **JPEG photos:** `--quality 80` is a good default — usually 60–80% smaller
  than a camera original with no visible difference. Use `70` for web
  thumbnails, `85–90` when quality matters more than size. Below `60`,
  blocky artefacts start to show in smooth areas like skies.
- **PNG:** PNG is lossless, so there is no quality setting — the tool
  re-encodes with maximum compression (`optimize`, level 9). Savings are
  modest (often 5–20%) unless the image has large flat areas. For photos
  saved as PNG, converting to JPEG or WebP saves far more.
- **WebP:** usually 25–35% smaller than JPEG at the same visual quality,
  and it keeps transparency (unlike JPEG). Use `--format webp` when your
  target supports it (all modern browsers do). Note that converting a
  transparent PNG to JPEG flattens transparency onto a white background.
- **Resizing:** shrinking dimensions saves more than lowering quality.
  A 4000 px photo resized to 1200 px wide is typically 5–10× smaller
  before quality is even considered. `--max-width`/`--max-height` fit the
  image inside the box without distorting it and never enlarge small images.

## EXIF

**EXIF metadata is kept by default** for JPEG output (camera model,
settings, orientation, and possibly GPS location). Pass `--strip-exif`
to remove it — recommended before publishing photos publicly, since
EXIF can contain your location. PNG and WebP outputs do not carry the
original EXIF.

## How it works

`image_compressor/core.py` does the work (load with Pillow, resize with
LANCZOS, re-encode with the chosen settings, write to the destination);
`image_compressor/cli.py` is the argument parser and reporter. The
library API is importable too:

```python
from pathlib import Path
from image_compressor.core import Options, run

report = run(Path("photos"), Path("compressed"), Options(quality=75, max_width=1200))
print(f"Saved {report.total_saved_percent:.1f}%")
```

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests generate their own images (photo-like JPEG, transparent PNG, small
and large images) and check compression, resizing, aspect ratio, WebP
conversion, dry-run, recursion, and that originals are never modified.

## License

MIT — see [LICENSE](LICENSE).
