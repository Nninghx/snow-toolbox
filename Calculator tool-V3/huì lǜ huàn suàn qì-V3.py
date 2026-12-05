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

# 汇率（相对于 USD 的汇率，硬编码）
EXCHANGE_RATES = {
    "USD": {"name": "美元", "rate": 1.0},
    "CNY": {"name": "人民币", "rate": 7.24},
    "EUR": {"name": "欧元", "rate": 0.92},
    "GBP": {"name": "英镑", "rate": 0.79},
    "JPY": {"name": "日元", "rate": 154.5},
    "HKD": {"name": "港币", "rate": 7.78},
    "KRW": {"name": "韩元", "rate": 1375.0},
    "AUD": {"name": "澳元", "rate": 1.53},
    "CAD": {"name": "加元", "rate": 1.37},
    "SGD": {"name": "新加坡元", "rate": 1.34},
    "CHF": {"name": "瑞士法郎", "rate": 0.88},
    "RUB": {"name": "卢布", "rate": 96.5},
}

CURRENCY_OPTIONS = [ft.dropdown.Option(k, f"{k} - {v['name']}") for k, v in EXCHANGE_RATES.items()]


class ExchangeRateApp:
    """汇率换算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "汇率换算器"
        page.window.width = 620
        page.window.height = 600
        page.window.min_width = 500
        page.window.min_height = 480
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.amount_field = ft.TextField(
            label="金额", width=240, value="100",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )
        self.from_currency = ft.Dropdown(label="从", width=200, value="USD", options=CURRENCY_OPTIONS)
        self.to_currency = ft.Dropdown(label="到", width=200, value="CNY", options=CURRENCY_OPTIONS)
        self.result_text = ft.Text("", size=20, weight=ft.FontWeight.BOLD,
                                    font_family=self.font_family, color=ft.Colors.BLUE_700)
        self.rate_text = ft.Text("", size=13, font_family=self.font_family, color=ft.Colors.BLUE_GREY_600)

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
        currency_row = ft.Row([self.from_currency, self.to_currency], spacing=16,
                               alignment=ft.MainAxisAlignment.CENTER)
        btn_swap = ft.OutlinedButton("互换", icon=ft.Icons.SWAP_HORIZ, on_click=self.on_swap)
        btn_convert = ft.ElevatedButton(
            "换算", icon=ft.Icons.CURRENCY_EXCHANGE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_convert,
        )
        btn_row = ft.Row([btn_convert, btn_swap], spacing=12, alignment=ft.MainAxisAlignment.CENTER)

        input_card = self._make_card("输入信息", ft.Column([
            ft.Row([self.amount_field], alignment=ft.MainAxisAlignment.CENTER),
            currency_row, btn_row,
        ], spacing=12))

        result_card = self._make_card("换算结果", ft.Column([
            self.result_text, self.rate_text,
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        # 汇率参考表
        ref_header = ft.Row([
            ft.Text("货币", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=80),
            ft.Text("名称", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=80),
            ft.Text("对美元汇率", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=100),
        ], spacing=8)
        ref_rows = [ref_header]
        for code, info in EXCHANGE_RATES.items():
            ref_rows.append(ft.Row([
                ft.Text(code, size=12, font_family=self.font_family, width=80),
                ft.Text(info["name"], size=12, font_family=self.font_family, width=80),
                ft.Text(str(info["rate"]), size=12, font_family=self.font_family, width=100),
            ], spacing=8))
        ref_card = self._make_card("汇率参考（硬编码，仅供演示）", ft.Column(ref_rows, spacing=2, scroll=ft.ScrollMode.AUTO))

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

    def on_swap(self, e):
        self.from_currency.value, self.to_currency.value = self.to_currency.value, self.from_currency.value
        self.page.update()

    def on_convert(self, e):
        try:
            amount = float(self.amount_field.value)
        except (ValueError, TypeError):
            self.show_status("请输入有效金额", success=False)
            return

        from_code = self.from_currency.value
        to_code = self.to_currency.value
        if from_code not in EXCHANGE_RATES or to_code not in EXCHANGE_RATES:
            self.show_status("请选择有效的货币", success=False)
            return

        from_rate = EXCHANGE_RATES[from_code]["rate"]
        to_rate = EXCHANGE_RATES[to_code]["rate"]
        # Convert: amount in from_currency -> USD -> to_currency
        usd_amount = amount / from_rate
        result = usd_amount * to_rate
        rate = to_rate / from_rate

        self.result_text.value = f"{amount:.2f} {from_code} = {result:.2f} {to_code}"
        self.rate_text.value = f"汇率：1 {from_code} = {rate:.4f} {to_code}"
        self.page.update()


def main(page: ft.Page):
    ExchangeRateApp(page)


if __name__ == "__main__":
    ft.app(target=main)
