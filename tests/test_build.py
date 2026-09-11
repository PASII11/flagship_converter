"""build.py: модели docling, чистка и проверка бандла (модуль в корне — грузим по пути)."""
import importlib.util
import shutil
from pathlib import Path

import pytest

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
    (tmp_path / "RapidOcr/torch/PP-OCRv4/det/ch_PP-OCRv4_det_infer.pth").unlink()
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
