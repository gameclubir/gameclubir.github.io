"""ساخت متن پست از یک ردیف بازی در Supabase.

هر بخش فقط وقتی نمایش داده می‌شود که مقدارش در داده‌ها باشد؛ چیزی حدس زده نمی‌شود.
- لینک صفحه‌ی بازی همیشه در پست هست.
- لینک‌های دانلود پارت‌ها (download_parts) اگر در سایت ثبت شده باشند، اضافه می‌شوند.
- html_mode=True (برای تلگرام): لینک‌ها به‌صورت متن لینک‌دار و همه‌ی متن‌ها escape می‌شوند.
"""
from __future__ import annotations

import html as html_lib
from urllib.parse import quote

from .config import SiteSettings, TemplateSettings


def game_page_url(site: SiteSettings, game_id: str) -> str:
    return f"{site.public_base_url}/{site.game_page}?id={quote(str(game_id), safe='')}"


def build_post(
    game: dict,
    page_url: str,
    template: TemplateSettings,
    max_chars: int,
    max_description_chars: int,
    html_mode: bool = False,
) -> str:
    esc = (lambda s: html_lib.escape(s, quote=False)) if html_mode else (lambda s: s)

    title = _clean(game.get("title")) or ""
    lines: list[str] = [esc(template.title.format(title=title))]

    description = _clean(game.get("description"))
    if description and template.description_heading:
        lines += ["", esc(template.description_heading), esc(_truncate(description, max_description_chars))]

    requirements = _requirement_rows(game.get("min_specs"), template.requirement_labels, esc)
    if requirements:
        lines += ["", esc(template.requirements_heading), *requirements]

    downloads = []
    for column, label in template.download_labels.items():
        value = _clean(game.get(column))
        if value:
            downloads.append(f"- {esc(label)} {esc(value)}")
    if downloads:
        lines += ["", esc(template.download_heading), *downloads]

    parts = _download_parts(game.get("download_parts"), html_mode)
    if parts:
        if template.parts_heading:
            lines += ["", esc(template.parts_heading)]
        lines += parts

    lines += ["", esc(template.link_heading), esc(page_url)]
    if template.footer:
        lines += ["", esc(template.footer)]

    text = "\n".join(lines)
    if len(text) > max_chars:
        raise ValueError(f"متن پست {len(text)} کاراکتر است؛ بیشتر از سقف {max_chars}")
    return text


def _download_parts(raw, html_mode: bool) -> list[str]:
    """download_parts همان فهرستی از {label, url} است که در پنل ادمین ذخیره می‌شود. فقط لینک‌های http(s) قبول می‌شوند."""
    if not isinstance(raw, list):
        return []
    rows = []
    for index, part in enumerate(raw, start=1):
        if not isinstance(part, dict):
            continue
        url = str(part.get("url") or "").strip()
        if not url.startswith(("https://", "http://")):
            continue
        label = _clean(part.get("label")) or str(index)
        if html_mode:
            rows.append(f'- <a href="{html_lib.escape(url, quote=True)}">{html_lib.escape(label, quote=False)}</a>')
        else:
            rows.append(f"- {label}: {url}")
    return rows


def _requirement_rows(specs, labels: dict[str, str], esc) -> list[str]:
    """min_specs همان ساختاری است که سایت می‌خواند: os، cpu، gpu، ram_gb، storage_gb و text."""
    if not isinstance(specs, dict):
        return []
    rows = []
    for key, label in labels.items():
        value = _clean(specs.get(key))
        if not value or value == "0":
            continue
        if key.endswith("_gb"):
            value = f"{value} GB"
        rows.append(f"- {esc(label)} {esc(value)}")
    if not rows:
        free_text = _clean(specs.get("text"))
        if free_text:
            rows.append(f"- {esc(_truncate(free_text, 300))}")
    return rows


def _clean(value) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    text = " ".join(str(value).split())
    return text or None


def _truncate(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ،,.") + "…"
