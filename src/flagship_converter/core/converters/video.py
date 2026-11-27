"""Конвертер видео на базе FFmpeg."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from flagship_converter.core.converters.audio import SUPPORTED_OUTPUT as AUDIO_TARGETS
from flagship_converter.core.converters.audio_fit import MAX_FIT_ATTEMPTS, encode_audio_to_fit
from flagship_converter.core.converters.base import ConversionCancelled, safe_output_path
from flagship_converter.core.converters.media import (
    SIZE_BITRATE_FLOOR_BPS,
    SIZE_CONTAINER_MARGIN,
    audio_encode_args,
    compute_size_bitrate,
    get_ffmpeg_path,
    minimum_video_bytes,
    probe_media_info,
    run_ffmpeg,
)
from flagship_converter.core.encoders import encoder_name
from flagship_converter.core.fit import KB, FitError, FitReport, target_size_bytes
from flagship_converter.i18n import t

SUPPORTED_INPUT = {".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".m4v"}
SUPPORTED_OUTPUT = {"mp4", "mkv", "avi", "webm", "gif"} | AUDIO_TARGETS

SIZE_AUDIO_BPS = 128_000


class VideoConverter:
    supported_inputs = SUPPORTED_INPUT
    supported_outputs = SUPPORTED_OUTPUT

    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() in SUPPORTED_INPUT

    def build_output_path(
        self,
        input_path: Path,
        output_dir: Path,
        target_ext: str,
        overwrite: bool,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        base = output_dir / f"{input_path.stem}.{target_ext.lstrip('.')}"
        return safe_output_path(base, overwrite)

    def convert(
        self,
        input_path: Path,
        output_path: Path,
        params: dict[str, object],
        cancel_cb: Callable[[], bool],
        progress_cb: Callable[[int], None] | None = None,
    ) -> FitReport | None:
        if cancel_cb():
            return None

        target_ext = output_path.suffix.lower().lstrip(".")
        limit = target_size_bytes(params)
        if target_ext in AUDIO_TARGETS:
            if limit:
                return encode_audio_to_fit(
                    input_path, output_path, target_ext, limit, cancel_cb, progress_cb,
                    strip_video=True,
                )
            self._convert_to_audio(input_path, output_path, params, cancel_cb, progress_cb)
            return None

        if target_ext == "gif":
            self._convert_to_gif(input_path, output_path, params, cancel_cb, progress_cb)
            return None

        video_bitrate = str(params.get("video_bitrate", "2.5M"))
        codec_id = str(params.get("video_codec", "h264"))
        accel_id = str(params.get("video_accel", "cpu"))

        if target_ext == "webm":
            vcodec = "libvpx-vp9"
            audio_args = ["-c:a", "libopus", "-b:a", "128k"] if limit else ["-c:a", "libopus"]
        else:
            try:
                vcodec = encoder_name(codec_id, accel_id)
            except ValueError:
                vcodec = encoder_name("h264", "cpu")

            audio_args = ["-c:a", "aac", "-b:a", "128k" if limit else "192k"]

        command = [get_ffmpeg_path(), "-y", "-i", str(input_path), "-c:v", vcodec]

        def encode(bitrate: str, size_args: list[str], progress: Callable[[int], None] | None):
            # 8-битный 4:2:0 поддерживается аппаратными энкодерами и плеерами.
            run_ffmpeg(
                [*command, "-b:v", bitrate, *size_args, "-pix_fmt", "yuv420p",
                 *audio_args, str(output_path)],
                cancel_cb,
                progress,
            )

        if not limit:
            encode(video_bitrate, [], progress_cb)
            return None

        info = probe_media_info(input_path)
        video_bps = compute_size_bitrate(limit, info.duration_s, SIZE_AUDIO_BPS)
        source_bps = None
        if info.video_kbps:
            source_bps = info.video_kbps * KB
        elif info.bitrate_kbps:
            source_bps = info.bitrate_kbps * KB - SIZE_AUDIO_BPS
        if source_bps is not None:
            video_bps = min(video_bps, max(SIZE_BITRATE_FLOOR_BPS, source_bps))

        for attempt in range(MAX_FIT_ATTEMPTS):
            if cancel_cb():
                raise ConversionCancelled()
            encode(
                str(video_bps), ["-maxrate", str(video_bps), "-bufsize", str(video_bps * 2)],
                progress_cb if attempt == 0 else None,
            )
            size = output_path.stat().st_size
            if 0 < size <= limit:
                return FitReport(size, detail=t("{n} кбит/с").format(n=video_bps // KB))
            if not size:
                break
            video_bps = int(video_bps * limit / size * SIZE_CONTAINER_MARGIN)
            if video_bps < SIZE_BITRATE_FLOOR_BPS:
                raise FitError(max(size, minimum_video_bytes(info.duration_s, SIZE_AUDIO_BPS)))
        raise FitError()

    def _convert_to_audio(
        self,
        input_path: Path,
        output_path: Path,
        params: dict[str, object],
        cancel_cb: Callable[[], bool],
        progress_cb: Callable[[int], None] | None,
    ) -> None:
        """Извлечение аудио дорожки из видео файла."""
        target_ext = output_path.suffix.lower().lstrip(".")
        audio_bitrate = str(params.get("audio_bitrate", "192k"))
        cmd = [
            get_ffmpeg_path(), "-y", "-i", str(input_path), "-vn",
            *audio_encode_args(target_ext, audio_bitrate),
            str(output_path),
        ]
        run_ffmpeg(cmd, cancel_cb, progress_cb)

    def _convert_to_gif(
        self,
        input_path: Path,
        output_path: Path,
        params: dict[str, object],
        cancel_cb: Callable[[], bool],
        progress_cb: Callable[[int], None] | None,
    ) -> None:
        """Конвертация видео в анимированный GIF с палеттой."""
        fps = int(params.get("gif_fps", 15))
        width = int(params.get("gif_width", 480))
        filters = [f"fps={fps}"]
        if width > 0:
            filters.append(f"scale={width}:-1:flags=lanczos")
        chain = ",".join(filters)

        def first_half(percent: int) -> None:
            if progress_cb:
                progress_cb(percent // 2)

        def second_half(percent: int) -> None:
            if progress_cb:
                progress_cb(50 + percent // 2)

        palette_path = output_path.with_suffix(".palette.png")
        try:
            cmd1 = [
                get_ffmpeg_path(), "-y", "-i", str(input_path),
                "-vf", f"{chain},palettegen", str(palette_path),
            ]
            run_ffmpeg(cmd1, cancel_cb, first_half)
            if cancel_cb():
                return
            cmd2 = [
                get_ffmpeg_path(), "-y", "-i", str(input_path),
                "-i", str(palette_path),
                "-lavfi", f"{chain}[x];[x][1:v]paletteuse",
                str(output_path),
            ]
            run_ffmpeg(cmd2, cancel_cb, second_half)
        finally:
            try:
                palette_path.unlink(missing_ok=True)
            except OSError:
                pass
