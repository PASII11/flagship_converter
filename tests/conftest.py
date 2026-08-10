"""Shared pytest fixtures: keep global mutable UI state deterministic across tests."""
import pytest

from flagship_converter import i18n


@pytest.fixture(autouse=True)
def _reset_language():
    i18n.set_language("ru")
    yield
    i18n.set_language("ru")


@pytest.fixture()
def encoders(tmp_path):
    """EncoderRegistry с фиксированным набором рабочих пар — без реальной пробы ffmpeg."""
    from PySide6.QtCore import QSettings

    from flagship_converter.ui.encoder_registry import EncoderRegistry

    registry = EncoderRegistry(
        settings=QSettings(str(tmp_path / "encoders.ini"), QSettings.Format.IniFormat)
    )
    registry._working = {
        "h264:cpu", "h264:amd",
        "h265:cpu", "h265:amd",
        "av1:cpu",
    }
    registry._loaded_from_cache = True
    return registry
