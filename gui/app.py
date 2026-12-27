import os
from tkinter import Tk, filedialog

import flet as ft
from flet import Colors

from core.data import (
    DATA_FILE, CatalogError, read_catalog, save_data, create_folder, add_item, LastDeletion,
    move_item, copy_item, find_path, path_names, iter_folders,
    is_descendant, is_folder, is_broken, sort_nodes, clear_exists_cache, count_broken,
    siblings_of, reorder, dashboard_stats, iter_nodes, find_by_id,
)
from core.opener import open_item, reveal_in_folder
from core.settings import BASE_FONT, MAX_FONT, MIN_FONT, load_settings, save_settings
from core.inputs import note_text, web_address
from gui.appearance import Appearance

MUTED = Colors.ON_SURFACE_VARIANT
LINE = Colors.OUTLINE_VARIANT
RADIUS = 2  # почти прямые углы везде
SHAPE = ft.RoundedRectangleBorder(radius=RADIUS)
BTN = ft.ButtonStyle(shape=SHAPE)
MIN_SIDEBAR, MAX_SIDEBAR = 200, 700
# Цвет типа элемента: файлы остаются нейтральными, ссылки/заметки/папки с компьютера различимы
TYPE_COLOR = {"url": "#5B8DB8", "note": "#C49A3C", "folder": "#6BA386"}
TYPE_LABEL = {"file": "файл", "url": "ссылка", "note": "заметка", "folder": "папка"}
# Цвет действия: создание/добавление — акцент, удаление — красный, остальное — нейтральное
ACCENT = Colors.PRIMARY


def name_text(node, size, color=None, **kw):
    """Название узла; закреплённые отмечены звёздочкой"""
    name = node.get("name", "") or "Без имени"
    if node.get("pinned"):
        return ft.Text(spans=[ft.TextSpan("★ ", ft.TextStyle(color=ACCENT)), ft.TextSpan(name)],
                       size=size, color=color, **kw)
    return ft.Text(name, size=size, color=color, **kw)


def plural(n, forms):
    """plural(3, ("элемент", "элемента", "элементов")) -> "элемента" """
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return forms[0]
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return forms[1]
    return forms[2]

SORT_TREE_OPTIONS = [
    ("default", "Свой порядок"),
    ("name_asc", "По имени А → Я"),
    ("name_desc", "По имени Я → А"),
]
SORT_ITEMS_OPTIONS = SORT_TREE_OPTIONS[:1] + SORT_TREE_OPTIONS[1:] + [("type", "По типу")]


# ---------------------------------------------------------------- маленькие обёртки

def Dlg(**kw):
    return ft.AlertDialog(scrollable=True, shape=ft.RoundedRectangleBorder(radius=4), **kw)


def ibtn(icon, tip, on_click=None, **kw):
    """Кнопка-иконка с подсказкой при наведении"""
    return ft.IconButton(icon=icon, tooltip=tip, on_click=on_click, icon_size=20,
                         icon_color=MUTED, style=BTN, **kw)


# ---------------------------------------------------------------- тема

