"""Maya timeSlider 旁的 Playblast 按钮与右键选项菜单。

左键点击触发 playblast；右键点击弹出不自动关闭的输出选项菜单。
"""

from __future__ import annotations

from pb_src import playblast
from pb_src import settings as settings_store
from pb_src.config import (
    CONTAINER_CODECS,
    DEFAULT_CODEC,
    PlayblastSettings,
)
from pb_src.i18n import (
    get_language_preference,
    set_language_preference,
    tr,
    tr_preset,
)
from pb_src.ui import attach_timeslider, presets
from pb_src.ui.qt_compat import (
    QAction,
    QActionGroup,
    QtCore,
    QtGui,
    QtWidgets,
    event_global_pos,
    event_pos,
    icon_path,
    isValid,
    scale_px,
)

BUTTON_NAME = "playblastButton"
MENU_NAME = "playblastOptionsMenu"
ICON_FILE = "res_playblast_play.svg"
ICON_HOVER_FILE = "res_playblast_play_hover.svg"

_CONTAINER_LABELS = (("mp4", "MP4"), ("mkv", "MKV"))
_CODEC_LABELS = (
    ("av1", "AV1"),
    ("hevc", "H.265 / HEVC"),
    ("h264", "H.264 / AVC"),
)
_RESOLUTION_LABELS = (
    ("1280x720", "1280 × 720"),
    ("1920x1080", "1920 × 1080"),
    ("2560x1440", "2560 × 1440"),
    ("3840x2160", "3840 × 2160"),
    ("4096x2160", "4096 × 2160"),
    ("view", "From View"),
    ("render", "From Render Settings"),
)
_QUALITY_LABELS = (("high", "High"), ("medium", "Medium"), ("low", "Low"))
_SCALE_LABELS = (("25", "25%"), ("50", "50%"), ("75", "75%"), ("100", "100%"))
_LANGUAGE_LABELS = (("auto", "Auto"), ("en", "English"), ("zh", "中文"))

_BUTTON = None
_DEBUG_WINDOW = None
_RUNNING = False


def _run_playblast() -> None:
    global _RUNNING
    if _RUNNING:
        return
    _RUNNING = True
    try:
        playblast.playblast(settings_store.read_settings())
    finally:
        _RUNNING = False


def _add_choice_actions(
    menu: QtWidgets.QMenu,
    labels: tuple[tuple[str, str], ...],
    selected: str,
    group: QActionGroup | None = None,
) -> dict[str, QAction]:
    if group is None:
        group = QActionGroup(menu)
        group.setExclusive(True)
    actions: dict[str, QAction] = {}
    for value, label in labels:
        action = menu.addAction(tr(label))
        action.setCheckable(True)
        action.setData(value)
        action.setChecked(value == selected)
        group.addAction(action)
        actions[value] = action
    return actions


class _StayOpenMenu(QtWidgets.QMenu):
    """点击菜单内参数项时保持菜单打开，仅在点击 Playblast 或菜单外时关闭。"""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.close_action: QAction | None = None
        self.owner: object | None = None

    def mouseReleaseEvent(self, event) -> None:
        action = self.actionAt(event_pos(event))
        if action is None:
            event.accept()
            return
        if action.menu() is not None or action is self.close_action:
            super().mouseReleaseEvent(event)
            return
        action.trigger()
        event.accept()


