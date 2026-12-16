from __future__ import annotations

import unittest

from pb_src import i18n


class TestI18n(unittest.TestCase):
    def test_english_returns_source_text(self) -> None:
        self.assertEqual(i18n.tr("Auto Play", language="en_US"), "Auto Play")
        self.assertEqual(
            i18n.tr('Replace preset "{name}"?', language="en_US", name="Demo"),
            'Replace preset "Demo"?',
        )

    def test_chinese_translates_and_formats_placeholders(self) -> None:
        self.assertEqual(i18n.tr("Auto Play", language="zh_CN"), "自动播放")
        self.assertEqual(i18n.tr("From View", language="zh_CN"), "当前视口")
        self.assertEqual(
            i18n.tr("Playblasting ({width}x{height})...", language="zh_CN", width=1920, height=1080),
            "正在拍屏 (1920x1080)...",
        )
        self.assertEqual(
            i18n.tr('Delete preset "{name}"?', language="zh_CN", name="Shot01"),
            '确定删除预设“Shot01”吗？',
        )

    def test_universal_or_unknown_text_passes_through(self) -> None:
        self.assertEqual(i18n.tr("MP4", language="zh_CN"), "MP4")
        self.assertEqual(i18n.tr("1920 × 1080", language="zh_CN"), "1920 × 1080")

    def test_tr_preset_only_translates_default(self) -> None:
        self.assertEqual(i18n.tr_preset("Default", language="zh_CN"), "默认")
        self.assertEqual(i18n.tr_preset("Default", language="en_US"), "Default")
        # 即使自定义预设名碰巧与翻译键同名，也保持原名不翻译。
        self.assertEqual(i18n.tr_preset("High", language="zh_CN"), "High")

    def test_language_preference_switching(self) -> None:
        original = i18n.get_language_preference()
        try:
            i18n.set_language_preference("zh")
            self.assertEqual(i18n.current_language(), "zh_CN")
            self.assertEqual(i18n.tr("Language"), "语言")
            self.assertEqual(i18n.tr("Auto"), "跟随 Maya")

            i18n.set_language_preference("en")
            self.assertEqual(i18n.current_language(), "en_US")
            self.assertEqual(i18n.tr("Language"), "Language")

            i18n.set_language_preference("auto")
            self.assertEqual(i18n.get_language_preference(), "auto")

            with self.assertRaises(ValueError):
                i18n.set_language_preference("jp")
        finally:
            i18n.set_language_preference(original)


if __name__ == "__main__":
    unittest.main()
