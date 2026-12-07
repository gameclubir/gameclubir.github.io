"""تست‌های آفلاین ربات. هیچ درخواست شبکه‌ای واقعی انجام نمی‌شود.

اجرا: python -m unittest discover -s tests -v   (از پوشه‌ی rubika-bot)
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from bot.config import ConfigError, RubikaSettings, SiteSettings, SupabaseSettings, TemplateSettings, read_site_config_js  # noqa: E402
from bot.formatter import build_post, game_page_url  # noqa: E402
from bot.rubika import RubikaClient, RubikaError  # noqa: E402
from bot.state import State, load_state, save_state  # noqa: E402
from bot.supabase import SupabaseClient, SupabaseError, eligible_games  # noqa: E402

FIXTURE_GAME = json.loads((ROOT / "tests" / "fixtures" / "sample_game.json").read_text(encoding="utf-8"))
SITE = SiteSettings(public_base_url="https://gameclubir.github.io", game_page="game.html")


def _template() -> TemplateSettings:
    return TemplateSettings(
        title="🎮 {title}",
        description_heading="📝 توضیحات:",
        requirements_heading="💻 حداقل سیستم مورد نیاز:",
        download_heading="📦 اطلاعات دانلود:",
        link_heading="🔗 مشاهده مشخصات و دانلود بازی:",
        footer="",
        requirement_labels={
            "os": "سیستم‌عامل:",
            "cpu": "پردازنده:",
            "ram_gb": "رم:",
            "gpu": "کارت گرافیک:",
            "storage_gb": "فضای مورد نیاز:",
        },
        download_labels={"download_size": "حجم بازی:", "download_password": "رمز فایل:"},
    )


class FakeResponse:
    def __init__(self, status_code: int, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text or (json.dumps(payload, ensure_ascii=False) if payload is not None else "")

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    """ثبت‌کننده‌ی درخواست‌ها؛ پاسخ‌ها به ترتیب برگردانده می‌شوند."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[dict] = []

    def _next(self, **kwargs):
        self.calls.append(kwargs)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def get(self, url, params=None, headers=None, timeout=None):
        return self._next(method="GET", url=url, params=params, headers=headers, timeout=timeout, json=None)

    def post(self, url, json=None, timeout=None):
        return self._next(method="POST", url=url, params=None, headers=None, timeout=timeout, json=json)


