from __future__ import annotations

import importlib
import sys
import types
import unittest
from unittest import mock


def _load_qt_compat_with_fake_qt(qt_version: str):
    """在无真实 PySide 的单测环境中以指定 Qt 版本号加载 qt_compat 模块。"""
    fake_qt_core = types.ModuleType("PySide6.QtCore")
    fake_qt_core.qVersion = lambda: qt_version  # ty:ignore[unresolved-attribute]

    fake_qt_gui = types.ModuleType("PySide6.QtGui")
    fake_qt_gui.QAction = object  # ty:ignore[unresolved-attribute]
    fake_qt_gui.QActionGroup = object  # ty:ignore[unresolved-attribute]

    fake_qt_widgets = types.ModuleType("PySide6.QtWidgets")

    fake_pyside6 = types.ModuleType("PySide6")
    fake_pyside6.QtCore = fake_qt_core  # ty:ignore[unresolved-attribute]
    fake_pyside6.QtGui = fake_qt_gui  # ty:ignore[unresolved-attribute]
    fake_pyside6.QtWidgets = fake_qt_widgets  # ty:ignore[unresolved-attribute]

    fake_shiboken6 = types.ModuleType("shiboken6")
    fake_shiboken6.getCppPointer = lambda obj: (0,)  # ty:ignore[unresolved-attribute]
    fake_shiboken6.isValid = lambda obj: True  # ty:ignore[unresolved-attribute]
    fake_shiboken6.wrapInstance = lambda ptr, cls: None  # ty:ignore[unresolved-attribute]

    injected = {
        "PySide6": fake_pyside6,
        "PySide6.QtCore": fake_qt_core,
        "PySide6.QtGui": fake_qt_gui,
        "PySide6.QtWidgets": fake_qt_widgets,
        "shiboken6": fake_shiboken6,
    }
    saved = {name: sys.modules.get(name) for name in (*injected, "pb_src.ui.qt_compat")}
    try:
        sys.modules.pop("pb_src.ui.qt_compat", None)
        sys.modules.update(injected)
        return importlib.import_module("pb_src.ui.qt_compat")
    finally:
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original


class TestScalePx(unittest.TestCase):
    def test_qt6_still_applies_maya_mqtutil_dpi_scale(self) -> None:
        qt_compat = _load_qt_compat_with_fake_qt("6.8.3")
        self.assertTrue(qt_compat.IS_QT6)

        fake_mqtutil = types.SimpleNamespace(dpiScale=lambda val: val * 1.5)
        fake_omui = types.ModuleType("maya.OpenMayaUI")
        fake_omui.MQtUtil = fake_mqtutil  # ty:ignore[unresolved-attribute]
        fake_maya = types.ModuleType("maya")
        fake_maya.OpenMayaUI = fake_omui  # ty:ignore[unresolved-attribute]

        with mock.patch.dict(
            sys.modules,
            {"maya": fake_maya, "maya.OpenMayaUI": fake_omui},
        ):
            self.assertEqual(qt_compat.scale_px(27), 40)

    def test_falls_back_to_maya_dpi_setting_when_mqtutil_unavailable(self) -> None:
        qt_compat = _load_qt_compat_with_fake_qt("6.8.3")

        fake_cmds = types.ModuleType("maya.cmds")
        fake_cmds.mayaDpiSetting = lambda **_kwargs: 2.0  # ty:ignore[unresolved-attribute]
        fake_maya = types.ModuleType("maya")
        fake_maya.cmds = fake_cmds  # ty:ignore[unresolved-attribute]

        with mock.patch.dict(
            sys.modules,
            {"maya": fake_maya, "maya.cmds": fake_cmds, "maya.OpenMayaUI": None},
        ):
            self.assertEqual(qt_compat.scale_px(27), 54)

    def test_macos_or_no_maya_keeps_logical_size(self) -> None:
        qt_compat = _load_qt_compat_with_fake_qt("6.8.3")

        fake_mqtutil = types.SimpleNamespace(dpiScale=lambda val: val * 1.0)
        fake_omui = types.ModuleType("maya.OpenMayaUI")
        fake_omui.MQtUtil = fake_mqtutil  # ty:ignore[unresolved-attribute]
        fake_maya = types.ModuleType("maya")
        fake_maya.OpenMayaUI = fake_omui  # ty:ignore[unresolved-attribute]

        with mock.patch.dict(
            sys.modules,
            {"maya": fake_maya, "maya.OpenMayaUI": fake_omui},
        ):
            self.assertEqual(qt_compat.scale_px(27), 27)

        with mock.patch.dict(
            sys.modules,
            {"maya": None, "maya.OpenMayaUI": None, "maya.cmds": None},
        ):
            self.assertEqual(qt_compat.scale_px(27), 27)


if __name__ == "__main__":
    unittest.main()
