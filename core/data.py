"""Работа с data.json: папки, подпапки, элементы"""

import copy
import json
import os
import time
import uuid
from pathlib import Path

# Файлы данных лежат в корне проекта, а не там, откуда запустили программу
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data.json"
BACKUP_FILE = BASE_DIR / "data.json.bak"
CURRENT_VERSION = 2


# ---------------------------------------------------------------- загрузка

def default_data() -> dict:
    return {"version": CURRENT_VERSION, "collections": []}


def new_id() -> str:
    """Глобально уникальный id"""
    return uuid.uuid4().hex[:10]


def is_folder(node: dict) -> bool:
    """Корневая папка (без type) или подпапка"""
    return node.get("type") in (None, "subfolder") and "items" in node


def _normalize(data: dict) -> dict:
    """Чинит структуру и делает id глобально уникальными (миграция со старых item_001)"""
    if not isinstance(data, dict):
        return default_data()
    data.setdefault("collections", [])
    seen = set()

    def walk(items):
        for it in items:
            if it.get("id") is None or it["id"] in seen or str(it["id"]).startswith("item_"):
                it["id"] = new_id()
            seen.add(it["id"])
            if it.get("type") in (None, "subfolder"):
                it.setdefault("items", [])
                walk(it["items"])

    walk(data["collections"])
    data["version"] = CURRENT_VERSION
    return data


