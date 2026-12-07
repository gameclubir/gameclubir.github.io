"""نقطه‌ی ورود ربات: `python rubika-bot/main.py`

گزینه‌ها:
  --dry-run  فقط پیش‌نمایش پست‌ها؛ نه ارسال، نه ذخیره‌ی وضعیت
  --force    نادیده گرفتن فاصله‌ی زمانی بین اجراها
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from bot.config import ConfigError, Settings, load_settings
from bot.formatter import build_post, game_page_url
from bot.rubika import RubikaClient, RubikaError
from bot.state import load_last_run, load_state, save_last_run, save_state
from bot.supabase import SupabaseClient, SupabaseError, eligible_games

log = logging.getLogger("gameclub")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="انتشار خودکار بازی‌های GAME CLUB در روبیکا")
    parser.add_argument("--dry-run", action="store_true", help="فقط پیش‌نمایش؛ بدون ارسال و بدون ذخیره")
    parser.add_argument("--force", action="store_true", help="نادیده گرفتن فاصله‌ی زمانی بین اجراها")
    return parser.parse_args(argv)


def _finish(settings: Settings, started: datetime, dry_run: bool, counts: dict, status: str) -> None:
    if dry_run:
        return
    save_last_run(
        settings.last_run_file,
        {"started_at": started.isoformat(), "finished_at": _utcnow().isoformat(), "status": status, **counts},
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)

    try:
        settings = load_settings()
    except (ConfigError, OSError) as exc:
        log.error("%s", exc)
        return 2

    token = os.environ.get("RUBIKA_BOT_TOKEN", "").strip()
    publishing = settings.post.enabled and not args.dry_run
    if publishing and not token:
        log.error("متغیر RUBIKA_BOT_TOKEN تنظیم نشده است (GitHub Secrets)")
        return 2
    if publishing and not settings.post.chat_id:
        log.error("post.chat_id در settings.toml خالی است")
        return 2

    started = _utcnow()
    if not args.dry_run and not args.force:
        last = load_last_run(settings.last_run_file)
        if last and started - datetime.fromisoformat(last["finished_at"]) < timedelta(
            hours=settings.post.check_interval_hours
        ):
            log.info("اجرای قبلی خیلی نزدیک بوده است؛ این بار کاری انجام نمی‌شود.")
            return 0

    try:
        rows = SupabaseClient(settings.source.supabase).fetch_active_games()
    except SupabaseError as exc:
        log.error("خواندن بازی‌ها از Supabase ناموفق بود: %s", exc)
        _finish(settings, started, args.dry_run, {"error": str(exc)}, "failed")
        return 1

    games = eligible_games(rows, settings.source.ignore_developers)
    state = load_state(settings.state_file)
    pending = [g for g in games if str(g["id"]) not in state.games]
    log.info("%d بازی فعال؛ %d بازی جدید.", len(games), len(pending))

    if not args.dry_run and not state.initialized and settings.post.baseline_on_first_run:
        for game in pending:
            state.games[str(game["id"])] = {"status": "seen", "at": started.isoformat()}
        state.initialized = True
        save_state(settings.state_file, state)
        log.info("اولین اجرا: %d بازی موجود ثبت شد و پستی ارسال نشد.", len(pending))
        _finish(settings, started, args.dry_run, {"active": len(games), "baselined": len(pending)}, "ok")
        return 0

    client = RubikaClient(token, settings.rubika) if publishing else None
    posted = skipped = failed = 0

    for game in pending[: settings.post.max_per_run]:
        game_id = str(game["id"])
        title = str(game.get("title") or "").strip()

        missing = [f for f in settings.source.required_fields if not str(game.get(f) or "").strip()]
        if missing:
            log.warning("%s: فیلد ضروری خالی است (%s)؛ پست نشد.", title or game_id, ", ".join(missing))
            skipped += 1
            continue

        page_url = game_page_url(settings.site, game_id)
        try:
            text = build_post(
                game,
                page_url,
                settings.template,
                settings.post.max_chars,
                settings.source.max_description_chars,
            )
        except ValueError as exc:
            log.warning("%s: %s", title, exc)
            skipped += 1
            continue

        if args.dry_run:
            print(f"\n{'=' * 60}\n{text}\n{'=' * 60}")
            posted += 1
            continue

        if not settings.post.enabled:
            log.info("انتشار خودکار غیرفعال است؛ «%s» ارسال نشد.", title)
            skipped += 1
            continue

        try:
            client.send_text(settings.post.chat_id, text)
        except RubikaError as exc:
            log.error("ارسال «%s» ناموفق بود: %s", title, exc)
            failed += 1
            continue

        # ثبت بلافاصله بعد از ارسال موفق، تا با قطع اجرا پست تکراری نشود
        state.games[game_id] = {"status": "posted", "title": title, "at": _utcnow().isoformat()}
        save_state(settings.state_file, state)
        posted += 1
        log.info("پست شد: %s", title)

    if not args.dry_run and not state.initialized:
        state.initialized = True
        save_state(settings.state_file, state)

    counts = {"active": len(games), "new": len(pending), "posted": posted, "skipped": skipped, "failed": failed}
    if args.dry_run:
        log.info("پیش‌نمایش تمام شد؛ هیچ‌چیز ارسال یا ذخیره نشد: %s", counts)
    else:
        log.info("اجرا تمام شد: %s", counts)
    _finish(settings, started, args.dry_run, counts, "ok" if not failed else "partial")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
