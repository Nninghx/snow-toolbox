# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
from pathlib import Path
from datetime import datetime, timedelta

import flet as ft


def get_project_root():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_base_class_path():
    base_py = get_project_root() / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


def run_startup_preflight():
    base_file = _resolve_base_class_path()
    spec = importlib.util.spec_from_file_location('public_base_class', str(base_file))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载公共基类：{base_file}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    try:
        base = module.PDFToolBase(root)
        if not root.winfo_exists():
            raise RuntimeError("授权或窗口初始化失败")
        current_font = getattr(base, 'current_font', None)
        if not current_font:
            raise RuntimeError("公共基类未成功加载字体")
        font_family = current_font[0]
        icon_path = str(base._get_project_root() / 'Image' / 'icon.ico')
        return font_family, icon_path
    finally:
        try:
            if root.winfo_exists():
                root.destroy()
        except Exception:
            pass


APP_FONT_FAMILY, APP_ICON_PATH = run_startup_preflight()


class DateCalculatorApp:
    """日期计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "日期计算器"
        page.window.width = 620
        page.window.height = 640
        page.window.min_width = 500
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        today = datetime.now()
        # 日期间隔控件
        self.date1_year = ft.Dropdown(label="年", width=90, value=str(today.year),
                                       options=[ft.dropdown.Option(str(y)) for y in range(1900, 2101)])
        self.date1_month = ft.Dropdown(label="月", width=70, value=str(today.month),
                                        options=[ft.dropdown.Option(str(m)) for m in range(1, 13)])
        self.date1_day = ft.Dropdown(label="日", width=70, value=str(today.day),
                                      options=[ft.dropdown.Option(str(d)) for d in range(1, 32)])

        self.date2_year = ft.Dropdown(label="年", width=90, value=str(today.year),
                                       options=[ft.dropdown.Option(str(y)) for y in range(1900, 2101)])
        self.date2_month = ft.Dropdown(label="月", width=70, value=str(today.month),
                                        options=[ft.dropdown.Option(str(m)) for m in range(1, 13)])
        self.date2_day = ft.Dropdown(label="日", width=70, value=str(today.day),
                                      options=[ft.dropdown.Option(str(d)) for d in range(1, 32)])

        self.interval_result = ft.Text("", size=14, weight=ft.FontWeight.BOLD,
                                        font_family=self.font_family, color=ft.Colors.BLUE_700)

        # 加减天数控件
        self.base_year = ft.Dropdown(label="年", width=90, value=str(today.year),
                                      options=[ft.dropdown.Option(str(y)) for y in range(1900, 2101)])
        self.base_month = ft.Dropdown(label="月", width=70, value=str(today.month),
                                       options=[ft.dropdown.Option(str(m)) for m in range(1, 13)])
        self.base_day = ft.Dropdown(label="日", width=70, value=str(today.day),
                                     options=[ft.dropdown.Option(str(d)) for d in range(1, 32)])
        self.days_offset = ft.TextField(label="天数", width=120, value="0",
                                         keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
                                         content_padding=8, border_radius=8)
        self.offset_result = ft.Text("", size=14, weight=ft.FontWeight.BOLD,
                                      font_family=self.font_family, color=ft.Colors.GREEN_700)

        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        date1_row = ft.Row([
            ft.Text("日期1：", size=13, font_family=self.font_family),
            self.date1_year, self.date1_month, self.date1_day,
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        date2_row = ft.Row([
            ft.Text("日期2：", size=13, font_family=self.font_family),
            self.date2_year, self.date2_month, self.date2_day,
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        btn_interval = ft.ElevatedButton(
            "计算间隔", icon=ft.Icons.DATE_RANGE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_calc_interval,
        )
        interval_card = self._make_card("日期间隔", ft.Column([date1_row, date2_row, btn_interval, self.interval_result], spacing=8))

        base_row = ft.Row([
            ft.Text("基准日期：", size=13, font_family=self.font_family),
            self.base_year, self.base_month, self.base_day,
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        offset_row = ft.Row([
            self.days_offset,
            ft.ElevatedButton("加减天数", icon=ft.Icons.CALCULATE,
                              bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                              on_click=self.on_calc_offset),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        offset_card = self._make_card("日期推算（加/减天数）", ft.Column([base_row, offset_row, self.offset_result], spacing=8))

        status_bar = ft.Container(
            content=ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
            padding=ft.Padding(12, 6, 12, 6), bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([interval_card, offset_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _parse_date(self, year_dd, month_dd, day_dd):
        try:
            return datetime(int(year_dd.value), int(month_dd.value), int(day_dd.value))
        except (ValueError, TypeError):
            return None

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_calc_interval(self, e):
        d1 = self._parse_date(self.date1_year, self.date1_month, self.date1_day)
        d2 = self._parse_date(self.date2_year, self.date2_month, self.date2_day)
        if d1 is None or d2 is None:
            self.show_status("请输入有效的日期", success=False)
            return
        delta = abs((d2 - d1).days)
        weeks = delta // 7
        months_approx = delta // 30
        self.interval_result.value = f"两日期相差 {delta} 天（约 {weeks} 周 / {months_approx} 个月）"
        self.page.update()

    def on_calc_offset(self, e):
        base = self._parse_date(self.base_year, self.base_month, self.base_day)
        if base is None:
            self.show_status("请输入有效的基准日期", success=False)
            return
        try:
            offset = int(self.days_offset.value or '0')
        except ValueError:
            self.show_status("请输入有效的天数", success=False)
            return
        result = base + timedelta(days=offset)
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        wd = weekday_names[result.weekday()]
        self.offset_result.value = f"结果日期：{result.strftime('%Y年%m月%d日')} {wd}"
        self.page.update()


def main(page: ft.Page):
    DateCalculatorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
