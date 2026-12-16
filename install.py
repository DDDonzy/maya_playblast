"""Maya Playblast Tools 拖拽安装脚本。

将本文件拖入 Maya 视口即可自动把插件（含内置 FFmpeg）复制到 Maya 用户目录、
写入 .mod 配置并在当前会话直接挂载按钮（无需重启 Maya，安装后可安全删除下载包）。
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from maya import cmds

SOURCE_ROOT = Path(__file__).resolve().parent
INSTALL_FOLDER_NAME = "playblastTools"
MODULE_FILENAME = "playblastTools.mod"

_REPLACE_DIRS = ("pb_src", "res", "ffmpeg", "scripts", "modules")
_IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.py[oc]")


def _user_app_dir() -> Path:
    return Path(str(cmds.internalVar(userAppDir=True))).resolve()


def _copy_plugin_files(source_root: Path, install_dir: Path) -> None:
    """将运行时所需文件复制到 Maya 用户目录，升级时保留用户自定义预设。"""
    if source_root.resolve() == install_dir.resolve():
        return

    install_dir.mkdir(parents=True, exist_ok=True)
    for folder_name in _REPLACE_DIRS:
        source_dir = source_root / folder_name
        if not source_dir.is_dir():
            raise FileNotFoundError(f"Required folder not found: {source_dir}")
        target_dir = install_dir / folder_name
        if target_dir.exists():
            shutil.rmtree(target_dir)
        shutil.copytree(source_dir, target_dir, ignore=_IGNORE_PATTERNS)

    # 预设目录按文件合并：更新 Default.json，保留用户已保存的自定义预设。
    source_presets = source_root / "presets"
    if source_presets.is_dir():
        target_presets = install_dir / "presets"
        target_presets.mkdir(parents=True, exist_ok=True)
        for preset_file in source_presets.glob("*.json"):
            shutil.copy2(preset_file, target_presets / preset_file.name)


def _write_module_file(install_dir: Path, target_module: Path) -> None:
    """生成指向安装目录的 Maya .mod 文件。"""
    template = install_dir / "modules" / MODULE_FILENAME
    if not template.is_file():
        raise FileNotFoundError(f"Module template not found: {template}")

    lines = template.read_text(encoding="utf-8").splitlines()
    if not lines or len(lines[0].split()) < 3:
        raise ValueError(f"Invalid .mod template header: {template}")

    header = lines[0].split()
    lines[0] = f"{header[0]} {header[1]} {header[2]} {install_dir.as_posix()}"

    target_module.parent.mkdir(parents=True, exist_ok=True)
    target_module.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _activate_in_current_session(install_dir: Path) -> None:
    """将新安装路径置顶注入当前会话并清理旧模块缓存，实现免重启热加载。"""
    for path in (install_dir / "scripts", install_dir):
        path_str = str(path)
        if path_str in sys.path:
            sys.path.remove(path_str)
        sys.path.insert(0, path_str)

    for name in [m for m in list(sys.modules) if m == "pb_src" or m.startswith("pb_src.")]:
        del sys.modules[name]


def install() -> Path:
    """执行完整安装流程并返回最终安装目录。"""
    app_dir = _user_app_dir()
    install_dir = app_dir / INSTALL_FOLDER_NAME
    target_module = app_dir / "modules" / MODULE_FILENAME

    _copy_plugin_files(SOURCE_ROOT, install_dir)
    _write_module_file(install_dir, target_module)
    _activate_in_current_session(install_dir)

    print(f'[Playblast] Installed to: "{install_dir}"')
    print(f'[Playblast] Module file: "{target_module}"')

    import maya.utils
    from pb_src.ui import playblast_ui

    maya.utils.executeDeferred(playblast_ui.attach_button_in_maya)
    return install_dir


def onMayaDroppedPythonFile(*args, **kwargs) -> None:
    try:
        install_dir = install()
    except Exception as err:  # noqa: BLE001
        cmds.warning(f"Maya Playblast Tools install failed: {err}")
        cmds.confirmDialog(
            title="Maya Playblast Tools",
            message=f"Installation failed:\n{err}",
            button=["OK"],
            icon="critical",
        )
        return

    cmds.confirmDialog(
        title="Maya Playblast Tools",
        message=(
            f"Installation complete!\n\n"
            f"Installed to:\n{install_dir}\n\n"
            f"You can now safely delete the downloaded folder."
        ),
        button=["OK"],
    )
