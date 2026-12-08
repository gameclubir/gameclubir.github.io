"""انتشار بازی‌های جدید به یک مقصد (روبیکا یا تلگرام).

هر مقصد فایل وضعیت خودش را دارد، پس پست شدن یک بازی در روبیکا روی تلگرام اثر نمی‌گذارد و برعکس.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import Settings, TemplateSettings
from .formatter import build_post, game_page_url
from .rubika import RubikaError
from .state import load_state, save_state
from .telegram import TelegramError

log = logging.getLogger("gameclub")

SEND_ERRORS = (RubikaError, TelegramError)


class Sender:
    """قرارداد مشترک: هر کلاینت باید send_text(chat_id, text) داشته باشد."""

    def send_text(self, chat_id: str, text: str) -> dict:  # pragma: no cover - فقط برای راهنمایی
        raise NotImplementedError


@dataclass(frozen=True)
class Destination:
    name: str
    token_env: str
    enabled: bool
    chat_id: str
    max_per_run: int
    baseline_on_first_run: bool
    state_file: Path
    template: TemplateSettings
    make_sender: Callable[[str], Sender]


def pending_games(games: list[dict], known: dict) -> list[dict]:
    return [g for g in games if str(g["id"]) not in known]


def publish_destination(
    dest: Destination,
    games: list[dict],
    settings: Settings,
    sender: Sender | None,
    now: datetime,
    dry_run: bool,
) -> dict:
    """بازی‌های جدید این مقصد را پست می‌کند و نتیجه را برمی‌گرداند.

    sender در حالت dry_run لازم نیست. در حالت عادی وقتی sender نباشد، چیزی ارسال نمی‌شود.
    """
    state = load_state(dest.state_file)
    pending = pending_games(games, state.games)
    result = {"new": len(pending), "posted": 0, "skipped": 0, "failed": 0, "baselined": 0}
    log.info("[%s] %d بازی جدید.", dest.name, len(pending))

    if not dry_run and not state.initialized and dest.baseline_on_first_run:
        for game in pending:
            state.games[str(game["id"])] = {"status": "seen", "at": now.isoformat()}
        state.initialized = True
        save_state(dest.state_file, state)
        result["baselined"] = len(pending)
        log.info("[%s] اولین اجرا: %d بازی موجود ثبت شد و پستی ارسال نشد.", dest.name, len(pending))
        return result

    for game in pending[: dest.max_per_run]:
        game_id = str(game["id"])
        title = str(game.get("title") or "").strip()

        missing = [f for f in settings.source.required_fields if not str(game.get(f) or "").strip()]
        if missing:
            log.warning("[%s] %s: فیلد ضروری خالی است (%s)؛ پست نشد.", dest.name, title or game_id, ", ".join(missing))
            result["skipped"] += 1
            continue

        page_url = game_page_url(settings.site, game_id)
        try:
            text = build_post(
                game,
                page_url,
                dest.template,
                settings.post.max_chars,
                settings.source.max_description_chars,
            )
        except ValueError as exc:
            log.warning("[%s] %s: %s", dest.name, title, exc)
            result["skipped"] += 1
            continue

        if dry_run:
            print(f"\n{'=' * 60}\n[{dest.name}]\n{text}\n{'=' * 60}")
            result["posted"] += 1
            continue

        try:
            sender.send_text(dest.chat_id, text)
        except SEND_ERRORS as exc:
            log.error("[%s] ارسال «%s» ناموفق بود: %s", dest.name, title, exc)
            result["failed"] += 1
            continue

        # ثبت بلافاصله بعد از ارسال موفق، تا با قطع اجرا پست تکراری نشود
        state.games[game_id] = {"status": "posted", "title": title, "at": now.isoformat()}
        save_state(dest.state_file, state)
        result["posted"] += 1
        log.info("[%s] پست شد: %s", dest.name, title)

    if not dry_run and not state.initialized:
        state.initialized = True
        save_state(dest.state_file, state)
    return result
