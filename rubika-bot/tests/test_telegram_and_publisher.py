"""تست‌های آفلاین کلاینت تلگرام و منطق انتشار چندمقصدی. هیچ درخواست شبکه‌ای واقعی انجام نمی‌شود.

اجرا: python -m unittest discover -s tests -v   (از پوشه‌ی rubika-bot)
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from bot.config import (  # noqa: E402
    Settings,
    SiteSettings,
    SourceSettings,
    SupabaseSettings,
    PostSettings,
    RubikaSettings,
    TelegramSettings,
    TemplateSettings,
)
from bot.publisher import Destination, publish_destination  # noqa: E402
from bot.state import load_state  # noqa: E402
from bot.telegram import MAX_TEXT_LENGTH, TelegramClient, TelegramError  # noqa: E402

FIXTURE_GAME = json.loads((ROOT / "tests" / "fixtures" / "sample_game.json").read_text(encoding="utf-8"))
TOKEN = "123456:SECRET-TOKEN-VALUE"
TG_SETTINGS = TelegramSettings(
    enabled=True,
    chat_id="@test_channel",
    max_per_run=2,
    baseline_on_first_run=True,
    api_base_url="https://api.telegram.org",
    timeout_seconds=5,
    max_retries=3,
    max_edits_per_run=10,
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
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, json=None, timeout=None):
        self.calls.append({"url": url, "json": json})
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class TelegramClientTests(unittest.TestCase):
    def _client(self, responses):
        session = FakeSession(responses)
        sleeps: list[float] = []
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=sleeps.append)
        return client, session, sleeps

    def test_send_uses_bot_token_in_path_and_returns_result(self):
        client, session, _ = self._client([FakeResponse(200, {"ok": True, "result": {"message_id": 7}})])
        data = client.send_text("@test_channel", "سلام")
        self.assertEqual(data["result"]["message_id"], 7)
        self.assertEqual(session.calls[0]["url"], f"https://api.telegram.org/bot{TOKEN}/sendMessage")
        self.assertEqual(session.calls[0]["json"], {"chat_id": "@test_channel", "text": "سلام", "parse_mode": "HTML"})

    def test_flood_limit_waits_for_retry_after_then_succeeds(self):
        body = {"ok": False, "error_code": 429, "description": "Too Many Requests", "parameters": {"retry_after": 7}}
        client, session, sleeps = self._client([FakeResponse(429, body), FakeResponse(200, {"ok": True, "result": {}})])
        client.send_text("@test_channel", "x")
        self.assertEqual(sleeps, [7])
        self.assertEqual(len(session.calls), 2)

    def test_server_error_is_retried(self):
        client, session, sleeps = self._client([FakeResponse(502), FakeResponse(200, {"ok": True, "result": {}})])
        client.send_text("@test_channel", "x")
        self.assertEqual(len(session.calls), 2)
        self.assertEqual(sleeps, [2])

    def test_bad_request_is_not_retried_and_token_is_hidden(self):
        body = {"ok": False, "error_code": 400, "description": f"Bad Request: chat not found {TOKEN}"}
        client, session, sleeps = self._client([FakeResponse(400, body)])
        with self.assertRaises(TelegramError) as ctx:
            client.send_text("@missing", "x")
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(sleeps, [])
        self.assertNotIn(TOKEN, str(ctx.exception))
        self.assertIn("chat not found", str(ctx.exception))

    def test_ok_false_in_200_body_is_failure(self):
        client, _, _ = self._client([FakeResponse(200, {"ok": False, "description": "nope"})])
        with self.assertRaises(TelegramError):
            client.send_text("@test_channel", "x")

    def test_network_error_exhausts_retries_without_leaking_url(self):
        import requests as rq

        err = rq.ConnectionError(f"failed to reach https://api.telegram.org/bot{TOKEN}/sendMessage")
        client, session, _ = self._client([err, err, err])
        with self.assertRaises(TelegramError) as ctx:
            client.send_text("@test_channel", "x")
        self.assertEqual(len(session.calls), 3)
        self.assertNotIn(TOKEN, str(ctx.exception))

    def test_text_over_telegram_limit_is_refused_before_any_request(self):
        client, session, _ = self._client([])
        with self.assertRaises(TelegramError):
            client.send_text("@test_channel", "ا" * (MAX_TEXT_LENGTH + 1))
        self.assertEqual(session.calls, [])

    def test_empty_token_is_refused(self):
        with self.assertRaises(TelegramError):
            TelegramClient("", TG_SETTINGS)


def _settings(state_dir: Path) -> Settings:
    supabase = SupabaseSettings(
        url="https://example.supabase.co",
        anon_key="anon",
        table="games",
        active_column="is_active",
        request_timeout_seconds=5,
    )
    return Settings(
        site=SiteSettings(public_base_url="https://gameclubir.github.io", game_page="game.html"),
        source=SourceSettings(
            supabase=supabase,
            ignore_developers=["Sample Studio"],
            required_fields=["title"],
            max_description_chars=500,
        ),
        post=PostSettings(
            enabled=True,
            chat_id="rubika-chat",
            max_per_run=2,
            baseline_on_first_run=True,
            check_interval_hours=5,
            max_chars=3500,
        ),
        template=TemplateSettings(
            title="🎮 {title}",
            description_heading="📝 توضیحات:",
            requirements_heading="💻 حداقل سیستم مورد نیاز:",
            download_heading="📦 اطلاعات دانلود:",
            link_heading="🔗 مشاهده مشخصات و دانلود بازی:",
            footer="",
            requirement_labels={"os": "سیستم‌عامل:"},
            download_labels={"download_size": "حجم بازی:"},
        ),
        rubika=RubikaSettings(
            api_base_url="https://botapi.rubika.ir/v3", send_method="sendMessage", timeout_seconds=5, max_retries=1
        ),
        telegram=TG_SETTINGS,
        telegram_template=TemplateSettings(
            title="🎮 {title}",
            description_heading="📝 Description:",
            requirements_heading="💻 Minimum System Requirements:",
            download_heading="📦 Download Info:",
            link_heading="🔗 View details & download:",
            footer="",
            requirement_labels={"os": "OS:"},
            download_labels={"download_size": "Size:"},
        ),
        state_file=state_dir / "published.json",
        telegram_state_file=state_dir / "published-telegram.json",
        last_run_file=state_dir / "last_run.json",
    )


def _games(n: int) -> list[dict]:
    out = []
    for i in range(n):
        game = dict(FIXTURE_GAME)
        game["id"] = f"00000000-0000-0000-0000-00000000000{i}"
        game["title"] = f"بازی {i}"
        out.append(game)
    return out


class FakeSender:
    def __init__(self, fail_on: set[str] | None = None):
        self.sent: list[tuple[str, str]] = []
        self._fail_on = fail_on or set()

    def send_text(self, chat_id, text):
        if any(title in text for title in self._fail_on):
            raise TelegramError("simulated failure")
        self.sent.append((chat_id, text))
        return {"ok": True}


NOW = datetime(2026, 12, 8, tzinfo=timezone.utc)


class EmptyDescriptionHeadingTests(unittest.TestCase):
    def test_empty_heading_omits_description_section(self):
        from bot.formatter import build_post

        template = _settings(Path(tempfile.mkdtemp())).template
        template = TemplateSettings(**{**template.__dict__, "description_heading": ""})
        game = dict(FIXTURE_GAME)
        post = build_post(game, "https://example.test/game.html?id=1", template, 3500, 500)
        self.assertNotIn(game["description"][:20], post)


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = _settings(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def _dest(self, name="تلگرام", state="published-telegram.json", baseline=True, max_per_run=2, max_edits=10):
        return Destination(
            name=name,
            token_env="TELEGRAM_BOT_TOKEN",
            enabled=True,
            chat_id="@test_channel",
            max_per_run=max_per_run,
            baseline_on_first_run=baseline,
            state_file=self.dir / state,
            template=self.settings.template,
            make_sender=lambda token: FakeSender(),
            max_edits_per_run=max_edits,
        )

    def test_first_run_baselines_existing_games_and_sends_nothing(self):
        sender = FakeSender()
        dest = self._dest()
        result = publish_destination(dest, _games(3), self.settings, sender, NOW, dry_run=False)
        self.assertEqual(result["baselined"], 3)
        self.assertEqual(sender.sent, [])
        self.assertTrue(load_state(dest.state_file).initialized)

    def test_after_baseline_only_new_games_are_posted_respecting_max_per_run(self):
        dest = self._dest()
        publish_destination(dest, _games(1), self.settings, FakeSender(), NOW, dry_run=False)  # baseline

        sender = FakeSender()
        result = publish_destination(dest, _games(4), self.settings, sender, NOW, dry_run=False)
        self.assertEqual(result["new"], 3)
        self.assertEqual(result["posted"], 2)
        self.assertEqual(len(sender.sent), 2)
        self.assertTrue(all(chat == "@test_channel" for chat, _ in sender.sent))

        # اجرای بعدی بازی‌های باقی‌مانده را می‌فرستد و تکراری نمی‌فرستد
        sender2 = FakeSender()
        publish_destination(dest, _games(4), self.settings, sender2, NOW, dry_run=False)
        self.assertEqual(len(sender2.sent), 1)

    def test_failed_send_is_not_marked_posted_so_it_retries_later(self):
        dest = self._dest()
        publish_destination(dest, _games(1), self.settings, FakeSender(), NOW, dry_run=False)  # baseline

        result = publish_destination(dest, _games(2), self.settings, FakeSender(fail_on={"بازی 1"}), NOW, dry_run=False)
        self.assertEqual(result["failed"], 1)
        state = load_state(dest.state_file)
        self.assertNotIn("00000000-0000-0000-0000-000000000001", state.games)

        retry = FakeSender()
        publish_destination(dest, _games(2), self.settings, retry, NOW, dry_run=False)
        self.assertEqual(len(retry.sent), 1)
        self.assertIn("بازی 1", retry.sent[0][1])

    def test_dry_run_writes_no_state_and_sends_nothing(self):
        dest = self._dest()
        sender = FakeSender()
        publish_destination(dest, _games(2), self.settings, sender, NOW, dry_run=True)
        self.assertEqual(sender.sent, [])
        self.assertFalse(dest.state_file.exists())

    def test_each_destination_keeps_its_own_state(self):
        rubika_dest = self._dest(name="روبیکا", state="published.json")
        telegram_dest = self._dest(name="تلگرام", state="published-telegram.json")

        publish_destination(rubika_dest, _games(1), self.settings, FakeSender(), NOW, dry_run=False)
        publish_destination(telegram_dest, _games(2), self.settings, FakeSender(), NOW, dry_run=False)
        publish_destination(rubika_dest, _games(3), self.settings, FakeSender(), NOW, dry_run=False)

        rubika_state = load_state(rubika_dest.state_file)
        telegram_state = load_state(telegram_dest.state_file)
        self.assertEqual(len(rubika_state.games), 3)
        self.assertEqual(len(telegram_state.games), 2)


class EditSender:
    """فرستنده‌ی ساختگی با قابلیت ویرایش؛ message_id پیام‌ها را برمی‌گرداند."""

    def __init__(self, fail_edit=False):
        self.sent: list[tuple[str, str]] = []
        self.edits: list[tuple[str, int, str]] = []
        self._next_id = 100
        self._fail_edit = fail_edit

    def send_text(self, chat_id, text):
        self._next_id += 1
        self.sent.append((chat_id, text))
        return {"ok": True, "result": {"message_id": self._next_id}}

    def edit_text(self, chat_id, message_id, text):
        if self._fail_edit:
            raise TelegramError("simulated edit failure")
        self.edits.append((chat_id, message_id, text))
        return {"ok": True, "result": {}}


def _changed(games: list[dict], index: int, title: str) -> list[dict]:
    out = [dict(g) for g in games]
    out[index]["title"] = title
    return out


class EditFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = _settings(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def _dest(self, max_edits=10):
        return Destination(
            name="تلگرام",
            token_env="TELEGRAM_BOT_TOKEN",
            enabled=True,
            chat_id="@test_channel",
            max_per_run=5,
            baseline_on_first_run=True,
            state_file=self.dir / "published-telegram.json",
            template=self.settings.template,
            make_sender=lambda token: EditSender(),
            max_edits_per_run=max_edits,
        )

    def _post_one(self, dest, games, sender):
        publish_destination(dest, games, self.settings, sender, NOW, dry_run=False)

    def test_posted_message_id_and_hash_are_stored(self):
        dest = self._dest()
        games = _games(2)
        self._post_one(dest, games, EditSender())  # baseline
        sender = EditSender()
        self._post_one(dest, _games(3), sender)
        state = load_state(dest.state_file)
        posted = [e for e in state.games.values() if e.get("status") == "posted"]
        self.assertEqual(len(posted), 1)
        self.assertIsInstance(posted[0]["message_id"], int)
        self.assertEqual(len(posted[0]["hash"]), 16)

    def test_changed_game_text_edits_the_existing_post_once(self):
        dest = self._dest()
        games = _games(3)
        self._post_one(dest, games[:1], EditSender())  # baseline: id0 seen
        sender = EditSender()
        self._post_one(dest, games[:2], sender)  # id1 posted
        self.assertEqual(len(sender.sent), 1)

        changed = _changed(games[:2], 1, "بازی تغییر یافته")
        sender2 = EditSender()
        self._post_one(dest, changed, sender2)
        self.assertEqual(len(sender2.edits), 1)
        chat, message_id, text = sender2.edits[0]
        self.assertEqual(chat, "@test_channel")
        self.assertIn("بازی تغییر یافته", text)
        self.assertEqual(sender2.sent, [])

        sender3 = EditSender()
        self._post_one(dest, changed, sender3)  # بدون تغییر دوباره ویرایش نمی‌شود
        self.assertEqual(sender3.edits, [])

    def test_failed_edit_is_retried_on_next_run(self):
        dest = self._dest()
        games = _games(2)
        self._post_one(dest, games[:1], EditSender())
        self._post_one(dest, games[:2], EditSender())
        changed = _changed(games[:2], 1, "بازی تغییر یافته")

        result = publish_destination(dest, changed, self.settings, EditSender(fail_edit=True), NOW, dry_run=False)
        self.assertEqual(result["edit_failed"], 1)

        retry = EditSender()
        self._post_one(dest, changed, retry)
        self.assertEqual(len(retry.edits), 1)

    def test_missing_message_is_not_retried_forever(self):
        dest = self._dest()
        games = _games(2)
        self._post_one(dest, games[:1], EditSender())
        self._post_one(dest, games[:2], EditSender())
        changed = _changed(games[:2], 1, "بازی تغییر یافته")

        result = publish_destination(dest, changed, self.settings, MissingMessageSender(), NOW, dry_run=False)
        self.assertEqual(result["edit_failed"], 0)
        state = load_state(dest.state_file)
        posted = [e for e in state.games.values() if e.get("status") == "posted"]
        self.assertTrue(all("message_id" not in e for e in posted))

        next_run = EditSender()
        self._post_one(dest, changed, next_run)
        self.assertEqual(next_run.edits, [])

    def test_edits_respect_max_edits_per_run(self):
        dest = self._dest(max_edits=1)
        games = _games(3)
        self._post_one(dest, games[:1], EditSender())
        self._post_one(dest, games[:3], EditSender())  # id1 و id2 پست شده‌اند
        changed = [dict(g) for g in games]
        changed[1]["title"] = "الف"
        changed[2]["title"] = "ب"
        sender = EditSender()
        self._post_one(dest, changed, sender)
        self.assertEqual(len(sender.edits), 1)

    def test_sender_without_edit_support_never_edits(self):
        class PlainSender:
            def __init__(self):
                self.sent = []

            def send_text(self, chat_id, text):
                self.sent.append(text)
                return {"ok": True}

        dest = self._dest()
        games = _games(2)
        self._post_one(dest, games[:1], EditSender())
        self._post_one(dest, games[:2], PlainSender())
        changed = _changed(games[:2], 1, "بازی تغییر یافته")
        plain = PlainSender()
        result = publish_destination(dest, changed, self.settings, plain, NOW, dry_run=False)
        self.assertEqual(result["edited"], 0)
        self.assertEqual(plain.sent, [])


class MissingMessageSender(EditSender):
    def edit_text(self, chat_id, message_id, text):
        raise TelegramError("HTTP 400: Bad Request: message to edit not found")


class TelegramEditTests(unittest.TestCase):
    def test_edit_calls_edit_method_with_message_id(self):
        session = FakeSession([FakeResponse(200, {"ok": True, "result": {"message_id": 5}})])
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=lambda s: None)
        client.edit_text("@test_channel", 5, "new text")
        self.assertEqual(session.calls[0]["url"], f"https://api.telegram.org/bot{TOKEN}/editMessageText")
        self.assertEqual(session.calls[0]["json"], {"chat_id": "@test_channel", "message_id": 5, "text": "new text", "parse_mode": "HTML"})

    def test_not_modified_counts_as_success(self):
        body = {"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"}
        session = FakeSession([FakeResponse(400, body)])
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=lambda s: None)
        client.edit_text("@test_channel", 5, "same text")  # نباید خطا بدهد
        self.assertEqual(len(session.calls), 1)

class PhotoTelegramTests(unittest.TestCase):
    def test_send_photo_payload_and_caption_limit(self):
        session = FakeSession([FakeResponse(200, {"ok": True, "result": {"message_id": 9}})])
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=lambda s: None)
        client.send_photo("@test_channel", "https://cdn.example/cover.jpg", "متن")
        self.assertEqual(session.calls[0]["url"], f"https://api.telegram.org/bot{TOKEN}/sendPhoto")
        self.assertEqual(session.calls[0]["json"], {"chat_id": "@test_channel", "photo": "https://cdn.example/cover.jpg", "caption": "متن", "parse_mode": "HTML"})
        with self.assertRaises(TelegramError):
            client.send_photo("@test_channel", "https://cdn.example/cover.jpg", "ا" * 1025)

    def test_edit_media_payload_and_not_modified_is_success(self):
        body = {"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"}
        session = FakeSession([FakeResponse(400, body)])
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=lambda s: None)
        client.edit_media("@test_channel", 9, "https://cdn.example/cover.jpg", "متن")
        self.assertEqual(session.calls[0]["url"], f"https://api.telegram.org/bot{TOKEN}/editMessageMedia")
        self.assertEqual(
            session.calls[0]["json"]["media"],
            {"type": "photo", "media": "https://cdn.example/cover.jpg", "caption": "متن", "parse_mode": "HTML"},
        )


class PhotoSender(EditSender):
    def __init__(self):
        super().__init__()
        self.photos: list[tuple[str, str, str]] = []
        self.media_edits: list[tuple[str, int, str, str]] = []

    def send_photo(self, chat_id, photo_url, caption):
        self._next_id += 1
        self.photos.append((chat_id, photo_url, caption))
        return {"ok": True, "result": {"message_id": self._next_id}}

    def edit_media(self, chat_id, message_id, photo_url, caption):
        self.media_edits.append((chat_id, message_id, photo_url, caption))
        return {"ok": True, "result": {}}


class CoverFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = _settings(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def _dest(self):
        return Destination(
            name="تلگرام",
            token_env="TELEGRAM_BOT_TOKEN",
            enabled=True,
            chat_id="@test_channel",
            max_per_run=5,
            baseline_on_first_run=True,
            state_file=self.dir / "published-telegram.json",
            template=self.settings.template,
            make_sender=lambda token: PhotoSender(),
            max_edits_per_run=10,
        )

    def _games_with_cover(self, n):
        games = _games(n)
        for g in games:
            g["cover_url"] = "https://cdn.example/" + g["id"] + ".jpg"
        return games

    def test_new_game_with_cover_is_sent_as_photo(self):
        dest = self._dest()
        games = self._games_with_cover(2)
        publish_destination(dest, games[:1], self.settings, PhotoSender(), NOW, dry_run=False)  # baseline
        sender = PhotoSender()
        publish_destination(dest, games, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(len(sender.photos), 1)
        self.assertEqual(sender.photos[0][1], games[1]["cover_url"])
        self.assertEqual(sender.sent, [])
        entry = load_state(dest.state_file).games[str(games[1]["id"])]
        self.assertEqual(entry["kind"], "photo")

    def test_changed_title_edits_photo_caption_with_media(self):
        dest = self._dest()
        games = self._games_with_cover(2)
        publish_destination(dest, games[:1], self.settings, PhotoSender(), NOW, dry_run=False)
        publish_destination(dest, games, self.settings, PhotoSender(), NOW, dry_run=False)
        changed = [dict(g) for g in games]
        changed[1]["title"] = "عنوان جدید"
        sender = PhotoSender()
        publish_destination(dest, changed, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(len(sender.media_edits), 1)
        chat, _, cover, caption = sender.media_edits[0]
        self.assertEqual(cover, games[1]["cover_url"])
        self.assertIn("عنوان جدید", caption)

    def test_sender_without_photo_support_sends_text(self):
        dest = self._dest()
        games = self._games_with_cover(2)
        publish_destination(dest, games[:1], self.settings, EditSender(), NOW, dry_run=False)
        sender = EditSender()
        publish_destination(dest, games, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(len(sender.sent), 1)

    def test_photo_failure_falls_back_to_text_post(self):
        class BrokenPhotoSender(EditSender):
            def send_photo(self, chat_id, photo_url, caption):
                raise TelegramError("HTTP 400: wrong HTTP URL specified")

        dest = self._dest()
        games = self._games_with_cover(2)
        publish_destination(dest, games[:1], self.settings, PhotoSender(), NOW, dry_run=False)
        sender = BrokenPhotoSender()
        result = publish_destination(dest, games, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(result["posted"], 1)
        self.assertEqual(len(sender.sent), 1)
        self.assertEqual(load_state(dest.state_file).games[str(games[1]["id"])]["kind"], "text")

    def test_long_caption_falls_back_to_text_post(self):
        dest = self._dest()
        games = self._games_with_cover(2)
        games[1]["title"] = "ا" * 1100  # description کوتاه می‌شود؛ عنوان طولانی کپشن را از 1024 رد می‌کند
        publish_destination(dest, games[:1], self.settings, PhotoSender(), NOW, dry_run=False)
        sender = PhotoSender()
        publish_destination(dest, games, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(sender.photos, [])
        self.assertEqual(len(sender.sent), 1)


class DeletingPhotoSender(PhotoSender):
    def __init__(self, fail_photo=False, fail_delete=False):
        super().__init__()
        self._next_id = 500  # شماره‌ی پیام‌ها با پست‌های متنی قبلی (از ۱۰۰) تداخل نداشته باشد
        self.deleted: list[int] = []
        self._fail_photo = fail_photo
        self._fail_delete = fail_delete

    def send_photo(self, chat_id, photo_url, caption):
        if self._fail_photo:
            raise TelegramError("failed to get HTTP URL content")
        return super().send_photo(chat_id, photo_url, caption)

    def delete_message(self, chat_id, message_id):
        if self._fail_delete:
            raise TelegramError("message can't be deleted")
        self.deleted.append(message_id)
        return {"ok": True, "result": True}


class CoverUpgradeTests(unittest.TestCase):
    """پست متنی که بعداً کاور پیدا می‌کند باید با عکس دوباره فرستاده شود و پست متنی قبلی حذف شود."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.settings = _settings(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def _dest(self):
        return Destination(
            name="تلگرام",
            token_env="TELEGRAM_BOT_TOKEN",
            enabled=True,
            chat_id="@test_channel",
            max_per_run=5,
            baseline_on_first_run=True,
            state_file=self.dir / "published-telegram.json",
            template=self.settings.template,
            make_sender=lambda token: EditSender(),
            max_edits_per_run=10,
        )

    def _setup_text_post(self):
        """بازی دوم بدون کاور به‌صورت متنی منتشر می‌شود. برمی‌گرداند (dest, games)."""
        dest = self._dest()
        games = _games(2)
        publish_destination(dest, games[:1], self.settings, EditSender(), NOW, dry_run=False)  # baseline
        publish_destination(dest, games, self.settings, EditSender(), NOW, dry_run=False)
        return dest, games

    @staticmethod
    def _with_cover(games, index):
        out = [dict(g) for g in games]
        out[index]["cover_url"] = "https://cdn.example/cover.webp"
        return out

    def test_text_post_is_replaced_by_photo_when_cover_appears(self):
        dest, games = self._setup_text_post()
        old_id = load_state(dest.state_file).games[str(games[1]["id"])]["message_id"]
        sender = DeletingPhotoSender()
        result = publish_destination(dest, self._with_cover(games, 1), self.settings, sender, NOW, dry_run=False)

        self.assertEqual(len(sender.photos), 1)
        self.assertEqual(sender.deleted, [old_id])
        self.assertEqual(sender.edits, [])
        self.assertEqual(result["edited"], 1)
        entry = load_state(dest.state_file).games[str(games[1]["id"])]
        self.assertEqual(entry["kind"], "photo")
        self.assertNotEqual(entry["message_id"], old_id)

    def test_upgraded_post_is_stable_on_next_run(self):
        dest, games = self._setup_text_post()
        with_cover = self._with_cover(games, 1)
        publish_destination(dest, with_cover, self.settings, DeletingPhotoSender(), NOW, dry_run=False)
        sender = DeletingPhotoSender()
        publish_destination(dest, with_cover, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(sender.photos, [])
        self.assertEqual(sender.deleted, [])

    def test_failed_photo_keeps_old_text_post_and_retries_later(self):
        dest, games = self._setup_text_post()
        old_state = load_state(dest.state_file).games[str(games[1]["id"])].copy()
        sender = DeletingPhotoSender(fail_photo=True)
        result = publish_destination(dest, self._with_cover(games, 1), self.settings, sender, NOW, dry_run=False)
        self.assertEqual(result["edit_failed"], 1)
        self.assertEqual(sender.deleted, [])
        self.assertEqual(load_state(dest.state_file).games[str(games[1]["id"])], old_state)

        retry = DeletingPhotoSender()
        publish_destination(dest, self._with_cover(games, 1), self.settings, retry, NOW, dry_run=False)
        self.assertEqual(len(retry.photos), 1)
        self.assertEqual(len(retry.deleted), 1)

    def test_failed_delete_keeps_new_photo_recorded_so_no_duplicate_post(self):
        dest, games = self._setup_text_post()
        with_cover = self._with_cover(games, 1)
        sender = DeletingPhotoSender(fail_delete=True)
        publish_destination(dest, with_cover, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(len(sender.photos), 1)
        retry = DeletingPhotoSender()
        publish_destination(dest, with_cover, self.settings, retry, NOW, dry_run=False)
        self.assertEqual(retry.photos, [])

    def test_text_post_without_cover_is_still_text_edited(self):
        dest, games = self._setup_text_post()
        changed = _changed(games, 1, "بازی تغییر یافته")
        sender = DeletingPhotoSender()
        publish_destination(dest, changed, self.settings, sender, NOW, dry_run=False)
        self.assertEqual(sender.photos, [])
        self.assertEqual(sender.deleted, [])
        self.assertEqual(len(sender.edits), 1)

    def test_sender_without_delete_support_is_not_upgraded(self):
        dest, games = self._setup_text_post()
        sender = PhotoSender()  # عکس دارد ولی حذف پیام ندارد؛ مثل مسیر قبلی، پست متنی نباید تغییر کند
        publish_destination(dest, self._with_cover(games, 1), self.settings, sender, NOW, dry_run=False)
        self.assertEqual(sender.photos, [])
        self.assertEqual(load_state(dest.state_file).games[str(games[1]["id"])]["kind"], "text")


class DeleteMessageClientTests(unittest.TestCase):
    def test_delete_message_calls_delete_method_with_ids(self):
        session = FakeSession([FakeResponse(200, {"ok": True, "result": True})])
        client = TelegramClient(TOKEN, TG_SETTINGS, session=session, sleep=lambda _: None)
        client.delete_message("@test_channel", 42)
        self.assertEqual(session.calls[0]["url"], f"https://api.telegram.org/bot{TOKEN}/deleteMessage")
        self.assertEqual(session.calls[0]["json"], {"chat_id": "@test_channel", "message_id": 42})


if __name__ == "__main__":
    unittest.main()
