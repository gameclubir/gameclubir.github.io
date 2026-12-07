"""ذخیره‌ی وضعیت: کدام صفحات بازی پست شده‌اند و آخرین اجرا کی بوده است."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class State:
    initialized: bool = False
    # کلید: نشانی یکتای صفحه‌ی بازی؛ مقدار: {"status": "posted" | "seen", "title": ..., "at": ...}
    games: dict[str, dict] = field(default_factory=dict)


def load_state(path: Path) -> State:
    if not path.exists():
        return State()
    data = json.loads(path.read_text(encoding="utf-8"))
    return State(initialized=bool(data.get("initialized", False)), games=dict(data.get("games", {})))


def save_state(path: Path, state: State) -> None:
    _write_json(path, {"version": 1, "initialized": state.initialized, "games": state.games})


def load_last_run(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_last_run(path: Path, summary: dict) -> None:
    _write_json(path, summary)


def _write_json(path: Path, payload: dict) -> None:
    """نوشتن امن: اول فایل موقت، بعد جایگزینی اتمیک."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)
