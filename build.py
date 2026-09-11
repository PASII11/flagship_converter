"""Build the Windows executable with bundled local conversion tools."""
from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import urllib.request
from collections.abc import Mapping
from pathlib import Path

from flagship_converter.core.ocr_models import (
    OCR_LANGUAGES,
    RAPIDOCR_DIR,
    OcrLanguage,
    OcrModelFile,
)

DATA_SEP = ";" if os.name == "nt" else ":"

# Модели docling, которые реально загружает приложение, и файлы, по которым
# проверяется их наличие (пути относительно папки моделей). Ключ — имя модели
# в CLI `docling-tools models download`. Сверяется с дефолтами docling в
# tests/test_build.py.
DOCLING_MODEL_FILES: dict[str, list[str]] = {
    "layout": [
        "docling-project--docling-layout-heron/model.safetensors",
        "docling-project--docling-layout-heron/config.json",
        "docling-project--docling-layout-heron/preprocessor_config.json",
    ],
    "tableformer": [
        "docling-project--docling-models/model_artifacts/tableformer/accurate/"
        "tableformer_accurate.safetensors",
        "docling-project--docling-models/model_artifacts/tableformer/accurate/tm_config.json",
    ],
    "rapidocr": [
        "RapidOcr/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_infer.onnx",
        "RapidOcr/onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_infer.onnx",
    ],
}

# Модели, которые приложение не загружает: code/formula enrichment и классификация
# картинок не включаются, таблицы идут в режиме ACCURATE (сторож в tests/test_build.py).
# OCR работает через onnxruntime с моделями языков из core/ocr_models.py, поэтому
# torch-модели RapidOCR и китайская модель распознавания со словарём не нужны.
UNUSED_MODEL_DIRS: tuple[str, ...] = (
    "docling-project--CodeFormulaV2",
    "docling-project--DocumentFigureClassifier-v2.0",
    "docling-project--docling-models/model_artifacts/tableformer/fast",
    "RapidOcr/torch",
    "RapidOcr/onnx/PP-OCRv4/rec",
    "RapidOcr/paddle/PP-OCRv4",
)

# Файлы разработки и дубль моделей в собранном бандле (пути относительно
# _internal): при работе приложения их не открывает ни Windows, ни Python.
# Заголовки C++ читает только компилятор, .lib — только линкер, protoc —
# инструмент сборки; rapidocr/models дублирует docling_models/RapidOcr.
DIST_PRUNE_DIRS: tuple[str, ...] = ("torch/include", "pymupdf/mupdf-devel", "rapidocr/models")
DIST_PRUNE_GLOBS: tuple[str, ...] = ("**/*.lib", "torch/bin/protoc*.exe")

# Внешние утилиты, которые build.py кладёт в корень _internal.
BUNDLED_BINARIES: tuple[str, ...] = ("ffmpeg.exe", "wkhtmltopdf.exe")


def _required_binary(name: str, default_paths: list[Path] | None = None) -> Path:
    found = shutil.which(name)
    if found:
        return Path(found)

    for candidate in default_paths or []:
        if candidate.exists():
            return candidate

    raise FileNotFoundError(f"Required binary was not found: {name}")


def _package_dir(package: str) -> Path:
    spec = importlib.util.find_spec(package)
    if not spec or not spec.origin:
        raise RuntimeError(f"Required package is not importable: {package}")
    return Path(spec.origin).resolve().parent


def _missing_models(models_dir: Path) -> list[str]:
    """Модели из DOCLING_MODEL_FILES, у которых нет хотя бы одного файла."""
    return [
        name
        for name, files in DOCLING_MODEL_FILES.items()
        if not all((models_dir / rel).is_file() for rel in files)
    ]


def _ensure_docling_models(build_dir: Path) -> Path:
    """Докачать недостающие модели штатным загрузчиком docling.

    Проверка идёт по файлам, а не по «папка не пуста»: иначе модель, добавленная
    в набор после первой загрузки (так случилось с RapidOCR), не докачивается.
    """
    models_dir = build_dir / "docling_models"
    missing = _missing_models(models_dir)
    if not missing:
        return models_dir

    models_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "docling.cli.tools",
            "models",
            "download",
            *missing,
            "--output-dir",
            str(models_dir),
        ],
        check=True,
    )
    return models_dir


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url: str, dest: Path) -> None:
    """Скачать url в dest, перезаписывая файл."""
    with urllib.request.urlopen(url, timeout=60) as response, dest.open("wb") as fh:
        shutil.copyfileobj(response, fh)


def _ocr_model_files(languages: Mapping[str, OcrLanguage]) -> list[OcrModelFile]:
    """Все файлы моделей языков OCR: модель распознавания и её словарь."""
    return [f for lang in languages.values() for f in (lang.rec_model, lang.rec_keys)]


