"""Build the Windows executable with bundled local conversion tools."""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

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
        "RapidOcr/torch/PP-OCRv4/det/ch_PP-OCRv4_det_infer.pth",
        "RapidOcr/torch/PP-OCRv4/cls/ch_ptocr_mobile_v2.0_cls_infer.pth",
        "RapidOcr/torch/PP-OCRv4/rec/ch_PP-OCRv4_rec_infer.pth",
        "RapidOcr/paddle/PP-OCRv4/rec/ch_PP-OCRv4_rec_infer/ppocr_keys_v1.txt",
    ],
}

# Модели, которые приложение не загружает: code/formula enrichment и классификация
# картинок не включаются, таблицы идут в режиме ACCURATE (сторож в tests/test_build.py).
# onnx-модели RapidOcr остаются намеренно: если в окружении появится onnxruntime,
# docling сам переключится на onnx-движок.
UNUSED_MODEL_DIRS: tuple[str, ...] = (
    "docling-project--CodeFormulaV2",
    "docling-project--DocumentFigureClassifier-v2.0",
    "docling-project--docling-models/model_artifacts/tableformer/fast",
)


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
    print("Build complete. See dist/FlagshipConverter.")


if __name__ == "__main__":
    main()
