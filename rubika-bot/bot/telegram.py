"""کلاینت Telegram Bot API برای ارسال متن به کانال.

مستندات رسمی: https://core.telegram.org/bots/api
- آدرس متد: https://api.telegram.org/bot<token>/sendMessage
- پاسخ موفق: {"ok": true, "result": {...}}
- پاسخ خطا: {"ok": false, "error_code": ..., "description": ..., "parameters": {"retry_after": ...}}
- حداکثر طول متن: ۴۰۹۶ کاراکتر (در پست‌ها با max_chars محدود می‌شود)

توکن فقط داخل آدرس درخواست است و هرگز در پیام خطا یا لاگ چاپ نمی‌شود.
"""
from __future__ import annotations

import logging
import time

import requests

from .config import TelegramSettings

log = logging.getLogger("gameclub.telegram")

MAX_TEXT_LENGTH = 4096


class TelegramError(RuntimeError):
    """ارسال به تلگرام ناموفق بود."""


class TelegramClient:
    def __init__(
        self,
        token: str,
        settings: TelegramSettings,
        session: requests.Session | None = None,
        sleep=time.sleep,
    ):
        if not token:
            raise TelegramError("توکن ربات تلگرام خالی است")
        self._token = token
        self._settings = settings
        self._session = session or requests.Session()
        self._sleep = sleep

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***")

    def send_text(self, chat_id: str, text: str) -> dict:
        if len(text) > MAX_TEXT_LENGTH:
            raise TelegramError(f"متن پیام از {MAX_TEXT_LENGTH} کاراکتر بیشتر است")
        url = f"{self._settings.api_base_url}/bot{self._token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text}
        attempts = max(1, self._settings.max_retries)
        last_error = "unknown"

        for attempt in range(1, attempts + 1):
            retry_wait = 2**attempt
            try:
                resp = self._session.post(url, json=payload, timeout=self._settings.timeout_seconds)
            except requests.RequestException as exc:
                # فقط نام نوع خطا؛ متن خطا ممکن است URL شامل توکن را داشته باشد
                last_error = f"خطای شبکه: {type(exc).__name__}"
            else:
                if resp.status_code == 429:
                    retry_wait = _retry_after(resp, default=retry_wait)
                    last_error = "HTTP 429 (محدودیت تعداد درخواست)"
                elif resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}"
                elif resp.status_code >= 400:
                    raise TelegramError(f"HTTP {resp.status_code}: {self._redact(_description(resp))}")
                else:
                    return self._parse(resp)

            if attempt < attempts:
                log.warning("تلاش %d از %d ناموفق (%s)؛ %d ثانیه دیگر", attempt, attempts, last_error, retry_wait)
                self._sleep(retry_wait)

        raise TelegramError(f"ارسال پس از {attempts} تلاش ناموفق بود ({last_error})")

    def _parse(self, resp: requests.Response) -> dict:
        try:
            data = resp.json()
        except ValueError as exc:
            raise TelegramError("پاسخ تلگرام قالب JSON نداشت") from exc
        if not isinstance(data, dict) or data.get("ok") is not True:
            raise TelegramError(self._redact(f"پاسخ غیرمنتظره از تلگرام: {str(data)[:200]}"))
        return data


def _retry_after(resp: requests.Response, default: int) -> int:
    try:
        value = resp.json().get("parameters", {}).get("retry_after")
    except (ValueError, AttributeError):
        return default
    if isinstance(value, int) and value > 0:
        return min(value, 60)
    return default


def _description(resp: requests.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return resp.text[:200]
    if isinstance(data, dict):
        return str(data.get("description", ""))[:200]
    return str(data)[:200]
