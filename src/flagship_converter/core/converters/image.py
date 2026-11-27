"""Конвертер изображений на базе Pillow."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from flagship_converter.core.converters.base import safe_output_path
from flagship_converter.core.converters.image_fit import IMAGE_FORMATS, fit_image
from flagship_converter.core.fit import FitReport, target_size_bytes
from flagship_converter.i18n import t

register_heif_opener()

SUPPORTED_INPUT = {
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".gif",
    ".heic", ".heif", ".avif",
}
SUPPORTED_OUTPUT = set(IMAGE_FORMATS)


class ImageConverter:
    """Конвертирует изображения между форматами через Pillow."""

    supported_inputs = SUPPORTED_INPUT
    supported_outputs = SUPPORTED_OUTPUT

    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() in SUPPORTED_INPUT

    def build_output_path(
        self,
        input_path: Path,
        output_dir: Path,
        target_ext: str,
        overwrite: bool,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        base = output_dir / f"{input_path.stem}.{target_ext.lstrip('.')}"
        return safe_output_path(base, overwrite)

    def convert(
        self,
        input_path: Path,
        output_path: Path,
        params: dict[str, object],
        cancel_cb: Callable[[], bool],
        progress_cb: Callable[[int], None] | None = None,
    ) -> FitReport | None:
        if cancel_cb():
            return None

        target_ext = output_path.suffix.lower().lstrip(".")
        limit = target_size_bytes(params)

        q_obj = params.get("quality")
        if isinstance(q_obj, int):
            quality = q_obj
        elif isinstance(q_obj, str):
            quality = int(q_obj)
        else:
            quality = 85

        lossless_webp = bool(params.get("lossless_webp", False))

        try:
            img: Image.Image = Image.open(input_path)
            with img:
                img = ImageOps.exif_transpose(img)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                if limit:
                    data, report = fit_image(img, target_ext, limit, cancel_cb)
                    output_path.write_bytes(data)
                    return report
                save_kwargs: dict[str, int | bool] = {}

                if target_ext in ("jpg", "jpeg"):
                    quality = max(1, min(quality, 95))
                    if img.mode in ("RGBA", "P", "LA"):
                        img = img.convert("RGB")
                    save_kwargs = {"quality": quality, "optimize": True}

                elif target_ext == "png":
                    save_kwargs = {"optimize": True}

                elif target_ext == "webp":
                    if lossless_webp:
                        save_kwargs = {"lossless": True}
                    else:
                        quality = max(1, min(quality, 95))
                        save_kwargs = {"quality": quality}

                elif target_ext == "avif":
                    quality = max(1, min(quality, 95))
                    save_kwargs = {"quality": quality}

                pil_format = IMAGE_FORMATS.get(target_ext, target_ext.upper())
                img.save(str(output_path), format=pil_format, **save_kwargs)

                if progress_cb:
                    progress_cb(100)
                return None

        except UnidentifiedImageError as e:
            raise RuntimeError(
                t("Не удалось открыть изображение: {name}").format(name=input_path.name)
            ) from e
        except OSError as e:
            raise RuntimeError(
                t("Ошибка при сохранении {name}: {error}").format(
                    name=output_path.name, error=e
                )
            ) from e
