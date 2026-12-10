"""image-compressor: bulk image compression and resizing (Pillow)."""

from .core import FileResult, Options, RunReport, collect_inputs, run

__version__ = "1.0.0"
__all__ = ["FileResult", "Options", "RunReport", "collect_inputs", "run"]
