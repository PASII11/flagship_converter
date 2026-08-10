"""Какие энкодеры реально работают на этой машине: кэш + фоновая проба."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSettings, QThreadPool, Signal

from flagship_converter.core.converters.media import get_ffmpeg_path
from flagship_converter.core.encoders import CODECS, combo_key, probe_all

CACHE_KEY = "encoder_probe"


def _cpu_only() -> set[str]:
    return {combo_key(codec, "cpu") for codec in CODECS}


def _fingerprint() -> str:
    """Отпечаток бинарника ffmpeg: размер и время правки."""
    try:
        stat = Path(get_ffmpeg_path()).stat()
    except (OSError, RuntimeError):
        return ""
    return f"{stat.st_size}-{int(stat.st_mtime)}"


class _ProbeTask(QRunnable):
    def __init__(self, registry: EncoderRegistry) -> None:
        super().__init__()
        self._registry = registry

    def run(self) -> None:
        self._registry._run_probe()


class EncoderRegistry(QObject):
    """Множество рабочих комбинаций кодек+ускорение с кэшем в настройках."""

    updated = Signal()

    def __init__(
        self, settings: QSettings | None = None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._settings = settings or QSettings("Flagship", "FlagshipConverter")
        self._working: set[str] = _cpu_only()
        self._loaded_from_cache = False
        self._load_cache()

    def working(self) -> set[str]:
        return set(self._working)

    def _load_cache(self) -> None:
        raw = self._settings.value(CACHE_KEY)
        if not raw:
            return
        try:
            data = json.loads(str(raw))
            fingerprint = str(data["fingerprint"])
            working = {str(item) for item in data["working"]}
        except (json.JSONDecodeError, KeyError, TypeError):
            return
        if fingerprint and fingerprint == _fingerprint():
            self._working = working or _cpu_only()
            self._loaded_from_cache = True

    def start(self) -> None:
        """Если кэш неактуален — запустить пробу в фоне."""
        if self._loaded_from_cache:
            return
        QThreadPool.globalInstance().start(_ProbeTask(self))

    def _run_probe(self) -> None:
        try:
            ffmpeg = get_ffmpeg_path()
        except RuntimeError:
            return
        working = probe_all(ffmpeg)
        if not working:
            return
        self._working = working
        self._settings.setValue(
            CACHE_KEY,
            json.dumps({"fingerprint": _fingerprint(), "working": sorted(working)}),
        )
        self._settings.sync()
        self.updated.emit()