class _OptionsMenuBuilder:
    """构建右键选项菜单并维护与 PlayblastSettings / 预设之间的同步。"""

    def __init__(self, button: QtWidgets.QWidget) -> None:
        self._button = button
        self._menu = _StayOpenMenu(button)
        self._menu.setObjectName(MENU_NAME)
        self._menu.owner = self
        self._settings = settings_store.read_settings()

        self._flag_actions: dict[str, QAction] = {}
        self._choice_actions: dict[str, dict[str, QAction]] = {}
        self._preset_actions: dict[str, QAction] = {}
        self._preset_menu: QtWidgets.QMenu | None = None
        self._preset_group: QActionGroup | None = None
        self._delete_preset_action: QAction | None = None
        self._loaded_presets: dict[str, PlayblastSettings] = {}
        self._syncing_ui = False

    def build(self) -> QtWidgets.QMenu:
        self._populate()
        return self._menu

    def _populate(self) -> None:
        self._settings = settings_store.read_settings()
        self._flag_actions.clear()
        self._choice_actions.clear()
        self._preset_actions.clear()
        self._preset_menu = None
        self._preset_group = None
        self._delete_preset_action = None
        self._menu.close_action = None

        self._build_flags()
        self._build_video_sections()
        self._build_choice_section(
            "Resolution", "resolution", _RESOLUTION_LABELS, self._settings.resolution, separate_after=5
        )
        self._build_choice_section(
            "Quality", "quality", _QUALITY_LABELS, self._settings.quality
        )
        self._build_choice_section(
            "Scale", "scale", _SCALE_LABELS, str(self._settings.scale)
        )
        self._build_presets()
        self._build_language_menu()
        self._build_playblast_action()

    def _rebuild(self) -> None:
        self._menu.clear()
        self._populate()
        self._button.setToolTip(tr("Playblast\nRight-click for output options"))
        self._menu.adjustSize()

    def _build_flags(self) -> None:
        for label, field_name in (("Auto Play", "auto_play"), ("Sound", "sound")):
            action = self._menu.addAction(tr(label))
            action.setCheckable(True)
            action.setChecked(bool(getattr(self._settings, field_name)))
            action.toggled.connect(
                lambda checked, key=field_name: self._on_flag_toggled(key, checked)
            )
            self._flag_actions[field_name] = action

    def _build_video_sections(self) -> None:
        self._menu.addSection(tr("Container"))
        container_actions = _add_choice_actions(
            self._menu, _CONTAINER_LABELS, self._settings.container
        )
        self._choice_actions["container"] = container_actions

        self._menu.addSection(tr("Video Codec"))
        codec_actions = _add_choice_actions(self._menu, _CODEC_LABELS, self._settings.codec)
        self._choice_actions["codec"] = codec_actions

        for value, action in codec_actions.items():
            action.triggered.connect(
                lambda _checked=False, choice=value: self._update_setting("codec", choice)
            )
        for value, action in container_actions.items():
            action.triggered.connect(
                lambda _checked=False, choice=value: self._on_container_selected(choice)
            )
        self._refresh_codec_enabled_state(self._settings.container)

    def _build_choice_section(
        self,
        title: str,
        field_name: str,
        labels: tuple[tuple[str, str], ...],
        current: str,
        separate_after: int | None = None,
    ) -> None:
        self._menu.addSection(tr(title))
        if separate_after is None:
            actions = _add_choice_actions(self._menu, labels, current)
        else:
            group = QActionGroup(self._menu)
            group.setExclusive(True)
            actions = _add_choice_actions(self._menu, labels[:separate_after], current, group)
            self._menu.addSeparator()
            actions.update(
                _add_choice_actions(self._menu, labels[separate_after:], current, group)
            )
        self._choice_actions[field_name] = actions
        for value, action in actions.items():
            parsed_value: object = int(value) if field_name == "scale" else value
            action.triggered.connect(
                lambda _checked=False, key=field_name, choice=parsed_value: self._update_setting(
                    key, choice
                )
            )

    def _build_presets(self) -> None:
        self._loaded_presets = presets.load_presets(PlayblastSettings())
        self._menu.addSection(tr("Preset"))
        self._preset_menu = _StayOpenMenu(self._menu)
        self._preset_menu.setTitle(tr("Preset"))
        self._menu.addMenu(self._preset_menu)
        self._preset_group = QActionGroup(self._preset_menu)
        self._preset_group.setExclusive(True)

        self._add_preset_action(presets.DEFAULT_PRESET_NAME)
        for name in sorted(
            (n for n in self._loaded_presets if n != presets.DEFAULT_PRESET_NAME),
            key=str.casefold,
        ):
            self._add_preset_action(name)

        self._menu.addSeparator()
        save_action = self._menu.addAction(tr("Save Preset"))
        save_action.triggered.connect(self._save_preset)
        self._delete_preset_action = self._menu.addAction(tr("Delete Current Preset"))
        self._delete_preset_action.triggered.connect(self._delete_preset)

        # 仅当保存的预设与当前 optionVar 设置一致时高亮预设，绝不覆盖用户自定义设置。
        stored_preset = settings_store.read_preset_name()
        if (
            stored_preset in self._loaded_presets
            and self._loaded_presets[stored_preset] == self._settings
        ):
            self._preset_actions[stored_preset].setChecked(True)
            self._delete_preset_action.setEnabled(stored_preset != presets.DEFAULT_PRESET_NAME)
        else:
            self._delete_preset_action.setEnabled(False)

    def _build_language_menu(self) -> None:
        self._menu.addSeparator()
        language_menu = _StayOpenMenu(self._menu)
        language_menu.setTitle(tr("Language"))
        self._menu.addMenu(language_menu)
        actions = _add_choice_actions(language_menu, _LANGUAGE_LABELS, get_language_preference())
        for value, action in actions.items():
            action.triggered.connect(
                lambda _checked=False, choice=value: self._on_language_selected(choice)
            )

    def _on_language_selected(self, mode: str) -> None:
        if mode == get_language_preference():
            return
        set_language_preference(mode)
        QtCore.QTimer.singleShot(0, self._rebuild)

    def _build_playblast_action(self) -> None:
        self._menu.addSection(tr("Playblast"))
        playblast_action = self._menu.addAction(QtGui.QIcon(icon_path(ICON_FILE)), tr("Playblast"))
        playblast_action.triggered.connect(_run_playblast)
        self._menu.close_action = playblast_action

    def _add_preset_action(self, name: str) -> QAction:
        assert self._preset_menu is not None and self._preset_group is not None
        action = self._preset_menu.addAction(tr_preset(name))
        action.setCheckable(True)
        self._preset_group.addAction(action)
        action.triggered.connect(
            lambda _checked=False, preset_name=name: self._apply_preset(preset_name)
        )
        self._preset_actions[name] = action
        return action

    def _refresh_codec_enabled_state(self, container: str) -> None:
        allowed = CONTAINER_CODECS[container]
        for value, action in self._choice_actions["codec"].items():
            action.setEnabled(value in allowed)

    def _mark_custom_settings(self) -> None:
        settings_store.write_preset_name("")
        if self._preset_group is not None:
            self._preset_group.setExclusive(False)
            for action in self._preset_actions.values():
                action.setChecked(False)
            self._preset_group.setExclusive(True)
        if self._delete_preset_action is not None:
            self._delete_preset_action.setEnabled(False)

    def _update_setting(self, field_name: str, value: object) -> None:
        if self._syncing_ui:
            return
        self._settings = self._settings.with_updates(**{field_name: value})
        settings_store.write_settings(self._settings)
        self._mark_custom_settings()

    def _on_flag_toggled(self, field_name: str, checked: bool) -> None:
        self._update_setting(field_name, checked)

    def _on_container_selected(self, container: str) -> None:
        if self._syncing_ui:
            return
        allowed = CONTAINER_CODECS[container]
        codec = self._settings.codec if self._settings.codec in allowed else DEFAULT_CODEC
        self._settings = self._settings.with_updates(container=container, codec=codec)
        settings_store.write_settings(self._settings)
        self._refresh_codec_enabled_state(container)
        self._choice_actions["codec"][codec].setChecked(True)
        self._mark_custom_settings()

    def _apply_preset(self, name: str) -> None:
        preset = self._loaded_presets[name]
        self._settings = preset
        settings_store.write_settings(preset)

        self._syncing_ui = True
        try:
            self._flag_actions["auto_play"].setChecked(preset.auto_play)
            self._flag_actions["sound"].setChecked(preset.sound)
            self._choice_actions["container"][preset.container].setChecked(True)
            self._refresh_codec_enabled_state(preset.container)
            self._choice_actions["codec"][preset.codec].setChecked(True)
            self._choice_actions["resolution"][preset.resolution].setChecked(True)
            self._choice_actions["quality"][preset.quality].setChecked(True)
            self._choice_actions["scale"][str(preset.scale)].setChecked(True)
        finally:
            self._syncing_ui = False

        settings_store.write_preset_name(name)
        self._preset_actions[name].setChecked(True)
        if self._delete_preset_action is not None:
            self._delete_preset_action.setEnabled(name != presets.DEFAULT_PRESET_NAME)

    def _save_preset(self) -> None:
        name, accepted = QtWidgets.QInputDialog.getText(
            self._button, tr("Save Preset"), tr("Preset name:")
        )
        name = name.strip()
        if not accepted or not name:
            return
        if not presets.is_valid_name(name):
            QtWidgets.QMessageBox.warning(
                self._button,
                tr("Invalid Preset Name"),
                tr("Use a name other than Default and avoid Windows filename characters."),
            )
            return

        path = presets.PRESET_DIR / f"{name}.json"
        if path.exists():
            buttons = QtWidgets.QMessageBox.StandardButton
            answer = QtWidgets.QMessageBox.question(
                self._button,
                tr("Replace Preset"),
                tr('Replace preset "{name}"?', name=name),
                buttons.Yes | buttons.No,
                buttons.No,
            )
            if answer != buttons.Yes:
                return

        try:
            presets.save_preset(name, self._settings)
        except OSError as err:
            QtWidgets.QMessageBox.critical(self._button, tr("Save Preset Failed"), str(err))
            return

        self._loaded_presets[name] = self._settings
        if name not in self._preset_actions:
            self._add_preset_action(name)
        settings_store.write_preset_name(name)
        self._preset_actions[name].setChecked(True)
        if self._delete_preset_action is not None:
            self._delete_preset_action.setEnabled(True)

    def _delete_preset(self) -> None:
        name = settings_store.read_preset_name()
        if name not in self._preset_actions or name == presets.DEFAULT_PRESET_NAME:
            return
        buttons = QtWidgets.QMessageBox.StandardButton
        answer = QtWidgets.QMessageBox.question(
            self._button,
            tr("Delete Preset"),
            tr('Delete preset "{name}"?', name=name),
            buttons.Yes | buttons.No,
            buttons.No,
        )
        if answer != buttons.Yes:
            return
        try:
            presets.delete_preset(name)
        except OSError as err:
            QtWidgets.QMessageBox.critical(self._button, tr("Delete Preset Failed"), str(err))
            return

        action = self._preset_actions.pop(name)
        if self._preset_group is not None:
            self._preset_group.removeAction(action)
        action.deleteLater()
        self._loaded_presets.pop(name, None)
        self._apply_preset(presets.DEFAULT_PRESET_NAME)