def _ensure_ocr_models(
    models_dir: Path, languages: Mapping[str, OcrLanguage] = OCR_LANGUAGES
) -> None:
    """Докачать модели языков OCR из реестра и проверить их SHA-256.

    Файл с неверным хэшем перекачивается; при несовпадении после загрузки сборка
    падает, а недокачанный .part не остаётся.
    """
    for model_file in _ocr_model_files(languages):
        target = models_dir / RAPIDOCR_DIR / model_file.path
        if target.is_file() and _sha256(target) == model_file.sha256:
            continue
        print(f"  downloading {model_file.path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".part")
        try:
            _download(model_file.url, partial)
            if _sha256(partial) != model_file.sha256:
                raise RuntimeError(f"Checksum mismatch for {model_file.url}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)


def _prune_model_junk(models_dir: Path) -> None:
    """Удалить служебный мусор загрузчика HuggingFace и неиспользуемые модели.

    .cache/huggingface хранит блокировки и недокачанные файлы с именами
    длиннее MAX_PATH — они роняют компиляцию Inno Setup.
    """
    for cache_dir in list(models_dir.rglob(".cache")):
        shutil.rmtree(cache_dir, ignore_errors=True)
    for leftover in list(models_dir.rglob("*.incomplete")):
        leftover.unlink(missing_ok=True)
    for rel in UNUSED_MODEL_DIRS:
        shutil.rmtree(models_dir / rel, ignore_errors=True)


def _tree_size(path: Path) -> int:
    """Размер файла или суммарный размер файлов папки в байтах."""
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _prune_dist(internal_dir: Path) -> int:
    """Удалить из собранного бандла файлы разработки; вернуть освобождённые байты.

    Отсутствующие пути пропускаются — состав пакетов меняется от версии к версии.
    """
    targets = [internal_dir / rel for rel in DIST_PRUNE_DIRS]
    for pattern in DIST_PRUNE_GLOBS:
        targets.extend(p for p in internal_dir.glob(pattern) if p.is_file())

    freed = 0
    for target in targets:
        if not target.exists():
            continue
        size = _tree_size(target)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        freed += size
        print(f"  pruned {target.relative_to(internal_dir)} ({size / 2**20:.1f} MB)")
    return freed


def _verify_bundle(internal_dir: Path) -> None:
    """Упасть, если в бандле нет файлов, без которых конвертация не работает."""
    required = [
        Path("docling_models") / rel
        for files in DOCLING_MODEL_FILES.values()
        for rel in files
    ]
    required += [
        Path("docling_models") / RAPIDOCR_DIR / f.path for f in _ocr_model_files(OCR_LANGUAGES)
    ]
    required += [Path(name) for name in BUNDLED_BINARIES]
    missing = [str(rel) for rel in required if not (internal_dir / rel).is_file()]
    if missing:
        raise RuntimeError("Bundle is missing required files:\n  " + "\n  ".join(missing))


def main() -> None:
    build_dir = Path("build_tools")
    build_dir.mkdir(exist_ok=True)

    ffmpeg_path = _required_binary("ffmpeg")
    wkhtml_path = _required_binary(
        "wkhtmltopdf",
        [
            Path(r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe"),
            Path(r"C:\Program Files (x86)\wkhtmltopdf\bin\wkhtmltopdf.exe"),
        ],
    )

    shutil.copy2(ffmpeg_path, build_dir / "ffmpeg.exe")
    shutil.copy2(wkhtml_path, build_dir / "wkhtmltopdf.exe")

    rapid_dir = _package_dir("rapidocr")
    docling_models_dir = _ensure_docling_models(build_dir)
    _ensure_ocr_models(docling_models_dir)
    _prune_model_junk(docling_models_dir)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--name=FlagshipConverter",
        "--windowed",
        f"--add-binary={build_dir / 'ffmpeg.exe'}{DATA_SEP}.",
        f"--add-binary={build_dir / 'wkhtmltopdf.exe'}{DATA_SEP}.",
        f"--add-data={rapid_dir}{DATA_SEP}rapidocr",
        f"--add-data={docling_models_dir}{DATA_SEP}docling_models",
        "--collect-all=docling",
        "--collect-all=docling_parse",
        "--collect-all=docling_core",
        "--collect-all=huggingface_hub",
        "--collect-all=pypdfium2",
        "--collect-all=pdf2docx",
        "--collect-all=fitz",
        "--collect-all=pymupdf",
        "--collect-all=torch",
        "--collect-all=spacy",
        "--collect-all=transformers",
        "--collect-all=pydantic",
        "--collect-all=onnxruntime",
        "--hidden-import=torch",
        "--hidden-import=rapidocr",
        "--copy-metadata=docling",
        "--copy-metadata=docling-core",
        "--copy-metadata=docling-ibm-models",
        "--copy-metadata=docling-parse",
        "--copy-metadata=pypdfium2",
        "--copy-metadata=pdf2docx",
        "--copy-metadata=torch",
        "--copy-metadata=torchvision",
        "src/flagship_converter/app.py",
    ]

    subprocess.run(cmd, check=True)

    internal_dir = Path("dist") / "FlagshipConverter" / "_internal"
    freed = _prune_dist(internal_dir)
    _verify_bundle(internal_dir)
    bundle_size = _tree_size(internal_dir.parent)
    print(f"Pruned {freed / 2**20:.0f} MB; bundle size {bundle_size / 2**20:.0f} MB.")
    print("Build complete. See dist/FlagshipConverter.")


if __name__ == "__main__":
    main()
