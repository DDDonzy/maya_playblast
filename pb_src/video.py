"""纯 Python FFmpeg 流式视频编码模块（无 Maya / Qt 依赖）。

负责延迟定位 FFmpeg、自动探测可用的 GPU 硬件编码器（失败回退 CPU 软编），
并通过异步管道将内存 RGBA 帧流与可选音频单次合成为目标视频。
"""

from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

from pb_src.config import (
    CODEC_ENCODER_CANDIDATES,
    DEFAULT_CODEC,
    DEFAULT_CONTAINER,
    DEFAULT_QUALITY,
    MF_QUALITY_VALUES,
    QUALITY_VALUES,
    SOFTWARE_ENCODERS,
    ensure_quality,
    ensure_video_format,
)

_ENCODER_LINE_RE = re.compile(r"^\s*[VAS\.][F\.][S\.][X\.][B\.][D\.]\s+(\S+)")
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_BUNDLED_FFMPEG = (
    Path(__file__).resolve().parent.parent
    / "ffmpeg"
    / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
)


def _remove_file_if_exists(path: Path) -> None:
    """兼容 Python 3.7（Maya 2022）的安全删文件辅助函数。"""
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def get_ffmpeg_exe() -> Path:
    """按优先级解析 FFmpeg 路径：环境变量覆盖 → 包内自带 ffmpeg → 系统 PATH。"""
    for env_key in ("PLAYBLAST_FFMPEG_EXE", "IMAGEIO_FFMPEG_EXE"):
        override = os.environ.get(env_key, "").strip()
        if override:
            return Path(override)

    if _BUNDLED_FFMPEG.is_file():
        return _BUNDLED_FFMPEG

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return Path(system_ffmpeg)

    raise RuntimeError(
        f"FFmpeg executable not found at '{_BUNDLED_FFMPEG}' or in system PATH."
    )


@lru_cache(maxsize=8)
def list_available_encoders(ffmpeg: Path) -> frozenset[str]:
    """查询指定 FFmpeg 二进制内编译包含的编码器集合（会话级缓存）。"""
    try:
        result = subprocess.run(
            [ffmpeg.as_posix(), "-hide_banner", "-encoders"],
            check=True,
            capture_output=True,
            text=True,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.CalledProcessError):
        return frozenset()

    encoders: set[str] = set()
    for line in result.stdout.splitlines():
        match = _ENCODER_LINE_RE.match(line)
        if match:
            encoders.add(match.group(1))
    return frozenset(encoders)


def build_video_encoder_args(
    encoder: str,
    codec: str,
    container: str,
    quality: str,
    *,
    include_container_flags: bool = True,
) -> list[str]:
    """根据具体编码器（GPU 硬编 / CPU 软编）生成画质与容器参数。"""
    quality_value = QUALITY_VALUES[quality][codec]

    if encoder.endswith("_nvenc"):
        args = [
            "-c:v",
            encoder,
            "-preset",
            "p4",
            "-rc",
            "vbr",
            "-cq",
            str(quality_value),
            "-b:v",
            "0",
        ]
    elif encoder.endswith("_amf"):
        args = [
            "-c:v",
            encoder,
            "-quality",
            "balanced",
            "-rc",
            "cqp",
            "-qp_i",
            str(quality_value),
            "-qp_p",
            str(quality_value),
        ]
    elif encoder.endswith("_qsv"):
        args = [
            "-c:v",
            encoder,
            "-global_quality",
            str(quality_value),
        ]
    elif encoder.endswith("_mf"):
        args = [
            "-c:v",
            encoder,
            "-rate_control",
            "quality",
            "-quality",
            str(MF_QUALITY_VALUES[quality]),
        ]
    elif encoder == "libaom-av1":
        args = [
            "-c:v",
            encoder,
            "-crf",
            str(quality_value),
            "-b:v",
            "0",
            "-cpu-used",
            "6",
        ]
    else:
        args = ["-c:v", encoder, "-crf", str(quality_value)]

    if include_container_flags:
        if codec == "hevc" and container == "mp4":
            args.extend(("-tag:v", "hvc1"))
        if container == "mp4":
            args.extend(("-movflags", "+faststart"))
    return args


