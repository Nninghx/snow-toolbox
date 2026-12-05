# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import calendar
from datetime import datetime
from pathlib import Path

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

# 中国主要节日/假日（公历固定日期）
SOLAR_HOLIDAYS = {
    (1, 1): "元旦", (2, 14): "情人节", (3, 8): "妇女节",
    (3, 12): "植树节", (4, 1): "愚人节", (4, 5): "清明节",
    (5, 1): "劳动节", (5, 4): "青年节", (6, 1): "儿童节",
    (7, 1): "建党节", (8, 1): "建军节", (9, 10): "教师节",
    (10, 1): "国庆节", (10, 2): "国庆节", (10, 3): "国庆节",
    (12, 24): "平安夜", (12, 25): "圣诞节",
}

WEEKDAY_NAMES = ["一", "二", "三", "四", "五", "六", "日"]


def get_holiday(month, day):
    return SOLAR_HOLIDAYS.get((month, day), "")


class CalendarApp:
    """日历工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        today = datetime.now()
        page.title = "日历工具"
        page.window.width = 620
        page.window.height = 700
        page.window.min_width = 500
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.current_year = today.year
        self.current_month = today.month
        self.today = today
        self.selected_date = None

        self.year_dd = ft.Dropdown(
            label="年", width=100, value=str(self.current_year),
            options=[ft.dropdown.Option(str(y)) for y in range(1900, 2101)],
            on_change=self._on_date_change,
        )
        self.month_dd = ft.Dropdown(
            label="月", width=80, value=str(self.current_month),
            options=[ft.dropdown.Option(str(m), f"{m}月") for m in range(1, 13)],
            on_change=self._on_date_change,
        )

        self.calendar_grid = ft.Column(spacing=2)
        self.info_text = ft.Text("", size=13, font_family=self.font_family,
                                  color=ft.Colors.BLUE_GREY_600)

        self._build_ui()
        self._render_calendar()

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
        nav_row = ft.Row([
            ft.IconButton(ft.Icons.CHEVRON_LEFT, on_click=self.on_prev_month),
            self.year_dd, self.month_dd,
            ft.IconButton(ft.Icons.CHEVRON_RIGHT, on_click=self.on_next_month),
            ft.OutlinedButton("今天", on_click=self.on_today),
        ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            alignment=ft.MainAxisAlignment.CENTER)

        nav_card = self._make_card("导航", nav_row)
        cal_card = self._make_card("月历", self.calendar_grid)
        info_card = self._make_card("日期信息", self.info_text)

        self.page.add(
            ft.Container(
                content=ft.Column([nav_card, cal_card, info_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _on_date_change(self, e):
        try:
            self.current_year = int(self.year_dd.value)
            self.current_month = int(self.month_dd.value)
            self._render_calendar()
            self.page.update()
        except (ValueError, TypeError):
            pass

    def _render_calendar(self):
        self.calendar_grid.controls.clear()

        # 表头
        header = ft.Row([
            ft.Container(ft.Text(f"周{d}", size=12, weight=ft.FontWeight.BOLD,
                                  font_family=self.font_family,
                                  color=ft.Colors.RED if i >= 5 else ft.Colors.BLUE_GREY_700),
                          width=50, alignment=ft.alignment.center)
            for i, d in enumerate(WEEKDAY_NAMES)
        ], spacing=2)
        self.calendar_grid.controls.append(header)

        # 获取当月日历矩阵
        cal = calendar.monthcalendar(self.current_year, self.current_month)
        for week in cal:
            cells = []
            for i, day in enumerate(week):
                if day == 0:
                    cells.append(ft.Container(width=50, height=40))
                    continue

                is_today = (self.current_year == self.today.year and
                             self.current_month == self.today.month and
                             day == self.today.day)
                holiday = get_holiday(self.current_month, day)
                is_weekend = i >= 5

                bg = ft.Colors.BLUE_600 if is_today else (ft.Colors.RED_50 if holiday else ft.Colors.TRANSPARENT)
                fg = ft.Colors.WHITE if is_today else (ft.Colors.RED if (is_weekend or holiday) else ft.Colors.BLUE_GREY_800)

                cell = ft.Container(
                    content=ft.Column([
                        ft.Text(str(day), size=14, weight=ft.FontWeight.BOLD if is_today else None,
                                color=fg, font_family=self.font_family),
                        ft.Text(holiday, size=9, color=ft.Colors.RED_600) if holiday else ft.Container(),
                    ], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                    width=50, height=40, alignment=ft.alignment.center,
                    border_radius=6, bgcolor=bg,
                    on_click=lambda e, d=day: self._on_day_click(d),
                    ink=True,
                )
                cells.append(cell)
            self.calendar_grid.controls.append(ft.Row(cells, spacing=2))

    def _on_day_click(self, day):
        self.selected_date = datetime(self.current_year, self.current_month, day)
        weekday_names = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
        wd = weekday_names[self.selected_date.weekday()]
        holiday = get_holiday(self.current_month, day)
        info = f"📅 {self.current_year}年{self.current_month}月{day}日 {wd}"
        if holiday:
            info += f" 🎉 {holiday}"
        self.info_text.value = info
        self.page.update()

    def on_prev_month(self, e):
        if self.current_month == 1:
            self.current_month = 12
            self.current_year -= 1
        else:
            self.current_month -= 1
        self.year_dd.value = str(self.current_year)
        self.month_dd.value = str(self.current_month)
        self._render_calendar()
        self.page.update()

    def on_next_month(self, e):
        if self.current_month == 12:
            self.current_month = 1
            self.current_year += 1
        else:
            self.current_month += 1
        self.year_dd.value = str(self.current_year)
        self.month_dd.value = str(self.current_month)
        self._render_calendar()
        self.page.update()

    def on_today(self, e):
        self.current_year = self.today.year
        self.current_month = self.today.month
        self.year_dd.value = str(self.current_year)
        self.month_dd.value = str(self.current_month)
        self._render_calendar()
        self._on_day_click(self.today.day)
        self.page.update()


def main(page: ft.Page):
    CalendarApp(page)


if __name__ == "__main__":
    ft.app(target=main)
