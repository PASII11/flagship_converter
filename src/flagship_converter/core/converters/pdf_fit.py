"""Сжатие растровых изображений внутри PDF без растеризации страниц."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from flagship_converter.core.converters.base import ConversionCancelled
from flagship_converter.core.fit import FitError, FitReport
from flagship_converter.i18n import t

PDF_STEPS = ((200, 80), (150, 70), (120, 60), (96, 50), (72, 40))


def fit_pdf(
    input_path: Path,
    output_path: Path,
    limit_bytes: int,
    cancel_cb: Callable[[], bool],
    progress_cb: Callable[[int], None] | None = None,
) -> FitReport:
    import pymupdf

    if cancel_cb():
        raise ConversionCancelled()
    save_options = {"garbage": 4, "deflate": True, "encryption": pymupdf.PDF_ENCRYPT_KEEP}
    with pymupdf.open(input_path) as document:
        data = document.tobytes(**save_options)
        minimum = len(data)
        if minimum <= limit_bytes:
            output_path.write_bytes(data)
            return FitReport(minimum, detail=t("без потерь"))
        if not any(page.get_image_info() for page in document):
            raise FitError(minimum)

    for index, (dpi, quality) in enumerate(PDF_STEPS):
        if cancel_cb():
            raise ConversionCancelled()
        if progress_cb:
            progress_cb(10 + 80 * index // len(PDF_STEPS))
        with pymupdf.open(input_path) as document:
            document.rewrite_images(dpi_threshold=dpi + 1, dpi_target=dpi, quality=quality)
            data = document.tobytes(**save_options)
        size = len(data)
        if size <= limit_bytes:
            output_path.write_bytes(data)
            return FitReport(size, detail=t("картинки {dpi} dpi").format(dpi=dpi))
        minimum = min(minimum, size)
    raise FitError(minimum)