class ConfigJsTests(unittest.TestCase):
    def test_reads_url_and_anon_key_in_site_format(self):
        text = (
            'window.GAME_CLUB_CONFIG = {\n'
            '  SUPABASE_URL: "https://abc.supabase.co",\n'
            '  SUPABASE_ANON_KEY: "sb_publishable_TEST",\n'
            '  AI_FUNCTION_NAME: "ai-assistant",\n'
            '};'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.js"
            path.write_text(text, encoding="utf-8")
            self.assertEqual(read_site_config_js(path), ("https://abc.supabase.co", "sb_publishable_TEST"))

    def test_placeholder_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.js"
            path.write_text('SUPABASE_URL: "https://YOUR-PROJECT.supabase.co", SUPABASE_ANON_KEY: "x"', encoding="utf-8")
            with self.assertRaises(ConfigError):
                read_site_config_js(path)


class SupabaseClientTests(unittest.TestCase):
    SETTINGS = SupabaseSettings(
        url="https://abc.supabase.co",
        anon_key="sb_publishable_TEST",
        table="games",
        active_column="is_active",
        request_timeout_seconds=5,
    )

    def test_queries_active_games_oldest_first_with_anon_key(self):
        session = FakeSession([FakeResponse(200, [FIXTURE_GAME])])
        client = SupabaseClient(self.SETTINGS, session=session, sleep=lambda _s: None)
        rows = client.fetch_active_games()
        self.assertEqual(rows, [FIXTURE_GAME])
        call = session.calls[0]
        self.assertEqual(call["url"], "https://abc.supabase.co/rest/v1/games")
        self.assertEqual(call["params"], {"select": "*", "is_active": "eq.true", "order": "created_at.asc"})
        self.assertEqual(call["headers"]["apikey"], "sb_publishable_TEST")

    def test_server_error_is_retried(self):
        session = FakeSession([FakeResponse(503), FakeResponse(200, [])])
        client = SupabaseClient(self.SETTINGS, session=session, sleep=lambda _s: None)
        self.assertEqual(client.fetch_active_games(), [])
        self.assertEqual(len(session.calls), 2)

    def test_client_error_is_not_retried(self):
        session = FakeSession([FakeResponse(401, text="invalid api key")])
        client = SupabaseClient(self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(SupabaseError):
            client.fetch_active_games()
        self.assertEqual(len(session.calls), 1)

    def test_non_list_payload_is_rejected(self):
        session = FakeSession([FakeResponse(200, {"message": "oops"})])
        client = SupabaseClient(self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(SupabaseError):
            client.fetch_active_games()

    def test_network_failure_exhausts_retries(self):
        session = FakeSession([requests.ConnectionError("boom")] * 3)
        client = SupabaseClient(self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(SupabaseError):
            client.fetch_active_games()
        self.assertEqual(len(session.calls), 3)


class EligibilityTests(unittest.TestCase):
    def test_sample_studio_and_untitled_rows_are_dropped(self):
        rows = [
            {"id": "a", "title": "ok", "developer": "Real Studio"},
            {"id": "b", "title": "fake", "developer": "sample studio"},
            {"title": "no id", "developer": "Real Studio"},
        ]
        result = eligible_games(rows, ["Sample Studio"])
        self.assertEqual([r["id"] for r in result], ["a"])


class FormatterTests(unittest.TestCase):
    def test_full_post_has_expected_sections_and_page_link(self):
        text = build_post(
            FIXTURE_GAME,
            game_page_url(SITE, FIXTURE_GAME["id"]),
            _template(),
            max_chars=3500,
            max_description_chars=500,
        )
        self.assertTrue(text.startswith("🎮 بازی تست"))
        self.assertIn("📝 توضیحات:\nیک توضیح کوتاه برای تست کد.", text)
        self.assertIn("- سیستم‌عامل: Windows 10 64-bit", text)
        self.assertIn("- رم: 8 GB", text)
        self.assertIn("- فضای مورد نیاز: 25 GB", text)
        self.assertIn("- حجم بازی: 12 GB", text)
        self.assertIn("- رمز فایل: 1234", text)
        self.assertIn(
            "https://gameclubir.github.io/game.html?id=11111111-2222-3333-4444-555555555555",
            text,
        )

    def test_download_link_is_never_the_direct_file(self):
        game = dict(FIXTURE_GAME, download_url="https://example.com/file.zip")
        text = build_post(game, game_page_url(SITE, game["id"]), _template(), 3500, 500)
        self.assertNotIn("example.com", text)

    def test_missing_values_are_omitted_not_guessed(self):
        game = {"id": "x", "title": "خالی", "min_specs": {}, "download_size": None}
        text = build_post(game, game_page_url(SITE, "x"), _template(), 3500, 500)
        self.assertNotIn("حداقل سیستم", text)
        self.assertNotIn("اطلاعات دانلود", text)
        self.assertNotIn("توضیحات", text)
        self.assertNotIn("وضعیت تست", text)
        self.assertIn("game.html?id=x", text)

    def test_free_text_specs_used_when_structured_missing(self):
        game = {"id": "x", "title": "t", "min_specs": {"text": "حافظه‌ی ۴ گیگ و کارت گرافیک قدیمی"}}
        text = build_post(game, game_page_url(SITE, "x"), _template(), 3500, 500)
        self.assertIn("- حافظه‌ی ۴ گیگ و کارت گرافیک قدیمی", text)

    def test_long_description_is_cut(self):
        game = dict(FIXTURE_GAME, description="کلمه " * 200)
        text = build_post(game, game_page_url(SITE, game["id"]), _template(), 3500, 60)
        desc_line = text.split("📝 توضیحات:\n")[1].split("\n")[0]
        self.assertLessEqual(len(desc_line), 61)
        self.assertTrue(desc_line.endswith("…"))

    def test_post_over_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            build_post(FIXTURE_GAME, game_page_url(SITE, FIXTURE_GAME["id"]), _template(), 50, 500)

    def test_game_id_is_url_encoded(self):
        self.assertEqual(
            game_page_url(SITE, "a b&c"),
            "https://gameclubir.github.io/game.html?id=a%20b%26c",
        )


class StateTests(unittest.TestCase):
    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "published.json"
            save_state(path, State(initialized=True, games={"g1": {"status": "posted", "title": "x", "at": "t"}}))
            loaded = load_state(path)
            self.assertTrue(loaded.initialized)
            self.assertIn("g1", loaded.games)
            self.assertFalse(path.with_name(path.name + ".tmp").exists())

    def test_missing_file_means_fresh_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = load_state(Path(tmp) / "nope.json")
            self.assertFalse(state.initialized)
            self.assertEqual(state.games, {})


class RubikaClientTests(unittest.TestCase):
    SETTINGS = RubikaSettings(
        api_base_url="https://botapi.example.test/v3",
        send_method="sendMessage",
        timeout_seconds=5,
        max_retries=3,
    )
    TOKEN = "SECRET-TOKEN-123"

    def test_retries_server_error_then_succeeds(self):
        session = FakeSession([FakeResponse(500), FakeResponse(200, {"status": "OK"})])
        client = RubikaClient(self.TOKEN, self.SETTINGS, session=session, sleep=lambda _s: None)
        self.assertEqual(client.send_text("chat-1", "hello"), {"status": "OK"})
        self.assertEqual(session.calls[1]["json"], {"chat_id": "chat-1", "text": "hello"})

    def test_client_error_is_not_retried_and_token_is_hidden(self):
        session = FakeSession([FakeResponse(401, text=f"bad token {self.TOKEN}")])
        client = RubikaClient(self.TOKEN, self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(RubikaError) as ctx:
            client.send_text("chat-1", "hello")
        self.assertEqual(len(session.calls), 1)
        self.assertNotIn(self.TOKEN, str(ctx.exception))

    def test_network_errors_exhaust_retries_without_leaking_url(self):
        session = FakeSession([requests.ConnectionError("boom")] * 3)
        client = RubikaClient(self.TOKEN, self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(RubikaError) as ctx:
            client.send_text("chat-1", "hello")
        self.assertEqual(len(session.calls), 3)
        self.assertNotIn(self.TOKEN, str(ctx.exception))

    def test_non_ok_status_in_body_is_failure(self):
        session = FakeSession([FakeResponse(200, {"status": "ERROR"})])
        client = RubikaClient(self.TOKEN, self.SETTINGS, session=session, sleep=lambda _s: None)
        with self.assertRaises(RubikaError):
            client.send_text("chat-1", "hello")

    def test_empty_token_is_refused(self):
        with self.assertRaises(RubikaError):
            RubikaClient("", self.SETTINGS)


class BundledSettingsTests(unittest.TestCase):
    def test_bundled_settings_load_and_read_site_config(self):
        from bot.config import load_settings

        # در مخزن، config.js سایت در ../config.js است؛ اگر نبود، تست رد نمی‌شود اما خطای واضح می‌دهد
        config_js = ROOT.parent / "config.js"
        if not config_js.exists():
            self.skipTest("config.js در کنار پوشه‌ی ربات پیدا نشد")
        settings = load_settings()
        self.assertTrue(settings.source.supabase.url.startswith("https://"))
        self.assertEqual(settings.source.required_fields, ["title"])
        self.assertIn("ram_gb", settings.template.requirement_labels)


if __name__ == "__main__":
    unittest.main()
