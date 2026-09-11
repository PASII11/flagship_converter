"""build.py: модели docling, чистка и проверка бандла (модуль в корне — грузим по пути)."""
import hashlib
import importlib.util
import shutil
from pathlib import Path

import pytest

from flagship_converter.core.ocr_models import OcrLanguage, OcrModelFile

_BUILD_PATH = Path(__file__).resolve().parents[1] / "build.py"
_spec = importlib.util.spec_from_file_location("build", _BUILD_PATH)
build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build)


def _touch(path: Path, size: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    return path


def _make_models(models_dir: Path) -> None:
    """Все файлы из DOCLING_MODEL_FILES — как после успешной загрузки."""
    for files in build.DOCLING_MODEL_FILES.values():
        for rel in files:
            _touch(models_dir / rel)


def _record_runs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[str], dict]]:
    calls: list[tuple[list[str], dict]] = []

    def fake_run(cmd, **kwargs):
        calls.append((list(cmd), kwargs))

    monkeypatch.setattr(build.subprocess, "run", fake_run)
    return calls


def test_missing_models_complete_tree(tmp_path):
    _make_models(tmp_path)
    assert build._missing_models(tmp_path) == []


def test_missing_models_empty_dir(tmp_path):
    assert build._missing_models(tmp_path) == ["layout", "tableformer", "rapidocr"]


def test_missing_models_without_rapidocr(tmp_path):
    _make_models(tmp_path)
    shutil.rmtree(tmp_path / "RapidOcr")
    assert build._missing_models(tmp_path) == ["rapidocr"]


def test_missing_models_counts_single_missing_file(tmp_path):
    _make_models(tmp_path)
    (tmp_path / "RapidOcr/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_infer.onnx").unlink()
    assert build._missing_models(tmp_path) == ["rapidocr"]


def test_ensure_models_skips_download_when_complete(tmp_path, monkeypatch):
    calls = _record_runs(monkeypatch)
    _make_models(tmp_path / "docling_models")

    result = build._ensure_docling_models(tmp_path)

    assert result == tmp_path / "docling_models"
    assert calls == []


def test_ensure_models_downloads_only_missing(tmp_path, monkeypatch):
    calls = _record_runs(monkeypatch)
    models_dir = tmp_path / "docling_models"
    _make_models(models_dir)
    shutil.rmtree(models_dir / "RapidOcr")

    build._ensure_docling_models(tmp_path)

    assert len(calls) == 1
    cmd, kwargs = calls[0]
    start = cmd.index("download") + 1
    end = cmd.index("--output-dir")
    assert cmd[start:end] == ["rapidocr"]
    assert cmd[end + 1] == str(models_dir)
    assert kwargs.get("check") is True


def _make_unused_models(models_dir: Path) -> None:
    """Модели и мусор загрузчика, которых в бандле быть не должно."""
    _touch(models_dir / "docling-project--CodeFormulaV2/model.safetensors")
    _touch(models_dir / "docling-project--DocumentFigureClassifier-v2.0/model.onnx")
    _touch(
        models_dir
        / "docling-project--docling-models/model_artifacts/tableformer/fast"
        / "tableformer_fast.safetensors"
    )
    _touch(models_dir / "docling-project--docling-layout-heron/.cache/huggingface/x.lock")
    _touch(models_dir / "RapidOcr/torch/PP-OCRv4/det/partial.pth.incomplete")


def test_prune_model_junk_removes_unused_models(tmp_path):
    _make_models(tmp_path)
    _make_unused_models(tmp_path)

    build._prune_model_junk(tmp_path)

    assert not (tmp_path / "docling-project--CodeFormulaV2").exists()
    assert not (tmp_path / "docling-project--DocumentFigureClassifier-v2.0").exists()
    assert not (
        tmp_path / "docling-project--docling-models/model_artifacts/tableformer/fast"
    ).exists()
    assert list(tmp_path.rglob(".cache")) == []
    assert list(tmp_path.rglob("*.incomplete")) == []


def test_prune_model_junk_keeps_used_models(tmp_path):
    _make_models(tmp_path)
    _make_unused_models(tmp_path)
    onnx_model = _touch(tmp_path / "RapidOcr/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_infer.onnx")

    build._prune_model_junk(tmp_path)

    assert build._missing_models(tmp_path) == []
    assert onnx_model.exists()