@lru_cache(maxsize=32)
def probe_encoder(ffmpeg: Path, encoder: str, codec: str) -> bool:
    """用 1 帧空输出实测当前显卡与驱动是否真正支持该编码器。"""
    command = [
        ffmpeg.as_posix(),
        "-hide_banner",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=256x256:r=25:d=0.04",
        "-pix_fmt",
        "yuv420p",
        *build_video_encoder_args(
            encoder,
            codec,
            DEFAULT_CONTAINER,
            "medium",
            include_container_flags=False,
        ),
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def resolve_video_encoder(
    codec: str,
    ffmpeg: Path,
    *,
    hardware: bool = True,
) -> str:
    """优先返回本机可用的 GPU 硬件编码器，全部不可用时回退 CPU 软编。"""
    software_encoder = SOFTWARE_ENCODERS[codec]
    if not hardware:
        return software_encoder

    available = list_available_encoders(ffmpeg)
    for candidate in CODEC_ENCODER_CANDIDATES[codec]:
        if candidate == software_encoder:
            return candidate
        if candidate in available and probe_encoder(ffmpeg, candidate, codec):
            return candidate
    return software_encoder


def build_audio_args(
    audio_path: Path | None,
    *,
    audio_start: float = 0.0,
    audio_end: float | None = None,
    start_time: float = 0.0,
    frame_count: int = 0,
    fps: float = 24.0,
) -> tuple[list[str], list[str]]:
    """计算时间轴对齐后的音频输入与编码参数；无有效重叠区间时返回空列表。"""
    if audio_path is None:
        return ([], [])
    if frame_count <= 0:
        raise ValueError("frame_count must be positive when audio is provided.")

    video_duration = frame_count / fps
    skip = max(0.0, start_time - audio_start)
    delay = max(0.0, audio_start - start_time)
    audio_length = video_duration - delay

    if audio_end is not None and audio_end > audio_start:
        clip_start = max(start_time, audio_start)
        audio_length = min(audio_length, audio_end - clip_start)

    if audio_length <= 0:
        return ([], [])

    audio_input: list[str] = []
    if skip > 0:
        audio_input.extend(("-ss", f"{skip:g}"))
    audio_input.extend(("-t", f"{audio_length:g}", "-i", audio_path.as_posix()))

    audio_output: list[str] = ["-c:a", "aac", "-b:a", "192k"]
    delay_ms = round(delay * 1000)
    if delay_ms > 0:
        audio_output.extend(("-af", f"adelay={delay_ms}:all=1"))
    return (audio_input, audio_output)


def build_pipe_command(
    *,
    ffmpeg: Path,
    width: int,
    height: int,
    row_pitch: int,
    fps: float,
    output_path: Path,
    container: str = DEFAULT_CONTAINER,
    codec: str = DEFAULT_CODEC,
    quality: str = DEFAULT_QUALITY,
    encoder: str,
    vflip: bool = False,
    audio_path: Path | None = None,
    audio_start: float = 0.0,
    audio_end: float | None = None,
    start_time: float = 0.0,
    frame_count: int = 0,
) -> list[str]:
    """构建从 stdin 接收 RGBA 原始帧流并输出视频的 FFmpeg 命令。"""
    container = container.lower()
    codec = codec.lower()
    quality = quality.lower()
    ensure_video_format(container, codec)
    ensure_quality(quality)

    expected_suffix = f".{container}"
    if output_path.suffix.lower() != expected_suffix:
        raise ValueError(f"{container} output path must end with {expected_suffix}.")
    if row_pitch % 4 != 0 or row_pitch < width * 4:
        raise ValueError(f"Invalid row_pitch {row_pitch} for RGBA width {width}.")

    input_width = row_pitch // 4
    even_width = (width // 2) * 2
    even_height = (height // 2) * 2

    filters: list[str] = []
    if vflip:
        filters.append("vflip")
    if input_width != even_width or height != even_height:
        filters.append(f"crop={even_width}:{even_height}:0:0")

    audio_input, audio_output = build_audio_args(
        audio_path,
        audio_start=audio_start,
        audio_end=audio_end,
        start_time=start_time,
        frame_count=frame_count,
        fps=fps,
    )

    command = [
        ffmpeg.as_posix(),
        "-hide_banner",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{input_width}x{height}",
        "-framerate",
        f"{fps:g}",
        "-i",
        "pipe:0",
    ]
    command.extend(audio_input)
    if filters:
        command.extend(("-vf", ",".join(filters)))
    command.extend(build_video_encoder_args(encoder, codec, container, quality))
    command.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-colorspace",
            "bt709",
        ]
    )
    command.extend(audio_output)
    command.append(output_path.as_posix())
    return command


class FFmpegPipeEncoder:
    """通过有界异步队列向 FFmpeg stdin 持续推送 RGBA 帧的流式编码器。"""

    def __init__(
        self,
        *,
        width: int,
        height: int,
        row_pitch: int,
        fps: float,
        output_path: Path,
        container: str = DEFAULT_CONTAINER,
        codec: str = DEFAULT_CODEC,
        quality: str = DEFAULT_QUALITY,
        vflip: bool = False,
        audio_path: Path | None = None,
        audio_start: float = 0.0,
        audio_end: float | None = None,
        start_time: float = 0.0,
        frame_count: int = 0,
        hardware: bool = True,
        ffmpeg: Path | None = None,
        queue_size: int = 4,
    ) -> None:
        self.output_path = Path(output_path)
        self.ffmpeg = Path(ffmpeg) if ffmpeg is not None else get_ffmpeg_exe()
        self.encoder = resolve_video_encoder(codec.lower(), self.ffmpeg, hardware=hardware)

        command = build_pipe_command(
            ffmpeg=self.ffmpeg,
            width=width,
            height=height,
            row_pitch=row_pitch,
            fps=fps,
            output_path=self.output_path,
            container=container,
            codec=codec,
            quality=quality,
            encoder=self.encoder,
            vflip=vflip,
            audio_path=audio_path,
            audio_start=audio_start,
            audio_end=audio_end,
            start_time=start_time,
            frame_count=frame_count,
        )

        try:
            self._process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError as err:
            raise RuntimeError(f"FFmpeg not found: {self.ffmpeg}") from err

        self._queue: queue.Queue[bytes | None] = queue.Queue(maxsize=max(1, queue_size))
        self._stop_event = threading.Event()
        self._write_error: BaseException | None = None
        self._stderr_chunks: list[bytes] = []
        self._closed = False

        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._writer_thread = threading.Thread(target=self._writer_loop, daemon=True)
        self._stderr_thread.start()
        self._writer_thread.start()

    def _drain_stderr(self) -> None:
        pipe = self._process.stderr
        if pipe is None:
            return
        try:
            self._stderr_chunks.append(pipe.read())
        finally:
            pipe.close()

    def _writer_loop(self) -> None:
        pipe = self._process.stdin
        if pipe is None:
            return
        try:
            while not self._stop_event.is_set():
                item = self._queue.get()
                if item is None:
                    break
                pipe.write(item)
        except BaseException as err:  # noqa: BLE001
            self._write_error = err
            self._stop_event.set()
        finally:
            try:
                pipe.close()
            except OSError:
                pass

    def _stderr_text(self) -> str:
        return b"".join(self._stderr_chunks).decode("utf-8", errors="replace").strip()

    def write_frame(self, frame_bytes: bytes) -> None:
        """将一帧原始 RGBA 数据推入异步编码队列。"""
        while True:
            if self._write_error is not None:
                err = self._write_error
                self.abort()
                raise RuntimeError(f"FFmpeg conversion failed: {self._stderr_text() or err}") from err
            try:
                self._queue.put(frame_bytes, timeout=0.1)
                return
            except queue.Full:
                continue

    def close(self) -> Path:
        """等待队列刷完并收尾封装输出文件。"""
        if self._closed:
            return self.output_path
        self._closed = True

        if not self._stop_event.is_set():
            while not self._stop_event.is_set():
                try:
                    self._queue.put(None, timeout=0.1)
                    break
                except queue.Full:
                    continue

        self._writer_thread.join()
        return_code = self._process.wait()
        self._stderr_thread.join()

        if self._write_error is not None or return_code != 0:
            _remove_file_if_exists(self.output_path)
            detail = self._stderr_text() or str(self._write_error or f"exit code {return_code}")
            raise RuntimeError(f"FFmpeg conversion failed: {detail}")
        return self.output_path

    def abort(self) -> None:
        """中断编码并清理未完成的输出文件。"""
        if self._closed:
            return
        self._closed = True
        self._stop_event.set()

        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass

        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()

        self._writer_thread.join(timeout=2)
        self._stderr_thread.join(timeout=2)
        _remove_file_if_exists(self.output_path)
