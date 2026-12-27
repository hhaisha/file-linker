"""Работа с data.json: папки, подпапки, элементы"""

import copy
import json
import os
import tempfile
import time
import uuid
from pathlib import Path

# Файлы данных лежат в корне проекта, а не там, откуда запустили программу
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data.json"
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
    if not isinstance(data, dict) or not isinstance(data.get("collections"), list):
        raise ValueError("Нет списка папок")
    if data.get("version", 1) not in (1, CURRENT_VERSION):
        raise CatalogError("Версия каталога не поддерживается. Данные не изменены.")
    seen = set()

    def walk(items, root=False):
        if not isinstance(items, list):
            raise ValueError("Ожидался список элементов")
        for it in items:
            if not isinstance(it, dict) or not isinstance(it.get("name"), str):
                raise ValueError("Повреждено название элемента")
            if root and it.get("type") not in (None, "subfolder"):
                raise ValueError("На верхнем уровне должны быть папки")
            if any(not isinstance(it.get(k, ""), str) for k in ("body", "target") if it.get(k) is not None):
                raise ValueError("Повреждены данные элемента")
            if not isinstance(it.get("id"), str) or not it["id"] or it["id"] in seen or str(it["id"]).startswith("item_"):
                it["id"] = new_id()
            seen.add(it["id"])
            if it.get("type") in (None, "subfolder"):
                it.setdefault("items", [])
                walk(it["items"])

    walk(data["collections"], root=True)
    data["version"] = CURRENT_VERSION
    return data


def _read(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return _normalize(json.load(f))


class CatalogError(Exception):
    """Нет достоверной версии каталога, с которой можно продолжать работу."""


def _backup(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def read_catalog(path: Path | None = None) -> tuple[dict, bool]:
    """Возвращает каталог и признак применения резервной копии."""
    path = DATA_FILE if path is None else Path(path)
    backup = _backup(path)
    if not path.exists() and not backup.exists():
        return default_data(), False
    for candidate in (path, backup):
        try:
            return _read(candidate), candidate == backup
        except (ValueError, OSError, RecursionError):
            continue
    raise CatalogError("Не удалось прочитать каталог и его резервную копию. "
                       "Данные не изменены. Проверьте файлы в папке проекта.")


def load_data(path: Path | None = None) -> dict:
    return read_catalog(path)[0]


def atomic_write(path: Path, payload: bytes) -> None:
    """Уникальное имя исключает перезапись чужого или оставшегося .tmp."""
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(payload)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def save_data(data: dict, path: Path | None = None) -> None:
    path = DATA_FILE if path is None else Path(path)
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if path.exists():
        try:
            previous = path.read_bytes()
            _normalize(json.loads(previous.decode("utf-8")))
        except (ValueError, RecursionError):
            # После восстановления не заменяем рабочую копию испорченным JSON.
            if not _backup(path).exists():
                raise CatalogError("Каталог повреждён. Запись отменена.")
            try:
                _read(_backup(path))
            except (ValueError, RecursionError) as err:
                raise CatalogError("Резервная копия повреждена. Запись отменена.") from err
        else:
            atomic_write(_backup(path), previous)
    atomic_write(path, payload)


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


def dashboard_stats(data: dict):
    """Сводка для главной: (счётчики, [(корневая папка, число элементов)], [(битая ссылка, папка)])"""
    stats = {"folders": 0, "file": 0, "url": 0, "note": 0, "local": 0, "broken": 0}
    roots, broken = [], []

    def walk(items, parent):
        n = 0
        for it in items:
            if is_folder(it):
                stats["folders"] += 1
                n += walk(it["items"], it)
            else:
                n += 1
                kind = {"file": "file", "url": "url", "note": "note", "folder": "local"}.get(it.get("type"))
                if kind:
                    stats[kind] += 1
                if is_broken(it):
                    stats["broken"] += 1
                    broken.append((it, parent))
        return n

    for c in data["collections"]:
        stats["folders"] += 1
        roots.append((c, walk(c["items"], c)))
    return stats, roots, broken


def iter_nodes(data: dict):
    """Все узлы дерева вместе с родителем: (узел, родитель | None для корневых)"""

    def walk(items, parent):
        for it in items:
            yield it, parent
            if it.get("items"):
                yield from walk(it["items"], it)

    yield from walk(data["collections"], None)


def find_by_id(data: dict, node_id):
    for n, p in iter_nodes(data):
        if n.get("id") == node_id:
            return n, p
    return None, None


class LastDeletion:
    """Хранит один удалённый узел вместе с потомками до отмены или конца сеанса."""

    def __init__(self):
        self.node = None
        self.parent_id = None
        self.index = 0

    def delete(self, data: dict, node: dict) -> bool:
        path = find_path(data, node)
        if not path:
            return False
        parent = path[-2] if len(path) > 1 else None
        siblings = data["collections"] if parent is None else parent["items"]
        index = next(i for i, item in enumerate(siblings) if item is node)
        self.node = siblings.pop(index)
        self.parent_id = parent["id"] if parent is not None else None
        self.index = index
        return True

    def restore(self, data: dict) -> bool:
        if self.node is None or find_by_id(data, self.node["id"])[0] is not None:
            return False
        if self.parent_id is None:
            siblings = data["collections"]
        else:
            parent, _ = find_by_id(data, self.parent_id)
            if parent is None or not is_folder(parent):
                return False
            siblings = parent["items"]
        siblings.insert(self.index, self.node)
        self.node = None
        return True
