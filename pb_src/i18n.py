"""Playblast 工具双语本地化模块（默认跟随 Maya 语言，支持手动切换）。

- auto：跟随 Maya 界面语言（zh_* 显示简体中文，其余显示英文）
- en：强制英文
- zh：强制简体中文

仅负责界面文案翻译，底层 optionVar 与预设键名始终保持英文。
"""

from __future__ import annotations

from contextlib import suppress
from functools import lru_cache

from pb_src.config import DEFAULT_LANGUAGE, LANGUAGES

_ZH_CN: dict[str, str] = {
    "Playblast\nRight-click for output options": "拍屏\n右键打开输出选项",
    "Auto Play": "自动播放",
    "Sound": "音频",
    "Container": "容器格式",
    "Video Codec": "视频编码",
    "Resolution": "分辨率",
    "Quality": "画质",
    "Scale": "缩放比例",
    "Preset": "预设",
    "Language": "语言",
    "Auto": "跟随 Maya",
    "Playblast": "拍屏",
    "From View": "当前视口",
    "From Render Settings": "渲染设置",
    "High": "高",
    "Medium": "中",
    "Low": "低",
    "Default": "默认",
    "Save Preset": "保存预设",
    "Delete Current Preset": "删除当前预设",
    "Preset name:": "预设名称：",
    "Invalid Preset Name": "预设名称无效",
    "Use a name other than Default and avoid Windows filename characters.": (
        "请勿使用 Default，且不能包含 Windows 非法文件名字符。"
    ),
    "Replace Preset": "覆盖预设",
    'Replace preset "{name}"?': '确定覆盖预设“{name}”吗？',
    "Save Preset Failed": "保存预设失败",
    "Delete Preset": "删除预设",
    'Delete preset "{name}"?': '确定删除预设“{name}”吗？',
    "Delete Preset Failed": "删除预设失败",
    "Playblast Button Debug": "拍屏按钮调试",
    "{container} Video (*.{ext})": "{container} 视频 (*.{ext})",
    "Select Video Save Location": "选择视频保存位置",
    "Playblasting ({width}x{height})...": "正在拍屏 ({width}x{height})...",
    "No audio loaded on the time slider; exporting without sound.": (
        "时间滑块未加载音频，将输出无声视频。"
    ),
    "Audio file not found ({path}); exporting without sound.": (
        "找不到音频文件（{path}），将输出无声视频。"
    ),
    "Playblast cancelled.": "已取消拍屏。",
}

_LANGUAGE_PREFERENCE: str | None = None


@lru_cache(maxsize=1)
def _maya_ui_language() -> str:
    """查询当前 Maya 界面语言代码；非 Maya 环境默认返回 en_US。"""
    try:
        from maya import cmds

        language = cmds.about(uiLanguage=True)
    except Exception:  # noqa: BLE001
        return "en_US"
    return str(language or "en_US")


def get_language_preference() -> str:
    """读取当前生效的语言偏好（auto / en / zh）。"""
    global _LANGUAGE_PREFERENCE
    if _LANGUAGE_PREFERENCE is None:
        try:
            from pb_src import settings as settings_store

            _LANGUAGE_PREFERENCE = settings_store.read_language()
        except Exception:  # noqa: BLE001
            _LANGUAGE_PREFERENCE = DEFAULT_LANGUAGE
    return _LANGUAGE_PREFERENCE


def set_language_preference(mode: str) -> None:
    """更新语言偏好并持久化到 Maya optionVar。"""
    global _LANGUAGE_PREFERENCE
    normalized = mode.lower()
    if normalized not in LANGUAGES:
        raise ValueError(f"Unsupported language mode: {mode}. Expected one of: {', '.join(LANGUAGES)}.")
    _LANGUAGE_PREFERENCE = normalized
    with suppress(ImportError, RuntimeError):
        from pb_src import settings as settings_store

        settings_store.write_language(normalized)


def current_language() -> str:
    """返回当前生效的语言代码（zh_CN 或 en_US / Maya 语言代码）。"""
    preference = get_language_preference()
    if preference == "zh":
        return "zh_CN"
    if preference == "en":
        return "en_US"
    return _maya_ui_language()


def is_chinese(language: str | None = None) -> bool:
    code = current_language() if language is None else language
    return code.lower().startswith("zh")


def tr(text: str, *, language: str | None = None, **kwargs: object) -> str:
    """按当前语言翻译界面文案，并格式化占位符。"""
    template = _ZH_CN.get(text, text) if is_chinese(language) else text
    return template.format(**kwargs) if kwargs else template


def tr_preset(name: str, *, language: str | None = None) -> str:
    """仅翻译内置 Default 预设的显示名，用户自定义预设保持原名。"""
    if name == "Default":
        return tr("Default", language=language)
    return name
