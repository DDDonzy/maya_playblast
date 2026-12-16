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


def scale_px(base_dp: int) -> int:
    """将逻辑像素换算为当前 Qt / Maya DPI 下的控件尺寸。

    - Qt 6（Maya 2025–2027）：全局自动 High-DPI 缩放，直接使用逻辑像素；
    - Qt 5（Maya 2022–2024）：按 Maya 的 mayaDpiSetting 缩放系数换算。
    """
    if IS_QT6:
        return base_dp
    try:
        from maya import cmds

        factor = float(cmds.mayaDpiSetting(query=True, realScaleValue=True))
    except Exception:  # noqa: BLE001
        factor = 1.0
    return max(16, round(base_dp * factor))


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
