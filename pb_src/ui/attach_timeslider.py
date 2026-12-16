"""将自定义 Qt 控件幂等挂载到 Maya timeSlider 旁。"""

from __future__ import annotations

import maya.OpenMayaUI as omui
from maya import cmds

from pb_src.ui.qt_compat import QtWidgets, wrapInstance

TARGET_LAYOUT_NAME = "MainTimeSliderLayout"
HOST_OBJECT_NAME = "playblastTimeSliderHost"
MAX_PARENT_STEPS = 20


def _get_maya_control(name: str) -> QtWidgets.QWidget | None:
    """按 Maya 控件名取回其 Qt 控件；找不到返回 None。"""
    maya_control = omui.MQtUtil.findControl(name)  # ty:ignore[unresolved-attribute]
    if not maya_control:
        return None
    return wrapInstance(int(maya_control), QtWidgets.QWidget)


def _find_layout_from(widget: QtWidgets.QWidget) -> QtWidgets.QWidget:
    """从给定控件向上查找 objectName == TARGET_LAYOUT_NAME 的父级。"""
    current = widget
    for _ in range(MAX_PARENT_STEPS + 1):
        if current is None:
            break
        if current.objectName() == TARGET_LAYOUT_NAME:
            return current
        current = current.parent()
    raise RuntimeError(
        f"Could not find '{TARGET_LAYOUT_NAME}' within {MAX_PARENT_STEPS} parents "
        f"from '{widget.objectName() or widget}'."
    )


def attach(widget: QtWidgets.QWidget) -> QtWidgets.QWidget | None:
    """把传入控件挂载到 Maya 主 timeSlider 的 MainTimeSliderLayout 右侧（幂等）。"""
    time_controls = cmds.lsUI(type="timeControl") or []
    for control_name in time_controls:
        time_control_widget = _get_maya_control(control_name)
        if time_control_widget is None:
            continue

        slider_container = _find_layout_from(time_control_widget)
        parent = slider_container.parent()

        # 已挂载过则复用现有宿主，热重装时替换旧按钮，避免重复包裹或按钮重叠。
        if parent is not None and parent.objectName() == HOST_OBJECT_NAME:
            host_layout = parent.layout()
            if host_layout is not None and host_layout.indexOf(widget) == -1:
                if widget.objectName():
                    for index in reversed(range(host_layout.count())):
                        item = host_layout.itemAt(index)
                        existing = item.widget() if item is not None else None
                        if (
                            existing is not None
                            and existing is not widget
                            and existing.objectName() == widget.objectName()
                        ):
                            host_layout.removeWidget(existing)
                            existing.setParent(None)
                            existing.deleteLater()
                host_layout.addWidget(widget)
            return parent

        host = QtWidgets.QWidget(parent)
        host.setObjectName(HOST_OBJECT_NAME)

        layout = QtWidgets.QHBoxLayout(host)
        layout.setContentsMargins(0, 0, 20, 0)
        layout.addWidget(slider_container)
        layout.addWidget(widget)

        if parent is not None and parent.layout() is not None:
            parent.layout().addWidget(host)

        return host

    return None
