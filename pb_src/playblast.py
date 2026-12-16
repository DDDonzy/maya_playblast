"""Playblast 最终执行入口。

串联场景采集（viewport_capture）、路径选择、进度条/ESC 中断与
FFmpeg 内存管道编码（video），全程不产生临时图像序列。
"""

from __future__ import annotations

from pathlib import Path
from time import perf_counter

import maya.utils
from maya import cmds, mel

from pb_src import settings as settings_store
from pb_src.config import PlayblastSettings
from pb_src.i18n import tr
from pb_src.video import FFmpegPipeEncoder
from pb_src.viewport_capture import SceneCaptureData, ViewportCapturer


def select_output_path(container: str) -> Path | None:
    """弹窗选择视频输出路径并记忆上次目录；用户取消返回 None。"""
    starting_directory = settings_store.read_last_output_directory()
    dialog_path = cmds.fileDialog2(
        fileFilter=tr("{container} Video (*.{ext})", container=container.upper(), ext=container),
        dialogStyle=2,
        caption=tr("Select Video Save Location"),
        startingDirectory=starting_directory,
        fileMode=0,
    )
    if not dialog_path:
        return None

    output_path = Path(dialog_path[0])
    suffix = f".{container}"
    if output_path.suffix.lower() != suffix:
        output_path = output_path.with_suffix(suffix)

    settings_store.write_last_output_path(output_path)
    return output_path


def _get_main_progress_bar() -> str:
    try:
        bar = mel.eval("$pbTmpProgressBar = $gMainProgressBar;")
    except RuntimeError:
        return ""
    return str(bar) if bar else ""


def _notify_output(output_path: str, encoder: str, elapsed: float) -> None:
    message = f"{output_path} ({encoder}, {elapsed:.2f}s)"
    cmds.inViewMessage(amg=message, pos="botCenter", fade=True)
    print(f"[Playblast] {message}")


def playblast(
    settings: PlayblastSettings | None = None,
    *,
    output_path: Path | None = None,
    hardware: bool = True,
) -> Path | None:
    """将当前激活 3D 视口流式编码为视频。

    Args:
        settings: 输出配置；为 None 时从 Maya optionVar 读取当前设置。
        output_path: 指定输出文件路径时跳过保存弹窗（便于脚本与测试调用）。
        hardware: True 时自动优先使用 GPU 硬件编码，不可用时回退 CPU 软编。

    Returns:
        成功时返回输出视频路径；用户取消对话框或按 ESC 中断时返回 None。
    """
    active_settings = settings_store.read_settings() if settings is None else settings

    # 在弹窗前记录视口与场景状态，避免对话框夺走视口焦点。
    data = SceneCaptureData.instance_from_scene()
    width, height = data.resolve_output_size(active_settings.resolution, active_settings.scale)
    frames = data.frame_numbers()

    audio_path: Path | None = None
    if active_settings.sound:
        if data.audio_path is None:
            cmds.warning(tr("No audio loaded on the time slider; exporting without sound."))
        elif not data.audio_path.is_file():
            cmds.warning(
                tr("Audio file not found ({path}); exporting without sound.", path=data.audio_path)
            )
        else:
            audio_path = data.audio_path

    if output_path is None:
        target_path = select_output_path(active_settings.container)
        if target_path is None:
            return None
    else:
        target_path = Path(output_path)
        suffix = f".{active_settings.container}"
        if target_path.suffix.lower() != suffix:
            target_path = target_path.with_suffix(suffix)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    progress_bar = _get_main_progress_bar()
    started_at = perf_counter()
    encoder: FFmpegPipeEncoder | None = None
    cancelled = False

    if progress_bar:
        cmds.progressBar(
            progress_bar,
            edit=True,
            beginProgress=True,
            isInterruptable=True,
            status=tr("Playblasting ({width}x{height})...", width=width, height=height),
            maxValue=len(frames),
        )

    try:
        with ViewportCapturer(data, width, height) as capturer:
            for frame in frames:
                if progress_bar and cmds.progressBar(
                    progress_bar, query=True, isCancelled=True
                ):
                    cancelled = True
                    break

                frame_bytes, row_pitch = capturer.capture_frame(frame)
                if encoder is None:
                    encoder = FFmpegPipeEncoder(
                        width=width,
                        height=height,
                        row_pitch=row_pitch,
                        fps=data.fps,
                        output_path=target_path,
                        container=active_settings.container,
                        codec=active_settings.codec,
                        quality=active_settings.quality,
                        vflip=capturer.vflip,
                        audio_path=audio_path,
                        audio_start=data.audio_start or 0.0,
                        audio_end=data.audio_end,
                        start_time=SceneCaptureData.to_seconds(data.start_time),
                        frame_count=len(frames),
                        hardware=hardware,
                    )
                encoder.write_frame(frame_bytes)
                if progress_bar:
                    cmds.progressBar(progress_bar, edit=True, step=1)
    except Exception:
        if encoder is not None:
            encoder.abort()
        raise
    finally:
        if progress_bar:
            cmds.progressBar(progress_bar, edit=True, endProgress=True)

    if cancelled:
        if encoder is not None:
            encoder.abort()
        cmds.warning(tr("Playblast cancelled."))
        return None

    if encoder is None:
        raise RuntimeError("No frames were captured during playblast.")

    result = encoder.close()
    elapsed = perf_counter() - started_at

    if active_settings.auto_play:
        cmds.launch(movie=result.as_posix())
    maya.utils.executeDeferred(_notify_output, result.as_posix(), encoder.encoder, elapsed)
    return result


if __name__ == "__main__":
    playblast()
