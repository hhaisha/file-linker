import json

import pytest

from core import data as d, settings
from core.inputs import web_address, note_text
from core.opener import open_item


def sample():
    data = d.default_data()
    d.create_folder(data, None, "Первая")
    root = data["collections"][0]
    d.add_item(root, "note", name="План", body="Текст")
    d.create_folder(data, root, "Вложенная")
    child = root["items"][1]
    d.add_item(child, "url", name="Сайт", target="https://example.org")
    d.add_item(root, "note", name="После", body="Другое")
    return data, root, child


def test_restore_in_place_and_keep_later_changes(tmp_path):
    data, root, folder = sample()
    real = tmp_path / "Пример.txt"
    real.write_bytes(b"untouched")
    d.add_item(folder, "file", name="Копия", target=str(real))
    folder["pinned"] = True
    expected = json.dumps(folder)
    history = d.LastDeletion()
    assert history.delete(data, folder)
    assert d.find_by_id(data, folder["id"]) == (None, None)
    root["name"] = "Изменено позже"
    d.add_item(root, "note", name="Новая", body="Запись")
    assert history.restore(data)
    assert not history.restore(data)
    assert root["name"] == "Изменено позже"
    assert root["items"][-1]["name"] == "Новая"
    assert json.dumps(root["items"][1]) == expected
    assert real.read_bytes() == b"untouched"


def test_delete_root_and_replace_undo():
    data, root, folder = sample()
    history = d.LastDeletion()
    assert not history.restore(data)
    assert history.delete(data, folder)
    assert history.delete(data, root)
    assert not history.delete(data, root)
    assert not data["collections"]
    assert history.restore(data)
    assert data["collections"][0] is root
    assert d.find_by_id(data, folder["id"]) == (None, None)


def test_move_parent_during_undo():
    data, root, folder = sample()
    history = d.LastDeletion()
    history.delete(data, folder)
    d.create_folder(data, None, "Новая папка")
    assert d.move_item(data, root, data["collections"][1])
    assert history.restore(data)
    assert d.find_path(data, folder)[-2] is root


def test_move_and_copy_without_cycles():
    data, root, folder = sample()
    assert d.copy_item(root, folder) is None
    assert not d.move_item(data, root, folder)
    clone = d.copy_item(folder, root)
    assert clone["id"] != folder["id"]
    assert clone["items"][0]["id"] != folder["items"][0]["id"]
    assert d.reorder(data, clone, "first")
    assert root["items"][0] is clone


@pytest.mark.parametrize("bad", [b'{', b'null', b'{"collections":[42]}', b'\xff', None])
def test_restore_good_backup_without_overwriting_it(tmp_path, bad):
    path = tmp_path / "custom.json"
    backup = tmp_path / "custom.json.bak"
    data, root, _ = sample()
    d.save_data(data, path)
    root["name"] = "Изменение"
    d.save_data(data, path)
    before = backup.read_bytes()
    if bad is None:
        path.unlink()
    else:
        path.write_bytes(bad)
    loaded, recovered = d.read_catalog(path)
    assert recovered and loaded["collections"][0]["name"] == "Первая"
    d.save_data(loaded, path)
    assert d.load_data(path) == loaded
    assert backup.read_bytes() == before


def test_no_silent_reset(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("invalid")
    with pytest.raises(d.CatalogError):
        d.load_data(path)
    assert path.read_text() == "invalid"


@pytest.mark.parametrize("url", ["", "http://", "https:///path", "ftp://example.org",
                                "file:///C:/test", "C:\\test.txt", "foo bar", "https://a.org:abc"])
def test_invalid_url(url):
    with pytest.raises(ValueError):
        web_address(url)


def test_open_url(monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    assert open_item({"type": "url", "target": "example.org/doc"}) == (True, "")
    assert not open_item({"type": "url", "target": "file:///test"})[0]
    assert opened == ["https://example.org/doc"]


def test_note_keeps_formatting():
    assert note_text("   один\nдва ") == "   один\nдва "
    with pytest.raises(ValueError):
        note_text(" \n ")


@pytest.mark.parametrize("value, expected", [(32, 32), (9, 9), (200, 32), (-1, 9), (None, 13)])
def test_settings_bounds(tmp_path, monkeypatch, value, expected):
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "settings.json")
    settings.save_settings(dict(font_size=value, theme="dark", recent=None))
    loaded = settings.load_settings()
    assert loaded["font_size"] == expected
    assert loaded["theme"] == "dark"
    assert loaded["recent"] == []


def test_unknown_version_is_never_replaced_by_old_backup(tmp_path):
    path = tmp_path / "data.json"
    d.save_data(d.default_data(), path)
    d.save_data(d.default_data(), path)
    payload = '{"version": 999, "collections": []}'
    path.write_text(payload)
    with pytest.raises(d.CatalogError):
        d.load_data(path)
    with pytest.raises(d.CatalogError):
        d.save_data(d.default_data(), path)
    assert path.read_text() == payload