def make_theme(dark: bool) -> ft.Theme:
    if dark:
        cs = ft.ColorScheme(
            primary="#98A2F3", on_primary="#12142B",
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
            primary="#5260C8", on_primary="#FFFFFF",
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
        return icon(I.LINK, TYPE_COLOR["url"])
    if t == "note":
        return icon(I.STICKY_NOTE_2_OUTLINED, TYPE_COLOR["note"])
    if t == "folder":
        return icon(I.FOLDER_OPEN_OUTLINED, TYPE_COLOR["folder"])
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

        look = Appearance(settings["font_size"] / BASE_FONT)
        px, txt = look.px, look.text
        TF, DD = look.field, look.dropdown
        FBtn, OBtn, TBtn = look.filled, look.outlined, look.plain
        page.window.min_width, page.window.min_height = 660, 460
        try:
            data, recovered = read_catalog()
        except CatalogError as ex:
            page.add(txt(str(ex), color=Colors.ERROR), txt(str(DATA_FILE), selectable=True))
            return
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
        items_grid = ft.GridView(expand=1, child_aspect_ratio=1.0,
                                 spacing=12, run_spacing=12, padding=16)
        # Главная (дашборд): показывается, пока ни одна папка не открыта
        dash_col = ft.Column(scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                             spacing=0)
        dashboard = ft.Container(content=dash_col, padding=ft.Padding.all(20), expand=True)
        title = txt("Выберите папку слева", size=16, weight=ft.FontWeight.W_600,
                        expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)

        # Поиск и сортировка: отдельно для дерева папок и для содержимого открытой папки
        tree_search_field = TF(hint_text="Поиск по папкам", prefix_icon=ft.Icons.SEARCH, dense=True,
                               border_color=LINE, text_size=13, autofocus=True, expand=True)
        tree_search_row = ft.Container(ft.Row([tree_search_field]), visible=False,
                                       padding=ft.Padding.only(left=12, right=12, bottom=8))
        items_search_field = TF(hint_text="Поиск в этой папке", prefix_icon=ft.Icons.SEARCH, dense=True,
                                border_color=LINE, text_size=13, autofocus=True, expand=True)
        items_search_row = ft.Container(ft.Row([items_search_field]), visible=False,
                                        padding=ft.Padding.only(left=16, right=16, bottom=8))

        add_root_btn = ibtn(ft.Icons.CREATE_NEW_FOLDER_OUTLINED, "Новая папка")
        add_root_btn.icon_color = ACCENT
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

        snack = ft.SnackBar(txt(""))
        page.overlay.append(snack)  # один на всё приложение

        def refresh(*controls):
            """Обновить только указанные элементы. page.update() сравнивает ВЕСЬ интерфейс
            и на большом дереве заметно тормозит, поэтому он используется только там, где без него нельзя."""
            if not ui["ready"]:
                return  # до page.add всё и так будет отправлено целиком
            for c in controls:
                c.update()

        def toast(msg):
            if snack.open:
                snack.open = False
                refresh(snack)
            snack.content = txt(msg, size=13)
            snack.open = True
            refresh(snack)

        def persist_settings():
            try:
                save_settings(settings)
            except OSError:
                toast("Не удалось сохранить настройки")

        def section_label(text):
            return txt(text, size=11, weight=ft.FontWeight.W_600, color=MUTED)

        def sync_toolbar():
            """Состояние кнопок: серые и неактивные, пока ни одна папка не открыта"""
            has = current_folder is not None
            for b in (add_sub_btn, add_item_btn, items_search_btn, items_sort_btn):
                b.disabled = not has
                b.icon_color = MUTED if has else Colors.OUTLINE
            if has:
                add_sub_btn.icon_color = ACCENT
                add_item_btn.icon_color = ACCENT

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
            try:
                save_data(data)
                save_warning.visible = False
            except (OSError, CatalogError):
                save_warning.visible = True
            refresh(save_warning)
            if current_folder is not None and find_path(data, current_folder) is None:
                current_folder = None
            render_tree()
            render_items(current_folder)

        save_warning = ft.Container(ft.Row([
            txt("Изменения не записаны. Проверьте права и свободное место.",
                expand=True, color=Colors.ERROR),
            TBtn("Повторить", on_click=lambda e: commit()),
        ]), visible=False, padding=6)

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
            return max(sidebar.width - 24, 120)

        def text_w(text, size):
            """Грубая оценка ширины текста в px (с запасом)"""
            return int(len(str(text)) * px(size) * 0.62) + 6

        def empty_placeholder():
            return ft.Container(txt("Пусто", size=12, color=MUTED),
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
        file_row_styles = {}
        card_styles = {}

        def select_file(iid):
            """Выделить элемент (None — снять выделение)."""
            old = ui["sel_item"]

            if old == iid:
                return

            ui["sel_item"] = iid

            changed = []

            for k in (old, iid):
                for styles in (file_row_styles, card_styles):
                    update_style = styles.get(k)
                    if update_style is not None:
                        control = update_style()
                        if control is not None:
                            changed.append(control)

            if ui["ready"] and changed:
                page.update(*changed)

        def open_from_tree(folder):
            select_file(None)
            render_items(folder)

        def accept_drop(e, dest):
            """Перенести элемент, который отпустили на папку dest."""
            item_id = e.src.data if e.src else None

            item, _ = find_by_id(data, item_id)

            if item is None:
                toast("Не удалось найти элемент")
                return

            if not move_item(data, item, dest):
                toast("Не удалось переместить элемент")
                return

            expanded.add(dest["id"])
            commit()

            toast("Перемещено в: " + path_names(data, dest))

        def drag_will_accept(e, header):
            """Подсветить папку, когда над ней находится перетаскиваемый элемент."""
            if e.accept:
                header.border = ft.Border.all(2, ACCENT)
                header.bgcolor = Colors.SURFACE_CONTAINER_HIGHEST
                header.update()

        def drag_leave(e, header, folder):
            """Убрать подсветку после ухода курсора."""
            header.border = None
            selected = current_folder is not None and current_folder["id"] == folder["id"]
            header.bgcolor = Colors.SURFACE_CONTAINER_HIGH if selected else None
            header.update()

        def make_file_row(item, width):
            """Строка файла в дереве."""
            iid = item["id"]
            target = item.get("target")

            if is_broken(item):
                tip = f"Не найдено на диске:\n{target}" if target else "Путь не указан"
            else:
                tip = target if item.get("type") in ("file", "folder", "url") else None

            hovered = False

            def update_style():
                selected = ui["sel_item"] == iid

                row.bgcolor = (
                    Colors.SURFACE_CONTAINER_HIGH if selected
                    else Colors.SURFACE_CONTAINER if hovered
                    else None
                )

                row.border = ft.Border.all(1, ACCENT) if selected else None
                return row

            def hover(e):
                nonlocal hovered
                hovered = str(e.data).lower() == "true"
                update_style()
                row.update()

            row = ft.Container(
                content=ft.Row(
                    [
                        get_item_icon(item, 18),
                        name_text(
                            item, px(12), expand=True,
                            max_lines=1,
                            overflow=ft.TextOverflow.ELLIPSIS
                        )
                    ],
                    spacing=12
                ),
                width=width,
                padding=ft.Padding.only(left=14, top=7, bottom=7),
                border_radius=RADIUS,
                tooltip=tip,
                on_hover=hover,
            )

            file_rows[iid] = row
            file_row_styles[iid] = update_style
            update_style()

            def tap(e):
                select_file(iid)

            def menu(e):
                select_file(iid)
                show_node_menu(item)

            return ft.Draggable(
                group="file_linker",
                data=iid,
                content=ft.GestureDetector(
                    content=row,
                    on_tap=tap,
                    on_double_tap=lambda e, it=item: handle_open(it),
                    on_secondary_tap=menu,
                ),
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
                            name_text(folder, px(13), expand=True, max_lines=1,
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

            drop_target = ft.DragTarget(
                group="file_linker",
                content=header,
                on_accept=lambda e, f=folder: accept_drop(e, f),
                on_will_accept=lambda e, h=header: drag_will_accept(e, h),
                on_leave=lambda e, h=header, f=folder: drag_leave(e, h, f),
            )

            return ft.Column([drop_target, wrapper], spacing=0)

        def render_tree(light=False):
            """light=True — меняется только список (например, при вводе в поиск)"""
            q = tree_search_field.value.strip().lower() if ui["tree_search"] else ""
            folders_list.controls.clear()
            headers.clear()
            file_rows.clear()
            file_row_styles.clear()
            controls = build_tree_items(data["collections"], q)
            if not controls:
                msg = "Ничего не найдено" if q else "Папок пока нет"
                controls = [ft.Container(txt(msg, size=12, color=MUTED),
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
            """Карточка элемента с наведением и выделением."""
            iid = item["id"]
            broken = is_broken(item)

            hovered = False

            def update_style():
                selected = ui["sel_item"] == iid

                body.bgcolor = (
                    Colors.SURFACE_CONTAINER_HIGH if selected
                    else Colors.SURFACE_CONTAINER if hovered
                    else Colors.SURFACE_CONTAINER_LOW
                )

                body.border = ft.Border.all(
                    1,
                    Colors.ERROR if broken
                    else ACCENT if selected
                    else LINE
                )

                return body

            def hover(e):
                nonlocal hovered
                hovered = str(e.data).lower() == "true"
                update_style()
                body.update()

            body = ft.Container(
                content=ft.Column(
                    [
                        get_item_icon(item, px(36)),
                        name_text(
                            item, px(12),
                            text_align=ft.TextAlign.CENTER,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS
                        )
                    ],
                    spacing=6,
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER
                ),
                bgcolor=Colors.SURFACE_CONTAINER_LOW,
                border_radius=RADIUS,
                padding=10,
                border=ft.Border.all(1, Colors.ERROR if broken else LINE),
                tooltip=("Не найдено на диске: " + (item.get("target") or "")) if broken
                        else item.get("name"),
                on_hover=hover,
            )

            card_styles[iid] = update_style
            update_style()

            return ft.Draggable(
                group="file_linker",
                data=iid,
                content=ft.GestureDetector(
                    content=body,
                    on_tap=lambda e: select_file(iid),
                    on_double_tap=lambda e, it=item: handle_open(it),
                    on_secondary_tap=lambda e, it=item: (
                        select_file(iid),
                        show_node_menu(it)
                    ),
                ),
            )

        def dash_row(icon_ctrl, name, sub, trailing, on_tap, bar=None):
            def hover(e):
                on = str(e.data).lower() == "true"
                e.control.bgcolor = Colors.SURFACE_CONTAINER_HIGH if on else None
                e.control.update()

            texts = [txt(name, size=13, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)]
            if sub:
                texts.append(txt(sub, size=11, color=MUTED, max_lines=1,
                                     overflow=ft.TextOverflow.ELLIPSIS))
            if bar is not None:
                texts.append(bar)
            body = ft.Container(
                ft.Row([icon_ctrl, ft.Column(texts, spacing=3, expand=True),
                        txt(trailing, size=12, color=MUTED, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS, width=min(180, max(65, ((page.width or 1100) - sidebar.width - 100) * .32)), text_align=ft.TextAlign.RIGHT)],
                       spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=12, vertical=10),
                border_radius=RADIUS, on_hover=hover)
            return ft.GestureDetector(content=body, on_tap=on_tap, mouse_cursor=ft.MouseCursor.CLICK)

        def stat_card(icon, color, value, label, alert=False):
            return ft.Container(
                ft.Column([ft.Icon(icon, size=20, color=Colors.ERROR if alert else color),
                           txt(str(value), size=26, weight=ft.FontWeight.W_600),
                           txt(label, size=12, color=MUTED)], spacing=4),
                width=min(240, max(130, px(150))), padding=14, bgcolor=Colors.SURFACE_CONTAINER_LOW, border_radius=RADIUS,
                border=ft.Border.all(1, Colors.ERROR if alert else LINE))

        def node_row(node, parent):
            """Строка для закреплённых/недавних: папка открывается, элемент открывается как обычно"""
            kind = "папка" if is_folder(node) else TYPE_LABEL.get(node.get("type"), "")
            sub = path_names(data, parent) if parent is not None else None
            if is_folder(node):
                on_tap = lambda e, n=node: open_folder(n)
            else:
                on_tap = lambda e, n=node: handle_open(n)
            return dash_row(get_item_icon(node, 20), node.get("name", ""), sub, kind, on_tap)

        def build_dashboard():
            stats, roots, broken = dashboard_stats(data)
            I = ft.Icons
            total = stats["file"] + stats["url"] + stats["note"] + stats["local"]
            head = lambda text: ft.Container(section_label(text), padding=ft.Padding.only(top=24, bottom=8))

            hero = ft.Row([
                ft.Container(ft.Icon(I.FOLDER_COPY_OUTLINED, size=28, color=Colors.ON_PRIMARY),
                             bgcolor=Colors.PRIMARY, padding=12, border_radius=RADIUS),
                ft.Column([
                    txt("File Linker", size=22, weight=ft.FontWeight.W_600, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                    txt(f"{total} {plural(total, ('элемент', 'элемента', 'элементов'))} в "
                            f"{stats['folders']} {plural(stats['folders'], ('папке', 'папках', 'папках'))}", size=12, color=MUTED),
                ], spacing=2, expand=True),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)

            cards = [
                stat_card(I.FOLDER_OUTLINED, MUTED, stats["folders"], "Папки"),
                stat_card(I.INSERT_DRIVE_FILE_OUTLINED, MUTED, stats["file"], "Файлы"),
                stat_card(I.LINK, TYPE_COLOR["url"], stats["url"], "Ссылки"),
                stat_card(I.STICKY_NOTE_2_OUTLINED, TYPE_COLOR["note"], stats["note"], "Заметки"),
                stat_card(I.FOLDER_OPEN_OUTLINED, TYPE_COLOR["folder"], stats["local"], "Папки с компьютера"),
            ]
            if stats["broken"]:
                cards.append(stat_card(I.LINK_OFF, MUTED, stats["broken"], "Не найдено на диске", alert=True))

            ctrls = [hero, head("ОБЗОР"), ft.Row(cards, wrap=True, spacing=12, run_spacing=12)]

            # --- диаграмма: из чего состоит коллекция
            parts = [("Файлы", stats["file"], Colors.OUTLINE),
                     ("Ссылки", stats["url"], TYPE_COLOR["url"]),
                     ("Заметки", stats["note"], TYPE_COLOR["note"]),
                     ("Папки с компьютера", stats["local"], TYPE_COLOR["folder"])]
            parts = [x for x in parts if x[1] > 0]
            if total:
                ctrls.append(head("РАСПРЕДЕЛЕНИЕ"))
                ctrls.append(ft.Row([ft.Container(expand=n, bgcolor=c, height=12, border_radius=RADIUS)
                                     for _, n, c in parts], spacing=2))
                legend = ft.Row(
                    [txt(spans=[
                        ft.TextSpan("• ", ft.TextStyle(color=c, weight=ft.FontWeight.BOLD)),
                        ft.TextSpan(f"{label} · {n} ({round(n * 100 / total)}%)")
                    ], size=12, color=MUTED) for label, n, c in parts],
                    wrap=True, spacing=18, run_spacing=6)
                ctrls.append(ft.Container(legend, padding=ft.Padding.only(top=10)))

            # --- закреплённые и недавние
            pinned = [(n, p) for n, p in iter_nodes(data) if n.get("pinned")]
            if pinned:
                ctrls.append(head("ЗАКРЕПЛЁННЫЕ"))
                ctrls.extend(node_row(n, p) for n, p in pinned[:8])

            recent = []
            for rid in settings.get("recent", []):
                n, p = find_by_id(data, rid)
                if n is not None:
                    recent.append((n, p))
            if recent:
                ctrls.append(head("НЕДАВНИЕ"))
                ctrls.extend(node_row(n, p) for n, p in recent[:6])

            # --- папки с «диаграммой» наполнения
            ctrls.append(head("ПАПКИ"))
            if not roots:
                ctrls.append(txt("Пока пусто. Создайте первую папку значком слева или правым кликом "
                                     "по списку папок.", size=13, color=MUTED))
            max_n = max([n for _, n in roots] or [1]) or 1
            for root, n in roots:
                bar = None
                if n:
                    cells = [ft.Container(expand=n, bgcolor=Colors.PRIMARY, border_radius=2)]
                    if max_n > n:
                        cells.append(ft.Container(expand=max_n - n))
                    bar = ft.Container(ft.Row(cells, spacing=0), height=4, border_radius=2,
                                       bgcolor=Colors.SURFACE_CONTAINER_HIGHEST)
                ctrls.append(dash_row(
                    ft.Icon(I.FOLDER_OUTLINED, size=20, color=MUTED), root.get("name", ""),
                    None, f"{n} {plural(n, ('элемент', 'элемента', 'элементов'))}",
                    lambda e, r=root: open_folder(r), bar=bar))

            if broken:
                ctrls.append(head("ТРЕБУЮТ ВНИМАНИЯ"))
                for it, parent in broken[:10]:
                    ctrls.append(dash_row(
                        ft.Icon(I.LINK_OFF, size=20, color=Colors.ERROR), it.get("name", ""),
                        it.get("target") or "Путь не указан", path_names(data, parent),
                        lambda e, pr=parent: open_folder(pr)))
                if len(broken) > 10:
                    ctrls.append(ft.Container(txt(f"…и ещё {len(broken) - 10}", size=12, color=MUTED),
                                              padding=ft.Padding.only(left=12, top=6)))
            dash_col.controls = ctrls

        def empty_note(text):
            return ft.Container(txt(text, color=MUTED, size=13), padding=8)

        def render_items(folder, light=False):
            """light=True — меняется только список карточек (например, при вводе в поиск)"""
            nonlocal current_folder
            # при смене папки поиск по содержимому сбрасывается
            if folder is not ui["shown"] or folder is None:
                ui["items_search"] = False
                items_search_field.value = ""
                if folder is not None:
                    touch_recent(folder)
                ui["shown"] = folder
                light = False
            current_folder = folder

            items_grid.controls.clear()
            card_styles.clear()
            p = find_path(data, folder) if folder is not None else None
            back_btn.visible = bool(p and len(p) > 1)
            items_search_row.visible = ui["items_search"] and folder is not None

            dashboard.visible = folder is None
            items_grid.visible = folder is not None
            if folder is None:
                title.value = "Главная"
                build_dashboard()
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
                refresh(content_header, items_grid, dashboard)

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

        def toggle_pin(node):
            if node.get("pinned"):
                node.pop("pinned", None)
            else:
                node["pinned"] = True
            commit()

        def touch_recent(node):
            """Запомнить открытую папку/элемент для блока «Недавние» на главной"""
            rid = node.get("id")
            if not rid:
                return
            settings["recent"] = ([rid] + [x for x in settings.get("recent", []) if x != rid])[:8]
            persist_settings()

        def handle_open(item):
            if not is_folder(item):
                touch_recent(item)
            if is_folder(item):
                open_folder(item)
            elif item.get("type") == "note":
                show_dialog(Dlg(title=txt(item.get("name", "Заметка")),
                                content=txt(item.get("body", "Пусто"), selectable=True)))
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
                    title=txt(label, size=13), dense=True,
                    on_click=lambda e, v=value: pick(v)))
            dlg = Dlg(title=txt("Сортировка", size=16),
                      content=ft.Column(rows, tight=True, width=max(280, px(220)), spacing=0))
            show_dialog(dlg)

        # ------------------------------------------------------------ контекстное меню

        def show_node_menu(node):
            is_root = any(node is c for c in data["collections"])
            folder = is_folder(node)
            local = node.get("type") in ("file", "folder")
            I = ft.Icons

            def entry(icon, text, fn, danger=False, accent=False):
                def click(e):
                    close_dialog(menu)
                    fn()
                icon_color = Colors.ERROR if danger else (ACCENT if accent else MUTED)
                return ft.ListTile(leading=ft.Icon(icon, size=20, color=icon_color),
                                   title=txt(text, size=13, color=Colors.ERROR if danger else None),
                                   dense=True, on_click=click)

            rows = [entry(I.OPEN_IN_NEW, "Открыть", lambda: handle_open(node))]
            if local:
                rows.append(entry(I.FOLDER_SHARED_OUTLINED, "Показать в проводнике", lambda: reveal(node)))
            rows.append(entry(I.EDIT_OUTLINED, "Переименовать / изменить", lambda: show_edit_dialog(node)))
            rows.append(entry(I.SWAP_VERT, "Порядок…", lambda: show_reorder_dialog(node)))
            pinned = bool(node.get("pinned"))
            rows.append(entry(I.STAR if pinned else I.STAR_BORDER,
                              "Открепить с главной" if pinned else "Закрепить на главной",
                              lambda: toggle_pin(node), accent=True))
            if folder:
                rows.append(entry(I.CREATE_NEW_FOLDER_OUTLINED, "Создать подпапку здесь",
                                  lambda: show_create_folder_dialog(node), accent=True))
            if not is_root:
                rows.append(entry(I.DRIVE_FILE_MOVE_OUTLINED, "Переместить в…",
                                  lambda: show_transfer_dialog(node, copy_mode=False)))
                rows.append(entry(I.CONTENT_COPY_OUTLINED, "Копировать в…",
                                  lambda: show_transfer_dialog(node, copy_mode=True)))
            rows.append(entry(I.DELETE_OUTLINE, "Удалить", lambda: confirm_delete(node), danger=True))

            menu = Dlg(title=txt(node.get("name", "Элемент"), size=16),
                       content=ft.Column(rows, tight=True, width=max(320, min(660, px(290))), spacing=0))
            show_dialog(menu)

        def reveal(node):
            ok, err = reveal_in_folder(node.get("target"))
            if not ok:
                toast(err)

        # ------------------------------------------------------------ диалоги

        deletion = LastDeletion()

        def undo_delete(e):
            node = deletion.node
            if node is None:
                return
            if not deletion.restore(data):
                toast("Не удалось вернуть элемент в исходную папку")
                return
            undo_btn.visible = False
            refresh(undo_btn)
            for folder in find_path(data, node)[:-1]:
                expanded.add(folder["id"])
            commit()
            toast("Восстановлено «" + node["name"] + "»")

        undo_btn = ibtn(ft.Icons.UNDO, "Отменить удаление", undo_delete, visible=False)

        def confirm_delete(node):
            text = ("Папка и всё её содержимое будут удалены из программы."
                    if is_folder(node) and node.get("items") else "Элемент удалится из программы.")
            text += " Файлы на диске не затрагиваются."
            if deletion.node is not None:
                text += f'\n\nПосле этого вернуть «{deletion.node["name"]}» уже не получится.'

            def yes(e):
                if not dlg.open or not deletion.delete(data, node):
                    return
                undo_btn.tooltip = f'Вернуть «{node["name"]}»'
                undo_btn.visible = True
                close_dialog(dlg)
                commit()
                toast("Удалено. Для отмены нажмите стрелку рядом с настройками.")

            dlg = Dlg(
                title=txt(f'Удалить «{node["name"]}»?', size=16, max_lines=3, overflow=ft.TextOverflow.ELLIPSIS), content=txt(text),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         ft.FilledButton("Удалить", on_click=yes,
                                         style=look.button_style(bgcolor=Colors.ERROR, color=Colors.ON_ERROR))])
            show_dialog(dlg)

        def show_create_folder_dialog(parent=None):
            name_input = TF(label="Название папки", autofocus=True)

            def save(e):
                if not dlg.open:
                    return
                name = (name_input.value or "").strip()
                if not name:
                    name_input.error = "Введите название"
                    page.update()
                    return
                create_folder(data, parent, name)
                if parent is not None:
                    expanded.add(parent["id"])
                close_dialog(dlg)
                commit()

            name_input.on_submit = save
            dlg = Dlg(
                title=txt("Новая подпапка" if parent else "Новая папка"),
                content=ft.Column([name_input], tight=True, width=max(300, px(240))),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Создать", on_click=save)])
            show_dialog(dlg)

        def show_edit_dialog(node):
            t = node.get("type")
            name_input = TF(label="Название", value=node.get("name", ""))
            target_input = TF(label="Адрес ссылки" if t == "url" else "Путь", value=node.get("target", "")) \
                if t in ("file", "folder", "url") else None
            body_input = TF(label="Текст", multiline=True, min_lines=3, max_lines=8,
                            value=node.get("body", "")) if t == "note" else None

            def save(e):
                if not dlg.open:
                    return
                name = (name_input.value or "").strip()
                if not name:
                    name_input.error = "Введите название"
                    page.update()
                    return
                change = {"name": name}
                try:
                    if target_input is not None:
                        target = (target_input.value or "").strip()
                        if not target:
                            raise ValueError("Введите адрес сайта" if t == "url" else "Введите путь")
                        change["target"] = web_address(target) if t == "url" else target
                    if body_input is not None:
                        change["body"] = note_text(body_input.value)
                except ValueError as ex:
                    field = body_input if t == "note" else target_input
                    field.error = str(ex)
                    refresh(field)
                    return
                node.update(change)
                close_dialog(dlg)
                commit()

            content = [c for c in (name_input, target_input, body_input) if c is not None]
            dlg = Dlg(
                title=txt("Редактировать"),
                content=ft.Column(content, tight=True, width=max(400, px(290))),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Сохранить", on_click=save)])
            show_dialog(dlg)

        def show_reorder_dialog(node):
            """Свой порядок: кнопки двигают элемент среди соседей, окно остаётся открытым"""
            pos_text = txt("", size=12, color=MUTED)
            hint = txt("", size=12, color=MUTED, visible=False)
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
                title=txt("Порядок", size=16),
                content=ft.Column([
                    txt(node.get("name", ""), size=13, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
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
                options.append(ft.DropdownOption(key=f["id"], text=label, content=txt(label, size=13)))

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
                title=txt("Копировать в…" if copy_mode else "Переместить в…"),
                content=ft.Column([dd], tight=True, width=440),
                actions=[TBtn("Отмена", on_click=lambda e: close_dialog(dlg)),
                         FBtn("Копировать" if copy_mode else "Переместить", on_click=go)])
            show_dialog(dlg)

        def show_add_item_dialog(e=None, preset=None):
            parent = current_folder
            if parent is None:
                return

            choices = {"file": "Файл", "folder": "Папка с компьютера",
                       "url": "Ссылка", "note": "Заметка"}
            paths = {"file": [], "folder": []}
            type_dd = DD(label="Тип элемента",
                         options=[ft.DropdownOption(key=k, text=v, content=txt(v, size=13)) for k, v in choices.items()],
                         value=preset if preset in choices else "file")
            name = TF(label="Название (необязательно)")
            path = TF(label="Путь к файлу", read_only=True, expand=True)
            browse_btn = ibtn(ft.Icons.FOLDER_OPEN_OUTLINED, "Выбрать на компьютере")
            path_row = ft.Row([path, browse_btn], spacing=6)
            address = TF(label="Адрес ссылки", hint_text="https://example.com")
            note = TF(label="Текст заметки", multiline=True, min_lines=3, max_lines=8)

            def sync_fields(e=None):
                kind = type_dd.value
                selected = paths.get(kind, [])
                path_row.visible = kind in paths
                address.visible = kind == "url"
                note.visible = kind == "note"
                name.visible = len(selected) <= 1
                path.label = "Путь к папке" if kind == "folder" else "Путь к файлу"
                path.value = (f"Выбрано файлов: {len(selected)}" if len(selected) > 1
                              else selected[0] if selected else "")
                path.error = address.error = note.error = None
                if e is not None:
                    page.update()

            def browse(ev):
                kind = type_dd.value
                if kind not in paths:
                    return
                chosen = pick_paths(kind)
                if chosen:
                    paths[kind] = chosen
                    sync_fields(ev)

            def save(ev):
                if not dlg.open:
                    return
                kind = type_dd.value
                title_value = (name.value or "").strip()
                if kind == "url":
                    try:
                        url = web_address(address.value)
                    except ValueError as ex:
                        address.error = str(ex)
                        refresh(address)
                        return
                    add_item(parent, kind, name=title_value or url, target=url)
                elif kind == "note":
                    try:
                        body = note_text(note.value)
                    except ValueError as ex:
                        note.error = str(ex)
                        refresh(note)
                        return
                    add_item(parent, kind, name=title_value or "Заметка", body=body)
                elif kind in paths:
                    chosen = paths[kind]
                    if not chosen:
                        path.error = "Выберите папку" if kind == "folder" else "Выберите файл"
                        refresh(path)
                        return
                    add_paths(parent, kind, chosen, title_value)
                else:
                    return
                close_dialog(dlg)
                commit()

            browse_btn.on_click = browse
            type_dd.on_select = sync_fields
            sync_fields()
            dlg = Dlg(
                title=txt("Добавить элемент", size=18, weight=ft.FontWeight.W_600),
                content=ft.Column([type_dd, name, path_row, address, note], tight=True,
                                  horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                                  spacing=16, width=max(460, px(330))),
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
            current = settings["font_size"]
            preview = ft.Text("Мои папки и заметки", size=current, max_lines=2,
                              overflow=ft.TextOverflow.ELLIPSIS)
            number = ft.Text(str(current), size=20, weight=ft.FontWeight.W_600)
            slider = ft.Slider(min=MIN_FONT, max=MAX_FONT, divisions=MAX_FONT - MIN_FONT,
                               value=current, expand=True, label="{value}")
            smaller = ibtn(ft.Icons.REMOVE, "Уменьшить шрифт")
            larger = ibtn(ft.Icons.ADD, "Увеличить шрифт")

            def set_size(value, update=True):
                value = max(MIN_FONT, min(MAX_FONT, round(value)))
                number.value = str(value)
                slider.value = preview.size = value
                smaller.disabled = value == MIN_FONT
                larger.disabled = value == MAX_FONT
                if update:
                    refresh(dlg.content)

            slider.on_change = lambda ev: set_size(ev.control.value)
            smaller.on_click = lambda ev: set_size(slider.value - 1)
            larger.on_click = lambda ev: set_size(slider.value + 1)
            set_size(current, False)

            def apply_font(ev):
                size = int(slider.value)
                settings["font_size"] = size
                look.scale = size / BASE_FONT
                persist_settings()
                app_label.size = px(13)
                folders_label.size = px(11)
                title.size = px(16)
                for field in (tree_search_field, items_search_field):
                    field.text_size = px(13)
                    field.hint_style = ft.TextStyle(size=px(13))
                layout()
                render_tree()
                render_items(current_folder)
                close_dialog(dlg)

            content = ft.Column([
                txt("Размер шрифта", size=13, weight=ft.FontWeight.W_600),
                ft.Row([smaller, slider, larger, number], spacing=4),
                ft.Container(preview, padding=12, bgcolor=Colors.SURFACE_CONTAINER_LOW,
                             border=ft.Border.all(1, LINE), border_radius=RADIUS),
                TBtn(f"По умолчанию ({BASE_FONT})", on_click=lambda e: set_size(BASE_FONT)),
                ft.Divider(height=16, color=LINE),
                txt("Тема", size=13), theme_row,
                ft.Divider(height=16, color=LINE),
                section_label("ДАННЫЕ"),
                txt("Файл с папками и ссылками", size=12, color=MUTED),
                txt(str(DATA_FILE), size=12, selectable=True),
            ], tight=True, width=490, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)

            dlg = Dlg(title=txt("Настройки", size=18), content=content,
                      actions=[TBtn("Закрыть", on_click=lambda ev: close_dialog(dlg)),
                               FBtn("Применить", on_click=apply_font)])
            show_dialog(dlg)

        # ------------------------------------------------------------ меню пустых областей

        def pick_paths(kind):
            try:
                if kind == "folder":
                    res = _tk(filedialog.askdirectory, title="Выберите папку")
                    return [res] if res else []
                res = _tk(filedialog.askopenfilenames, title="Выберите файлы")
                return list(res) if res else []
            except Exception as ex:
                toast(f"Не удалось открыть диалог: {ex}")
                return []

        def add_paths(parent, kind, paths, name=""):
            for path in paths:
                label = name if name and len(paths) == 1 else os.path.basename(path.rstrip("/\\")) or path
                add_item(parent, kind, name=label, target=path)

        def quick_add(kind):
            parent = current_folder
            if parent is None:
                return
            paths = pick_paths(kind)
            if paths:
                add_paths(parent, kind, paths)
                commit()

        def recheck_links():
            clear_exists_cache()
            render_tree()
            render_items(current_folder)
            n = count_broken(data)
            toast("Все локальные пути доступны" if n == 0 else f"Не найдено на диске: {n}")

        def expand_all():
            expanded.update(f["id"] for f, _ in iter_folders(data))
            render_tree()

        def collapse_all():
            expanded.clear()
            render_tree()

        def show_menu(title, entries):
            """entries: список (иконка, текст, действие)"""
            rows = []
            for icon, text, fn, *kind in entries:
                def click(e, fn=fn):
                    close_dialog(menu)
                    fn()
                rows.append(ft.ListTile(leading=ft.Icon(icon, size=20,
                                                        color=ACCENT if kind and kind[0] == "create" else MUTED),
                                        title=txt(text, size=13), dense=True, on_click=click))
            menu = Dlg(title=txt(title, size=16),
                       content=ft.Column(rows, tight=True, width=max(320, min(660, px(290))), spacing=0))
            show_dialog(menu)

        def show_tree_menu(e=None):
            I = ft.Icons
            show_menu("Папки", [
                (I.CREATE_NEW_FOLDER_OUTLINED, "Новая папка", lambda: show_create_folder_dialog(None), "create"),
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
                (I.INSERT_DRIVE_FILE_OUTLINED, "Добавить файлы…", lambda: quick_add("file"), "create"),
                (I.FOLDER_OPEN_OUTLINED, "Добавить папку с компьютера…", lambda: quick_add("folder"), "create"),
                (I.LINK, "Добавить ссылку (URL)", lambda: show_add_item_dialog(preset="url"), "create"),
                (I.STICKY_NOTE_2_OUTLINED, "Добавить заметку", lambda: show_add_item_dialog(preset="note"), "create"),
                (I.CREATE_NEW_FOLDER_OUTLINED, "Новая подпапка",
                 lambda: show_create_folder_dialog(current_folder), "create"),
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

        def go_home(e=None):
            select_file(None)
            render_items(None)

        app_label = txt("File Linker", size=13, weight=ft.FontWeight.W_600)
        folders_label = section_label("ПАПКИ")
        top_bar = ft.Container(
            content=ft.Row([
                ft.GestureDetector(
                    content=ft.Container(
                        ft.Row([ft.Container(ft.Icon(ft.Icons.FOLDER_COPY_OUTLINED, size=16,
                                                     color=Colors.ON_PRIMARY),
                                             bgcolor=Colors.PRIMARY, padding=5, border_radius=RADIUS),
                                app_label], spacing=8),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=6), tooltip="На главную"),
                    on_tap=go_home, mouse_cursor=ft.MouseCursor.CLICK),
                ft.Container(expand=True),
                undo_btn,
                ibtn(ft.Icons.SETTINGS_OUTLINED, "Настройки", show_settings_dialog),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.Padding.symmetric(horizontal=8, vertical=0),
            bgcolor=Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border(bottom=ft.BorderSide(1, LINE)),
        )

        sidebar_header = ft.Container(
            ft.Row([ft.Container(folders_label, expand=True, padding=ft.Padding.only(left=8)),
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
            layout()
            refresh(sidebar, items_grid)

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
                    content=ft.Container(content=ft.Column([dashboard, items_grid], spacing=0, expand=True),
                                         bgcolor=Colors.SURFACE),
                    on_secondary_tap=show_content_menu, expand=True),
            ], spacing=0, expand=True),
            expand=True, bgcolor=Colors.SURFACE,
        )

        def layout():
            width = page.width or 1100
            sidebar.width = min(ui["sidebar_w"], max(MIN_SIDEBAR, width - 340))
            folders_label.size = min(px(11), int((sidebar.width - 144) / 3.8))
            look.grid(items_grid, width - sidebar.width - 7 - 32)

        def resize(e):
            layout()
            render_tree()
            refresh(sidebar, items_grid)

        page.on_resize = resize
        layout()
        render_tree()
        render_items(None)

        page.add(
            ft.Column([
                top_bar, save_warning,
                ft.Row([sidebar, divider, content_panel], expand=True, spacing=0),
            ], spacing=0, expand=True)
        )
        ui["ready"] = True
        if recovered:
            toast("Каталог восстановлен из data.json.bak")

    ft.run(main)
