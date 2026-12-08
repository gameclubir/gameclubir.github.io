"""انتشار بازی‌ها به یک مقصد (روبیکا یا تلگرام).

- بازی‌های جدید پست می‌شوند. اگر مقصد عکس پشتیبانی کند و بازی کاور داشته باشد، کاور با متن پست فرستاده می‌شود.
- اگر متن یا کاور یک بازی که قبلاً پست شده تغییر کند، همان پست ویرایش می‌شود (فقط وقتی مقصد از ویرایش پشتیبانی کند).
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
from .telegram import MAX_CAPTION_LENGTH, TelegramError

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
    html: bool = False


def pending_games(games: list[dict], known: dict) -> list[dict]:
    return [g for g in games if str(g["id"]) not in known]


def text_hash(text: str, cover: str | None) -> str:
    # برای پست‌های متنی همان هش قبلی (فقط متن) حفظ می‌شود تا ویرایش ناخواسته پیش نیاید
    key = text if not cover else f"{cover}\n{text}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _cover(game: dict) -> str | None:
    cover = str(game.get("cover_url") or "").strip()
    return cover if cover.startswith("https://") else None


def _render(game: dict, settings: Settings, dest: Destination) -> str:
    return build_post(
        game,
        game_page_url(settings.site, str(game["id"])),
        dest.template,
        settings.post.max_chars,
        settings.source.max_description_chars,
        html_mode=dest.html,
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
        kind = entry.get("kind", "text")
        if kind == "text" and _upgrade_to_photo(dest, game, settings, sender, state, entry, game_id, now, counts):
            continue
        cover = _cover(game) if kind == "photo" else None
        if kind == "photo" and cover is None:
            continue  # کاور از سایت حذف شده؛ عکس پست قبلی را نمی‌توانیم بدون عکس نگه داریم
        try:
            text = _render(game, settings, dest)
        except ValueError:
            continue
        if kind == "photo" and len(text) > MAX_CAPTION_LENGTH:
            continue
        new_hash = text_hash(text, cover)
        if new_hash == entry["hash"]:
            continue
        try:
            if kind == "photo":
                if not hasattr(sender, "edit_media"):
                    continue
                sender.edit_media(dest.chat_id, entry["message_id"], cover, text)
            else:
                if not hasattr(sender, "edit_text"):
                    continue
                sender.edit_text(dest.chat_id, entry["message_id"], text)
        except SEND_ERRORS as exc:
            if "message to edit not found" in str(exc):
                # پیام قبلی در کانال وجود ندارد (مثلاً دستی پاک شده)؛ دیگر هر اجرا تلاش نمی‌کنیم
                entry.pop("message_id", None)
                save_state(dest.state_file, state)
                log.warning("[%s] پیام قبلی «%s» در کانال پیدا نشد؛ دیگر ویرایش نمی‌شود.", dest.name, entry.get("title", game_id))
                continue
            log.error("[%s] ویرایش «%s» ناموفق بود: %s", dest.name, entry.get("title", game_id), exc)
            counts["edit_failed"] += 1
            continue
        entry["hash"] = new_hash
        entry["edited_at"] = now.isoformat()
        save_state(dest.state_file, state)
        counts["edited"] += 1
        log.info("[%s] پست ویرایش شد: %s", dest.name, entry.get("title", game_id))
    return counts


def _upgrade_to_photo(dest, game, settings, sender, state: State, entry: dict, game_id: str, now: datetime, counts: dict) -> bool:
    """پست متنیِ قبلی حالا کاور دارد: پست عکس‌دار تازه فرستاده می‌شود و بعد پست متنی قبلی حذف می‌شود.

    تلگرام اجازه نمی‌دهد یک پست متنی را با ویرایش به عکس تبدیل کنی، پس پست جدید لازم است.
    پست جدید اول فرستاده می‌شود تا اگر کاور هنوز قابل دانلود نبود، پست قبلی دست‌نخورده بماند.
    برمی‌گرداند True یعنی این بازی در این اجرا مدیریت شد (و نباید متن آن ویرایش شود).
    """
    cover = _cover(game)
    if cover is None or not hasattr(sender, "send_photo") or not hasattr(sender, "delete_message"):
        return False
    title = entry.get("title", game_id)
    try:
        text = _render(game, settings, dest)
    except ValueError:
        return False
    if len(text) > MAX_CAPTION_LENGTH:
        return False

    try:
        response = sender.send_photo(dest.chat_id, cover, text)
    except SEND_ERRORS as exc:
        counts["edit_failed"] += 1
        log.warning("[%s] کاور «%s» هنوز قابل ارسال نیست؛ پست متنی قبلی باقی می‌ماند: %s", dest.name, title, exc)
        return False  # تغییر متن همان پست متنی همچنان اعمال شود

    new_message_id = _message_id(response)
    if new_message_id is None:
        counts["edit_failed"] += 1
        log.error("[%s] پست عکس «%s» شماره پیام نداشت؛ پست متنی قبلی حذف نشد.", dest.name, title)
        return True

    # ثبت پیام جدید قبل از حذف قدیمی، تا اگر حذف ناموفق شد، اجرای بعد دوباره پست نکند
    old_message_id = entry["message_id"]
    entry.update({"kind": "photo", "message_id": new_message_id, "hash": text_hash(text, cover), "edited_at": now.isoformat()})
    save_state(dest.state_file, state)
    counts["edited"] += 1
    log.info("[%s] کاور به پست «%s» اضافه شد.", dest.name, title)

    try:
        sender.delete_message(dest.chat_id, old_message_id)
    except SEND_ERRORS as exc:
        # تلگرام ممکن است حذف پیام‌های قدیمی را نپذیرد؛ در آن صورت باید پست متنی را دستی حذف کرد
        log.warning("[%s] پست متنی قدیمی «%s» حذف نشد (%s). لطفاً دستی حذف شود.", dest.name, title, exc)
    return True


def _send(dest, sender, game, text: str) -> tuple[object, str]:
    """ارسال پست؛ اگر کاور و امکان عکس باشد، با عکس فرستاده می‌شود. برمی‌گرداند (پاسخ، نوع پست)."""
    cover = _cover(game)
    if cover and hasattr(sender, "send_photo") and len(text) <= MAX_CAPTION_LENGTH:
        try:
            return sender.send_photo(dest.chat_id, cover, text), "photo"
        except TelegramError as exc:
            # اگر تلگرام عکس را نگرفت (مثلاً آدرس کاور قابل دانلود نیست)، پست متنی بفرست تا بازی گیر نکند
            log.warning("[%s] ارسال با کاور ناموفق بود (%s)؛ به‌صورت متنی ارسال می‌شود.", dest.name, exc)
    return sender.send_text(dest.chat_id, text), "text"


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

    if not dry_run and sender is not None and dest.max_edits_per_run > 0:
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
            cover_note = f" (با کاور: {_cover(game)})" if _cover(game) else ""
            print(f"\n{'=' * 60}\n[{dest.name}]{cover_note}\n{text}\n{'=' * 60}")
            result["posted"] += 1
            continue

        try:
            response, kind = _send(dest, sender, game, text)
        except SEND_ERRORS as exc:
            log.error("[%s] ارسال «%s» ناموفق بود: %s", dest.name, title, exc)
            result["failed"] += 1
            continue

        # ثبت بلافاصله بعد از ارسال موفق، تا با قطع اجرا پست تکراری نشود
        cover = _cover(game) if kind == "photo" else None
        entry = {"status": "posted", "title": title, "at": now.isoformat(), "kind": kind, "hash": text_hash(text, cover)}
        message_id = _message_id(response)
        if message_id is not None:
            entry["message_id"] = message_id
        state.games[game_id] = entry
        save_state(dest.state_file, state)
        result["posted"] += 1
        log.info("[%s] پست شد: %s (%s)", dest.name, title, "با کاور" if kind == "photo" else "متنی")

    if not dry_run and not state.initialized:
        state.initialized = True
        save_state(dest.state_file, state)
    return result
