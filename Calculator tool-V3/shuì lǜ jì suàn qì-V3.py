# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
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

# 个人所得税累进税率表（月度，已扣除起征点 5000 元）
TAX_BRACKETS = [
    (3000,   0.03, 0),
    (12000,  0.10, 210),
    (25000,  0.20, 1410),
    (35000,  0.25, 2660),
    (55000,  0.30, 4410),
    (80000,  0.35, 7160),
    (float('inf'), 0.45, 15160),
]

THRESHOLD = 5000  # 起征点


def calc_tax(taxable_income: float) -> tuple[float, float, int]:
    """计算个人所得税，返回 (税额, 税率, 速算扣除数)"""
    if taxable_income <= 0:
        return 0.0, 0.0, 0
    for limit, rate, deduction in TAX_BRACKETS:
        if taxable_income <= limit:
            tax = taxable_income * rate - deduction
            return max(tax, 0), rate, deduction
    return 0.0, 0.0, 0


class TaxCalculatorApp:
    """税率计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "个人所得税计算器"
        page.window.width = 640
        page.window.height = 680
        page.window.min_width = 520
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.income_field = ft.TextField(
            label="月收入（元）", width=200, value="15000",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )
        self.insurance_field = ft.TextField(
            label="五险一金扣除（元）", width=200, value="3000",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )
        self.special_field = ft.TextField(
            label="专项附加扣除（元）", width=200, value="0",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )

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
        input_col = ft.Column([
            ft.Row([self.income_field], alignment=ft.MainAxisAlignment.CENTER),
            ft.Row([self.insurance_field], alignment=ft.MainAxisAlignment.CENTER),
            ft.Row([self.special_field], alignment=ft.MainAxisAlignment.CENTER),
            ft.ElevatedButton(
                "计算税额", icon=ft.Icons.CALCULATE,
                bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                on_click=self.on_calculate,
            ),
        ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        input_card = self._make_card("收入信息", input_col)

        result_card = self._make_card("计算结果", self.result_area)

        # 税率表参考
        bracket_header = ft.Row([
            ft.Text("级数", size=11, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=40),
            ft.Text("应纳税所得额", size=11, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=120),
            ft.Text("税率", size=11, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=60),
            ft.Text("速算扣除数", size=11, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=80),
        ], spacing=4)
        bracket_rows = [bracket_header]
        bracket_labels = [
            "不超过3000元", "3000-12000元", "12000-25000元",
            "25000-35000元", "35000-55000元", "55000-80000元", "超过80000元",
        ]
        for i, ((limit, rate, ded), label) in enumerate(zip(TAX_BRACKETS, bracket_labels)):
            bracket_rows.append(ft.Row([
                ft.Text(str(i + 1), size=11, font_family=self.font_family, width=40),
                ft.Text(label, size=11, font_family=self.font_family, width=120),
                ft.Text(f"{rate * 100:.0f}%", size=11, font_family=self.font_family, width=60),
                ft.Text(str(ded), size=11, font_family=self.font_family, width=80),
            ], spacing=4))
        ref_card = self._make_card("税率表（月度，起征点5000元）", ft.Column(bracket_rows, spacing=2))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, result_card, ref_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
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
            income = float(self.income_field.value)
            insurance = float(self.insurance_field.value or '0')
            special = float(self.special_field.value or '0')
        except (ValueError, TypeError):
            self.show_status("请输入有效的数值", success=False)
            return

        taxable = income - insurance - special - THRESHOLD
        tax, rate, deduction = calc_tax(taxable)
        after_tax = income - insurance - tax

        self.result_area.controls.clear()
        items = [
            ("月收入", f"¥{income:,.2f}"),
            ("五险一金", f"¥{insurance:,.2f}"),
            ("专项附加扣除", f"¥{special:,.2f}"),
            ("起征点", f"¥{THRESHOLD:,.2f}"),
            ("应纳税所得额", f"¥{max(taxable, 0):,.2f}"),
            ("适用税率", f"{rate * 100:.0f}%" if rate > 0 else "无需缴税"),
            ("应纳税额", f"¥{tax:,.2f}"),
            ("税后收入", f"¥{after_tax:,.2f}"),
        ]
        for label, val in items:
            color = ft.Colors.RED if label == "应纳税额" else ft.Colors.BLUE_GREY_800
            if label == "税后收入":
                color = ft.Colors.GREEN_700
            self.result_area.controls.append(ft.Row([
                ft.Text(f"{label}：", size=13, font_family=self.font_family, width=120),
                ft.Text(val, size=14, weight=ft.FontWeight.BOLD,
                        font_family=self.font_family, color=color),
            ]))
        self.page.update()


def main(page: ft.Page):
    TaxCalculatorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
