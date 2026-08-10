"""video_codecs: stable codec IDs and legacy display-text migration."""
from flagship_converter.ui.video_codecs import (
    DEFAULT_VIDEO_ACCEL,
    DEFAULT_VIDEO_CODEC,
    VIDEO_ACCEL_IDS,
    VIDEO_CODEC_IDS,
    migrate_video_accel,
    migrate_video_codec,
)


def test_new_ids():
    assert VIDEO_CODEC_IDS == ["h264", "h265", "av1"]
    assert VIDEO_ACCEL_IDS == ["cpu", "amd", "nvidia", "intel"]
    assert DEFAULT_VIDEO_CODEC == "h264"
    assert DEFAULT_VIDEO_ACCEL == "cpu"


def test_old_values_migrate_to_h264():
    for old in ("auto", "amd", "nvidia", "intel", "Авто (CPU x264)", "AMD (AMF)"):
        assert migrate_video_codec(old) == "h264"


def test_new_codec_values_pass_through():
    for codec in VIDEO_CODEC_IDS:
        assert migrate_video_codec(codec) == codec


def test_accel_migration():
    assert migrate_video_accel("auto") == "cpu"
    assert migrate_video_accel("Авто (CPU x264)") == "cpu"
    assert migrate_video_accel("amd") == "amd"
    assert migrate_video_accel("AMD (AMF)") == "amd"
    assert migrate_video_accel("NVIDIA (NVENC)") == "nvidia"
    assert migrate_video_accel("Intel (QSV)") == "intel"
    assert migrate_video_accel("") == "cpu"
    assert migrate_video_accel("мусор") == "cpu"


def test_accel_new_values_pass_through():
    for accel in VIDEO_ACCEL_IDS:
        assert migrate_video_accel(accel) == accel
