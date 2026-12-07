"""خواندن بازی‌های فعال از جدول games در Supabase (همان داده‌ای که سایت نمایش می‌دهد).

سایت با کلید عمومی anon و فیلتر is_active=true می‌خواند؛ ربات هم دقیقاً همین کار را می‌کند.
RLS جدول اجازه‌ی خواندن عمومی می‌دهد، پس نیازی به کلید مدیر نیست.
"""
from __future__ import annotations

import logging
import time

import requests

from .config import SupabaseSettings

log = logging.getLogger("gameclub.supabase")


class SupabaseError(RuntimeError):
    """خواندن از Supabase ناموفق بود."""


class SupabaseClient:
    ATTEMPTS = 3

    def __init__(self, settings: SupabaseSettings, session: requests.Session | None = None, sleep=time.sleep):
        self._s = settings
        self._session = session or requests.Session()
        self._sleep = sleep

    def fetch_active_games(self) -> list[dict]:
        """بازی‌های فعال را از قدیمی به جدید برمی‌گرداند (ترتیب ارسال پست‌ها)."""
        url = f"{self._s.url}/rest/v1/{self._s.table}"
        params = {
            "select": "*",
            self._s.active_column: "eq.true",
            "order": "created_at.asc",
        }
        headers = {"apikey": self._s.anon_key, "Accept": "application/json"}

        last_error = "unknown"
        for attempt in range(1, self.ATTEMPTS + 1):
            try:
                resp = self._session.get(url, params=params, headers=headers, timeout=self._s.request_timeout_seconds)
            except requests.RequestException as exc:
                last_error = f"خطای شبکه: {type(exc).__name__}"
            else:
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}"
                elif resp.status_code >= 400:
                    raise SupabaseError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                else:
                    return _parse_rows(resp)
            if attempt < self.ATTEMPTS:
                self._sleep(2**attempt)
        raise SupabaseError(f"خواندن جدول {self._s.table} ناموفق بود ({last_error})")


def _parse_rows(resp: requests.Response) -> list[dict]:
    try:
        data = resp.json()
    except ValueError as exc:
        raise SupabaseError("پاسخ Supabase قالب JSON نداشت") from exc
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise SupabaseError("پاسخ Supabase فهرست رکوردها نبود")
    return data


def eligible_games(rows: list[dict], ignore_developers: list[str]) -> list[dict]:
    """بازی‌های دارای شناسه و عنوان که سازنده‌شان در فهرست نادیده‌گرفتنی نیست.

    بازی‌های نمونه‌ی داخل schema.sql با سازنده‌ی «Sample Studio» ساختگی‌اند و نباید پست شوند.
    """
    ignored = {name.strip().lower() for name in ignore_developers}
    result = []
    for row in rows:
        if not str(row.get("id") or "").strip():
            continue
        if str(row.get("developer") or "").strip().lower() in ignored:
            continue
        result.append(row)
    return result
