import os
from tkinter import Tk, filedialog

import flet as ft
from flet import Colors

from core.data import (
    DATA_FILE, load_data, save_data, create_folder, add_item, remove_anywhere,
    move_item, copy_item, find_path, path_names, iter_folders,
    is_descendant, is_folder, is_broken, sort_nodes, clear_exists_cache, count_broken,
    siblings_of, reorder,
)
from core.opener import open_item, reveal_in_folder
from core.settings import load_settings, save_settings

MUTED = Colors.ON_SURFACE_VARIANT
LINE = Colors.OUTLINE_VARIANT
RADIUS = 2  # почти прямые углы везде
SHAPE = ft.RoundedRectangleBorder(radius=RADIUS)
BTN = ft.ButtonStyle(shape=SHAPE)
MIN_SIDEBAR, MAX_SIDEBAR = 200, 700

SORT_TREE_OPTIONS = [
    ("default", "Свой порядок"),
    ("name_asc", "По имени А → Я"),
    ("name_desc", "По имени Я → А"),
]
SORT_ITEMS_OPTIONS = SORT_TREE_OPTIONS[:1] + SORT_TREE_OPTIONS[1:] + [("type", "По типу")]


# ---------------------------------------------------------------- маленькие обёртки

def Dlg(**kw):
    return ft.AlertDialog(shape=ft.RoundedRectangleBorder(radius=4), **kw)


def TF(**kw):
    kw.setdefault("border_radius", RADIUS)
    return ft.TextField(**kw)


def DD(**kw):
    kw.setdefault("border_radius", RADIUS)
    return ft.Dropdown(**kw)


def FBtn(text, **kw):
    kw.setdefault("style", BTN)
    return ft.FilledButton(text, **kw)


def OBtn(text, **kw):
    kw.setdefault("style", BTN)
    return ft.OutlinedButton(text, **kw)


def TBtn(text, **kw):
    kw.setdefault("style", BTN)
    return ft.TextButton(text, **kw)


def ibtn(icon, tip, on_click=None, **kw):
    """Кнопка-иконка с подсказкой при наведении"""
    return ft.IconButton(icon=icon, tooltip=tip, on_click=on_click, icon_size=20,
                         icon_color=MUTED, style=BTN, **kw)


# ---------------------------------------------------------------- тема

def make_theme(dark: bool) -> ft.Theme:
    if dark:
        cs = ft.ColorScheme(
            primary="#E6E6E3", on_primary="#161616",
            secondary="#B5B5B1", on_secondary="#161616",
            error="#E5736E", on_error="#161616",
            surface="#161616", on_surface="#E6E6E3",
            on_surface_variant="#9A9A96",
            outline="#5A5A57", outline_variant="#2C2C2B",
            surface_tint=Colors.TRANSPARENT,
            surface_container_lowest="#121212",
            surface_container_low="#1C1C1B",
            surface_container="#222221",
            surface_container_high="#2A2A29",
            surface_container_highest="#323230",
        )
    else:
        cs = ft.ColorScheme(
            primary="#2A2A28", on_primary="#FFFFFF",
            secondary="#5C5C58", on_secondary="#FFFFFF",
            error="#B3261E", on_error="#FFFFFF",
            surface="#FFFFFF", on_surface="#1F1F1D",
            on_surface_variant="#6B6B67",
            outline="#A8A8A3", outline_variant="#E4E4E0",
            surface_tint=Colors.TRANSPARENT,
            surface_container_lowest="#FFFFFF",
            surface_container_low="#F6F6F4",
            surface_container="#EFEFEC",
            surface_container_high="#E8E8E4",
            surface_container_highest="#E0E0DB",
        )
    return ft.Theme(color_scheme=cs)


