"""Таблица энкодеров ffmpeg и проверка их работоспособности на этой машине.

`ffmpeg -encoders` перечисляет всё, что скомпилировано в сборку, независимо от
установленного железа, поэтому единственный достоверный признак — пробное
кодирование нескольких кадров.
"""
from __future__ import annotations

import subprocess
import sys

CODECS: tuple[str, ...] = ("h264", "h265", "av1")
ACCELS: tuple[str, ...] = ("cpu", "amd", "nvidia", "intel")
GPU_ACCELS: tuple[str, ...] = ("amd", "nvidia", "intel")

ENCODER_MATRIX: dict[tuple[str, str], str] = {
    ("h264", "cpu"): "libx264",
    ("h264", "amd"): "h264_amf",
    ("h264", "nvidia"): "h264_nvenc",
    ("h264", "intel"): "h264_qsv",
    ("h265", "cpu"): "libx265",
    ("h265", "amd"): "hevc_amf",
    ("h265", "nvidia"): "hevc_nvenc",
    ("h265", "intel"): "hevc_qsv",
    ("av1", "cpu"): "libsvtav1",
    ("av1", "amd"): "av1_amf",
    ("av1", "nvidia"): "av1_nvenc",
    ("av1", "intel"): "av1_qsv",
}

PROBE_TIMEOUT_S = 20


def combo_key(codec: str, accel: str) -> str:
    """Ключ комбинации для множества рабочих энкодеров."""
    return f"{codec}:{accel}"


def encoder_name(codec: str, accel: str) -> str:
    """Имя энкодера ffmpeg для пары кодек+ускорение."""
    try:
        return ENCODER_MATRIX[(codec, accel)]
    except KeyError:
        raise ValueError(f"Unknown codec/accel pair: {codec}/{accel}") from None


def resolve_accel(accel: str, codec: str, working: set[str]) -> str:
    """Ускорение, если оно доступно для этого кодека, иначе процессор."""
    if combo_key(codec, accel) in working:
        return accel
    return "cpu"


def _probe_encoder(ffmpeg_path: str, encoder: str) -> bool:
    creationflags = 0
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    cmd = [
        ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "testsrc2=duration=0.1:size=320x240:rate=10",
        "-c:v", encoder, "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=PROBE_TIMEOUT_S,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def probe_all(ffmpeg_path: str) -> set[str]:
    """Рабочие комбинации. Вендор проверяется по H.264: провал — остальные его
    кодеки не пробуем (экономит секунды на машинах без нужного GPU)."""
    working: set[str] = set()
    for codec in CODECS:
        if _probe_encoder(ffmpeg_path, encoder_name(codec, "cpu")):
            working.add(combo_key(codec, "cpu"))
    for accel in GPU_ACCELS:
        if not _probe_encoder(ffmpeg_path, encoder_name("h264", accel)):
            continue
        working.add(combo_key("h264", accel))
        for codec in ("h265", "av1"):
            if _probe_encoder(ffmpeg_path, encoder_name(codec, accel)):
                working.add(combo_key(codec, accel))
    return working
