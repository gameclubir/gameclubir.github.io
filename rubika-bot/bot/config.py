"""خواندن settings.toml و مشخصات اتصال Supabase از config.js همان سایت.

کلید عمومی (anon) را دوباره در تنظیمات ربات نمی‌نویسیم: مقدار از config.js خوانده می‌شود
تا با سایت همیشه یکی باشد. کلید service_role هرگز استفاده نمی‌شود.
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS = ROOT_DIR / "settings.toml"


class ConfigError(ValueError):
    """مقدار ناقص یا نامعتبر در تنظیمات."""


@dataclass(frozen=True)
class SupabaseSettings:
    url: str
    anon_key: str
    table: str
    active_column: str
    request_timeout_seconds: int


@dataclass(frozen=True)
class SourceSettings:
    supabase: SupabaseSettings
    ignore_developers: list[str]
    required_fields: list[str]
    max_description_chars: int


@dataclass(frozen=True)
class SiteSettings:
    public_base_url: str
    game_page: str


@dataclass(frozen=True)
class PostSettings:
    enabled: bool
    chat_id: str
    max_per_run: int
    baseline_on_first_run: bool
    check_interval_hours: float
    max_chars: int


@dataclass(frozen=True)
class TemplateSettings:
    title: str
    description_heading: str
    requirements_heading: str
    download_heading: str
    link_heading: str
    footer: str
    requirement_labels: dict[str, str]
    download_labels: dict[str, str]
    parts_heading: str = ""


@dataclass(frozen=True)
class RubikaSettings:
    api_base_url: str
    send_method: str
    timeout_seconds: int
    max_retries: int


@dataclass(frozen=True)
class TelegramSettings:
    enabled: bool
    chat_id: str
    max_per_run: int
    baseline_on_first_run: bool
    api_base_url: str
    timeout_seconds: int
    max_retries: int
    max_edits_per_run: int


@dataclass(frozen=True)
class Settings:
    site: SiteSettings
    source: SourceSettings
    post: PostSettings
    template: TemplateSettings
    rubika: RubikaSettings
    telegram: TelegramSettings
    telegram_template: TemplateSettings
    state_file: Path
    telegram_state_file: Path
    last_run_file: Path


def read_site_config_js(path: Path) -> tuple[str, str]:
    """آدرس و کلید anon پروژه‌ی Supabase را از config.js سایت می‌خواند."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"فایل config.js سایت خوانده نشد ({path}): {exc}") from exc
    url = re.search(r'SUPABASE_URL\s*:\s*"([^"]+)"', text)
    key = re.search(r'SUPABASE_ANON_KEY\s*:\s*"([^"]+)"', text)
    if not url or not key or "YOUR-PROJECT" in url.group(1):
        raise ConfigError("SUPABASE_URL یا SUPABASE_ANON_KEY در config.js پیدا نشد یا هنوز تنظیم نشده است")
    return url.group(1).rstrip("/"), key.group(1)


def _section(data: dict, name: str) -> dict:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"بخش [{name}] در settings.toml وجود ندارد")
    return value


def _get(section: dict, key: str, where: str):
    if key not in section:
        raise ConfigError(f"کلید «{key}» در بخش [{where}] وجود ندارد")
    return section[key]


def _load_template(section: dict, where: str) -> TemplateSettings:
    return TemplateSettings(
        title=str(_get(section, "title", where)),
        description_heading=str(_get(section, "description_heading", where)),
        requirements_heading=str(_get(section, "requirements_heading", where)),
        download_heading=str(_get(section, "download_heading", where)),
        link_heading=str(_get(section, "link_heading", where)),
        footer=str(_get(section, "footer", where)).strip(),
        requirement_labels=dict(_get(section, "requirement_labels", where)),
        download_labels=dict(_get(section, "download_labels", where)),
        parts_heading=str(section.get("parts_heading", "")).strip(),
    )


def load_settings(path: Path = DEFAULT_SETTINGS) -> Settings:
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"فایل تنظیمات نامعتبر است: {exc}") from exc

    site = _section(data, "site")
    source = _section(data, "source")
    post = _section(data, "post")
    template = _section(data, "template")
    rubika = _section(data, "rubika")
    telegram = _section(data, "telegram")
    paths = _section(data, "paths")

    supabase_url, anon_key = read_site_config_js(
        (ROOT_DIR / str(_get(site, "site_config_js", "site"))).resolve()
    )

    return Settings(
        site=SiteSettings(
            public_base_url=str(_get(site, "public_base_url", "site")).rstrip("/"),
            game_page=str(_get(site, "game_page", "site")).lstrip("/"),
        ),
        source=SourceSettings(
            supabase=SupabaseSettings(
                url=supabase_url,
                anon_key=anon_key,
                table=str(_get(source, "table", "source")),
                active_column=str(_get(source, "active_column", "source")),
                request_timeout_seconds=int(_get(source, "request_timeout_seconds", "source")),
            ),
            ignore_developers=[str(s) for s in _get(source, "ignore_developers", "source")],
            required_fields=[str(s) for s in _get(source, "required_fields", "source")],
            max_description_chars=int(_get(source, "max_description_chars", "source")),
        ),
        post=PostSettings(
            enabled=bool(_get(post, "enabled", "post")),
            chat_id=str(_get(post, "chat_id", "post")).strip(),
            max_per_run=int(_get(post, "max_per_run", "post")),
            baseline_on_first_run=bool(_get(post, "baseline_on_first_run", "post")),
            check_interval_hours=float(_get(post, "check_interval_hours", "post")),
            max_chars=int(_get(post, "max_chars", "post")),
        ),
        template=_load_template(template, "template"),
        rubika=RubikaSettings(
            api_base_url=str(_get(rubika, "api_base_url", "rubika")).rstrip("/"),
            send_method=str(_get(rubika, "send_method", "rubika")),
            timeout_seconds=int(_get(rubika, "timeout_seconds", "rubika")),
            max_retries=int(_get(rubika, "max_retries", "rubika")),
        ),
        telegram_template=_load_template(_section(telegram, "template"), "telegram.template"),
        telegram=TelegramSettings(
            enabled=bool(_get(telegram, "enabled", "telegram")),
            chat_id=str(_get(telegram, "chat_id", "telegram")).strip(),
            max_per_run=int(_get(telegram, "max_per_run", "telegram")),
            baseline_on_first_run=bool(_get(telegram, "baseline_on_first_run", "telegram")),
            api_base_url=str(_get(telegram, "api_base_url", "telegram")).rstrip("/"),
            timeout_seconds=int(_get(telegram, "timeout_seconds", "telegram")),
            max_retries=int(_get(telegram, "max_retries", "telegram")),
            max_edits_per_run=int(_get(telegram, "max_edits_per_run", "telegram")),
        ),
        state_file=ROOT_DIR / str(_get(paths, "state_file", "paths")),
        telegram_state_file=ROOT_DIR / str(_get(paths, "telegram_state_file", "paths")),
        last_run_file=ROOT_DIR / str(_get(paths, "last_run_file", "paths")),
    )
