"""Playblast 工具的配置模型与常量定义。

纯 Python 模块，无 Maya / Qt 依赖，供 core / video / ui / tests 共用。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

DEFAULT_CONTAINER = "mp4"
DEFAULT_CODEC = "h264"
DEFAULT_RESOLUTION = "view"
DEFAULT_SCALE = 100
DEFAULT_QUALITY = "high"
DEFAULT_AUTO_PLAY = True
DEFAULT_SOUND = True
DEFAULT_LANGUAGE = "auto"

LANGUAGES: tuple[str, ...] = ("auto", "en", "zh")

CONTAINER_CODECS: dict[str, tuple[str, ...]] = {
    "mp4": ("h264", "hevc", "av1"),
    "mkv": ("h264", "hevc", "av1"),
}

# 运行时按顺序探测可用的硬件编码器，全部不可用时回退到最后的 CPU 软编。
CODEC_ENCODER_CANDIDATES: dict[str, tuple[str, ...]] = {
    "h264": ("h264_nvenc", "h264_amf", "h264_qsv", "h264_mf", "libx264"),
    "hevc": ("hevc_nvenc", "hevc_amf", "hevc_qsv", "libx265"),
    "av1": ("av1_nvenc", "av1_amf", "av1_qsv", "libaom-av1"),
}

SOFTWARE_ENCODERS: dict[str, str] = {
    "h264": "libx264",
    "hevc": "libx265",
    "av1": "libaom-av1",
}

RESOLUTION_PRESETS: dict[str, tuple[int, int]] = {
    "1280x720": (1280, 720),
    "1920x1080": (1920, 1080),
    "2560x1440": (2560, 1440),
    "3840x2160": (3840, 2160),
    "4096x2160": (4096, 2160),
}
RESOLUTION_CHOICES: tuple[str, ...] = (*RESOLUTION_PRESETS, "view", "render")

SCALES: tuple[int, ...] = (25, 50, 75, 100)

# 各画质档位对应的 CRF / CQ / QP 基准值（数值越小画质越高）。
QUALITY_VALUES: dict[str, dict[str, int]] = {
    "high": {"h264": 18, "hevc": 21, "av1": 28},
    "medium": {"h264": 23, "hevc": 26, "av1": 34},
    "low": {"h264": 28, "hevc": 31, "av1": 40},
}
# Windows Media Foundation (h264_mf) 使用 0-100 质量标尺（数值越大画质越高）。
MF_QUALITY_VALUES: dict[str, int] = {
    "high": 90,
    "medium": 75,
    "low": 60,
}

# Maya optionVar 键名（保持与历史版本一致）
LAST_OUTPUT_PATH_OPTION = "playblastToolsLastOutputPath"
AUTO_PLAY_OPTION = "playblastToolsAutoPlay"
SOUND_OPTION = "playblastToolsSound"
CONTAINER_OPTION = "playblastToolsContainer"
CODEC_OPTION = "playblastToolsCodec"
RESOLUTION_OPTION = "playblastToolsResolution"
SCALE_OPTION = "playblastToolsScale"
QUALITY_OPTION = "playblastToolsQuality"
PRESET_OPTION = "playblastToolsPreset"
LANGUAGE_OPTION = "playblastToolsLanguage"


def ensure_video_format(container: str, codec: str) -> None:
    if container not in CONTAINER_CODECS:
        raise ValueError(
            f"Unsupported video container: {container}. "
            f"Expected one of: {', '.join(CONTAINER_CODECS)}."
        )
    if codec not in CONTAINER_CODECS[container]:
        raise ValueError(f"{codec} is not supported in the {container} container.")


def ensure_resolution(resolution: str) -> None:
    if resolution not in RESOLUTION_CHOICES:
        raise ValueError(
            f"Unsupported resolution: {resolution}. "
            f"Expected one of: {', '.join(RESOLUTION_CHOICES)}."
        )


def ensure_scale(scale: int) -> None:
    if isinstance(scale, bool) or not isinstance(scale, int) or not 10 <= scale <= 100:
        raise ValueError("Resolution scale must be an integer between 10 and 100 percent.")


def ensure_quality(quality: str) -> None:
    if quality not in QUALITY_VALUES:
        raise ValueError(
            f"Unsupported video quality: {quality}. "
            f"Expected one of: {', '.join(QUALITY_VALUES)}."
        )


@dataclass(frozen=True)
class PlayblastSettings:
    """一次拍屏输出参数的单一真相源（optionVar / 预设 / 执行入口共用）。"""

    container: str = DEFAULT_CONTAINER
    codec: str = DEFAULT_CODEC
    resolution: str = DEFAULT_RESOLUTION
    scale: int = DEFAULT_SCALE
    quality: str = DEFAULT_QUALITY
    auto_play: bool = DEFAULT_AUTO_PLAY
    sound: bool = DEFAULT_SOUND

    def __post_init__(self) -> None:
        container = str(self.container).lower()
        codec = str(self.codec).lower()
        resolution = str(self.resolution).lower()
        quality = str(self.quality).lower()

        object.__setattr__(self, "container", container)
        object.__setattr__(self, "codec", codec)
        object.__setattr__(self, "resolution", resolution)
        object.__setattr__(self, "quality", quality)

        ensure_video_format(container, codec)
        ensure_resolution(resolution)
        ensure_scale(self.scale)
        ensure_quality(quality)
        if type(self.auto_play) is not bool:
            raise ValueError(f"Invalid auto_play value: {self.auto_play!r}")
        if type(self.sound) is not bool:
            raise ValueError(f"Invalid sound value: {self.sound!r}")

    def with_updates(self, **changes: object) -> PlayblastSettings:
        """返回更新指定字段后的新配置对象，并自动校验。"""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, object]:
        return {
            "auto_play": self.auto_play,
            "codec": self.codec,
            "container": self.container,
            "quality": self.quality,
            "resolution": self.resolution,
            "scale": self.scale,
            "sound": self.sound,
        }

    @classmethod
    def from_mapping(cls, data: object) -> PlayblastSettings:
        """从 JSON/字典反序列化配置；自动忽略旧版 frame_format 字段。"""
        if not isinstance(data, Mapping):
            raise TypeError("Settings root must be a JSON object.")

        # 旧版预设不含 sound 字段时默认关闭，避免整份预设失效。
        raw_sound = data.get("sound")
        sound = False if raw_sound is None else raw_sound

        return cls(
            container=str(data.get("container", "")),
            codec=str(data.get("codec", "")),
            resolution=str(data.get("resolution", "")),
            scale=data.get("scale"),  # ty:ignore[invalid-argument-type]
            quality=str(data.get("quality", "")),
            auto_play=data.get("auto_play"),  # ty:ignore[invalid-argument-type]
            sound=sound,  # ty:ignore[invalid-argument-type]
        )
