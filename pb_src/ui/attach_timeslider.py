"""将自定义 Qt 控件无侵入挂载到 Maya 原生 Time Slider 布局中。

优先使用 Maya 自 1996 年沿用至今的原生 $gTimeSliderForm (formLayout) 与
MQtUtil.addWidgetToMayaLayout 直接嵌入按钮，不劫持/重挂任何原生 Maya 控件，
兼容 Maya 2022–2027（PySide2 / PySide6 / Shiboken6）。
"""

from __future__ import annotations

import maya.OpenMayaUI as omui
from maya import cmds, mel

from pb_src.ui.qt_compat import QtWidgets, getCppPointer, wrapInstance

HOST_LAYOUT_NAME = "playblastButtonLayout"
DEFAULT_FORM_NAME = "MainTimeSliderLayout"
_LEGACY_WRAPPER_PREFIXES = ("playblastTimeSliderHost", "MyCustomHamburgerBox")
_RIGHT_MARGIN = 14
_SIBLING_SPACING = 8
_NATIVE_RIGHT_MARGIN = 7


def _form_exists(name: str) -> bool:
    return bool(cmds.formLayout(name, exists=True))


def _form_children(form: str) -> list[str]:
    children = cmds.formLayout(form, query=True, childArray=True)
    return list(children) if isinstance(children, (list, tuple)) else []


def _find_time_slider_form() -> str | None:
    """定位 Maya 原生时间滑块 formLayout 名称。"""
    try:
        form = str(mel.eval("$pbTimeSliderFormTmp = $gTimeSliderForm;"))
        if form and _form_exists(form):
            return form
    except RuntimeError:
        pass

    if _form_exists(DEFAULT_FORM_NAME):
        return DEFAULT_FORM_NAME

    # 兜底：从 timeControl 向上回溯最近的 formLayout
    for control in cmds.lsUI(type="timeControl") or []:
        parts = str(control).split("|")
        for depth in range(len(parts) - 1, 0, -1):
            candidate = "|".join(parts[:depth])
            if _form_exists(candidate):
                return candidate
    return None


def _unwrap_legacy_hosts(form: str) -> None:
    """清理旧版插件残留的外层 Qt 包装壳，把 MainTimeSliderLayout 还原回原生父级。"""
    ptr = omui.MQtUtil.findControl(form)  # ty:ignore[unresolved-attribute]
    if not ptr:
        return
    form_widget = wrapInstance(int(ptr), QtWidgets.QWidget)
    if not isinstance(form_widget, QtWidgets.QWidget):
        return

    wrappers: list[QtWidgets.QWidget] = []
    current = form_widget.parentWidget()
    while current is not None and current.objectName().startswith(_LEGACY_WRAPPER_PREFIXES):
        wrappers.append(current)
        current = current.parentWidget()

    if wrappers and current is not None and current.layout() is not None:
        current.layout().addWidget(form_widget)
        for wrapper in wrappers:
            wrapper.setParent(None)
            wrapper.deleteLater()


def _is_widget_in_host(widget: QtWidgets.QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None:
        if parent.objectName() == HOST_LAYOUT_NAME:
            return True
        parent = parent.parentWidget()
    return False


def detach() -> None:
    """从时间滑块干净卸载按钮宿主，并恢复 Maya 原生右侧按钮边距。"""
    form = _find_time_slider_form()
    if form is None:
        return

    children = _form_children(form)
    host_full = next((c for c in children if c.split("|")[-1] == HOST_LAYOUT_NAME), None)
    if host_full is not None:
        siblings = [c for c in children if c != host_full]
        if siblings:
            cmds.formLayout(
                form,
                edit=True,
                attachForm=[(siblings[-1], "right", _NATIVE_RIGHT_MARGIN)],
            )
        cmds.deleteUI(host_full)


def _attach_qt_fallback(widget: QtWidgets.QWidget) -> bool:
    """极少数未来版本找不到 formLayout 时的无侵入 Qt 兜底。"""
    for control in cmds.lsUI(type="timeControl") or []:
        ptr = omui.MQtUtil.findControl(control)  # ty:ignore[unresolved-attribute]
        if not ptr:
            continue
        current = wrapInstance(int(ptr), QtWidgets.QWidget)
        for _ in range(10):
            if not isinstance(current, QtWidgets.QWidget):
                break
            layout = current.layout()
            if isinstance(layout, QtWidgets.QHBoxLayout):
                if layout.indexOf(widget) == -1:
                    layout.addWidget(widget)
                return True
            current = current.parentWidget()
    return False


def attach(widget: QtWidgets.QWidget) -> str | None:
    """把自定义 Qt 控件无侵入嵌入 Maya 主时间滑块右侧（幂等、支持热重装）。"""
    form = _find_time_slider_form()
    if form is None:
        return HOST_LAYOUT_NAME if _attach_qt_fallback(widget) else None

    _unwrap_legacy_hosts(form)

    # 幂等：当前按钮已经挂在原生宿主内则直接返回。
    if cmds.layout(HOST_LAYOUT_NAME, exists=True) and _is_widget_in_host(widget):
        return HOST_LAYOUT_NAME

    # 清理可能残留的旧宿主与旧按钮（例如热重装）
    detach()

    siblings = _form_children(form)
    cmds.setParent(form)
    host_layout = cmds.rowLayout(
        HOST_LAYOUT_NAME,
        numberOfColumns=1,
        columnAlign=(1, "center"),
    )

    layout_ptr = omui.MQtUtil.findLayout(host_layout)  # ty:ignore[unresolved-attribute]
    widget_ptr = int(getCppPointer(widget)[0])
    omui.MQtUtil.addWidgetToMayaLayout(widget_ptr, int(layout_ptr))  # ty:ignore[unresolved-attribute]

    attach_form = [
        (host_layout, "top", 0),
        (host_layout, "bottom", 0),
        (host_layout, "right", _RIGHT_MARGIN),
    ]
    if siblings:
        cmds.formLayout(
            form,
            edit=True,
            attachForm=attach_form,
            attachNone=[(host_layout, "left")],
            attachControl=[(siblings[-1], "right", _SIBLING_SPACING, host_layout)],
        )
    else:
        cmds.formLayout(
            form,
            edit=True,
            attachForm=attach_form,
            attachNone=[(host_layout, "left")],
        )
    return host_layout
