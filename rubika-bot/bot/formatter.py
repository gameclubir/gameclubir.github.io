"""ساخت متن پست روبیکا از یک ردیف بازی در Supabase.

هر بخش فقط وقتی نمایش داده می‌شود که مقدارش در داده‌ها باشد؛ چیزی حدس زده نمی‌شود.
لینک پست، صفحه‌ی اختصاصی بازی در سایت است (نه لینک مستقیم فایل دانلود).
"""
from __future__ import annotations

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
) -> str:
    title = _clean(game.get("title")) or ""
    lines: list[str] = [template.title.format(title=title)]

    description = _clean(game.get("description"))
    if description and template.description_heading:
        lines += ["", template.description_heading, _truncate(description, max_description_chars)]

    requirements = _requirement_rows(game.get("min_specs"), template.requirement_labels)
    if requirements:
        lines += ["", template.requirements_heading, *requirements]

    downloads = []
    for column, label in template.download_labels.items():
        value = _clean(game.get(column))
        if value:
            downloads.append(f"- {label} {value}")
    if downloads:
        lines += ["", template.download_heading, *downloads]

    lines += ["", template.link_heading, page_url]
    if template.footer:
        lines += ["", template.footer]

    text = "\n".join(lines)
    if len(text) > max_chars:
        raise ValueError(f"متن پست {len(text)} کاراکتر است؛ بیشتر از سقف {max_chars}")
    return text


def _requirement_rows(specs, labels: dict[str, str]) -> list[str]:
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
        rows.append(f"- {label} {value}")
    if not rows:
        free_text = _clean(specs.get("text"))
        if free_text:
            rows.append(f"- {_truncate(free_text, 300)}")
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
