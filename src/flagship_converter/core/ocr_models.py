"""Модели распознавания текста (OCR) по языкам.

Единый источник правды для приложения и сборки: document.py берёт отсюда пути к
моделям внутри docling_models, build.py — что скачать и что проверить в бандле.
Добавить язык = добавить запись в OCR_LANGUAGES (модели — из репозитория RapidOCR).
Модуль без тяжёлых импортов: его импортирует build.py.
"""
from __future__ import annotations

from dataclasses import dataclass

MODELSCOPE_BASE = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.6.0"
RAPIDOCR_DIR = "RapidOcr"


@dataclass(frozen=True)
class OcrModelFile:
    """Файл модели: путь относительно docling_models/RapidOcr, как в репозитории RapidOCR."""

    path: str
    sha256: str

    @property
    def url(self) -> str:
        return f"{MODELSCOPE_BASE}/{self.path}"


@dataclass(frozen=True)
class OcrLanguage:
    """Модель распознавания строк и её словарь символов."""

    rec_model: OcrModelFile
    rec_keys: OcrModelFile


OCR_LANGUAGES: dict[str, OcrLanguage] = {
    # PP-OCRv5 eslav: русский, украинский, белорусский, латиница и цифры.
    "eslav": OcrLanguage(
        rec_model=OcrModelFile(
            "onnx/PP-OCRv5/rec/eslav_PP-OCRv5_rec_mobile_infer.onnx",
            "08705d6721849b1347d26187f15a5e362c431963a2a62bfff4feac578c489aab",
        ),
        rec_keys=OcrModelFile(
            "paddle/PP-OCRv5/rec/eslav_PP-OCRv5_rec_mobile_infer/ppocrv5_eslav_dict.txt",
            "3e95f1581557162870cacdba5af91a4c6be2890710d395b0c3c7578e7ee5e6eb",
        ),
    ),
}
DEFAULT_OCR_LANGUAGE = "eslav"
