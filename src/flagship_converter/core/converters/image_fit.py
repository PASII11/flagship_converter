"""Подбор качества и разрешения статичных изображений."""
from __future__ import annotations

from collections.abc import Callable
from io import BytesIO

from PIL import Image

from flagship_converter.core.converters.base import ConversionCancelled
from flagship_converter.core.fit import FitError, FitReport, image_has_real_alpha
from flagship_converter.i18n import t

IMAGE_FORMATS = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP",
                 "bmp": "BMP", "tiff": "TIFF", "avif": "AVIF"}
MIN_LONG_SIDE = 640


def fit_image(
    img: Image.Image, target_ext: str, limit_bytes: int, cancel_cb: Callable[[], bool]
) -> tuple[bytes, FitReport]:
    pil_format = IMAGE_FORMATS[target_ext]
    has_alpha = image_has_real_alpha(img)
    if has_alpha and pil_format in ("PNG", "WEBP", "AVIF"):
        img = img.convert("RGBA")
    elif pil_format == "JPEG" and img.mode not in ("RGB", "L", "CMYK"):
        img = img.convert("RGB")
    elif img.mode in ("P", "1"):
        img = img.convert("RGB")

    minimum = None

    def encode(image: Image.Image, **options: object) -> bytes:
        nonlocal minimum
        if cancel_cb():
            raise ConversionCancelled()
        with BytesIO() as buffer:
            image.save(buffer, format=pil_format, **options)
            data = buffer.getvalue()
        minimum = len(data) if minimum is None else min(minimum, len(data))
        return data

    longest = max(img.size)
    side = longest
    while True:
        scale = side / longest
        current = img if side == longest else img.resize(
            (max(1, round(img.width * scale)), max(1, round(img.height * scale))),
            Image.Resampling.LANCZOS,
        )
        best = None
        quality = None
        quantized = False
        if pil_format in ("JPEG", "WEBP", "AVIF"):
            low, high = 40, 92
            options = {"optimize": True} if pil_format == "JPEG" else {}
            while low <= high:
                candidate = (low + high) // 2
                data = encode(current, quality=candidate, **options)
                if len(data) <= limit_bytes:
                    best, quality = data, candidate
                    low = candidate + 1
                else:
                    high = candidate - 1
        elif pil_format == "PNG":
            best = encode(current, optimize=True)
            if len(best) > limit_bytes:
                method = Image.Quantize.FASTOCTREE if has_alpha else Image.Quantize.MEDIANCUT
                palette = current.convert("RGBA" if has_alpha else "RGB").quantize(256, method)
                best = encode(palette, optimize=True)
                quantized = True
        else:
            options = {"compression": "tiff_deflate"} if pil_format == "TIFF" else {}
            best = encode(current, **options)

        if best is not None and len(best) <= limit_bytes:
            details = []
            if quality is not None:
                details.append(t("качество {q}").format(q=quality))
            if side != longest:
                details.append(t("{p}% от исходного размера").format(p=round(scale * 100)))
            suggest = None
            heavy = quantized or scale < 0.75 or (quality is not None and quality < 60)
            if pil_format in ("JPEG", "PNG") and heavy:
                suggest = "webp"
            return best, FitReport(len(best), detail=", ".join(details), suggest_ext=suggest)
        if side <= MIN_LONG_SIDE:
            raise FitError(minimum)
        side = max(MIN_LONG_SIDE, int(side * 0.85))
