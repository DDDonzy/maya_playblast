from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pb_src.config import PlayblastSettings
from pb_src.ui import presets


class TestPlayblastSettings(unittest.TestCase):
    def test_defaults_and_case_normalization(self) -> None:
        settings = PlayblastSettings(
            container="MP4",
            codec="HEVC",
            resolution="1920X1080",
            scale=50,
            quality="LOW",
            auto_play=False,
            sound=True,
        )
        self.assertEqual(settings.container, "mp4")
        self.assertEqual(settings.codec, "hevc")
        self.assertEqual(settings.resolution, "1920x1080")
        self.assertEqual(settings.scale, 50)
        self.assertEqual(settings.quality, "low")
        self.assertFalse(settings.auto_play)
        self.assertTrue(settings.sound)

    def test_validation_rejects_invalid_values(self) -> None:
        with self.assertRaises(ValueError):
            PlayblastSettings(container="avi")
        with self.assertRaises(ValueError):
            PlayblastSettings(container="mov")
        with self.assertRaises(ValueError):
            PlayblastSettings(codec="vp9")
        with self.assertRaises(ValueError):
            PlayblastSettings(resolution="800x600")
        with self.assertRaises(ValueError):
            PlayblastSettings(scale=5)
        with self.assertRaises(ValueError):
            PlayblastSettings(scale=True)
        with self.assertRaises(ValueError):
            PlayblastSettings(quality="ultra")

    def test_with_updates_returns_new_validated_instance(self) -> None:
        base = PlayblastSettings()
        updated = base.with_updates(codec="av1", quality="medium", scale=75)
        self.assertEqual(base.codec, "h264")
        self.assertEqual(updated.codec, "av1")
        self.assertEqual(updated.quality, "medium")
        self.assertEqual(updated.scale, 75)

    def test_from_mapping_ignores_legacy_frame_format_and_defaults_sound(self) -> None:
        legacy = {
            "auto_play": True,
            "codec": "h264",
            "container": "mp4",
            "frame_format": "jpg",
            "quality": "high",
            "resolution": "view",
            "scale": 100,
        }
        parsed = PlayblastSettings.from_mapping(legacy)
        self.assertEqual(parsed, PlayblastSettings(sound=False))
        self.assertNotIn("frame_format", parsed.to_dict())

    def test_from_mapping_non_mapping_raises_type_error(self) -> None:
        with self.assertRaises(TypeError):
            PlayblastSettings.from_mapping(["not", "a", "dict"])


class TestPresetsStorage(unittest.TestCase):
    def test_load_recreates_default_and_handles_custom_presets(self) -> None:
        default = PlayblastSettings()
        with tempfile.TemporaryDirectory() as tmp:
            preset_dir = Path(tmp)
            loaded = presets.load_presets(default, preset_dir=preset_dir)
            self.assertEqual(loaded, {presets.DEFAULT_PRESET_NAME: default})
            self.assertTrue((preset_dir / "Default.json").is_file())

            custom = PlayblastSettings(container="mkv", codec="av1", resolution="1920x1080", scale=50)
            presets.save_preset("Review_AV1", custom, preset_dir=preset_dir)
            # 写入一份坏 JSON，验证会被安全忽略。
            (preset_dir / "Broken.json").write_text("{bad json", encoding="utf-8")

            reloaded = presets.load_presets(default, preset_dir=preset_dir)
            self.assertEqual(reloaded["Review_AV1"], custom)
            self.assertNotIn("Broken", reloaded)

            presets.delete_preset("Review_AV1", preset_dir=preset_dir)
            self.assertFalse((preset_dir / "Review_AV1.json").exists())

    def test_repo_default_json_matches_default_settings(self) -> None:
        default_json = json.loads(
            (presets.PRESET_DIR / "Default.json").read_text(encoding="utf-8")
        )
        self.assertEqual(presets.normalize_preset(default_json), PlayblastSettings())

    def test_is_valid_name(self) -> None:
        self.assertTrue(presets.is_valid_name("Animation_1080p"))
        self.assertFalse(presets.is_valid_name(""))
        self.assertFalse(presets.is_valid_name("default"))
        self.assertFalse(presets.is_valid_name("bad:name"))
        self.assertFalse(presets.is_valid_name("trailing."))
        self.assertFalse(presets.is_valid_name("trailing "))


if __name__ == "__main__":
    unittest.main()
