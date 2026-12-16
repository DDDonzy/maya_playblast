"""PySide6 / PySide2 跨版本兼容层（覆盖 Maya 2022–2027 / Qt 5.15–6.8+）。"""

from __future__ import annotations

from pathlib import Path

try:
    from PySide6 import QtCore, QtGui, QtWidgets  # ty:ignore[unresolved-import]
    from shiboken6 import getCppPointer, isValid, wrapInstance  # ty:ignore[unresolved-import]
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets  # ty:ignore[unresolved-import]
    from shiboken2 import getCppPointer, isValid, wrapInstance  # ty:ignore[unresolved-import]

IS_QT6 = QtCore.qVersion().startswith("6.")

QAction = getattr(QtGui, "QAction", None) or QtWidgets.QAction
QActionGroup = getattr(QtGui, "QActionGroup", None) or QtWidgets.QActionGroup

RES_DIR = Path(__file__).resolve().parent.parent.parent / "res"


def icon_path(filename: str) -> str:
    """返回 res 目录中图标资源的 POSIX 路径字符串。"""
    return (RES_DIR / filename).as_posix()


def _maya_dpi_scale() -> float:
    """获取 Maya 对自定义 Qt 控件实际需要乘上的 DPI 缩放系数。

    在 Windows / Linux 上，即使是 Qt 6（Maya 2025–2027），Maya 依然禁用 Qt 自动
    High-DPI 坐标缩放（devicePixelRatio 为 1.0），而是继续通过 MQtUtil.dpiScale /
    mayaDpiSetting 缩放原生与自定义 Qt 控件；在 macOS Retina 下返回 1.0，交由系统
    逻辑点自动缩放。
    """
    try:
        import maya.OpenMayaUI as omui

        factor = float(omui.MQtUtil.dpiScale(1.0))  # ty:ignore[unresolved-attribute]
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError):
        factor = 0.0
    if factor > 0:
        return factor

    try:
        from maya import cmds

        if hasattr(cmds, "mayaDpiSetting"):
            factor = float(cmds.mayaDpiSetting(query=True, realScaleValue=True))
    except (ImportError, AttributeError, RuntimeError, TypeError, ValueError):
        factor = 0.0
    if factor > 0:
        return factor

    return 1.0


def scale_px(base_dp: int) -> int:
    """将逻辑像素换算为当前 Maya DPI 下的 Qt 控件像素尺寸。"""
    return max(16, round(base_dp * _maya_dpi_scale()))


def event_pos(event) -> QtCore.QPoint:
    """兼容 Qt5/Qt6 鼠标事件相对坐标。"""
    if hasattr(event, "position"):
        return event.position().toPoint()
    return event.pos()


def event_global_pos(event) -> QtCore.QPoint:
    """兼容 Qt5/Qt6 鼠标与右键菜单事件全局坐标。"""
    if hasattr(event, "globalPosition"):
        return event.globalPosition().toPoint()
    return event.globalPos()


__all__ = [
    "IS_QT6",
    "RES_DIR",
    "QAction",
    "QActionGroup",
    "QtCore",
    "QtGui",
    "QtWidgets",
    "event_global_pos",
    "event_pos",
    "getCppPointer",
    "icon_path",
    "isValid",
    "scale_px",
    "wrapInstance",
]
