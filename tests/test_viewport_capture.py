from __future__ import annotations

import importlib
import sys
import types
import unittest
from unittest import mock


def _load_viewport_capture_with_fake_maya(*, is_opengl: bool):
    """在无真实 Maya 的单测环境中以指定 VP2 DrawAPI 加载 viewport_capture 模块。"""
    fake_target = mock.MagicMock(name="render_target")
    fake_target_manager = mock.MagicMock(name="render_target_manager")
    fake_target_manager.acquireRenderTarget.return_value = fake_target

    fake_mrenderer = types.SimpleNamespace(
        kR8G8B8A8_UNORM=0,
        getRenderTargetManager=lambda: fake_target_manager,
        drawAPIIsOpenGL=lambda: is_opengl,
        render=lambda _source, _targets: True,
    )

    fake_omr = types.ModuleType("maya.api.OpenMayaRender")
    fake_omr.MRenderer = fake_mrenderer  # ty:ignore[unresolved-attribute]
    fake_omr.MRenderTargetDescription = lambda *args: args  # ty:ignore[unresolved-attribute]

    fake_oma = types.ModuleType("maya.api.OpenMayaAnim")
    fake_oma.MAnimControl = types.SimpleNamespace(  # ty:ignore[unresolved-attribute]
        currentTime=lambda: 1.0,
        setCurrentTime=lambda _t: None,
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

    fake_cmds = types.ModuleType("maya.cmds")
    fake_cmds.modelEditor = lambda *_args, **_kwargs: True  # ty:ignore[unresolved-attribute]
    fake_cmds.setFocus = lambda *_args, **_kwargs: None  # ty:ignore[unresolved-attribute]
    fake_cmds.optionVar = lambda **_kwargs: True  # ty:ignore[unresolved-attribute]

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
        return importlib.import_module("pb_src.viewport_capture")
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
        vc = _load_viewport_capture_with_fake_maya(is_opengl=True)
        with vc.ViewportCapturer(self._make_scene_data(vc), 640, 360) as capturer:
            self.assertFalse(capturer.vflip)

    def test_directx11_does_not_enable_vflip(self) -> None:
        vc = _load_viewport_capture_with_fake_maya(is_opengl=False)
        with vc.ViewportCapturer(self._make_scene_data(vc), 640, 360) as capturer:
            self.assertFalse(capturer.vflip)


if __name__ == "__main__":
    unittest.main()