def _read(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return _normalize(json.load(f))


def load_data(path: Path = DATA_FILE) -> dict:
    """Загрузка данных. Если основной файл битый — берется бэкап"""
    if not path.exists():
        return default_data()
    try:
        return _read(path)
    except (json.JSONDecodeError, OSError):
        if BACKUP_FILE.exists():
            try:
                return _read(BACKUP_FILE)
            except (json.JSONDecodeError, OSError):
                pass
        return default_data()


def save_data(data: dict, path: Path = DATA_FILE) -> None:
    """Атомарная запись через временный файл + бэкап"""
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    if path.exists():
        BACKUP_FILE.write_bytes(path.read_bytes())
    os.replace(tmp, path)


# ---------------------------------------------------------------- создание

def create_folder(data: dict, parent: dict | None, name: str,
                  description: str = "") -> str:
    """parent=None — папка верхнего уровня, иначе подпапка"""
    folder = {"id": new_id(), "name": name, "description": description, "items": []}
    if parent is None:
        data["collections"].append(folder)
    else:
        folder["type"] = "subfolder"
        parent["items"].append(folder)
    return folder["id"]


def add_item(parent: dict, item_type: str, **kwargs) -> str:
    item = {"id": new_id(), "type": item_type}
    item.update(kwargs)
    parent["items"].append(item)
    return item["id"]


# ---------------------------------------------------------------- навигация

def find_path(data: dict, target: dict):
    """Список узлов от корня до target (включительно) или None"""

    def walk(items, trail):
        for it in items:
            if it is target:
                return trail + [it]
            if it.get("items"):
                res = walk(it["items"], trail + [it])
                if res:
                    return res
        return None

    return walk(data["collections"], [])


def path_names(data: dict, target: dict) -> str:
    p = find_path(data, target)
    return " / ".join(n.get("name", "?") for n in p) if p else ""


def iter_folders(data: dict):
    """Все папки (корневые и подпапки) вместе с их текстовым путём"""

    def walk(items, trail):
        for it in items:
            if is_folder(it):
                names = trail + [it["name"]]
                yield it, " / ".join(names)
                yield from walk(it["items"], names)

    yield from walk(data["collections"], [])


def is_descendant(folder: dict, node: dict) -> bool:
    """True, если node лежит внутри folder (на любой глубине)"""
    for it in folder.get("items", []):
        if it is node or (it.get("items") and is_descendant(it, node)):
            return True
    return False


def search(data: dict, query: str):
    """Поиск по названию по всем папкам: [(узел, путь до родителя)]"""
    q = query.lower().strip()
    result = []

    def walk(items, trail):
        for it in items:
            if q in str(it.get("name", "")).lower():
                result.append((it, " / ".join(trail)))
            if it.get("items"):
                walk(it["items"], trail + [it.get("name", "?")])

    walk(data["collections"], [])
    return result


# ---------------------------------------------------------------- изменение

def remove_anywhere(data: dict, target: dict) -> bool:
    """Удаление узла по ссылке на объект — в любой папке, на любой глубине"""

    def walk(items):
        for i, it in enumerate(items):
            if it is target:
                items.pop(i)
                return True
            if it.get("items") and walk(it["items"]):
                return True
        return False

    return walk(data["collections"])


def move_item(data: dict, item: dict, dest: dict) -> bool:
    """Перенос элемента в папку dest. Нельзя переносить папку в саму себя."""
    if not is_folder(dest):
        return False
    if item is dest or (item.get("items") and is_descendant(item, dest)):
        return False
    if any(it is item for it in dest["items"]):
        return True  # уже там
    if not remove_anywhere(data, item):
        return False
    if is_folder(item):
        item["type"] = "subfolder"
    dest["items"].append(item)
    return True


def _reid(node: dict) -> None:
    node["id"] = new_id()
    for ch in node.get("items", []):
        _reid(ch)


def copy_item(item: dict, dest: dict) -> dict | None:
    """Копия элемента (с новыми id) в папку dest"""
    if not is_folder(dest):
        return None
    if item is dest or (item.get("items") and is_descendant(item, dest)):
        return None
    dup = copy.deepcopy(item)
    _reid(dup)
    if is_folder(dup):
        dup["type"] = "subfolder"
    dest["items"].append(dup)
    return dup


_EXISTS_CACHE: dict = {}
_EXISTS_TTL = 3.0  # секунд


def _exists(path: str) -> bool:
    """os.path.exists с короткой памятью: при перерисовке одна и та же ссылка
    проверялась по несколько раз, а обращение к диску/сети — медленная операция."""
    now = time.monotonic()
    hit = _EXISTS_CACHE.get(path)
    if hit and now - hit[0] < _EXISTS_TTL:
        return hit[1]
    if len(_EXISTS_CACHE) > 5000:
        _EXISTS_CACHE.clear()
    res = os.path.exists(path)
    _EXISTS_CACHE[path] = (now, res)
    return res


def clear_exists_cache() -> None:
    _EXISTS_CACHE.clear()


def count_broken(data: dict) -> int:
    """Сколько ссылок в программе указывают на несуществующие файлы/папки"""

    def walk(items):
        n = 0
        for it in items:
            if is_broken(it):
                n += 1
            if it.get("items"):
                n += walk(it["items"])
        return n

    return walk(data["collections"])


def is_broken(item: dict) -> bool:
    """Ссылка на файл/папку, которых больше нет на диске"""
    if item.get("type") in ("file", "folder"):
        t = item.get("target")
        return not t or not _exists(t)
    return False


def sort_nodes(nodes: list, mode: str) -> list:
    """Сортировка только для отображения (данные не меняются).
    Режимы: default (порядок добавления), name_asc, name_desc, type.
    Папки в режимах сортировки идут первыми."""
    nodes = list(nodes)

    def name_key(n):
        return str(n.get("name", "")).lower()

    def ext(n):
        if is_folder(n):
            return ""
        return os.path.splitext(str(n.get("target") or n.get("name", "")))[1].lower()

    if mode == "name_asc":
        return sorted(nodes, key=lambda n: (not is_folder(n), name_key(n)))
    if mode == "name_desc":
        nodes.sort(key=name_key, reverse=True)
        nodes.sort(key=lambda n: not is_folder(n))  # стабильно: папки наверх
        return nodes
    if mode == "type":
        return sorted(nodes, key=lambda n: (not is_folder(n), str(n.get("type") or ""),
                                            ext(n), name_key(n)))
    return nodes


def siblings_of(data: dict, target: dict):
    """Список, в котором лежит узел (data["collections"] или items родителя), либо None"""
    if any(c is target for c in data["collections"]):
        return data["collections"]

    def walk(items):
        for it in items:
            kids = it.get("items")
            if kids is None:
                continue
            if any(k is target for k in kids):
                return kids
            res = walk(kids)
            if res is not None:
                return res
        return None

    return walk(data["collections"])


def reorder(data: dict, node: dict, where: str) -> bool:
    """Свой порядок: where = up | down | first | last. Меняет реальный порядок в данных."""
    lst = siblings_of(data, node)
    if lst is None:
        return False
    i = next(k for k, x in enumerate(lst) if x is node)
    if where == "up":
        j = max(0, i - 1)
    elif where == "down":
        j = min(len(lst) - 1, i + 1)
    elif where == "first":
        j = 0
    elif where == "last":
        j = len(lst) - 1
    else:
        return False
    if j == i:
        return False
    lst.insert(j, lst.pop(i))
    return True
