"""تست قالب پست: لینک پارت‌ها، escape تلگرام، و فوتر."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bot.config import load_settings  # noqa: E402
from bot.formatter import build_post  # noqa: E402

GAME = json.loads((ROOT / "tests" / "fixtures" / "sample_game.json").read_text(encoding="utf-8"))
PAGE = "https://gameclubir.github.io/game.html?id=abc"


class FormatterPartsTests(unittest.TestCase):
    def setUp(self):
        self.settings = load_settings()

    def game_with_parts(self, parts):
        return {**GAME, "download_parts": parts}

    def test_telegram_parts_are_hyperlinked_text_and_footer_added(self):
        game = self.game_with_parts([
            {"label": "پارت 1", "url": "https://dl.example/p1"},
            {"label": "پارت 2", "url": "https://dl.example/p2?a=1&b=2"},
        ])
        text = build_post(game, PAGE, self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertIn('<a href="https://dl.example/p1">پارت 1</a>', text)
        self.assertIn('<a href="https://dl.example/p2?a=1&amp;b=2">پارت 2</a>', text)
        self.assertTrue(text.endswith("📢 Join our channel: @GameClub_PC_PS"))
        self.assertIn("📥 Download links:", text)

    def test_rubika_parts_are_plain_label_and_url_with_persian_footer(self):
        game = self.game_with_parts([{"label": "پارت 1", "url": "https://dl.example/p1"}])
        text = build_post(game, PAGE, self.settings.template, 3500, 500)
        self.assertIn("- پارت 1: https://dl.example/p1", text)
        self.assertNotIn("<a ", text)
        self.assertTrue(text.endswith("📢 کانال ما: @GameClub_PC_PS"))

    def test_invalid_part_urls_are_skipped_and_missing_label_numbered(self):
        game = self.game_with_parts([
            {"label": "", "url": "javascript:alert(1)"},
            {"label": "", "url": "https://dl.example/ok"},
        ])
        text = build_post(game, PAGE, self.settings.template, 3500, 500)
        self.assertNotIn("javascript:", text)
        self.assertIn("- 2: https://dl.example/ok", text)

    def test_no_parts_means_no_parts_section(self):
        text = build_post(GAME, PAGE, self.settings.template, 3500, 500)
        self.assertNotIn("لینک‌های دانلود", text)

    def test_html_mode_escapes_dynamic_text(self):
        game = {**GAME, "title": "A & B <b>x</b>"}
        text = build_post(game, PAGE, self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertIn("A &amp; B &lt;b&gt;x&lt;/b&gt;", text)
        self.assertNotIn("<b>x</b>", text)

    def test_html_mode_escapes_page_url(self):
        text = build_post(GAME, "https://x.example/p?a=1&b=2", self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertIn("https://x.example/p?a=1&amp;b=2", text)


if __name__ == "__main__":
    unittest.main()
