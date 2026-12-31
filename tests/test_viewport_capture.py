from __future__ import annotations

import ctypes
import importlib
import sys
import types
import unittest
from unittest import mock


def _load_viewport_capture_with_fake_maya(
    *,
    is_opengl: bool,
    initial_time: float = 12.0,
    undo_enabled: bool = True,
    fail_current_time: bool = False,
):
    """在无真实 Maya 的单测环境中以指定 VP2 DrawAPI 加载 viewport_capture 模块。"""
    events: list[tuple[object, ...]] = []
    pixel_buffer = ctypes.create_string_buffer(b"\x01\x02\x03\x04" * 8)

    fake_target = mock.MagicMock(name="render_target")
    fake_target.rawData.return_value = (ctypes.addressof(pixel_buffer), 8, 16)
    fake_target_manager = mock.MagicMock(name="render_target_manager")
    fake_target_manager.acquireRenderTarget.return_value = fake_target

    def _fake_render(source, _targets):
        events.append(("render", source))
        return True

    fake_mrenderer = types.SimpleNamespace(
        kR8G8B8A8_UNORM=0,
        getRenderTargetManager=lambda: fake_target_manager,
        drawAPIIsOpenGL=lambda: is_opengl,
        render=_fake_render,
    )

    fake_omr = types.ModuleType("maya.api.OpenMayaRender")
    fake_omr.MRenderer = fake_mrenderer  # ty:ignore[unresolved-attribute]
    fake_omr.MRenderTargetDescription = lambda *args: args  # ty:ignore[unresolved-attribute]

    def _forbid_set_current_time(_time):
        raise AssertionError("MAnimControl.setCurrentTime must not be called")

    fake_oma = types.ModuleType("maya.api.OpenMayaAnim")
    fake_oma.MAnimControl = types.SimpleNamespace(  # ty:ignore[unresolved-attribute]
        currentTime=lambda: initial_time,
        setCurrentTime=_forbid_set_current_time,
    )

    fake_om = types.ModuleType("maya.api.OpenMaya")
    fake_om.MTime = types.SimpleNamespace(  # ty:ignore[unresolved-attribute]
        uiUnit=lambda: 0,
        kSeconds=1,
    )

    fake_omui = types.ModuleType("maya.api.OpenMayaUI")
    fake_omui.M3dView = types.SimpleNamespace()  # ty:ignore[unresolved-attribute]

    fake_maya_api = types.ModuleType("maya.api")
    fake_maya_api.OpenMaya = fake_om  # ty:ignore[unresolved-attribute]
    fake_maya_api.OpenMayaAnim = fake_oma  # ty:ignore[unresolved-attribute]
    fake_maya_api.OpenMayaRender = fake_omr  # ty:ignore[unresolved-attribute]
    fake_maya_api.OpenMayaUI = fake_omui  # ty:ignore[unresolved-attribute]

    state = {"time": initial_time, "undo": undo_enabled}

    def _fake_current_time(*args, **kwargs):
        if kwargs.get("query"):
            return state["time"]
        if kwargs.get("edit"):
            events.append(("currentTime", args[0]))
            if fail_current_time:
                raise RuntimeError("simulated currentTime failure")
            state["time"] = float(args[0])
            return state["time"]
        raise AssertionError(f"Unexpected currentTime call: {args!r}, {kwargs!r}")

    def _fake_undo_info(*_args, **kwargs):
        if kwargs.get("query") and kwargs.get("state"):
            return state["undo"]
        if "stateWithoutFlush" in kwargs:
            value = bool(kwargs["stateWithoutFlush"])
            state["undo"] = value
            events.append(("undoInfo", value))
            return None
        raise AssertionError(f"Unexpected undoInfo call: {kwargs!r}")

    fake_cmds = types.ModuleType("maya.cmds")
    fake_cmds.modelEditor = lambda *_args, **_kwargs: True  # ty:ignore[unresolved-attribute]
    fake_cmds.setFocus = lambda *_args, **_kwargs: None  # ty:ignore[unresolved-attribute]
    fake_cmds.optionVar = lambda **_kwargs: True  # ty:ignore[unresolved-attribute]
    fake_cmds.currentTime = _fake_current_time  # ty:ignore[unresolved-attribute]
    fake_cmds.undoInfo = _fake_undo_info  # ty:ignore[unresolved-attribute]

    fake_mel = types.ModuleType("maya.mel")
    fake_mel.eval = lambda _script: None  # ty:ignore[unresolved-attribute]

    fake_maya = types.ModuleType("maya")
    fake_maya.api = fake_maya_api  # ty:ignore[unresolved-attribute]
    fake_maya.cmds = fake_cmds  # ty:ignore[unresolved-attribute]
    fake_maya.mel = fake_mel  # ty:ignore[unresolved-attribute]

    injected = {
        "maya": fake_maya,
        "maya.api": fake_maya_api,
        "maya.api.OpenMaya": fake_om,
        "maya.api.OpenMayaAnim": fake_oma,
        "maya.api.OpenMayaRender": fake_omr,
        "maya.api.OpenMayaUI": fake_omui,
        "maya.cmds": fake_cmds,
        "maya.mel": fake_mel,
    }
    saved = {name: sys.modules.get(name) for name in (*injected, "pb_src.viewport_capture")}
    try:
        sys.modules.pop("pb_src.viewport_capture", None)
        sys.modules.update(injected)
        module = importlib.import_module("pb_src.viewport_capture")
        return module, events, state, pixel_buffer
    finally:
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