class _ButtonEventFilter(QtCore.QObject):
    """处理按钮悬停换图标、左键拍屏与右键弹出选项菜单。"""

    def __init__(
        self,
        menu: QtWidgets.QMenu,
        button: QtWidgets.QToolButton,
        normal_icon: QtGui.QIcon,
        hover_icon: QtGui.QIcon,
    ) -> None:
        super().__init__(button)
        self._menu = menu
        self._button = button
        self._normal_icon = normal_icon
        self._hover_icon = hover_icon
        self._left_pressed = False

    def eventFilter(self, watched, event) -> bool:
        event_type = event.type()
        event_enum = QtCore.QEvent.Type
        mouse_button = QtCore.Qt.MouseButton
        if event_type == event_enum.Enter:
            self._button.setIcon(self._hover_icon)
        elif event_type == event_enum.Leave:
            self._button.setIcon(self._normal_icon)
        elif event_type == event_enum.MouseButtonPress:
            if event.button() == mouse_button.RightButton:
                event.accept()
                return True
            if event.button() == mouse_button.LeftButton:
                self._left_pressed = True
        elif event_type == event_enum.MouseButtonRelease:
            if event.button() == mouse_button.RightButton:
                self._menu.popup(event_global_pos(event))
                event.accept()
                return True
            if event.button() == mouse_button.LeftButton:
                was_pressed = self._left_pressed
                self._left_pressed = False
                if was_pressed and self._button.rect().contains(event_pos(event)):
                    _run_playblast()
                event.accept()
                return True
        elif event_type == event_enum.ContextMenu:
            if not self._menu.isVisible():
                self._menu.popup(event_global_pos(event))
            event.accept()
            return True
        return super().eventFilter(watched, event)


