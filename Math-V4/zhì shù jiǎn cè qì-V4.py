# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import math
import importlib.util
from pathlib import Path

import flet as ft


def get_project_root():
    """返回项目根目录。"""
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_base_class_path():
    """解析公共基类文件路径，打包后自动使用 .pyc 字节码"""
    base_py = get_project_root() / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


def run_startup_preflight():
    """执行启动前置检查：加载公共基类并验证字体可用性。"""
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


def is_prime(n: int) -> bool:
    """判断一个数是否为质数。"""
    if n < 2:
        return False
    if n < 4:
        return True
    if n % 2 == 0 or n % 3 == 0:
        return False
    i = 5
    while i * i <= n:
        if n % i == 0 or n % (i + 2) == 0:
            return False
        i += 6
    return True


def primes_in_range(start: int, end: int) -> list[int]:
    """返回 [start, end] 范围内的所有质数。"""
    return [n for n in range(max(2, start), end + 1) if is_prime(n)]


def factorize(n: int) -> list[int]:
    """返回 n 的所有质因数。"""
    factors = []
    d = 2
    while d * d <= n:
        while n % d == 0:
            factors.append(d)
            n //= d
        d += 1
    if n > 1:
        factors.append(n)
    return factors


class PrimeDetectorApp:
    """质数检测器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "质数检测器"
        page.window.width = 660
        page.window.height = 680
        page.window.min_width = 500
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.number_field = ft.TextField(
            label="输入数字", hint_text="输入一个正整数",
            expand=True, border_radius=8, content_padding=10, text_size=14,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.result_text = ft.Text("", size=16, weight=ft.FontWeight.BOLD,
                                    font_family=self.font_family)
        self.detail_text = ft.Text("", size=13, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self.range_start = ft.TextField(
            label="起始值", value="1", width=140, border_radius=8,
            content_padding=10, text_size=14, keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.range_end = ft.TextField(
            label="结束值", value="100", width=140, border_radius=8,
            content_padding=10, text_size=14, keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.range_result = ft.TextField(
            label="范围内的质数", multiline=True, min_lines=4, max_lines=10,
            read_only=True, text_size=13, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.stats_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)
        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        check_card = self._make_card("质数检测", ft.Column([
            ft.Row([
                self.number_field,
                ft.ElevatedButton("检测", icon=ft.Icons.SEARCH,
                                   bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                   on_click=self._on_check),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.result_text,
            self.detail_text,
        ], spacing=8))

        range_card = self._make_card("范围查找", ft.Column([
            ft.Row([
                self.range_start, self.range_end,
                ft.ElevatedButton("查找质数", icon=ft.Icons.FILTER_LIST,
                                   bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                   on_click=self._on_range),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.range_result,
        ], spacing=8))

        status_bar = ft.Container(
            content=self.stats_text,
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.CALCULATE, size=32, color=ft.Colors.BLUE),
                        ft.Text("质数检测器", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    check_card, range_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_check(self, e):
        raw = (self.number_field.value or '').strip()
        if not raw:
            self._show_status("请输入一个数字", success=False)
            return
        try:
            n = int(raw)
            if n < 0:
                raise ValueError
        except ValueError:
            self._show_status("请输入非负整数", success=False)
            return

        if is_prime(n):
            self.result_text.value = f"{n} 是质数"
            self.result_text.color = ft.Colors.GREEN_700
            self.detail_text.value = f"{n} 只能被 1 和自身整除"
        else:
            self.result_text.value = f"{n} 不是质数"
            self.result_text.color = ft.Colors.RED_700
            factors = factorize(n)
            if factors:
                self.detail_text.value = f"质因数分解：{n} = {' × '.join(map(str, factors))}"
            else:
                self.detail_text.value = f"{n} 小于2，既不是质数也不是合数"
        self._show_status("检测完成")

    def _on_range(self, e):
        try:
            start = int(self.range_start.value or "1")
            end = int(self.range_end.value or "100")
        except ValueError:
            self._show_status("请输入有效的整数范围", success=False)
            return
        if start > end:
            start, end = end, start
        if end - start > 100000:
            self._show_status("范围过大（最大10万），请缩小范围", success=False)
            return

        primes = primes_in_range(start, end)
        self.range_result.value = ', '.join(map(str, primes))
        self._show_status(f"在 [{start}, {end}] 范围内找到 {len(primes)} 个质数")

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    PrimeDetectorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
