"""کلاینت ساده‌ی Rubika Bot API برای ارسال متن.

تأیید: ساختار پاسخ (فیلد status برابر "OK") و نام متد در settings.toml
باید با مستندات رسمی روبیکا تطبیق داده شود. توکن هرگز در پیام‌ها چاپ نمی‌شود.
"""
from __future__ import annotations

import logging
import time

import requests

from .config import RubikaSettings

log = logging.getLogger("gameclub.rubika")


class RubikaError(RuntimeError):
    """ارسال به روبیکا ناموفق بود."""


class RubikaClient:
    def __init__(
        self,
        token: str,
        settings: RubikaSettings,
        session: requests.Session | None = None,
        sleep=time.sleep,
    ):
        if not token:
            raise RubikaError("توکن ربات خالی است")
        self._token = token
        self._settings = settings
        self._session = session or requests.Session()
        self._sleep = sleep

    def _redact(self, text: str) -> str:
        return text.replace(self._token, "***")

    def send_text(self, chat_id: str, text: str) -> dict:
        url = f"{self._settings.api_base_url}/{self._token}/{self._settings.send_method}"
        payload = {"chat_id": chat_id, "text": text}
        attempts = max(1, self._settings.max_retries)
        last_error = "unknown"

        for attempt in range(1, attempts + 1):
            try:
                resp = self._session.post(url, json=payload, timeout=self._settings.timeout_seconds)
            except requests.RequestException as exc:
                # نام نوع خطا را ثبت می‌کنیم، نه متن خطا؛ چون ممکن است URL شامل توکن باشد
                last_error = f"خطای شبکه: {type(exc).__name__}"
            else:
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_error = f"HTTP {resp.status_code}"
                elif resp.status_code >= 400:
                    raise RubikaError(f"HTTP {resp.status_code}: {self._redact(resp.text[:200])}")
                else:
                    return self._parse(resp)

            if attempt < attempts:
                wait = 2**attempt
                log.warning("تلاش %d از %d ناموفق (%s)؛ %d ثانیه دیگر", attempt, attempts, last_error, wait)
                self._sleep(wait)

        raise RubikaError(f"ارسال پس از {attempts} تلاش ناموفق بود ({last_error})")

    def _parse(self, resp: requests.Response) -> dict:
        try:
            data = resp.json()
        except ValueError as exc:
            raise RubikaError("پاسخ API قالب JSON نداشت") from exc
        if not isinstance(data, dict) or data.get("status") != "OK":
            raise RubikaError(self._redact(f"پاسخ غیرمنتظره از API: {str(data)[:200]}"))
        return data
