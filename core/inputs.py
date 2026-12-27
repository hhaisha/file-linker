"""Проверки, общие для создания, редактирования и открытия элементов."""
import re
from urllib.parse import urlsplit


def web_address(raw: str) -> str:
    """Пропущенный протокол заменяем на HTTPS. Локальные пути здесь недопустимы."""
    url = (raw or "").strip()
    if not url:
        raise ValueError("Введите адрес сайта")
    if "\\" in url or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("Проверьте адрес. В нём не должно быть пробелов и обратных косых черт")
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        port = parts.port
    except ValueError:
        raise ValueError("Проверьте имя сайта и номер порта") from None
    if parts.scheme not in ("http", "https"):
        raise ValueError("Поддерживаются только http:// и https://")
    if (not host or parts.username is not None or parts.netloc.endswith(":")
            or port == 0 or ("." not in host and ":" not in host and host.lower() != "localhost")
            or (":" not in host and any(not re.fullmatch(r"[\w-]+", label)
                                         for label in host.rstrip(".").split(".")))):
        raise ValueError("Введите адрес сайта, например example.com")
    return url


def note_text(raw: str) -> str:
    if not (raw or "").strip():
        raise ValueError("Введите текст заметки")
    return raw