def _make_internal(root: Path) -> Path:
    """Мини-копия dist/FlagshipConverter: _internal с файлами разработки и рантайма."""
    internal = root / "FlagshipConverter" / "_internal"
    _touch(root / "FlagshipConverter" / "version.txt")
    sizes = {
        # файлы разработки — должны быть удалены
        "torch/include/ATen/core.h": 10,
        "torch/lib/torch_cpu.lib": 20,
        "torch/bin/protoc.exe": 7,
        "pymupdf/mupdf-devel/include/mupdf.h": 4,
        "pymupdf/mupdf-devel/lib/mupdfcpp64.lib": 6,
        "rapidocr/models/ch_PP-OCRv4_det_infer.pth": 8,
        "numpy/_core/lib/npymath.lib": 9,
        # рантайм — должно остаться
        "torch/lib/torch_cpu.dll": 5,
        "torch/bin/torch_shm_manager.exe": 3,
        "pymupdf/_mupdf.pyd": 2,
        "rapidocr/__init__.py": 1,
        "rapidocr/config.yaml": 1,
    }
    for rel, size in sizes.items():
        _touch(internal / rel, size)
    return internal


def test_prune_dist_removes_dev_only_files(tmp_path):
    internal = _make_internal(tmp_path)

    freed = build._prune_dist(internal)

    for rel in (
        "torch/include",
        "torch/lib/torch_cpu.lib",
        "torch/bin/protoc.exe",
        "pymupdf/mupdf-devel",
        "rapidocr/models",
        "numpy/_core/lib/npymath.lib",
    ):
        assert not (internal / rel).exists(), rel
    assert freed == 10 + 20 + 7 + 4 + 6 + 8 + 9


def test_prune_dist_keeps_runtime_files(tmp_path):
    internal = _make_internal(tmp_path)

    build._prune_dist(internal)

    for rel in (
        "torch/lib/torch_cpu.dll",
        "torch/bin/torch_shm_manager.exe",
        "pymupdf/_mupdf.pyd",
        "rapidocr/__init__.py",
        "rapidocr/config.yaml",
    ):
        assert (internal / rel).is_file(), rel
    assert (internal.parent / "version.txt").is_file()


def test_prune_dist_tolerates_missing_paths(tmp_path):
    internal = tmp_path / "_internal"
    internal.mkdir()

    assert build._prune_dist(internal) == 0


def _make_bundle(internal: Path) -> None:
    """Полный бандл: модели docling и языков OCR в docling_models, бинарники в корне."""
    _make_models(internal / "docling_models")
    for model_file in build._ocr_model_files(build.OCR_LANGUAGES):
        _touch(internal / "docling_models" / "RapidOcr" / model_file.path)
    for name in build.BUNDLED_BINARIES:
        _touch(internal / name)


def test_verify_bundle_accepts_complete_bundle(tmp_path):
    _make_bundle(tmp_path)
    build._verify_bundle(tmp_path)


def test_verify_bundle_reports_missing_model(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "docling_models/RapidOcr/onnx/PP-OCRv4/det/ch_PP-OCRv4_det_infer.onnx").unlink()

    with pytest.raises(RuntimeError, match="ch_PP-OCRv4_det_infer.onnx"):
        build._verify_bundle(tmp_path)


def test_verify_bundle_reports_missing_binary(tmp_path):
    _make_bundle(tmp_path)
    (tmp_path / "ffmpeg.exe").unlink()

    with pytest.raises(RuntimeError, match="ffmpeg.exe"):
        build._verify_bundle(tmp_path)


def test_docling_defaults_match_build_assumptions():
    """Сторож: build.py оставляет только модели, которые docling грузит по умолчанию."""
    from docling.cli.models import _AvailableModels
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.models.stages.ocr.rapid_ocr_model import RapidOcrModel

    hint = "docling сменил дефолты: сверить DOCLING_MODEL_FILES и UNUSED_MODEL_DIRS в build.py"
    options = PdfPipelineOptions()
    assert options.table_structure_options.mode == TableFormerMode.ACCURATE, hint
    assert options.do_picture_classification is False, hint
    layout_folder = options.layout_options.model_spec.model_repo_folder
    assert layout_folder == "docling-project--docling-layout-heron", hint

    assert RapidOcrModel._model_repo_folder == "RapidOcr", hint
    onnx_models = RapidOcrModel._default_models["onnxruntime"]
    keys = ("det_model_path", "cls_model_path")
    expected = {f"RapidOcr/{onnx_models[key]['path']}" for key in keys}
    assert set(build.DOCLING_MODEL_FILES["rapidocr"]) == expected, hint

    # OCR настроен явно (document._ocr_options) — движок onnxruntime должен быть установлен.
    assert importlib.util.find_spec("onnxruntime") is not None, hint
    # Ключи манифеста уходят в CLI docling как имена моделей.
    assert set(build.DOCLING_MODEL_FILES) <= {m.value for m in _AvailableModels}, hint


MODEL_BYTES = b"fake-model"
KEYS_BYTES = b"fake-keys"


