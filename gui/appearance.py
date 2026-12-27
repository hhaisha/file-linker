"""Масштаб задаётся для окна. Меняя его, пересчитываем размеры от базовых."""
import flet as ft


class Appearance:
    def __init__(self, scale):
        self.scale = scale

    def px(self, base):
        return max(1, round(base * self.scale))

    def text(self, value=None, *, size=14, **kw):
        return ft.Text(value, size=self.px(size), **kw)

    def field(self, **kw):
        size = kw.pop("text_size", 15)
        return ft.TextField(
            border_radius=2, text_size=self.px(size),
            label_style=ft.TextStyle(size=self.px(14)),
            hint_style=ft.TextStyle(size=self.px(size)),
            error_style=ft.TextStyle(size=self.px(12)), error_max_lines=4, **kw,
        )

    def dropdown(self, **kw):
        return ft.Dropdown(
            border_radius=2, text_size=self.px(15),
            label_style=ft.TextStyle(size=self.px(14)),
            error_style=ft.TextStyle(size=self.px(12)), **kw,
        )

    def button_style(self, **kw):
        return ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=2),
                              text_style=ft.TextStyle(size=self.px(14)), **kw)

    def filled(self, text, **kw):
        return ft.FilledButton(text, style=self.button_style(), **kw)

    def outlined(self, text, **kw):
        return ft.OutlinedButton(text, style=self.button_style(), **kw)

    def plain(self, text, **kw):
        return ft.TextButton(text, style=self.button_style(), **kw)

    def grid(self, grid, width):
        # Даже у крайней колонки должно быть место для двух строк подписи.
        cell_min = max(105, self.px(118))
        grid.runs_count = max(1, int((width + 12) // (cell_min + 12)))
        cell_width = max(1, (width + 12) / grid.runs_count - 12)
        grid.child_aspect_ratio = cell_width / max(105, self.px(102) + 22)