def _build_button(parent: QtWidgets.QWidget | None = None) -> QtWidgets.QToolButton:
    button = QtWidgets.QToolButton(parent)
    button.setObjectName(BUTTON_NAME)
    button_size = scale_px(27)
    button.setFixedSize(button_size, button_size)
    button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)

    normal_icon = QtGui.QIcon(icon_path(ICON_FILE))
    hover_icon = QtGui.QIcon(icon_path(ICON_HOVER_FILE))
    button.setIcon(normal_icon)
    button.setIconSize(QtCore.QSize(button_size, button_size))
    button.setToolTip(tr("Playblast\nRight-click for output options"))
    button.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
    button.setStyleSheet(
        f"QToolButton#{BUTTON_NAME} {{ background: transparent; border: none; }}"
        f"QToolButton#{BUTTON_NAME}:hover {{ background: transparent; }}"
    )

    menu = _OptionsMenuBuilder(button).build()
    button.installEventFilter(_ButtonEventFilter(menu, button, normal_icon, hover_icon))
    return button


def show_debug_window() -> QtWidgets.QDialog:
    """调试用：在独立窗口中显示 Playblast 按钮（不挂到 Maya 原生控件）。"""
    global _DEBUG_WINDOW

    if _DEBUG_WINDOW is not None and isValid(_DEBUG_WINDOW):
        _DEBUG_WINDOW.show()
        _DEBUG_WINDOW.raise_()
        _DEBUG_WINDOW.activateWindow()
        return _DEBUG_WINDOW

    _DEBUG_WINDOW = QtWidgets.QDialog()
    _DEBUG_WINDOW.setObjectName("playblastDebugWindow")
    _DEBUG_WINDOW.setWindowTitle(tr("Playblast Button Debug"))
    layout = QtWidgets.QVBoxLayout(_DEBUG_WINDOW)
    layout.addWidget(_build_button(_DEBUG_WINDOW))
    _DEBUG_WINDOW.show()
    return _DEBUG_WINDOW


def create_button() -> QtWidgets.QToolButton:
    """创建或复用 Playblast 按钮（左键拍屏，右键选项）。"""
    global _BUTTON

    if _BUTTON is not None and isValid(_BUTTON):
        return _BUTTON

    _BUTTON = _build_button(None)
    return _BUTTON


def attach_button_in_maya() -> None:
    button = create_button()
    attach_timeslider.attach(button)