def _put(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _fake_languages() -> dict[str, OcrLanguage]:
    """Реестр из одного языка с SHA-256 тестовых байт."""
    return {
        "xx": OcrLanguage(
            rec_model=OcrModelFile("onnx/xx/rec.onnx", hashlib.sha256(MODEL_BYTES).hexdigest()),
            rec_keys=OcrModelFile("paddle/xx/keys.txt", hashlib.sha256(KEYS_BYTES).hexdigest()),
        )
    }


def _serve(monkeypatch: pytest.MonkeyPatch, payloads: dict[str, bytes]) -> list[str]:
    """Подменить загрузку: URL → байты; вернуть список скачанных URL."""
    fetched: list[str] = []

    def fake_download(url: str, dest: Path) -> None:
        fetched.append(url)
        dest.write_bytes(payloads[url])

    monkeypatch.setattr(build, "_download", fake_download)
    return fetched


def test_ensure_ocr_models_skips_valid_files(tmp_path, monkeypatch):
    languages = _fake_languages()
    lang = languages["xx"]
    _put(tmp_path / "RapidOcr" / lang.rec_model.path, MODEL_BYTES)
    _put(tmp_path / "RapidOcr" / lang.rec_keys.path, KEYS_BYTES)
    fetched = _serve(monkeypatch, {})

    build._ensure_ocr_models(tmp_path, languages)

    assert fetched == []


def test_ensure_ocr_models_downloads_missing_file(tmp_path, monkeypatch):
    languages = _fake_languages()
    lang = languages["xx"]
    _put(tmp_path / "RapidOcr" / lang.rec_keys.path, KEYS_BYTES)
    fetched = _serve(monkeypatch, {lang.rec_model.url: MODEL_BYTES})

    build._ensure_ocr_models(tmp_path, languages)

    assert fetched == [lang.rec_model.url]
    assert (tmp_path / "RapidOcr" / lang.rec_model.path).read_bytes() == MODEL_BYTES
    assert list(tmp_path.rglob("*.part")) == []


def test_ensure_ocr_models_replaces_corrupted_file(tmp_path, monkeypatch):
    languages = _fake_languages()
    lang = languages["xx"]
    _put(tmp_path / "RapidOcr" / lang.rec_model.path, b"corrupted")
    _put(tmp_path / "RapidOcr" / lang.rec_keys.path, KEYS_BYTES)
    fetched = _serve(monkeypatch, {lang.rec_model.url: MODEL_BYTES})

    build._ensure_ocr_models(tmp_path, languages)

    assert fetched == [lang.rec_model.url]
    assert (tmp_path / "RapidOcr" / lang.rec_model.path).read_bytes() == MODEL_BYTES


def test_ensure_ocr_models_rejects_bad_download(tmp_path, monkeypatch):
    languages = _fake_languages()
    lang = languages["xx"]
    _put(tmp_path / "RapidOcr" / lang.rec_keys.path, KEYS_BYTES)
    _serve(monkeypatch, {lang.rec_model.url: b"tampered"})

    with pytest.raises(RuntimeError, match="Checksum mismatch"):
        build._ensure_ocr_models(tmp_path, languages)

    assert not (tmp_path / "RapidOcr" / lang.rec_model.path).exists()
    assert list(tmp_path.rglob("*.part")) == []


def test_prune_model_junk_removes_unused_ocr_models(tmp_path):
    _make_models(tmp_path)
    for rel in (
        "RapidOcr/torch/PP-OCRv4/det/ch_PP-OCRv4_det_infer.pth",
        "RapidOcr/onnx/PP-OCRv4/rec/ch_PP-OCRv4_rec_infer.onnx",
        "RapidOcr/paddle/PP-OCRv4/rec/ch_PP-OCRv4_rec_infer/ppocr_keys_v1.txt",
    ):
        _touch(tmp_path / rel)

    build._prune_model_junk(tmp_path)

    for rel in ("RapidOcr/torch", "RapidOcr/onnx/PP-OCRv4/rec", "RapidOcr/paddle/PP-OCRv4"):
        assert not (tmp_path / rel).exists(), rel


def test_prune_model_junk_keeps_ocr_language_models_and_font(tmp_path):
    _make_models(tmp_path)
    kept = [_touch(tmp_path / "RapidOcr/fonts/FZYTK.TTF")]
    for model_file in build._ocr_model_files(build.OCR_LANGUAGES):
        kept.append(_touch(tmp_path / "RapidOcr" / model_file.path))

    build._prune_model_junk(tmp_path)

    assert build._missing_models(tmp_path) == []
    for path in kept:
        assert path.exists(), path


def test_verify_bundle_reports_missing_ocr_language_model(tmp_path):
    _make_bundle(tmp_path)
    eslav = build.OCR_LANGUAGES["eslav"].rec_model
    (tmp_path / "docling_models" / "RapidOcr" / eslav.path).unlink()

    with pytest.raises(RuntimeError, match="eslav_PP-OCRv5_rec_mobile_infer.onnx"):
        build._verify_bundle(tmp_path)
