"""Playblast UI 预设文件的存储与校验层。

只负责 presets/*.json 的读写与名称校验，配置归一化复用 PlayblastSettings。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from pb_src.config import PlayblastSettings

DEFAULT_PRESET_NAME = "Default"
PRESET_DIR = Path(__file__).resolve().parent.parent.parent / "presets"
INVALID_PRESET_NAME = re.compile(r'[<>:"/\\|?*]')


def normalize_preset(data: object) -> PlayblastSettings:
    """校验并归一化 preset 内容；非法内容抛 TypeError / ValueError。"""
    return PlayblastSettings.from_mapping(data)


def load_presets(
    default_settings: PlayblastSettings,
    preset_dir: Path = PRESET_DIR,
) -> dict[str, PlayblastSettings]:
    """读取全部 preset；Default 缺失或与默认值不一致时自动重建。"""
    default_path = preset_dir / f"{DEFAULT_PRESET_NAME}.json"
    try:
        stored_default = normalize_preset(json.loads(default_path.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError, OSError, TypeError, ValueError):
        stored_default = None
    if stored_default != default_settings:
        save_preset(DEFAULT_PRESET_NAME, default_settings, preset_dir=preset_dir)

    presets: dict[str, PlayblastSettings] = {}
    for path in sorted(preset_dir.glob("*.json"), key=lambda item: item.stem.casefold()):
        try:
            presets[path.stem] = normalize_preset(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError, TypeError, ValueError) as err:
            print(f'Ignoring invalid preset "{path}": {err}')
    return presets


def save_preset(
    name: str,
    settings: PlayblastSettings,
    preset_dir: Path = PRESET_DIR,
) -> Path:
    """把 preset 写入 JSON 文件（原子替换）。"""
    preset_dir.mkdir(parents=True, exist_ok=True)
    path = preset_dir / f"{name}.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(settings.to_dict(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    return path


def delete_preset(name: str, preset_dir: Path = PRESET_DIR) -> None:
    """删除指定 preset 文件。"""
    (preset_dir / f"{name}.json").unlink()


def is_valid_name(name: str) -> bool:
    """名称合法：非空、非 Default、无 Windows 非法字符、无尾随点或空格。"""
    return bool(name) and not (
        name.casefold() == DEFAULT_PRESET_NAME.casefold()
        or INVALID_PRESET_NAME.search(name)
        or name != name.rstrip(". ")
    )
