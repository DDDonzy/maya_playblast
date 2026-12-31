"""Maya Viewport 2.0 场景采集与离屏内存抓帧模块。

使用 OpenMayaRender.MRenderer.render 直接将视口渲染到离屏 MRenderTarget，
逐帧输出内存中的 RGBA 字节流，不产生任何临时图像文件。
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING

from maya import cmds, mel
from maya.api import OpenMaya, OpenMayaRender, OpenMayaUI

if TYPE_CHECKING:
    from typing import Self

from pb_src.config import RESOLUTION_CHOICES, RESOLUTION_PRESETS

_PLAYBLAST_DISPLAY_OPTIONS = (
    "playblastShowControllers",
    "playblastShowNURBSCurves",
    "playblastShowNURBSSurfaces",
    "playblastShowPolyMeshes",
    "playblastShowSubdivSurfaces",
    "playblastShowPlanes",
    "playblastShowLights",
    "playblastShowCameras",
    "playblastShowJoints",
    "playblastShowIKHandles",
    "playblastShowDeformers",
    "playblastShowDynamics",
    "playblastShowParticleInstancers",
    "playblastShowFluids",
    "playblastShowHairSystems",
    "playblastShowFollicles",
    "playblastShowNCloths",
    "playblastShowNParticles",
    "playblastShowNRigids",
    "playblastShowDynamicConstraints",
    "playblastShowLocators",
    "playblastShowDimensions",
    "playblastShowPivots",
    "playblastShowHandles",
    "playblastShowTextures",
    "playblastShowStrokes",
    "playblastShowMotionTrails",
    "playblastShowPluginShapes",
    "playblastShowManipulators",
    "playblastShowClipGhosts",
    "playblastShowBluePencil",
    "playblastShowCVs",
    "playblastShowHulls",
    "playblastShowGrid",
    "playblastShowHUD",
    "playblastShowHoldOuts",
    "playblastShowSelectionHighlighting",
    "playblastShowImagePlane",
)


@dataclass
class SceneCaptureData:
    """一次拍屏所需的全部场景上下文数据。"""

    editor: str
    editor_full_path: str
    view_size: tuple[int, int]
    render_size: tuple[int, int] | None
    fps: float
    start_time: float
    end_time: float
    audio_path: Path | None = None
    audio_start: float | None = None
    audio_end: float | None = None

    @classmethod
    def instance_from_scene(cls) -> SceneCaptureData:
        """在拍屏流程开始时采集场景快照，后续弹窗不依赖视图焦点。"""
        editor_full_path, view_size = cls.get_active_panel()
        editor = editor_full_path.split("|")[-1]
        fps = cls.get_current_fps()
        start_time, end_time = cls.get_playback_range()

        audio_path = audio_start = audio_end = None
        audio_data = cls.get_playblast_audio()
        if audio_data is not None:
            audio_path, audio_start, audio_end = audio_data

        return cls(
            editor=editor,
            editor_full_path=editor_full_path,
            view_size=view_size,
            render_size=cls.get_render_size(),
            fps=fps,
            start_time=start_time,
            end_time=end_time,
            audio_path=audio_path,
            audio_start=audio_start,
            audio_end=audio_end,
        )

    @staticmethod
    def get_active_panel() -> tuple[str, tuple[int, int]]:
        """获取当前激活 3D 视图路径与像素尺寸。"""
        view = OpenMayaUI.M3dView.active3dView()
        panel_name = cmds.playblast(activeEditor=True)
        return (panel_name, (int(view.portWidth()), int(view.portHeight())))

    @staticmethod
    def get_current_fps() -> float:
        """查询当前场景 FPS。"""
        unit = OpenMaya.MTime.uiUnit()
        one_second = OpenMaya.MTime(1.0, OpenMaya.MTime.kSeconds)
        return one_second.asUnits(unit)

    @staticmethod
    def get_playback_range() -> tuple[float, float]:
        """查询当前时间滑块播放范围（场景时间单位）。"""
        start_time = float(cmds.playbackOptions(query=True, minTime=True))
        end_time = float(cmds.playbackOptions(query=True, maxTime=True))
        return (start_time, end_time)

    @staticmethod
    def get_render_size() -> tuple[int, int] | None:
        """查询 Render Settings 分辨率；设置无效时返回 None。"""
        width = int(cmds.getAttr("defaultResolution.width"))
        height = int(cmds.getAttr("defaultResolution.height"))
        if width <= 0 or height <= 0:
            return None
        return (width, height)

    @staticmethod
    def _get_sound_node() -> str | None:
        """返回主时间滑块挂载的声音节点名；没有则返回 None。"""
        time_controls = cmds.lsUI(type="timeControl")
        if not time_controls:
            return None
        sound = cmds.timeControl(time_controls[0], query=True, sound=True)
        return sound or None

    @staticmethod
    def to_seconds(value: float) -> float:
        """把当前场景时间单位下的数值换算成秒。"""
        return OpenMaya.MTime(value, OpenMaya.MTime.uiUnit()).asUnits(OpenMaya.MTime.kSeconds)

    @classmethod
    def get_playblast_audio(cls) -> tuple[Path, float, float] | None:
        """获取时间滑块音频：(文件路径, 起始秒, 结束秒)；无音频返回 None。"""
        node = cls._get_sound_node()
        if node is None:
            return None

        filename = str(cmds.getAttr(f"{node}.filename"))
        if not filename:
            return None

        start = cls.to_seconds(float(cmds.getAttr(f"{node}.offset")))
        end = cls.to_seconds(float(cmds.getAttr(f"{node}.endFrame")))
        return (Path(filename), start, end)

    def resolve_output_size(self, resolution: str, scale: int) -> tuple[int, int]:
        """结合分辨率模式与缩放比例计算最终偶像素尺寸。"""
        if resolution == "view":
            base_width, base_height = self.view_size
        elif resolution == "render":
            if self.render_size is None:
                raise RuntimeError("Render Settings contains an invalid image size.")
            base_width, base_height = self.render_size
        elif resolution in RESOLUTION_PRESETS:
            base_width, base_height = RESOLUTION_PRESETS[resolution]
        else:
            raise ValueError(
                f"Unsupported resolution: {resolution}. "
                f"Expected one of: {', '.join(RESOLUTION_CHOICES)}."
            )

        width = max(2, round(base_width * scale / 100) // 2 * 2)
        height = max(2, round(base_height * scale / 100) // 2 * 2)
        return (width, height)

    def frame_numbers(self) -> list[int]:
        """返回本次拍屏需要遍历的帧序列。"""
        start_frame = round(self.start_time)
        end_frame = round(self.end_time)
        if end_frame < start_frame:
            raise RuntimeError("Playback range is empty.")
        return list(range(start_frame, end_frame + 1))


def _initialize_playblast_options() -> None:
    """初始化 Maya Playblast 缺失的基础与显示 optionVar。"""
    mel.eval('source "performPlayblast.mel";')
    mel.eval("setPlayblastOptionVars(false);")
    for option in _PLAYBLAST_DISPLAY_OPTIONS:
        if not cmds.optionVar(exists=option):
            cmds.optionVar(intValue=(option, 1))


def _set_current_time(frame: float) -> None:
    """通过 maya.cmds 切换当前帧，释放 Python GIL 避免并行求值死锁且不污染撤销栈。"""
    undo_enabled = bool(cmds.undoInfo(query=True, state=True))
    if undo_enabled:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        cmds.currentTime(frame, edit=True)  # ty:ignore[unknown-argument]
    finally:
        if undo_enabled:
            cmds.undoInfo(stateWithoutFlush=True)


class ViewportCapturer:
    """Viewport 2.0 离屏帧抓取上下文。

    负责申请/释放 MRenderTarget、应用与恢复 Maya Playblast 显示选项、
    HUD 状态和原始时间轴位置。
    """

    def __init__(self, data: SceneCaptureData, width: int, height: int) -> None:
        self.data = data
        self.editor = data.editor
        self.width = width
        self.height = height
        self.vflip = False

        self._target_manager = None
        self._target = None
        self._original_time: float | None = None
        self._original_hud: bool | None = None
        self._view_vars_saved = False

    def __enter__(self) -> Self:
        target_manager = OpenMayaRender.MRenderer.getRenderTargetManager()
        if target_manager is None:
            raise RuntimeError("Viewport 2.0 renderer is not available.")

        self._target_manager = target_manager
        self._original_time = float(
            cmds.currentTime(query=True)  # ty:ignore[unknown-argument]
        )
        self._original_hud = bool(cmds.modelEditor(self.editor, query=True, hud=True))

        try:
            cmds.setFocus(self.editor)
            _initialize_playblast_options()
            mel.eval('source "doPlayblastArgList.mel";')
            mel.eval("getEditorViewVars();")
            self._view_vars_saved = True
            mel.eval("setPlayblastViewVars();")

            show_ornaments = bool(
                cmds.optionVar(  # ty:ignore[no-matching-overload]
                    query="playblastShowOrnaments"
                )
            )
            cmds.modelEditor(self.editor, edit=True, hud=show_ornaments)

            description = OpenMayaRender.MRenderTargetDescription(
                "maya_playblast_target",
                self.width,
                self.height,
                1,
                OpenMayaRender.MRenderer.kR8G8B8A8_UNORM,
                0,
                False,
            )
            target = target_manager.acquireRenderTarget(description)
            if target is None:
                raise RuntimeError(
                    f"Failed to acquire Viewport 2.0 render target ({self.width}x{self.height})."
                )
            self._target = target
        except Exception:
            self.__exit__(None, None, None)
            raise

        return self

    def capture_frame(self, frame: float) -> tuple[bytes, int]:
        """切换到指定帧并离屏渲染，返回 (RGBA 字节缓冲, row_pitch)。"""
        if self._target is None:
            raise RuntimeError("ViewportCapturer is not active.")

        _set_current_time(frame)
        rendered = OpenMayaRender.MRenderer.render(f"viewport:{self.editor}", [self._target])
        if not rendered:
            raise RuntimeError(f"Viewport 2.0 render failed at frame {frame}.")

        pointer, row_pitch, _slice_pitch = self._target.rawData()
        if not pointer:
            raise RuntimeError(f"Viewport 2.0 returned empty pixel buffer at frame {frame}.")
        try:
            frame_bytes = ctypes.string_at(pointer, row_pitch * self.height)
            return (frame_bytes, int(row_pitch))
        finally:
            self._target.freeRawData(pointer)

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        if self._target is not None and self._target_manager is not None:
            self._target_manager.releaseRenderTarget(self._target)
            self._target = None
        if self._original_hud is not None:
            cmds.modelEditor(self.editor, edit=True, hud=self._original_hud)
            self._original_hud = None
        if self._view_vars_saved:
            mel.eval("restoreEditorViewVars();")
            self._view_vars_saved = False
        if self._original_time is not None:
            _set_current_time(self._original_time)
            self._original_time = None
