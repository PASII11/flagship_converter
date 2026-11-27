"""Сжатие изображений в пакете DOCX с сохранением ссылок на них."""
from __future__ import annotations

import posixpath
from collections.abc import Callable
from io import BytesIO
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from PIL import Image

from flagship_converter.core.converters.base import ConversionCancelled
from flagship_converter.core.fit import FitError, FitReport, image_has_real_alpha
from flagship_converter.i18n import t

DOCX_STEPS = ((2000, 85), (1600, 75), (1280, 65), (1024, 55), (800, 45))
CONTENT_TYPES = "[Content_Types].xml"
CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def _recompress(data: bytes, side: int, quality: int) -> tuple[bytes, str]:
    try:
        with Image.open(BytesIO(data)) as img:
            alpha = image_has_real_alpha(img)
            fmt = "PNG" if alpha else "JPEG"
            mode = "RGBA" if alpha else "RGB"
            converted = img.convert(mode)
            converted.thumbnail((side, side), Image.Resampling.LANCZOS)
            options = {"optimize": True}
            if not alpha:
                options["quality"] = quality
            with BytesIO() as buffer:
                converted.save(buffer, format=fmt, **options)
                return buffer.getvalue(), fmt
    except (OSError, Image.DecompressionBombError):
        return data, ""


def _rewrite_relationships(name: str, data: bytes, renamed: dict[str, str]) -> bytes:
    base = posixpath.dirname(posixpath.dirname(unquote(name)))
    root = etree.fromstring(data)
    changed = False
    for rel in root.iter(f"{{{REL_NS}}}Relationship"):
        target = rel.get("Target")
        if not target or rel.get("TargetMode") == "External":
            continue
        url = urlsplit(target)
        path = unquote(url.path)
        absolute = path.startswith("/")
        part = posixpath.normpath(path.lstrip("/") if absolute else posixpath.join(base, path))
        if replacement := renamed.get(part):
            new_path = (
                f"/{replacement}" if absolute else posixpath.relpath(replacement, base or ".")
            )
            rel.set("Target", urlunsplit(url._replace(path=quote(new_path, safe="/"))))
            changed = True
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True) if changed else data


def _rewrite_content_types(data: bytes, renamed: dict[str, str]) -> bytes:
    root = etree.fromstring(data)
    default_tag = f"{{{CONTENT_NS}}}Default"
    if not any(item.get("Extension", "").lower() == "jpeg" for item in root.iter(default_tag)):
        etree.SubElement(root, default_tag, Extension="jpeg", ContentType="image/jpeg")
    for item in root.iter(f"{{{CONTENT_NS}}}Override"):
        old = unquote(item.get("PartName", "")).lstrip("/")
        if replacement := renamed.get(old):
            item.set("PartName", "/" + quote(replacement, safe="/"))
            item.set("ContentType", "image/jpeg")
    return etree.tostring(root, encoding="UTF-8", xml_declaration=True)


def fit_docx(
    input_path: Path,
    output_path: Path,
    limit_bytes: int,
    cancel_cb: Callable[[], bool],
    progress_cb: Callable[[int], None] | None = None,
) -> FitReport:
    with ZipFile(input_path) as source:
        entries = source.namelist()
        media = [name for name in entries if name.startswith("word/media/")
                 and PurePosixPath(name).suffix.lower() in (".jpg", ".jpeg", ".png")]
        minimum = None
        steps = ((0, 0), *DOCX_STEPS) if media else ((0, 0),)
        for index, (side, quality) in enumerate(steps):
            if cancel_cb():
                raise ConversionCancelled()
            if progress_cb:
                progress_cb(10 + 80 * index // len(steps))
            occupied = {name.casefold() for name in entries}
            occupied.update(unquote(name).casefold() for name in entries)
            replacements: dict[str, bytes] = {}
            renamed: dict[str, str] = {}
            if side:
                for name in media:
                    if cancel_cb():
                        raise ConversionCancelled()
                    original = source.read(name)
                    data, fmt = _recompress(original, side, quality)
                    if len(data) >= len(original):
                        continue
                    replacements[name] = data
                    if name.lower().endswith(".png") and fmt == "JPEG":
                        stem = name[:-4]
                        replacement = f"{stem}.jpeg"
                        suffix = 1
                        while unquote(replacement).casefold() in occupied:
                            replacement = f"{stem}_{suffix}.jpeg"
                            suffix += 1
                        renamed[name] = replacement
                        occupied.add(unquote(replacement).casefold())

            part_names = {unquote(old): unquote(new) for old, new in renamed.items()}
            with ZipFile(output_path, "w", ZIP_DEFLATED, compresslevel=9) as output:
                for name in entries:
                    if cancel_cb():
                        raise ConversionCancelled()
                    data = replacements[name] if name in replacements else source.read(name)
                    if part_names and name.endswith(".rels"):
                        data = _rewrite_relationships(name, data, part_names)
                    elif part_names and name == CONTENT_TYPES:
                        data = _rewrite_content_types(data, part_names)
                    output.writestr(renamed.get(name, name), data)
            size = output_path.stat().st_size
            if size <= limit_bytes:
                detail = t("картинки до {px} px").format(px=side) if side else t("без потерь")
                return FitReport(size, detail=detail)
            minimum = size if minimum is None else min(minimum, size)
    raise FitError(minimum)
