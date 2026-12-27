import os
import platform
import subprocess
import webbrowser

from core.inputs import web_address


def open_item(item: dict) -> tuple[bool, str]:
    """Открывает элемент. Возвращает (успех, сообщение об ошибке)."""
    t = item.get("type")
    target = item.get("target")

    if not target:
        return False, "Не указан путь"

    if t == "url":
        try:
            if not webbrowser.open(web_address(target)):
                return False, "Не удалось запустить браузер"
            return True, ""
        except Exception as ex:
            return False, str(ex)

    if t in ("file", "folder", "app"):
        return _open_local(target)

    return False, "Этот тип нельзя открыть"


def _open_local(path: str) -> tuple[bool, str]:
    if not os.path.exists(path):
        return False, f"Не найдено на диске: {path}"
    try:
        system = platform.system()
        if system == "Windows":
            os.startfile(path)
        elif system == "Darwin":
            subprocess.run(["open", path], check=False)
        else:
            subprocess.run(["xdg-open", path], check=False)
        return True, ""
    except Exception as ex:
        return False, str(ex)


def reveal_in_folder(path: str) -> tuple[bool, str]:
    """Показывает файл в проводнике (с выделением, где это возможно)"""
    if not path or not os.path.exists(path):
        return False, f"Не найдено на диске: {path}"
    try:
        system = platform.system()
        if system == "Windows":
            subprocess.run(["explorer", "/select,", os.path.normpath(path)], check=False)
        elif system == "Darwin":
            subprocess.run(["open", "-R", path], check=False)
        else:
            folder = path if os.path.isdir(path) else os.path.dirname(path)
            subprocess.run(["xdg-open", folder], check=False)
        return True, ""
    except Exception as ex:
        return False, str(ex)
