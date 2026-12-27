"""Настоящие элементы Flet с тестовой страницей и изолированным каталогом."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft
import pytest

from core import data, settings
from gui import app


def walk(control):
    yield control
    for attr in ("controls", "actions"):
        for child in getattr(control, attr, []) or []:
            yield from walk(child)
    for attr in ("content", "title"):
        child = getattr(control, attr, None)
        if isinstance(child, ft.Control):
            yield from walk(child)


def find(root, cls, **kw):
    return next(c for c in walk(root) if isinstance(c, cls)
                and all(getattr(c, k) == v for k, v in kw.items()))


def click(btn):
    btn.on_click(SimpleNamespace(control=btn))


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "DATA_FILE", tmp_path / "data.json")
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "settings.json")
    catalog = data.default_data()
    data.create_folder(catalog, None, "Тест")
    data.save_data(catalog)
    page = MagicMock(overlay=[], width=1120)
    monkeypatch.setattr(ft, "run", lambda main: main(page))
    monkeypatch.setattr(ft.Control, "update", lambda self: None)
    app.run()
    root = page.add.call_args.args[0]
    header = find(root, ft.DragTarget).content
    header.content.controls[0].on_tap(None)
    return SimpleNamespace(root=root, page=page, plus=find(root, ft.IconButton, tooltip="Добавить элемент"))


def select(dd, value):
    dd.value = value
    dd.on_select(SimpleNamespace(control=dd))


def saved():
    return data.load_data()["collections"][0]["items"]


@pytest.mark.parametrize("kind", ["note", "url"])
def test_plus_switch_and_save(ui, kind):
    click(ui.plus)
    dlg = ui.page.overlay[-1]
    dd, name, path_row, url, note = dlg.content.controls
    assert path_row.visible and not url.visible and not note.visible
    select(dd, "folder")
    assert path_row.controls[0].label == "Путь к папке"
    select(dd, "url")
    assert url.visible and not path_row.visible and not note.visible
    url.value = "example.org"
    select(dd, "note")
    assert note.visible and not path_row.visible and not url.visible
    note.value = "Раз\nДва"
    select(dd, kind)
    click(dlg.actions[-1])
    item, = saved()
    assert item["type"] == kind
    if kind == "note":
        assert item["body"] == "Раз\nДва" and "target" not in item
    else:
        assert item["target"] == "https://example.org" and "body" not in item


@pytest.mark.parametrize("kind", ["note", "url", "file", "folder"])
def test_wrong_input_never_saved(ui, kind):
    click(ui.plus)
    dlg = ui.page.overlay[-1]
    dd, name, row, url, note = dlg.content.controls
    select(dd, kind)
    click(dlg.actions[-1])
    field = {"note": note, "url": url}.get(kind, row.controls[0])
    assert dlg.open and field.error and not saved()


@pytest.mark.parametrize("kind, label", [("url", "Добавить ссылку (URL)"), ("note", "Добавить заметку")])
def test_shortcut_menu(ui, kind, label):
    area = next(c for c in walk(ui.root) if isinstance(c, ft.GestureDetector)
                and getattr(c.on_secondary_tap, "__name__", "") == "show_content_menu")
    area.on_secondary_tap(None)
    menu = ui.page.overlay[-1]
    click(next(row for row in menu.content.controls if row.title.value == label))
    dlg = ui.page.overlay[-1]
    dd, name, row, url, note = dlg.content.controls
    assert dd.value == kind and not row.visible
    if kind == "note":
        note.value = "Без пути"
    else:
        url.value = "https://example.org"
    click(dlg.actions[-1])
    assert saved()[0]["type"] == kind


def test_separate_path_selection(ui, monkeypatch):
    picked = iter([["C:/a.txt", "C:/b.txt"], "C:/docs"])
    monkeypatch.setattr(app, "_tk", lambda *a, **k: next(picked))
    click(ui.plus)
    dlg = ui.page.overlay[-1]
    dd, name, row, url, note = dlg.content.controls
    click(row.controls[1])
    assert not name.visible
    select(dd, "folder")
    assert not row.controls[0].value and name.visible
    click(row.controls[1])
    assert row.controls[0].value == "C:/docs"
    select(dd, "file")
    click(dlg.actions[-1])
    assert [it["target"] for it in saved()] == ["C:/a.txt", "C:/b.txt"]


def test_undo_from_toolbar(ui):
    header = find(ui.root, ft.DragTarget).content
    header.content.controls[0].on_secondary_tap(None)
    menu = ui.page.overlay[-1]
    click(menu.content.controls[-1])
    click(ui.page.overlay[-1].actions[-1])
    assert data.load_data()["collections"] == []
    undo = find(ui.root, ft.IconButton, icon=ft.Icons.UNDO)
    assert undo.visible
    click(undo)
    assert not undo.visible
    assert data.load_data()["collections"][0]["name"] == "Тест"


@pytest.mark.parametrize("size", [9, 32])
def test_font_live_and_persisted(ui, size):
    click(find(ui.root, ft.IconButton, tooltip="Настройки"))
    dlg = ui.page.overlay[-1]
    slider = find(dlg, ft.Slider)
    slider.value = size
    slider.on_change(SimpleNamespace(control=slider))
    click(dlg.actions[-1])
    assert settings.load_settings()["font_size"] == size
    assert find(ui.root, ft.Text, value="File Linker").size == size
    click(ui.plus)
    assert ui.page.overlay[-1].content.controls[1].text_size == round(15 * (size / 13))
