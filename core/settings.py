"""Настройки программы (settings.json рядом с data.json)"""

import json
import os
from pathlib import Path

SETTINGS_FILE = Path(__file__).resolve().parent.parent / "settings.json"

DEFAULTS = {
    "theme": "system",       # system | light | dark
    "sort_tree": "default",  # сортировка дерева папок: default | name_asc | name_desc
    "sort_items": "default", # сортировка содержимого: default | name_asc | name_desc | type
    "sidebar_width": 290,    # ширина левой панели (px), меняется перетаскиванием границы
}


def load_settings() -> dict:
    settings = dict(DEFAULTS)
    try:
        with SETTINGS_FILE.open("r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            settings.update({k: v for k, v in loaded.items() if k in DEFAULTS})
    except (OSError, json.JSONDecodeError):
        pass
    return settings


def save_settings(settings: dict) -> None:
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_FILE)