class TestViewportCapturerOrientation(unittest.TestCase):
    def _make_scene_data(self, module):
        return module.SceneCaptureData(
            editor="modelPanel4",
            editor_full_path="MainPane|viewPanes|modelPanel4",
            view_size=(1280, 720),
            render_size=(1280, 720),
            fps=30.0,
            start_time=1.0,
            end_time=10.0,
        )

    def test_opengl_does_not_enable_vflip(self) -> None:
        vc, _events, _state, _buf = _load_viewport_capture_with_fake_maya(is_opengl=True)
        with vc.ViewportCapturer(self._make_scene_data(vc), 640, 360) as capturer:
            self.assertFalse(capturer.vflip)

    def test_directx11_does_not_enable_vflip(self) -> None:
        vc, _events, _state, _buf = _load_viewport_capture_with_fake_maya(is_opengl=False)
        with vc.ViewportCapturer(self._make_scene_data(vc), 640, 360) as capturer:
            self.assertFalse(capturer.vflip)

    def test_capture_and_exit_use_cmds_current_time_without_undo_pollution(self) -> None:
        vc, events, state, _buf = _load_viewport_capture_with_fake_maya(
            is_opengl=True,
            initial_time=49.0,
            undo_enabled=True,
        )
        with vc.ViewportCapturer(self._make_scene_data(vc), 2, 2) as capturer:
            frame_bytes, row_pitch = capturer.capture_frame(5)

        self.assertEqual(row_pitch, 8)
        self.assertEqual(len(frame_bytes), 16)
        self.assertEqual(state["time"], 49.0)
        self.assertTrue(state["undo"])
        self.assertEqual(
            events,
            [
                ("undoInfo", False),
                ("currentTime", 5),
                ("undoInfo", True),
                ("render", "viewport:modelPanel4"),
                ("undoInfo", False),
                ("currentTime", 49.0),
                ("undoInfo", True),
            ],
        )

    def test_set_current_time_preserves_disabled_undo_state(self) -> None:
        vc, events, state, _buf = _load_viewport_capture_with_fake_maya(
            is_opengl=True,
            initial_time=10.0,
            undo_enabled=False,
        )
        with vc.ViewportCapturer(self._make_scene_data(vc), 2, 2) as capturer:
            capturer.capture_frame(3)

        self.assertEqual(state["time"], 10.0)
        self.assertFalse(state["undo"])
        self.assertEqual(
            events,
            [
                ("currentTime", 3),
                ("render", "viewport:modelPanel4"),
                ("currentTime", 10.0),
            ],
        )

    def test_set_current_time_restores_undo_on_error(self) -> None:
        vc, events, state, _buf = _load_viewport_capture_with_fake_maya(
            is_opengl=True,
            initial_time=10.0,
            undo_enabled=True,
            fail_current_time=True,
        )
        with self.assertRaises(RuntimeError):
            vc._set_current_time(7)

        self.assertTrue(state["undo"])
        self.assertEqual(
            events,
            [
                ("undoInfo", False),
                ("currentTime", 7),
                ("undoInfo", True),
            ],
        )


if __name__ == "__main__":
    unittest.main()
