"""Maya optionVar 持久化层。

集中管理拍屏设置、当前预设名以及上次视频保存目录的读写，
保持 UI 与核心编排层不直接操作 optionVar 细节。
"""

from __future__ import annotations

from pathlib import Path

from maya import cmds

from pb_src.config import (
    AUTO_PLAY_OPTION,
    CODEC_OPTION,
    CONTAINER_CODECS,
    CONTAINER_OPTION,
    DEFAULT_AUTO_PLAY,
    DEFAULT_CODEC,
    DEFAULT_CONTAINER,
    DEFAULT_LANGUAGE,
    DEFAULT_QUALITY,
    DEFAULT_RESOLUTION,
    DEFAULT_SCALE,
    DEFAULT_SOUND,
    LANGUAGE_OPTION,
    LANGUAGES,
    LAST_OUTPUT_PATH_OPTION,
    PRESET_OPTION,
    QUALITY_OPTION,
    QUALITY_VALUES,
    RESOLUTION_CHOICES,
    RESOLUTION_OPTION,
    SCALE_OPTION,
    SCALES,
    SOUND_OPTION,
    SOFTWARE_ENCODERS,
    PlayblastSettings,
)


def _query_option(option: str) -> object:
    return cmds.optionVar(  # ty:ignore[no-matching-overload]
        query=option
    )


def _read_choice(option: str, allowed: tuple[str, ...], default: str) -> str:
    if cmds.optionVar(exists=option):
        value = str(_query_option(option)).lower()
        if value in allowed:
            return value
    cmds.optionVar(stringValue=(option, default))
    return default


def _read_flag(option: str, default: bool) -> bool:
    if not cmds.optionVar(exists=option):
        cmds.optionVar(intValue=(option, int(default)))
        return default
    return bool(_query_option(option))


def read_settings() -> PlayblastSettings:
    """从 Maya optionVar 读取完整输出配置，非法组合自动回退到默认值。"""
    container = _read_choice(CONTAINER_OPTION, tuple(CONTAINER_CODECS), DEFAULT_CONTAINER)
    codec = _read_choice(CODEC_OPTION, tuple(SOFTWARE_ENCODERS), DEFAULT_CODEC)
    if codec not in CONTAINER_CODECS[container]:
        codec = DEFAULT_CODEC
        cmds.optionVar(stringValue=(CODEC_OPTION, codec))

    resolution = _read_choice(RESOLUTION_OPTION, RESOLUTION_CHOICES, DEFAULT_RESOLUTION)
    scale = int(_read_choice(SCALE_OPTION, tuple(str(v) for v in SCALES), str(DEFAULT_SCALE)))
    quality = _read_choice(QUALITY_OPTION, tuple(QUALITY_VALUES), DEFAULT_QUALITY)
    auto_play = _read_flag(AUTO_PLAY_OPTION, DEFAULT_AUTO_PLAY)
    sound = _read_flag(SOUND_OPTION, DEFAULT_SOUND)

    return PlayblastSettings(
        container=container,
        codec=codec,
        resolution=resolution,
        scale=scale,
        quality=quality,
        auto_play=auto_play,
        sound=sound,
    )


def write_settings(settings: PlayblastSettings) -> None:
    """把配置写入 Maya optionVar。"""
    cmds.optionVar(stringValue=(CONTAINER_OPTION, settings.container))
    cmds.optionVar(stringValue=(CODEC_OPTION, settings.codec))
    cmds.optionVar(stringValue=(RESOLUTION_OPTION, settings.resolution))
    cmds.optionVar(stringValue=(SCALE_OPTION, str(settings.scale)))
    cmds.optionVar(stringValue=(QUALITY_OPTION, settings.quality))
    cmds.optionVar(intValue=(AUTO_PLAY_OPTION, int(settings.auto_play)))
    cmds.optionVar(intValue=(SOUND_OPTION, int(settings.sound)))


def read_preset_name() -> str:
    """读取上次选中的预设名；自定义状态返回空字符串。"""
    if not cmds.optionVar(exists=PRESET_OPTION):
        return ""
    return str(_query_option(PRESET_OPTION))


def write_preset_name(name: str) -> None:
    cmds.optionVar(stringValue=(PRESET_OPTION, name))


def read_language() -> str:
    """读取界面语言偏好（auto / en / zh）。"""
    return _read_choice(LANGUAGE_OPTION, LANGUAGES, DEFAULT_LANGUAGE)


def write_language(language: str) -> None:
    cmds.optionVar(stringValue=(LANGUAGE_OPTION, language))


def read_last_output_directory() -> str:
    """读取上次输出文件所在目录（供文件保存对话框定位）。"""
    if not cmds.optionVar(exists=LAST_OUTPUT_PATH_OPTION):
        return ""
    previous_path = Path(str(_query_option(LAST_OUTPUT_PATH_OPTION)))
    return previous_path.parent.as_posix()


def write_last_output_path(output_path: Path) -> None:
    cmds.optionVar(stringValue=(LAST_OUTPUT_PATH_OPTION, output_path.as_posix()))
    cmds.savePrefs(general=True)
