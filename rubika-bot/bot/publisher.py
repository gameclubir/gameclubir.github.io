"""انتشار بازی‌ها به یک مقصد (روبیکا یا تلگرام).

- بازی‌های جدید پست می‌شوند.
- اگر متن پست یک بازی که قبلاً پست شده تغییر کند، همان پست ویرایش می‌شود (فقط وقتی مقصد از ویرایش پشتیبانی کند).
هر مقصد فایل وضعیت خودش را دارد، پس پست شدن در یکی روی دیگری اثر نمی‌گذارد.
"""
from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import Settings, TemplateSettings
from .formatter import build_post, game_page_url
from .rubika import RubikaError
from .state import State, load_state, save_state
from .telegram import TelegramError

log = logging.getLogger("gameclub")

SEND_ERRORS = (RubikaError, TelegramError)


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
    make_sender: Callable[[str], object]
    max_edits_per_run: int = 0


def pending_games(games: list[dict], known: dict) -> list[dict]:
    return [g for g in games if str(g["id"]) not in known]


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _render(game: dict, settings: Settings, dest: Destination) -> str:
    return build_post(
        game,
        game_page_url(settings.site, str(game["id"])),
        dest.template,
        settings.post.max_chars,
        settings.source.max_description_chars,
    )


def _message_id(response: object) -> int | None:
    result = response.get("result") if isinstance(response, dict) else None
    message_id = result.get("message_id") if isinstance(result, dict) else None
    return message_id if isinstance(message_id, int) else None


def _apply_edits(dest, games, settings, sender, state: State, now: datetime) -> dict:
    counts = {"edited": 0, "edit_failed": 0}
    by_id = {str(g["id"]): g for g in games}
    for game_id, entry in list(state.games.items()):
        if counts["edited"] + counts["edit_failed"] >= dest.max_edits_per_run:
            break
        if entry.get("status") != "posted" or "message_id" not in entry or "hash" not in entry:
            continue
        game = by_id.get(game_id)
        if game is None:
            continue
        try:
            text = _render(game, settings, dest)
        except ValueError:
            continue
        new_hash = text_hash(text)
        if new_hash == entry["hash"]:
            continue
        try:
            sender.edit_text(dest.chat_id, entry["message_id"], text)
        except SEND_ERRORS as exc:
            log.error("[%s] ویرایش «%s» ناموفق بود: %s", dest.name, entry.get("title", game_id), exc)
            counts["edit_failed"] += 1
            continue
        entry["hash"] = new_hash
        entry["edited_at"] = now.isoformat()
        save_state(dest.state_file, state)
        counts["edited"] += 1
        log.info("[%s] پست ویرایش شد: %s", dest.name, entry.get("title", game_id))
    return counts


def publish_destination(
    dest: Destination,
    games: list[dict],
    settings: Settings,
    sender,
    now: datetime,
    dry_run: bool,
) -> dict:
    """بازی‌های جدید این مقصد را پست و تغییرات را ویرایش می‌کند. sender در dry_run لازم نیست."""
    state = load_state(dest.state_file)
    pending = pending_games(games, state.games)
    result = {"new": len(pending), "posted": 0, "skipped": 0, "failed": 0, "baselined": 0, "edited": 0, "edit_failed": 0}
    log.info("[%s] %d بازی جدید.", dest.name, len(pending))

    if not dry_run and not state.initialized and dest.baseline_on_first_run:
        for game in pending:
            state.games[str(game["id"])] = {"status": "seen", "at": now.isoformat()}
        state.initialized = True
        save_state(dest.state_file, state)
        result["baselined"] = len(pending)
        log.info("[%s] اولین اجرا: %d بازی موجود ثبت شد و پستی ارسال نشد.", dest.name, len(pending))
        return result

    if not dry_run and sender is not None and hasattr(sender, "edit_text") and dest.max_edits_per_run > 0:
        result.update(_apply_edits(dest, games, settings, sender, state, now))

    for game in pending[: dest.max_per_run]:
        game_id = str(game["id"])
        title = str(game.get("title") or "").strip()

        missing = [f for f in settings.source.required_fields if not str(game.get(f) or "").strip()]
        if missing:
            log.warning("[%s] %s: فیلد ضروری خالی است (%s)؛ پست نشد.", dest.name, title or game_id, ", ".join(missing))
            result["skipped"] += 1
            continue

        try:
            text = _render(game, settings, dest)
        except ValueError as exc:
            log.warning("[%s] %s: %s", dest.name, title, exc)
            result["skipped"] += 1
            continue

        if dry_run:
            print(f"\n{'=' * 60}\n[{dest.name}]\n{text}\n{'=' * 60}")
            result["posted"] += 1
            continue

        try:
            response = sender.send_text(dest.chat_id, text)
        except SEND_ERRORS as exc:
            log.error("[%s] ارسال «%s» ناموفق بود: %s", dest.name, title, exc)
            result["failed"] += 1
            continue

        # ثبت بلافاصله بعد از ارسال موفق، تا با قطع اجرا پست تکراری نشود
        entry = {"status": "posted", "title": title, "at": now.isoformat(), "hash": text_hash(text)}
        message_id = _message_id(response)
        if message_id is not None:
            entry["message_id"] = message_id
        state.games[game_id] = entry
        save_state(dest.state_file, state)
        result["posted"] += 1
        log.info("[%s] پست شد: %s", dest.name, title)

    if not dry_run and not state.initialized:
        state.initialized = True
        save_state(dest.state_file, state)
    return result
