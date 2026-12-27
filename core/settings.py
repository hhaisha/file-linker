"""Настройки программы (settings.json рядом с data.json)."""
import json
import math
from pathlib import Path

from core.data import atomic_write

SETTINGS_FILE = Path(__file__).resolve().parent.parent / "settings.json"
MIN_FONT, BASE_FONT, MAX_FONT = 9, 13, 32
DEFAULTS = {
    "theme": "system", "sort_tree": "default", "sort_items": "default",
    "sidebar_width": 290, "recent": [], "font_scale": 1.0, "ui_scale": 1.0, "font_size": BASE_FONT,
    "confirm_delete": True, "startup": "home", "recent_limit": 8,
}


def bounded(value, lo, hi, fallback):
    if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
        return fallback
    return max(lo, min(value, hi))


def load_settings() -> dict:
    settings = {**DEFAULTS, "recent": []}
    try:
        loaded = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            settings.update({k: v for k, v in loaded.items() if k in DEFAULTS})
    except (OSError, ValueError, RecursionError):
        pass
    recent = settings["recent"]
    settings["recent"] = [x for x in recent if isinstance(x, str)][:8] if isinstance(recent, list) else []
    if settings["theme"] not in ("light", "dark", "system"):
        settings["theme"] = "system"
    settings["sidebar_width"] = int(bounded(settings["sidebar_width"], 200, 700, 290))
    settings["font_size"] = int(bounded(settings["font_size"], MIN_FONT, MAX_FONT, BASE_FONT))
    return settings


def save_settings(settings: dict) -> None:
    atomic_write(SETTINGS_FILE, json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8"))
