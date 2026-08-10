"""Кэш и фоновая проба доступных энкодеров."""
import json
from unittest.mock import patch

import pytest
from PySide6.QtCore import QSettings, QThreadPool
from PySide6.QtWidgets import QApplication

from flagship_converter.ui import encoder_registry as reg_mod
from flagship_converter.ui.encoder_registry import EncoderRegistry


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def qs(tmp_path):
    return QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)


def test_cpu_only_before_probe(app, qs):
    r = EncoderRegistry(settings=qs)
    assert r.working() == {"h264:cpu", "h265:cpu", "av1:cpu"}


def test_valid_cache_skips_probe(app, qs):
    with patch.object(reg_mod, "_fingerprint", return_value="fp1"):
        qs.setValue(
            "encoder_probe",
            json.dumps({"fingerprint": "fp1", "working": ["h264:cpu", "h264:amd"]}),
        )
        with patch.object(reg_mod, "probe_all") as probe:
            r = EncoderRegistry(settings=qs)
            r.start()
            QThreadPool.globalInstance().waitForDone(3000)
            probe.assert_not_called()
        assert r.working() == {"h264:cpu", "h264:amd"}


def test_stale_fingerprint_triggers_probe(app, qs):
    qs.setValue(
        "encoder_probe",
        json.dumps({"fingerprint": "old", "working": ["h264:cpu"]}),
    )
    with patch.object(reg_mod, "_fingerprint", return_value="new"):
        with patch.object(reg_mod, "get_ffmpeg_path", return_value="ffmpeg"):
            with patch.object(
                reg_mod, "probe_all", return_value={"h264:cpu", "h264:amd"}
            ):
                r = EncoderRegistry(settings=qs)
                fired = []
                r.updated.connect(lambda: fired.append(1))
                r._run_probe()  # синхронно, без потока
    assert r.working() == {"h264:cpu", "h264:amd"}
    assert fired == [1]
    saved = json.loads(str(qs.value("encoder_probe")))
    assert saved["fingerprint"] == "new"
    assert sorted(saved["working"]) == ["h264:amd", "h264:cpu"]


def test_broken_cache_ignored(app, qs):
    qs.setValue("encoder_probe", "{not json")
    with patch.object(reg_mod, "_fingerprint", return_value="fp"):
        with patch.object(reg_mod, "get_ffmpeg_path", return_value="ffmpeg"):
            with patch.object(reg_mod, "probe_all", return_value={"h264:cpu"}) as probe:
                r = EncoderRegistry(settings=qs)
                r.start()
                QThreadPool.globalInstance().waitForDone(3000)
                probe.assert_called()
