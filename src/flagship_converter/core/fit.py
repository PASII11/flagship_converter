"""Общие правила подгонки файлов под ограничение в байтах."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from PIL import Image

from flagship_converter.i18n import current_language, t

AUTO_FORMAT = "auto"
FIT_ASK = -1
KB = 1_000
MB = 1_000_000
MAX_LIMIT_BYTES = 4096 * MB
SIZE_CHOICES_BYTES = (8 * MB, 10 * MB, 25 * MB, 50 * MB)
COMPATIBLE_EXTS = {
    "audio": frozenset({".mp3", ".m4a"}),
    "image": frozenset({".jpg", ".jpeg", ".png"}),
    "video": frozenset({".mp4"}),
    "doc": frozenset({".pdf", ".docx"}),
}
_SIZE_TEXT = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(кб|kb|к|k|мб|mb|м|m)?", re.I)


@dataclass(frozen=True)
class FitReport:
    final_bytes: int
    copied: bool = False
    detail: str = ""
    suggest_ext: str | None = None


class FitError(RuntimeError):
    def __init__(self, min_bytes: int | None = None) -> None:
        self.min_bytes = min_bytes
        if min_bytes is None:
            message = t("Не удалось уложиться в заданный размер")
        else:
            message = t("Меньше {size} для этого файла не получится").format(
                size=format_size(min_bytes)
            )
        super().__init__(message)


def parse_size_text(text: str) -> int | None:
    text = text.strip()
    if len(text) > 64 or not (match := _SIZE_TEXT.fullmatch(text)):
        return None
    value, suffix = match.groups()
    unit = KB if suffix and suffix.casefold() in ("k", "kb", "к", "кб") else MB
    size = round(Decimal(value.replace(",", ".")) * unit)
    return size if KB <= size <= MAX_LIMIT_BYTES else None


def format_size(n_bytes: int) -> str:
    for factor, label in ((MB * KB, "ГБ"), (MB, "МБ"), (KB, "КБ")):
        if n_bytes >= factor:
            number = f"{n_bytes / factor:.1f}".removesuffix(".0")
            if current_language() == "ru":
                number = number.replace(".", ",")
            return f"{number} {t(label)}"
    return f"{n_bytes} {t('Б')}"


def fit_category(path: Path) -> str | None:
    from flagship_converter.core.converters import audio, image, video

    suffix = path.suffix.lower()
    for category, extensions in (
        ("audio", audio.SUPPORTED_INPUT),
        ("image", image.SUPPORTED_INPUT),
        ("video", video.SUPPORTED_INPUT),
        ("doc", COMPATIBLE_EXTS["doc"]),
    ):
        if suffix in extensions:
            return category
    return None


def image_has_real_alpha(img: Image.Image) -> bool:
    if img.mode not in ("RGBA", "LA", "PA", "RGBa", "La") and "transparency" not in img.info:
        return False
    return img.convert("RGBA").getchannel("A").getextrema()[0] < 255


def has_real_alpha(path: Path) -> bool:
    try:
        with Image.open(path) as img:
            return image_has_real_alpha(img)
    except (OSError, Image.DecompressionBombError):
        return False


def is_animated(path: Path) -> bool:
    try:
        with Image.open(path) as img:
            return bool(getattr(img, "is_animated", False))
    except (OSError, Image.DecompressionBombError):
        return False


def fit_supported(path: Path, target_ext: str | None = None) -> bool:
    category = fit_category(path)
    if category is None or target_ext in ("gif", "md"):
        return False
    return category != "image" or not is_animated(path)


def _normalize_format(ext: str) -> str:
    ext = ext.lower().lstrip(".")
    return {"jpeg": "jpg", "tif": "tiff"}.get(ext, ext)


def resolve_auto_target(path: Path, limit_bytes: int) -> str:
    category = fit_category(path)
    if category is None:
        raise FitError()
    suffix = path.suffix.lower()
    if suffix in COMPATIBLE_EXTS[category] and path.stat().st_size <= limit_bytes:
        return _normalize_format(suffix)
    if category == "image":
        return "png" if has_real_alpha(path) else "jpg"
    if category == "doc":
        return _normalize_format(suffix)
    return {"video": "mp4", "audio": "mp3"}[category]


def fits_as_is(input_path: Path, target_ext: str, limit_bytes: int) -> bool:
    return (
        limit_bytes > 0
        and _normalize_format(input_path.suffix) == _normalize_format(target_ext)
        and 0 < input_path.stat().st_size <= limit_bytes
    )


def target_size_bytes(params: dict[str, object]) -> int:
    value = params.get("target_size_bytes", 0)
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_LIMIT_BYTES:
        return value
    raise FitError()
