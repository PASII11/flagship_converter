"""Таблица энкодеров, откат ускорения и проба возможностей."""
from unittest.mock import patch

import pytest

from flagship_converter.core import encoders


def test_matrix_covers_all_pairs():
    for codec in encoders.CODECS:
        for accel in encoders.ACCELS:
            assert encoders.encoder_name(codec, accel)


def test_known_encoder_names():
    assert encoders.encoder_name("h264", "cpu") == "libx264"
    assert encoders.encoder_name("h264", "amd") == "h264_amf"
    assert encoders.encoder_name("h265", "cpu") == "libx265"
    assert encoders.encoder_name("h265", "nvidia") == "hevc_nvenc"
    assert encoders.encoder_name("av1", "cpu") == "libsvtav1"
    assert encoders.encoder_name("av1", "intel") == "av1_qsv"


def test_unknown_pair_raises():
    with pytest.raises(ValueError):
        encoders.encoder_name("vp9", "cpu")


def test_resolve_accel_keeps_available():
    working = {"h264:amd", "h264:cpu"}
    assert encoders.resolve_accel("amd", "h264", working) == "amd"


def test_resolve_accel_falls_back_to_cpu():
    working = {"h264:cpu"}
    assert encoders.resolve_accel("nvidia", "h264", working) == "cpu"
    assert encoders.resolve_accel("amd", "h265", working) == "cpu"


class _Result:
    def __init__(self, code: int) -> None:
        self.returncode = code


def test_probe_all_vendor_gating():
    """Провал h264 вендора => hevc/av1 этого вендора не пробуются."""
    calls: list[str] = []

    def fake_run(cmd, **kwargs):
        enc = cmd[cmd.index("-c:v") + 1]
        calls.append(enc)
        ok = enc.startswith("lib") or enc.endswith("_amf")
        return _Result(0 if ok else 1)

    with patch.object(encoders.subprocess, "run", side_effect=fake_run):
        working = encoders.probe_all("ffmpeg")

    assert working == {
        "h264:cpu", "h265:cpu", "av1:cpu",
        "h264:amd", "h265:amd", "av1:amd",
    }
    assert "hevc_nvenc" not in calls
    assert "av1_qsv" not in calls
    assert "h264_nvenc" in calls
    assert "h264_qsv" in calls


def test_probe_all_handles_failure():
    with patch.object(encoders.subprocess, "run", side_effect=OSError("boom")):
        assert encoders.probe_all("ffmpeg") == set()
