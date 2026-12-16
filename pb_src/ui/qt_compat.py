"""PySide6 / PySide2 轻量兼容层与图标资源路径解析。"""

from __future__ import annotations

from pathlib import Path

try:
    from PySide6 import QtCore, QtGui, QtWidgets  # ty:ignore[unresolved-import]
    from shiboken6 import isValid, wrapInstance  # ty:ignore[unresolved-import]
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets  # ty:ignore[unresolved-import]
    from shiboken2 import isValid, wrapInstance  # ty:ignore[unresolved-import]

QAction = getattr(QtGui, "QAction", None) or QtWidgets.QAction
QActionGroup = getattr(QtGui, "QActionGroup", None) or QtWidgets.QActionGroup

RES_DIR = Path(__file__).resolve().parent.parent.parent / "res"


def icon_path(filename: str) -> str:
    """返回 res 目录中图标资源的 POSIX 路径字符串。"""
    return (RES_DIR / filename).as_posix()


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
    "RES_DIR",
    "QAction",
    "QActionGroup",
    "QtCore",
    "QtGui",
    "QtWidgets",
    "event_global_pos",
    "event_pos",
    "icon_path",
    "isValid",
    "wrapInstance",
]
