"""Подбор битрейта и параметров PCM для заданного размера."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from flagship_converter.core.converters.base import ConversionCancelled
from flagship_converter.core.converters.media import (
    audio_encode_args,
    get_ffmpeg_path,
    probe_media_info,
    run_ffmpeg,
)
from flagship_converter.core.fit import KB, FitError, FitReport
from flagship_converter.i18n import t

MP3_BITRATES_KBPS = (320, 256, 224, 192, 160, 128, 112, 96, 80, 64, 56, 48, 40, 32)
AUDIO_FIT_MARGIN = 0.97
MAX_FIT_ATTEMPTS = 3
PCM_STEPS = ((44100, 2), (44100, 1), (32000, 1), (22050, 1), (16000, 1))


@dataclass(frozen=True)
class AudioFitPlan:
    bitrate_kbps: int
    mono: bool
    suggest_ext: str | None


def plan_lossy_fit(
    duration_s: float, limit_bytes: int, target_ext: str, source_kbps: int | None = None
) -> AudioFitPlan:
    if duration_s <= 0:
        raise FitError()
    budget = limit_bytes * 8 * AUDIO_FIT_MARGIN / duration_s / KB
    if source_kbps:
        source_cap = next(
            (rate for rate in reversed(MP3_BITRATES_KBPS) if rate >= source_kbps),
            MP3_BITRATES_KBPS[0],
        )
        budget = min(budget, source_cap)
    for rate in MP3_BITRATES_KBPS:
        if rate <= budget:
            suggest = "m4a" if target_ext == "mp3" and rate < 96 else None
            return AudioFitPlan(rate, rate < 64, suggest)
    raise FitError(ceil(32 * KB * duration_s / (8 * AUDIO_FIT_MARGIN)))


def _pcm_steps(source_rate: int | None, source_channels: int | None) -> list[tuple[int, int]]:
    return list(dict.fromkeys(
        (min(rate, source_rate or rate), min(channels, source_channels or channels))
        for rate, channels in PCM_STEPS
    ))


def plan_pcm_fit(
    duration_s: float, limit_bytes: int, source_rate: int | None, source_channels: int | None
) -> tuple[int, int]:
    for rate, channels in _pcm_steps(source_rate, source_channels):
        minimum = ceil(duration_s * rate) * channels * 2 + 44
        if minimum <= limit_bytes:
            return rate, channels
    raise FitError(minimum)


def encode_audio_to_fit(
    input_path: Path,
    output_path: Path,
    target_ext: str,
    limit_bytes: int,
    cancel_cb: Callable[[], bool],
    progress_cb: Callable[[int], None] | None,
    strip_video: bool = False,
) -> FitReport:
    info = probe_media_info(input_path)
    command = [get_ffmpeg_path(), "-y", "-i", str(input_path)]
    if strip_video:
        command.append("-vn")
    options: list[tuple[list[str], str, str | None]] = []
    if target_ext in ("wav", "flac"):
        steps = _pcm_steps(info.sample_rate, info.channels)
        if target_ext == "wav":
            first = plan_pcm_fit(info.duration_s, limit_bytes, info.sample_rate, info.channels)
            steps = steps[steps.index(first):]
        codec_args = audio_encode_args(target_ext, "")
        if target_ext == "flac":
            codec_args.extend(["-sample_fmt", "s16"])
        for rate, channels in steps:
            detail = t("{n} Гц").format(n=rate)
            if channels == 1:
                detail += ", " + t("моно")
            options.append(([*codec_args, "-ar", str(rate), "-ac", str(channels)], detail, None))
    else:
        source_kbps = info.audio_kbps or (None if strip_video else info.bitrate_kbps)
        plan = plan_lossy_fit(info.duration_s, limit_bytes, target_ext, source_kbps)
        rates = [rate for rate in MP3_BITRATES_KBPS if rate <= plan.bitrate_kbps]
        for rate in rates[:MAX_FIT_ATTEMPTS]:
            args = audio_encode_args(target_ext, f"{rate}k")
            detail = t("{n} кбит/с").format(n=rate)
            if rate < 64 or info.channels == 1:
                args.extend(["-ac", "1"])
                detail += ", " + t("моно")
            elif info.channels is None or info.channels > 2:
                args.extend(["-ac", "2"])
            suggest = "m4a" if target_ext == "mp3" and rate < 96 else None
            options.append((args, detail, suggest))

    closest = None
    for index, (args, detail, suggest) in enumerate(options):
        if cancel_cb():
            raise ConversionCancelled()
        run_ffmpeg(
            [*command, *args, str(output_path)], cancel_cb, progress_cb if not index else None
        )
        size = output_path.stat().st_size
        if 0 < size <= limit_bytes:
            return FitReport(size, detail=detail, suggest_ext=suggest)
        if size:
            closest = size if closest is None else min(closest, size)
    raise FitError(closest if target_ext in ("wav", "flac") else None)
