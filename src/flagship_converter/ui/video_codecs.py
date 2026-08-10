"""Стабильные идентификаторы кодека и ускорения видео.

Отображаемый текст переводится в UI через i18n.t(...); здесь только
идентификаторы, русские исходные подписи и миграция старых значений.
"""
from __future__ import annotations

VIDEO_CODEC_IDS: list[str] = ["h264", "h265", "av1"]
VIDEO_ACCEL_IDS: list[str] = ["cpu", "amd", "nvidia", "intel"]
DEFAULT_VIDEO_CODEC = "h264"
DEFAULT_VIDEO_ACCEL = "cpu"

VIDEO_CODEC_LABELS: dict[str, str] = {
    "h264": "H.264",
    "h265": "H.265 (HEVC)",
    "av1": "AV1",
}

VIDEO_ACCEL_LABELS: dict[str, str] = {
    "cpu": "Процессор",
    "amd": "AMD (AMF)",
    "nvidia": "NVIDIA (NVENC)",
    "intel": "Intel (QSV)",
}

# Раньше одно поле «кодек» хранило бэкенд рендера: auto/amd/nvidia/intel
# (и их подписи). Кодеком тогда всегда был H.264.
_LEGACY_ACCEL_VALUES: dict[str, str] = {
    "auto": "cpu",
    "cpu": "cpu",
    "amd": "amd",
    "nvidia": "nvidia",
    "intel": "intel",
    "Авто (CPU x264)": "cpu",
    "AMD (AMF)": "amd",
    "NVIDIA (NVENC)": "nvidia",
    "Intel (QSV)": "intel",
}


def migrate_video_codec(value: str) -> str:
    """Новые значения проходят как есть, старые (бэкенды) дают H.264."""
    if value in VIDEO_CODEC_IDS:
        return value
    return DEFAULT_VIDEO_CODEC


def migrate_video_accel(value: str) -> str:
    """Ускорение из нового значения либо из старого поля кодека."""
    if value in VIDEO_ACCEL_IDS:
        return value
    if value in _LEGACY_ACCEL_VALUES:
        return _LEGACY_ACCEL_VALUES[value]
    if "AMD" in value:
        return "amd"
    if "NVIDIA" in value:
        return "nvidia"
    if "Intel" in value:
        return "intel"
    return DEFAULT_VIDEO_ACCEL
