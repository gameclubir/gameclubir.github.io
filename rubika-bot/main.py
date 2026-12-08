"""نقطه‌ی ورود ربات: `python rubika-bot/main.py`

هر مقصد (روبیکا، تلگرام) جداگانه اجرا می‌شود و وضعیت جدا دارد.
مقصدی که فعال نباشد یا توکنش تنظیم نشده باشد، روی بقیه اثر نمی‌گذارد.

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
from bot.publisher import Destination, publish_destination
from bot.rubika import RubikaClient
from bot.state import load_last_run, save_last_run
from bot.supabase import SupabaseClient, SupabaseError, eligible_games
from bot.telegram import TelegramClient

log = logging.getLogger("gameclub")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="انتشار خودکار بازی‌های GAME CLUB در روبیکا و تلگرام")
    parser.add_argument("--dry-run", action="store_true", help="فقط پیش‌نمایش؛ بدون ارسال و بدون ذخیره")
    parser.add_argument("--force", action="store_true", help="نادیده گرفتن فاصله‌ی زمانی بین اجراها")
    return parser.parse_args(argv)


def _destinations(settings: Settings) -> list[Destination]:
    return [
        Destination(
            name="روبیکا",
            token_env="RUBIKA_BOT_TOKEN",
            enabled=settings.post.enabled,
            chat_id=settings.post.chat_id,
            max_per_run=settings.post.max_per_run,
            baseline_on_first_run=settings.post.baseline_on_first_run,
            state_file=settings.state_file,
            template=settings.template,
            make_sender=lambda token: RubikaClient(token, settings.rubika),
        ),
        Destination(
            name="تلگرام",
            token_env="TELEGRAM_BOT_TOKEN",
            enabled=settings.telegram.enabled,
            chat_id=settings.telegram.chat_id,
            max_per_run=settings.telegram.max_per_run,
            baseline_on_first_run=settings.telegram.baseline_on_first_run,
            state_file=settings.telegram_state_file,
            template=settings.telegram_template,
            make_sender=lambda token: TelegramClient(token, settings.telegram),
            max_edits_per_run=settings.telegram.max_edits_per_run,
            html=True,
        ),
    ]


def _finish(settings: Settings, started: datetime, dry_run: bool, summary: dict, status: str) -> None:
    if dry_run:
        return
    save_last_run(
        settings.last_run_file,
        {"started_at": started.isoformat(), "finished_at": _utcnow().isoformat(), "status": status, **summary},
    )


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)

    try:
        settings = load_settings()
    except (ConfigError, OSError) as exc:
        log.error("%s", exc)
        return 2

    active = [d for d in _destinations(settings) if d.enabled]
    if not active:
        log.info("هیچ مقصد فعالی در settings.toml نیست؛ کاری انجام نشد.")
        return 0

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
    log.info("%d بازی فعال در سایت.", len(games))

    results: dict[str, dict] = {}
    any_failed = False
    for dest in active:
        sender = None
        if not args.dry_run:
            token = os.environ.get(dest.token_env, "").strip()
            if not token:
                log.error("[%s] متغیر %s تنظیم نشده است (GitHub Secrets)", dest.name, dest.token_env)
                results[dest.name] = {"error": f"{dest.token_env} تنظیم نشده"}
                any_failed = True
                continue
            if not dest.chat_id:
                log.error("[%s] شناسه‌ی چت در settings.toml خالی است", dest.name)
                results[dest.name] = {"error": "شناسه‌ی چت خالی است"}
                any_failed = True
                continue
            sender = dest.make_sender(token)

        result = publish_destination(dest, games, settings, sender, started, args.dry_run)
        results[dest.name] = result
        if result["failed"] or result["edit_failed"]:
            any_failed = True

    summary = {"active": len(games), "destinations": results}
    status = "partial" if any_failed else "ok"
    if args.dry_run:
        log.info("پیش‌نمایش تمام شد؛ هیچ‌چیز ارسال یا ذخیره نشد: %s", summary)
    else:
        log.info("اجرا تمام شد: %s", summary)
    _finish(settings, started, args.dry_run, summary, status)
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