THEME_MODES = {"system": ft.ThemeMode.SYSTEM, "light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}
THEME_CHOICES = [
    ("system", "Системная", ft.Icons.BRIGHTNESS_AUTO),
    ("light", "Светлая", ft.Icons.LIGHT_MODE_OUTLINED),
    ("dark", "Тёмная", ft.Icons.DARK_MODE_OUTLINED),
]


# ---------------------------------------------------------------- иконки элементов

def get_item_icon(item, size=36):
    t = item.get("type")
    I = ft.Icons

    def icon(name, color=MUTED):
        return ft.Icon(name, size=size, color=color)

    if is_folder(item):
        return icon(I.FOLDER_OUTLINED)
    if is_broken(item):
        return icon(I.LINK_OFF, Colors.ERROR)
    if t == "url":
        return icon(I.LINK)
    if t == "note":
        return icon(I.STICKY_NOTE_2_OUTLINED)
    if t == "folder":
        return icon(I.FOLDER_OPEN_OUTLINED)
    if t == "file":
        # тип определяется по реальному пути, а не по названию (его можно переименовать)
        ext = os.path.splitext(item.get("target") or item.get("name", ""))[1].lower()
        if ext == ".pdf":
            return icon(I.PICTURE_AS_PDF_OUTLINED)
        if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
            return icon(I.IMAGE_OUTLINED)
        if ext in (".doc", ".docx", ".txt", ".md"):
            return icon(I.DESCRIPTION_OUTLINED)
        if ext in (".xls", ".xlsx", ".csv"):
            return icon(I.TABLE_CHART_OUTLINED)
        if ext in (".zip", ".rar", ".7z"):
            return icon(I.ARCHIVE_OUTLINED)
        return icon(I.INSERT_DRIVE_FILE_OUTLINED)
    return icon(I.HELP_OUTLINE)


def _tk(fn, **kwargs):
    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return fn(**kwargs)
    finally:
        root.destroy()


def run():
    def main(page: ft.Page):
        page.title = "File Linker"
        page.padding = 0
        page.spacing = 0

        settings = load_settings()
        page.theme = make_theme(False)
        page.dark_theme = make_theme(True)

        def apply_theme():
            page.theme_mode = THEME_MODES.get(settings["theme"], ft.ThemeMode.SYSTEM)

        apply_theme()

        data = load_data()
        current_folder = None
        expanded = set()
        # состояние интерфейса: открыт ли поиск в каждой из панелей, какая папка показана
        ui = {"tree_search": False, "items_search": False, "shown": None, "ready": False, "sel_item": None,
              "sidebar_w": max(MIN_SIDEBAR, min(MAX_SIDEBAR, int(settings.get("sidebar_width", 290))))}

        # ------------------------------------------------------------ элементы интерфейса

        # Дерево: вертикальная прокрутка внутри горизонтальной (полоса снизу), чтобы длинные
        # названия и глубокая вложенность не обрезались, а прокручивались вправо
        folders_list = ft.Column(spacing=0, scroll=ft.ScrollMode.AUTO)
        tree_scroll = ft.Row([folders_list], scroll=ft.ScrollMode.AUTO, expand=True, spacing=0,
                             vertical_alignment=ft.CrossAxisAlignment.START)
        items_grid = ft.GridView(expand=1, max_extent=140, child_aspect_ratio=1.0,
                                 spacing=12, run_spacing=12, padding=16)
        title = ft.Text("Выберите папку слева", size=16, weight=ft.FontWeight.W_600,
                        expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)

        # Поиск и сортировка: отдельно для дерева папок и для содержимого открытой папки
        tree_search_field = TF(hint_text="Поиск по папкам", prefix_icon=ft.Icons.SEARCH, dense=True,
                               height=36, border_color=LINE, text_size=13, autofocus=True, expand=True)
        tree_search_row = ft.Container(ft.Row([tree_search_field]), visible=False,
                                       padding=ft.Padding.only(left=12, right=12, bottom=8))
        items_search_field = TF(hint_text="Поиск в этой папке", prefix_icon=ft.Icons.SEARCH, dense=True,
                                height=36, border_color=LINE, text_size=13, autofocus=True, expand=True)
        items_search_row = ft.Container(ft.Row([items_search_field]), visible=False,
                                        padding=ft.Padding.only(left=16, right=16, bottom=8))

        add_root_btn = ibtn(ft.Icons.CREATE_NEW_FOLDER_OUTLINED, "Новая папка")
        tree_search_btn = ibtn(ft.Icons.SEARCH, "Поиск по папкам")
        tree_sort_btn = ibtn(ft.Icons.SORT, "Сортировка папок")

        back_btn = ibtn(ft.Icons.ARROW_UPWARD, "На уровень выше", visible=False)
        add_sub_btn = ibtn(ft.Icons.CREATE_NEW_FOLDER_OUTLINED, "Новая подпапка")
        add_item_btn = ibtn(ft.Icons.ADD, "Добавить элемент")
        items_search_btn = ibtn(ft.Icons.SEARCH, "Поиск в этой папке")
        items_sort_btn = ibtn(ft.Icons.SORT, "Сортировка содержимого")

        # ------------------------------------------------------------ утилиты

        def show_dialog(dlg):
            # Старые закрытые диалоги чистим пачкой и только когда их накопилось много.
            # Удалять диалог из overlay сразу после закрытия нельзя: он может остаться на экране.
            closed = [c for c in page.overlay if isinstance(c, ft.AlertDialog) and not c.open]
            if len(closed) > 10:
                for c in closed[:-4]:
                    page.overlay.remove(c)
            page.overlay.append(dlg)
            dlg.open = True
            page.update()

        def close_dialog(dlg):
            dlg.open = False
            page.update()

        snack = ft.SnackBar(ft.Text(""))
        page.overlay.append(snack)  # один на всё приложение

        def refresh(*controls):
            """Обновить только указанные элементы. page.update() сравнивает ВЕСЬ интерфейс
            и на большом дереве заметно тормозит, поэтому он используется только там, где без него нельзя."""
            if not ui["ready"]:
                return  # до page.add всё и так будет отправлено целиком
            for c in controls:
                c.update()

        def toast(msg):
            snack.content = ft.Text(msg)
            snack.open = True
            refresh(snack)

        def persist_settings():
            try:
                save_settings(settings)
            except OSError:
                toast("Не удалось сохранить настройки")

        def section_label(text):
            return ft.Text(text, size=11, weight=ft.FontWeight.W_600, color=MUTED)

        def sync_toolbar():
            """Состояние кнопок: серые и неактивные, пока ни одна папка не открыта"""
            has = current_folder is not None
            for b in (add_sub_btn, add_item_btn, items_search_btn, items_sort_btn):
                b.disabled = not has
                b.icon_color = MUTED if has else Colors.OUTLINE

            tree_search_btn.icon = ft.Icons.SEARCH_OFF if ui["tree_search"] else ft.Icons.SEARCH
            tree_search_btn.tooltip = "Закрыть поиск" if ui["tree_search"] else "Поиск по папкам"
            tree_search_btn.icon_color = Colors.ON_SURFACE if ui["tree_search"] else MUTED

            on = has and ui["items_search"]
            items_search_btn.icon = ft.Icons.SEARCH_OFF if on else ft.Icons.SEARCH
            items_search_btn.tooltip = "Закрыть поиск" if on else "Поиск в этой папке"
            if on:
                items_search_btn.icon_color = Colors.ON_SURFACE

            # если выбрана сортировка — иконка чуть заметнее
            tree_sort_btn.icon_color = Colors.ON_SURFACE if settings["sort_tree"] != "default" else MUTED
            if has and settings["sort_items"] != "default":
                items_sort_btn.icon_color = Colors.ON_SURFACE

        def commit():
            nonlocal current_folder
            save_data(data)
            if current_folder is not None and find_path(data, current_folder) is None:
                current_folder = None
            render_tree()
            render_items(current_folder)

        def open_folder(folder):
            p = find_path(data, folder)
            if p:
                for n in p:
                    expanded.add(n["id"])
            render_tree()
            render_items(folder)

        # ------------------------------------------------------------ дерево папок

        def _matches(n, q):
            return q in str(n.get("name", "")).lower()

        def _has_match(n, q):
            return _matches(n, q) or any(_has_match(c, q) for c in n.get("items", []))

        # Геометрия дерева (px). Строки получают конкретную ширину: пока всё помещается,
        # стрелка стоит у правого края панели; длинные названия уходят вправо (прокрутка).
        IND = 27          # сдвиг одного уровня вложенности (22 + 4 + линия 1)
        CHEVRON_W = 40

        def view_width():
            return max(ui["sidebar_w"] - 24, 120)

        def text_w(text, size):
            """Грубая оценка ширины текста в px (с запасом)"""
            return int(len(str(text)) * size * 0.62) + 6

        def empty_placeholder():
            return ft.Container(ft.Text("Пусто", size=12, color=MUTED),
                                padding=ft.Padding.only(left=14, top=6, bottom=6))

        def build_tree_items(items, q="", parent_matched=False, depth=0):
            controls = []
            avail = view_width() - IND * depth
            for item in sort_nodes(items, settings["sort_tree"]):
                if q and not parent_matched and not _has_match(item, q):
                    continue
                if is_folder(item):
                    sub_matched = bool(q) and (parent_matched or _matches(item, q))

                    def children_fn(it=item, sm=sub_matched, d=depth + 1):
                        return build_tree_items(it["items"], q, sm, d)

                    controls.append(make_folder_tile(item, children_fn, force_open=bool(q), depth=depth))
                else:
                    width = max(avail, 14 + 18 + 12 + text_w(item.get("name", ""), 12) + 8)
                    controls.append(make_file_row(item, width))
            return controls

        file_rows = {}  # id элемента -> строка в дереве

        def select_file(iid):
            """Выделить файл в дереве (None — снять выделение)"""
            old = ui["sel_item"]
            if old == iid:
                return
            ui["sel_item"] = iid
            changed = []
            for k in (old, iid):
                row = file_rows.get(k)
                if row is not None:
                    row.bgcolor = Colors.SURFACE_CONTAINER_HIGHEST if k == iid else None
                    changed.append(row)
            refresh(*changed)

        def open_from_tree(folder):
            select_file(None)
            render_items(folder)

        def make_file_row(item, width):
            """Один клик — выделить, двойной — открыть, правый — меню действий"""
            iid = item["id"]
            target = item.get("target")
            if is_broken(item):
                tip = f"Не найдено на диске:\n{target}" if target else "Путь не указан"
            else:
                tip = target if item.get("type") in ("file", "folder", "url") else None

            def shade(hovered=False):
                if ui["sel_item"] == iid:
                    return Colors.SURFACE_CONTAINER_HIGHEST
                return Colors.SURFACE_CONTAINER_HIGH if hovered else None

            def hover(e):
                e.control.bgcolor = shade(str(e.data).lower() == "true")
                e.control.update()

            row = ft.Container(
                ft.Row([get_item_icon(item, 18),
                        ft.Text(item.get("name", ""), size=12, expand=True, max_lines=1,
                                overflow=ft.TextOverflow.ELLIPSIS)], spacing=12),
                width=width, padding=ft.Padding.only(left=14, top=7, bottom=7),
                border_radius=RADIUS, on_hover=hover, bgcolor=shade(), tooltip=tip,
            )
            file_rows[iid] = row

            def menu(e):
                select_file(iid)
                show_node_menu(item)

            return ft.GestureDetector(
                content=row,
                on_tap=lambda e: select_file(iid),
                on_double_tap=lambda e, it=item: handle_open(it),
                on_secondary_tap=menu,
            )

        headers = {}  # id папки -> заголовок в дереве (для подсветки открытой папки)

        def paint_headers(update=False):
            """Подсветить открытую папку. Обновляются только те заголовки, у которых цвет изменился."""
            cur = current_folder["id"] if current_folder is not None else None
            changed = []
            for fid, c in headers.items():
                new = Colors.SURFACE_CONTAINER_HIGH if fid == cur else None
                if c.bgcolor != new:
                    c.bgcolor = new
                    changed.append(c)
            if update:
                refresh(*changed)

        def make_folder_tile(folder, children_fn, force_open=False, depth=0):
            """Клик по названию открывает папку справа. Сворачивание — только стрелкой справа.
            Содержимое свёрнутой папки не строится, пока её не раскроют (дерево остаётся лёгким)."""
            fid = folder["id"]
            is_open = force_open or fid in expanded

            kids = ft.Column([], spacing=0)
            wrapper = ft.Container(
                padding=ft.Padding.only(left=22),
                content=ft.Container(
                    padding=ft.Padding.only(left=4),
                    border=ft.Border(left=ft.BorderSide(1, LINE)),
                    content=kids,
                ),
                visible=is_open,
            )
            built = [False]

            def ensure_built():
                if not built[0]:
                    built[0] = True
                    kids.controls = children_fn() or [empty_placeholder()]

            if is_open:
                ensure_built()

            chevron = ft.IconButton(
                icon=ft.Icons.KEYBOARD_ARROW_UP if is_open else ft.Icons.KEYBOARD_ARROW_DOWN,
                tooltip="Свернуть" if is_open else "Развернуть",
                icon_size=18, icon_color=MUTED, style=BTN)

            def toggle(e):
                now_open = not wrapper.visible
                if now_open:
                    ensure_built()
                wrapper.visible = now_open
                chevron.icon = ft.Icons.KEYBOARD_ARROW_UP if now_open else ft.Icons.KEYBOARD_ARROW_DOWN
                chevron.tooltip = "Свернуть" if now_open else "Развернуть"
                if now_open:
                    expanded.add(fid)
                else:
                    expanded.discard(fid)
                refresh(wrapper, chevron)  # только эта папка, а не вся страница

            chevron.on_click = toggle

            def hover(e):
                on = str(e.data).lower() == "true"
                selected = current_folder is not None and current_folder["id"] == fid
                e.control.bgcolor = Colors.SURFACE_CONTAINER_HIGH if (on or selected) else None
                e.control.update()

            label_w = max(view_width() - IND * depth - 12 - 2 - CHEVRON_W,
                          20 + 12 + text_w(folder["name"], 13))
            label = ft.GestureDetector(
                content=ft.Container(
                    ft.Row([ft.Icon(ft.Icons.FOLDER_OUTLINED, size=20, color=MUTED),
                            ft.Text(folder["name"], size=13, expand=True, max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS)],
                           spacing=12),
                    padding=ft.Padding.symmetric(vertical=10), width=label_w),
                on_tap=lambda e, f=folder: open_from_tree(f),
                on_secondary_tap=lambda e, f=folder: show_node_menu(f),
            )
            selected_now = current_folder is not None and current_folder["id"] == fid
            header = ft.Container(
                ft.Row([label, chevron], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.only(left=12, right=2),
                border_radius=RADIUS, on_hover=hover,
                bgcolor=Colors.SURFACE_CONTAINER_HIGH if selected_now else None,
            )
            headers[fid] = header
            return ft.Column([header, wrapper], spacing=0)

        def render_tree(light=False):
            """light=True — меняется только список (например, при вводе в поиск)"""
            q = tree_search_field.value.strip().lower() if ui["tree_search"] else ""
            folders_list.controls.clear()
            headers.clear()
            file_rows.clear()
            controls = build_tree_items(data["collections"], q)
            if not controls:
                msg = "Ничего не найдено" if q else "Папок пока нет"
                controls = [ft.Container(ft.Text(msg, size=12, color=MUTED),
                                         padding=ft.Padding.only(left=12, top=8))]
            folders_list.controls.append(
                ft.Container(ft.Column(controls, spacing=0),
                             padding=ft.Padding.only(left=6, right=6, bottom=10)))
            tree_search_row.visible = ui["tree_search"]
            paint_headers()
            sync_toolbar()
            if light:
                refresh(folders_list)
            else:
                refresh(folders_list, tree_search_row, sidebar_header)

        def toggle_tree_search(e=None):
            ui["tree_search"] = not ui["tree_search"]
            if not ui["tree_search"]:
                tree_search_field.value = ""
            render_tree()

        tree_search_field.on_change = lambda e: render_tree(light=True)

        # ------------------------------------------------------------ содержимое открытой папки

        def make_card(item):
            broken = is_broken(item)

            def hover(e):
                on = str(e.data).lower() == "true"
                e.control.bgcolor = Colors.SURFACE_CONTAINER_HIGH if on else Colors.SURFACE_CONTAINER_LOW
                e.control.update()

            body = ft.Container(
                content=ft.Column(
                    [get_item_icon(item),
                     ft.Text(item.get("name", "Без имени"), size=12, text_align=ft.TextAlign.CENTER,
                             max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)],
                    spacing=6, alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=Colors.SURFACE_CONTAINER_LOW, border_radius=RADIUS, padding=10,
                border=ft.Border.all(1, Colors.ERROR if broken else LINE),
                tooltip="Файл не найден на диске" if broken else None,
                on_hover=hover,
            )
            return ft.GestureDetector(
                content=body,
                on_double_tap=lambda e, it=item: handle_open(it),
                on_secondary_tap=lambda e, it=item: show_node_menu(it),
            )

        def empty_note(text):
            return ft.Container(ft.Text(text, color=MUTED, size=13), padding=8)

        def render_items(folder, light=False):
            """light=True — меняется только список карточек (например, при вводе в поиск)"""
            nonlocal current_folder
            # при смене папки поиск по содержимому сбрасывается
            if folder is not ui["shown"] or folder is None:
                ui["items_search"] = False
                items_search_field.value = ""
                ui["shown"] = folder
                light = False
            current_folder = folder

            items_grid.controls.clear()
            p = find_path(data, folder) if folder is not None else None
            back_btn.visible = bool(p and len(p) > 1)
            items_search_row.visible = ui["items_search"] and folder is not None

            if folder is None:
                title.value = "Выберите папку слева"
                items_grid.controls.append(empty_note("Здесь будет содержимое выбранной папки"))
            else:
                title.value = " / ".join(n["name"] for n in p)
                q = items_search_field.value.strip().lower() if ui["items_search"] else ""
                view = [it for it in folder["items"] if q in str(it.get("name", "")).lower()]
                view = sort_nodes(view, settings["sort_items"])
                if not folder["items"]:
                    items_grid.controls.append(empty_note("Папка пуста"))
                elif not view:
                    items_grid.controls.append(empty_note("Ничего не найдено"))
                for it in view:
                    items_grid.controls.append(make_card(it))
            sync_toolbar()
            paint_headers(update=True)
            if light:
                refresh(items_grid)
            else:
                refresh(content_header, items_grid)

        def toggle_items_search(e=None):
            if current_folder is None:
                return
            ui["items_search"] = not ui["items_search"]
            if not ui["items_search"]:
                items_search_field.value = ""
            render_items(current_folder)

        items_search_field.on_change = lambda e: render_items(current_folder, light=True)

        def go_up(e):
            p = find_path(data, current_folder) if current_folder is not None else None
            if p and len(p) > 1:
                render_items(p[-2])

        def handle_open(item):
            if is_folder(item):
                open_folder(item)
            elif item.get("type") == "note":
                show_dialog(Dlg(title=ft.Text(item.get("name", "Заметка")),
                                content=ft.Text(item.get("body", "Пусто"), selectable=True)))
            else:
                ok, err = open_item(item)
                if not ok:
                    toast(err)

        # ------------------------------------------------------------ сортировка

        def show_sort_dialog(key, options, after):
            def pick(value):
                settings[key] = value
                persist_settings()
                close_dialog(dlg)
                after()

            rows = []
            for value, label in options:
                selected = settings[key] == value
                rows.append(ft.ListTile(
                    leading=ft.Icon(ft.Icons.CHECK, size=18) if selected else ft.Container(width=18),
                    title=ft.Text(label, size=13), dense=True,
                    on_click=lambda e, v=value: pick(v)))
            dlg = Dlg(title=ft.Text("Сортировка", size=16),
                      content=ft.Column(rows, tight=True, width=280, spacing=0))
            show_dialog(dlg)

        # ------------------------------------------------------------ контекстное меню

        def show_node_menu(node):
            is_root = any(node is c for c in data["collections"])
            folder = is_folder(node)
            local = node.get("type") in ("file", "folder")
            I = ft.Icons

            def entry(icon, text, fn, danger=False):
                def click(e):
                    close_dialog(menu)
                    fn()
                color = Colors.ERROR if danger else None
                return ft.ListTile(leading=ft.Icon(icon, size=20, color=color or MUTED),
                                   title=ft.Text(text, size=13, color=color),
                                   dense=True, on_click=click)

            rows = [entry(I.OPEN_IN_NEW, "Открыть", lambda: handle_open(node))]
            if local:
                rows.append(entry(I.FOLDER_SHARED_OUTLINED, "Показать в проводнике", lambda: reveal(node)))
            rows.append(entry(I.EDIT_OUTLINED, "Переименовать / изменить", lambda: show_edit_dialog(node)))
            rows.append(entry(I.SWAP_VERT, "Порядок…", lambda: show_reorder_dialog(node)))
            if folder:
                rows.append(entry(I.CREATE_NEW_FOLDER_OUTLINED, "Создать подпапку здесь",
                                  lambda: show_create_folder_dialog(node)))
            if not is_root:
                rows.append(entry(I.DRIVE_FILE_MOVE_OUTLINED, "Переместить в…",
                                  lambda: show_transfer_dialog(node, copy_mode=False)))
                rows.append(entry(I.CONTENT_COPY_OUTLINED, "Копировать в…",
                                  lambda: show_transfer_dialog(node, copy_mode=True)))
            rows.append(entry(I.DELETE_OUTLINE, "Удалить", lambda: confirm_delete(node), danger=True))

            menu = Dlg(title=ft.Text(node.get("name", "Элемент"), size=16),
                       content=ft.Column(rows, tight=True, width=320, spacing=0))
            show_dialog(menu)

        def reveal(node):
            ok, err = reveal_in_folder(node.get("target"))
            if not ok:
                toast(err)

        # ------------------------------------------------------------ диалоги

        def confirm_delete(node):
            text = ("Папка и всё её содержимое будут удалены из программы."
                    if is_folder(node) and node.get("items") else "Элемент удалится из программы.")
            text += " Файлы на диске не затрагиваются."

            def yes(e):
                remove_anywhere(data, node)
                close_dialog(dlg)
                commit()

            dlg = Dlg(
                title=ft.Text("Удалить?"), content=ft.Text(text),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         ft.FilledButton("Удалить", on_click=yes,
                                         style=ft.ButtonStyle(bgcolor=Colors.ERROR, color=Colors.ON_ERROR,
                                                              shape=SHAPE))])
            show_dialog(dlg)

        def show_create_folder_dialog(parent=None):
            name_input = TF(label="Название папки", autofocus=True)

            def save(e):
                name = (name_input.value or "").strip()
                if not name:
                    name_input.error_text = "Введите название"
                    page.update()
                    return
                create_folder(data, parent, name)
                if parent is not None:
                    expanded.add(parent["id"])
                close_dialog(dlg)
                commit()

            name_input.on_submit = save
            dlg = Dlg(
                title=ft.Text("Новая подпапка" if parent else "Новая папка"),
                content=ft.Column([name_input], tight=True, width=300),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Создать", on_click=save)])
            show_dialog(dlg)

        def show_edit_dialog(node):
            t = node.get("type")
            name_input = TF(label="Название", value=node.get("name", ""))
            target_input = TF(label="Путь / ссылка", value=node.get("target", "")) \
                if t in ("file", "folder", "url") else None
            body_input = TF(label="Текст", multiline=True, min_lines=3,
                            value=node.get("body", "")) if t == "note" else None

            def save(e):
                name = (name_input.value or "").strip()
                if not name:
                    name_input.error_text = "Введите название"
                    page.update()
                    return
                node["name"] = name
                if target_input is not None:
                    node["target"] = target_input.value
                if body_input is not None:
                    node["body"] = body_input.value
                close_dialog(dlg)
                commit()

            content = [c for c in (name_input, target_input, body_input) if c is not None]
            dlg = Dlg(
                title=ft.Text("Редактировать"),
                content=ft.Column(content, tight=True, width=400),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Сохранить", on_click=save)])
            show_dialog(dlg)

        def show_reorder_dialog(node):
            """Свой порядок: кнопки двигают элемент среди соседей, окно остаётся открытым"""
            pos_text = ft.Text("", size=12, color=MUTED)
            hint = ft.Text("", size=12, color=MUTED, visible=False)
            use_manual = TBtn("Включить «Свой порядок»", visible=False)

            up_b = ibtn(ft.Icons.ARROW_UPWARD, "Выше")
            down_b = ibtn(ft.Icons.ARROW_DOWNWARD, "Ниже")
            first_b = ibtn(ft.Icons.VERTICAL_ALIGN_TOP, "В начало")
            last_b = ibtn(ft.Icons.VERTICAL_ALIGN_BOTTOM, "В конец")

            def sync():
                lst = siblings_of(data, node) or []
                i = next((k for k, x in enumerate(lst) if x is node), 0)
                pos_text.value = f"Позиция {i + 1} из {len(lst)}"
                for b, off in ((up_b, i == 0), (first_b, i == 0),
                               (down_b, i >= len(lst) - 1), (last_b, i >= len(lst) - 1)):
                    b.disabled = off
                    b.icon_color = Colors.OUTLINE if off else MUTED
                where = [name for key, name in (("sort_tree", "в дереве папок"),
                                                ("sort_items", "в содержимом папки"))
                         if settings[key] != "default"]
                hint.visible = use_manual.visible = bool(where)
                if where:
                    hint.value = "Сейчас включена сортировка " + " и ".join(where) + ", порядок не будет виден."

            def move(where):
                if reorder(data, node, where):
                    commit()
                    sync()
                    page.update()

            def enable_manual(e):
                settings["sort_tree"] = settings["sort_items"] = "default"
                persist_settings()
                commit()
                sync()
                page.update()

            up_b.on_click = lambda e: move("up")
            down_b.on_click = lambda e: move("down")
            first_b.on_click = lambda e: move("first")
            last_b.on_click = lambda e: move("last")
            use_manual.on_click = enable_manual
            sync()

            dlg = Dlg(
                title=ft.Text("Порядок", size=16),
                content=ft.Column([
                    ft.Text(node.get("name", ""), size=13, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                    pos_text,
                    ft.Row([first_b, up_b, down_b, last_b], spacing=4),
                    hint, use_manual,
                ], tight=True, width=340, spacing=8),
                actions=[TBtn("Готово", on_click=lambda e: close_dialog(dlg))])
            show_dialog(dlg)

        def show_transfer_dialog(node, copy_mode):
            options, by_id = [], {}
            for f, label in iter_folders(data):
                if is_folder(node) and (f is node or is_descendant(node, f)):
                    continue
                by_id[f["id"]] = f
                options.append(ft.dropdown.Option(f["id"], label))

            if not options:
                toast("Нет подходящих папок")
                return

            dd = DD(label="Куда", options=options, width=420)

            def go(e):
                dest = by_id.get(dd.value)
                if dest is None:
                    dd.error_text = "Выберите папку"
                    page.update()
                    return
                ok = (copy_item(node, dest) is not None) if copy_mode else move_item(data, node, dest)
                if not ok:
                    toast("Нельзя выполнить это действие")
                    return
                expanded.add(dest["id"])
                close_dialog(dlg)
                commit()
                toast(("Скопировано в: " if copy_mode else "Перемещено в: ") + path_names(data, dest))

            dlg = Dlg(
                title=ft.Text("Копировать в…" if copy_mode else "Переместить в…"),
                content=ft.Column([dd], tight=True, width=440),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Копировать" if copy_mode else "Переместить", on_click=go)])
            show_dialog(dlg)

        def show_add_item_dialog(e=None, preset=None):
            if current_folder is None:
                return

            picked = []

            type_dd = DD(
                options=[ft.dropdown.Option("file", "Файлы"),
                         ft.dropdown.Option("folder", "Папка с компьютера"),
                         ft.dropdown.Option("url", "Ссылка (URL)"),
                         ft.dropdown.Option("note", "Заметка")],
                value="file", label="Тип элемента")
            name_input = TF(label="Название (необязательно)")
            path_input = TF(label="Путь", expand=True, read_only=True)
            url_input = TF(label="Ссылка (URL)", visible=False)
            note_body = TF(label="Текст заметки", multiline=True, min_lines=3, visible=False)

            def browse(ev):
                try:
                    if type_dd.value == "folder":
                        res = _tk(filedialog.askdirectory, title="Выберите папку")
                        paths = [res] if res else []
                    else:
                        res = _tk(filedialog.askopenfilenames, title="Выберите файлы")
                        paths = list(res) if res else []
                except Exception as ex:
                    toast(f"Не удалось открыть диалог: {ex}")
                    return
                if paths:
                    picked[:] = paths
                    path_input.value = paths[0] if len(paths) == 1 else f"Выбрано файлов: {len(paths)}"
                    path_input.error_text = None
                    page.update()

            path_row = ft.Row([path_input, ibtn(ft.Icons.FOLDER_OPEN_OUTLINED, "Обзор…", browse)])

            def on_type_change(ev):
                t = type_dd.value
                path_row.visible = t in ("file", "folder")
                url_input.visible = t == "url"
                note_body.visible = t == "note"
                picked.clear()
                path_input.value = ""
                page.update()

            type_dd.on_change = on_type_change

            if preset in ("file", "folder", "url", "note"):
                type_dd.value = preset
                path_row.visible = preset in ("file", "folder")
                url_input.visible = preset == "url"
                note_body.visible = preset == "note"

            def save(ev):
                t = type_dd.value
                name = (name_input.value or "").strip() or None

                if t == "note":
                    if not note_body.value:
                        note_body.error_text = "Введите текст"
                        page.update()
                        return
                    add_item(current_folder, "note", name=name or "Заметка", body=note_body.value)
                elif t == "url":
                    target = (url_input.value or "").strip()
                    if not target.startswith(("http://", "https://")):
                        url_input.error_text = "Ссылка должна начинаться с http:// или https://"
                        page.update()
                        return
                    add_item(current_folder, "url", name=name or target, target=target)
                else:
                    if not picked:
                        path_input.error_text = "Выберите путь"
                        page.update()
                        return
                    for p in picked:
                        nm = name if (name and len(picked) == 1) else os.path.basename(p.rstrip("/\\")) or p
                        add_item(current_folder, t, name=nm, target=p)

                close_dialog(dlg)
                commit()

            dlg = Dlg(
                title=ft.Text("Добавить элемент"),
                content=ft.Column([type_dd, name_input, path_row, url_input, note_body],
                                  tight=True, width=460),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Добавить", on_click=save)])
            show_dialog(dlg)

        # ------------------------------------------------------------ настройки

        def show_settings_dialog(e=None):
            theme_row = ft.Row(spacing=8, wrap=True)

            def fill():
                theme_row.controls.clear()
                for value, label, icon in THEME_CHOICES:
                    make = FBtn if settings["theme"] == value else OBtn
                    theme_row.controls.append(
                        make(label, icon=icon, on_click=lambda ev, v=value: pick_theme(v)))

            def pick_theme(value):
                settings["theme"] = value
                apply_theme()
                persist_settings()
                fill()
                page.update()

            fill()
            content = ft.Column([
                section_label("ВНЕШНИЙ ВИД"),
                ft.Text("Тема", size=13),
                theme_row,
                ft.Divider(height=24, color=LINE),
                section_label("ДАННЫЕ"),
                ft.Text("Файл с вашими папками и ссылками:", size=12, color=MUTED),
                ft.Text(str(DATA_FILE), size=12, selectable=True),
            ], tight=True, width=440, spacing=8)

            dlg = Dlg(title=ft.Text("Настройки"), content=content,
                      actions=[TBtn("Закрыть", on_click=lambda ev: close_dialog(dlg))])
            show_dialog(dlg)

        # ------------------------------------------------------------ меню пустых областей

        def quick_add(kind):
            """Выбрать файлы/папку в системном окне и сразу добавить в открытую папку"""
            if current_folder is None:
                return
            try:
                if kind == "folder":
                    res = _tk(filedialog.askdirectory, title="Выберите папку")
                    paths = [res] if res else []
                else:
                    res = _tk(filedialog.askopenfilenames, title="Выберите файлы")
                    paths = list(res) if res else []
            except Exception as ex:
                toast(f"Не удалось открыть диалог: {ex}")
                return
            for pth in paths:
                add_item(current_folder, kind, name=os.path.basename(pth.rstrip("/\\")) or pth, target=pth)
            if paths:
                commit()

        def recheck_links():
            clear_exists_cache()
            render_tree()
            render_items(current_folder)
            n = count_broken(data)
            toast("Все ссылки в порядке" if n == 0 else f"Не найдено на диске: {n}")

        def expand_all():
            expanded.update(f["id"] for f, _ in iter_folders(data))
            render_tree()

        def collapse_all():
            expanded.clear()
            render_tree()

        def show_menu(title, entries):
            """entries: список (иконка, текст, действие)"""
            rows = []
            for icon, text, fn in entries:
                def click(e, fn=fn):
                    close_dialog(menu)
                    fn()
                rows.append(ft.ListTile(leading=ft.Icon(icon, size=20, color=MUTED),
                                        title=ft.Text(text, size=13), dense=True, on_click=click))
            menu = Dlg(title=ft.Text(title, size=16),
                       content=ft.Column(rows, tight=True, width=320, spacing=0))
            show_dialog(menu)

        def show_tree_menu(e=None):
            I = ft.Icons
            show_menu("Папки", [
                (I.CREATE_NEW_FOLDER_OUTLINED, "Новая папка", lambda: show_create_folder_dialog(None)),
                (I.UNFOLD_MORE, "Развернуть все", expand_all),
                (I.UNFOLD_LESS, "Свернуть все", collapse_all),
                (I.SORT, "Сортировка…",
                 lambda: show_sort_dialog("sort_tree", SORT_TREE_OPTIONS, render_tree)),
                (I.REFRESH, "Перепроверить ссылки", recheck_links),
            ])

        def show_content_menu(e=None):
            if current_folder is None:
                show_tree_menu()
                return
            I = ft.Icons
            show_menu(current_folder.get("name", "Папка"), [
                (I.INSERT_DRIVE_FILE_OUTLINED, "Добавить файлы…", lambda: quick_add("file")),
                (I.FOLDER_OPEN_OUTLINED, "Добавить папку с компьютера…", lambda: quick_add("folder")),
                (I.LINK, "Добавить ссылку (URL)", lambda: show_add_item_dialog(preset="url")),
                (I.STICKY_NOTE_2_OUTLINED, "Добавить заметку", lambda: show_add_item_dialog(preset="note")),
                (I.CREATE_NEW_FOLDER_OUTLINED, "Новая подпапка",
                 lambda: show_create_folder_dialog(current_folder)),
                (I.SORT, "Сортировка…",
                 lambda: show_sort_dialog("sort_items", SORT_ITEMS_OPTIONS,
                                          lambda: render_items(current_folder))),
                (I.REFRESH, "Перепроверить ссылки", recheck_links),
            ])

        # ------------------------------------------------------------ подключение обработчиков

        add_root_btn.on_click = lambda e: show_create_folder_dialog(None)
        tree_search_btn.on_click = toggle_tree_search
        tree_sort_btn.on_click = lambda e: show_sort_dialog("sort_tree", SORT_TREE_OPTIONS, render_tree)

        back_btn.on_click = go_up
        add_sub_btn.on_click = lambda e: show_create_folder_dialog(current_folder)
        add_item_btn.on_click = show_add_item_dialog
        items_search_btn.on_click = toggle_items_search
        items_sort_btn.on_click = lambda e: show_sort_dialog(
            "sort_items", SORT_ITEMS_OPTIONS, lambda: render_items(current_folder))

        # ------------------------------------------------------------ сборка

        top_bar = ft.Container(
            content=ft.Row([ibtn(ft.Icons.SETTINGS_OUTLINED, "Настройки", show_settings_dialog)]),
            padding=ft.Padding.symmetric(horizontal=8, vertical=0),
            bgcolor=Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border(bottom=ft.BorderSide(1, LINE)),
        )

        sidebar_header = ft.Container(
            ft.Row([ft.Container(section_label("ПАПКИ"), expand=True, padding=ft.Padding.only(left=8)),
                    add_root_btn, tree_search_btn, tree_sort_btn],
                   spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding.only(left=8, right=8, top=6, bottom=2))

        content_header = ft.Container(
            ft.Column([
                ft.Row([back_btn, title, add_sub_btn, add_item_btn, items_search_btn, items_sort_btn],
                       spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                items_search_row,
            ], spacing=0),
            padding=ft.Padding.only(left=16, right=8, top=6, bottom=2),
            border=ft.Border(bottom=ft.BorderSide(1, LINE)),
        )

        sidebar = ft.Container(
            content=ft.Column([
                sidebar_header,
                tree_search_row,
                # правый клик по пустому месту списка папок
                ft.GestureDetector(
                    content=ft.Container(content=tree_scroll, bgcolor=Colors.SURFACE_CONTAINER_LOW),
                    on_secondary_tap=show_tree_menu, expand=True),
            ], spacing=0, expand=True),
            width=ui["sidebar_w"], bgcolor=Colors.SURFACE_CONTAINER_LOW,
        )

        # Граница между панелями: тяните влево-вправо, чтобы менять размер
        def divider_hover(e):
            on = str(e.data).lower() == "true"
            divider_box.bgcolor = Colors.SURFACE_CONTAINER_HIGHEST if on else None
            divider_box.update()

        def drag_delta_x(e):
            dx = getattr(e, "delta_x", None)
            if dx is None:
                dx = e.local_delta.x
            return dx

        def divider_drag(e):
            maximum = min(MAX_SIDEBAR, max(MIN_SIDEBAR, int((page.width or 1000) - 320)))
            ui["sidebar_w"] = max(MIN_SIDEBAR, min(maximum, ui["sidebar_w"] + drag_delta_x(e)))
            sidebar.width = ui["sidebar_w"]
            sidebar.update()

        def divider_drop(e):
            settings["sidebar_width"] = int(ui["sidebar_w"])
            persist_settings()
            render_tree()  # пересчитать ширину строк под новый размер

        divider_box = ft.Container(
            width=7, on_hover=divider_hover,
            content=ft.Row([ft.Container(width=1, bgcolor=LINE)],
                           alignment=ft.MainAxisAlignment.CENTER, spacing=0),
        )
        divider = ft.GestureDetector(
            content=divider_box,
            mouse_cursor=ft.MouseCursor.RESIZE_COLUMN,
            on_horizontal_drag_update=divider_drag,
            on_horizontal_drag_end=divider_drop,
        )

        content_panel = ft.Container(
            content=ft.Column([
                content_header,
                # правый клик по пустому месту содержимого папки
                ft.GestureDetector(
                    content=ft.Container(content=items_grid, bgcolor=Colors.SURFACE),
                    on_secondary_tap=show_content_menu, expand=True),
            ], spacing=0, expand=True),
            expand=True, bgcolor=Colors.SURFACE,
        )

        render_tree()
        render_items(None)

        page.add(
            ft.Column([
                top_bar,
                ft.Row([sidebar, divider, content_panel], expand=True, spacing=0),
            ], spacing=0, expand=True)
        )
        ui["ready"] = True

    ft.run(main)
