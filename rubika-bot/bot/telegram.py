"""کلاینت Telegram Bot API برای ارسال و ویرایش متن در کانال.

مستندات رسمی: https://core.telegram.org/bots/api
- آدرس متد: https://api.telegram.org/bot<token>/<METHOD>
- پاسخ موفق: {"ok": true, "result": {...}}
- پاسخ خطا: {"ok": false, "error_code": ..., "description": ..., "parameters": {"retry_after": ...}}
- حداکثر طول متن: ۴۰۹۶ کاراکتر (در پست‌ها با max_chars محدود می‌شود)
- ویرایش پیام‌های خود بات با editMessageText ممکن است (از سال ۲۰۱۶ در تاریخچه‌ی API آمده است)

توکن فقط داخل آدرس درخواست است و هرگز در پیام خطا یا لاگ چاپ نمی‌شود.
"""
from __future__ import annotations

import logging
import time

import requests

from .config import TelegramSettings

log = logging.getLogger("gameclub.telegram")

MAX_TEXT_LENGTH = 4096
MAX_CAPTION_LENGTH = 1024  # حد کپشن عکس در Bot API
NOT_MODIFIED = "message is not modified"


class TelegramError(RuntimeError):
    """ارسال یا ویرایش در تلگرام ناموفق بود."""


class TelegramClient:
    # publisher فقط در صورت وجود این ویژگی‌ها از آن‌ها استفاده می‌کند
    supports_edit = True
    supports_photo = True
    supports_delete = True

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
        return self._call("sendMessage", {"chat_id": chat_id, "text": text, "parse_mode": "HTML"})

    def edit_text(self, chat_id: str, message_id: int, text: str) -> dict:
        return self._call(
            "editMessageText", {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
        )

    def send_photo(self, chat_id: str, photo_url: str, caption: str) -> dict:
        if len(caption) > MAX_CAPTION_LENGTH:
            raise TelegramError(f"کپشن عکس از {MAX_CAPTION_LENGTH} کاراکتر بیشتر است")
        return self._call(
            "sendPhoto", {"chat_id": chat_id, "photo": photo_url, "caption": caption, "parse_mode": "HTML"}
        )

    def edit_media(self, chat_id: str, message_id: int, photo_url: str, caption: str) -> dict:
        if len(caption) > MAX_CAPTION_LENGTH:
            raise TelegramError(f"کپشن عکس از {MAX_CAPTION_LENGTH} کاراکتر بیشتر است")
        media = {"type": "photo", "media": photo_url, "caption": caption, "parse_mode": "HTML"}
        return self._call("editMessageMedia", {"chat_id": chat_id, "message_id": message_id, "media": media})

    def delete_message(self, chat_id: str, message_id: int) -> dict:
        return self._call("deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    def _call(self, method: str, payload: dict) -> dict:
        if len(payload.get("text", "")) > MAX_TEXT_LENGTH:  # کپشن‌ها جداگانه بررسی می‌شوند
            raise TelegramError(f"متن پیام از {MAX_TEXT_LENGTH} کاراکتر بیشتر است")
        url = f"{self._settings.api_base_url}/bot{self._token}/{method}"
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
                    desc = _description(resp)
                    if method in ("editMessageText", "editMessageMedia") and NOT_MODIFIED in desc.lower():
                        # متن تغییری نکرده است؛ برای ما یعنی ویرایش انجام شده است
                        return {"ok": True, "result": {"unchanged": True}}
                    raise TelegramError(f"HTTP {resp.status_code}: {self._redact(desc)}")
                else:
                    return self._parse(resp)

            if attempt < attempts:
                log.warning("تلاش %d از %d ناموفق (%s)؛ %d ثانیه دیگر", attempt, attempts, last_error, retry_wait)
                self._sleep(retry_wait)

        raise TelegramError(f"درخواست پس از {attempts} تلاش ناموفق بود ({last_error})")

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
