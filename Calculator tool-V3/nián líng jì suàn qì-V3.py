# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
from pathlib import Path
from datetime import datetime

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

ZODIAC_SIGNS = [
    (1, 20, "摩羯座 ♑"), (2, 19, "水瓶座 ♒"), (3, 21, "双鱼座 ♓"),
    (4, 20, "白羊座 ♈"), (5, 21, "金牛座 ♉"), (6, 21, "双子座 ♊"),
    (7, 23, "巨蟹座 ♋"), (8, 23, "狮子座 ♌"), (9, 23, "处女座 ♍"),
    (10, 23, "天秤座 ♎"), (11, 22, "天蝎座 ♏"), (12, 22, "射手座 ♐"),
]

CHINESE_ZODIAC = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]


def get_constellation(month, day):
    for m, d, name in ZODIAC_SIGNS:
        if month == m and day <= d:
            return name
        if month == m + 1 and day > d:
            continue
    # Fallback logic
    signs = ["摩羯座 ♑", "水瓶座 ♒", "双鱼座 ♓", "白羊座 ♈", "金牛座 ♉", "双子座 ♊",
             "巨蟹座 ♋", "狮子座 ♌", "处女座 ♍", "天秤座 ♎", "天蝎座 ♏", "射手座 ♐", "摩羯座 ♑"]
    boundaries = [(1,20),(2,19),(3,21),(4,20),(5,21),(6,21),(7,23),(8,23),(9,23),(10,23),(11,22),(12,22),(12,31)]
    for i, (bm, bd) in enumerate(boundaries):
        if (month < bm) or (month == bm and day <= bd):
            return signs[i]
    return "摩羯座 ♑"


def get_chinese_zodiac(year):
    return CHINESE_ZODIAC[(year - 4) % 12]


class AgeCalculatorApp:
    """年龄计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "年龄计算器"
        page.window.width = 600
        page.window.height = 620
        page.window.min_width = 480
        page.window.min_height = 500
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        now = datetime.now()
        self.birth_year = ft.Dropdown(label="年", width=100, value="1990",
                                       options=[ft.dropdown.Option(str(y)) for y in range(1900, now.year + 1)])
        self.birth_month = ft.Dropdown(label="月", width=80, value="1",
                                        options=[ft.dropdown.Option(str(m)) for m in range(1, 13)])
        self.birth_day = ft.Dropdown(label="日", width=80, value="1",
                                      options=[ft.dropdown.Option(str(d)) for d in range(1, 32)])

        self.result_area = ft.Column(spacing=6)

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
        birth_row = ft.Row([
            ft.Text("出生日期：", size=13, font_family=self.font_family),
            self.birth_year, self.birth_month, self.birth_day,
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        btn_calc = ft.ElevatedButton(
            "计算年龄", icon=ft.Icons.CALCULATE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_calculate,
        )
        input_card = self._make_card("出生日期", ft.Column([birth_row, btn_calc], spacing=8))

        result_card = self._make_card("计算结果", self.result_area)

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, result_card], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_calculate(self, e):
        try:
            by, bm, bd = int(self.birth_year.value), int(self.birth_month.value), int(self.birth_day.value)
            birth = datetime(by, bm, bd)
        except (ValueError, TypeError):
            self.show_status("请输入有效的出生日期", success=False)
            return

        now = datetime.now()
        if birth > now:
            self.show_status("出生日期不能晚于今天", success=False)
            return

        # 计算精确年龄
        years = now.year - birth.year
        months = now.month - birth.month
        days = now.day - birth.day
        if days < 0:
            months -= 1
            prev_month = now.month - 1 if now.month > 1 else 12
            import calendar
            days_in_prev = calendar.monthrange(now.year, prev_month)[1]
            days += days_in_prev
        if months < 0:
            years -= 1
            months += 12

        total_days = (now - birth).days
        total_hours = total_days * 24
        constellation = get_constellation(bm, bd)
        chinese_zodiac = get_chinese_zodiac(by)

        self.result_area.controls.clear()
        info_items = [
            ("🎂 年龄", f"{years} 岁 {months} 个月 {days} 天"),
            ("📅 总天数", f"{total_days} 天"),
            ("⏰ 总小时", f"{total_hours:,} 小时"),
            ("⭐ 星座", constellation),
            ("🐲 生肖", f"属{chinese_zodiac}"),
            ("📆 出生日", birth.strftime("%Y年%m月%d日")),
        ]
        for label, val in info_items:
            self.result_area.controls.append(ft.Row([
                ft.Text(label, size=13, font_family=self.font_family, width=100),
                ft.Text(val, size=14, weight=ft.FontWeight.BOLD,
                        font_family=self.font_family, color=ft.Colors.BLUE_700),
            ]))
        self.page.update()


def main(page: ft.Page):
    AgeCalculatorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
