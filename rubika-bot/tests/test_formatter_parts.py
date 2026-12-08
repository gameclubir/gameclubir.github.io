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

    def test_telegram_part_count_line_links_to_game_page_and_footer_added(self):
        game = self.game_with_parts([
            {"label": "پارت 1", "url": "https://dl.example/p1"},
            {"label": "پارت 2", "url": "https://dl.example/p2?a=1&b=2"},
        ])
        text = build_post(game, PAGE, self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertIn('<a href="https://gameclubir.github.io/game.html?id=abc">📥 Number of parts: 2</a>', text)
        self.assertNotIn("dl.example", text)
        self.assertTrue(text.endswith("📢 Join our channel: @GameClub_PC_PS"))

    def test_rubika_part_count_line_is_plain_text_with_persian_footer(self):
        game = self.game_with_parts([{"label": "پارت 1", "url": "https://dl.example/p1"}])
        text = build_post(game, PAGE, self.settings.template, 3500, 500)
        self.assertIn("📥 تعداد پارت: 1", text)
        self.assertNotIn("<a ", text)
        self.assertNotIn("dl.example", text)
        self.assertTrue(text.endswith("📢 کانال ما: @GameClub_PC_PS"))

    def test_telegram_has_no_second_link_when_count_line_is_linked(self):
        game = self.game_with_parts([{"label": "پارت 1", "url": "https://dl.example/p1"}])
        text = build_post(game, PAGE, self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertNotIn("View details", text)
        self.assertEqual(text.count(PAGE), 1)

    def test_telegram_keeps_link_block_when_no_parts(self):
        text = build_post(GAME, PAGE, self.settings.telegram_template, 4096, 500, html_mode=True)
        self.assertIn("View details", text)
        self.assertIn(PAGE, text)

    def test_rubika_keeps_link_block_with_parts(self):
        game = self.game_with_parts([{"label": "پارت 1", "url": "https://dl.example/p1"}])
        text = build_post(game, PAGE, self.settings.template, 3500, 500)
        self.assertIn(PAGE, text)

    def test_invalid_part_urls_are_not_counted(self):
        game = self.game_with_parts([
            {"label": "", "url": "javascript:alert(1)"},
            {"label": "", "url": "https://dl.example/ok"},
        ])
        text = build_post(game, PAGE, self.settings.template, 3500, 500)
        self.assertIn("📥 تعداد پارت: 1", text)

    def test_no_parts_means_no_part_count_line(self):
        text = build_post(GAME, PAGE, self.settings.template, 3500, 500)
        self.assertNotIn("تعداد پارت", text)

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
