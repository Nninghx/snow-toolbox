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


def gcd_multi(numbers: list[int]) -> int:
    """计算多个数的最大公约数。"""
    result = numbers[0]
    for n in numbers[1:]:
        result = math.gcd(result, n)
    return result


def lcm_multi(numbers: list[int]) -> int:
    """计算多个数的最小公倍数。"""
    result = numbers[0]
    for n in numbers[1:]:
        result = abs(result * n) // math.gcd(result, n)
    return result


def gcd_steps(a: int, b: int) -> list[str]:
    """展示辗转相除法求 GCD 的步骤。"""
    steps = []
    while b != 0:
        steps.append(f"{a} = {b} × {a // b} + {a % b}")
        a, b = b, a % b
    steps.append(f"GCD = {a}")
    return steps


def factorize(n: int) -> dict[int, int]:
    """质因数分解，返回 {质因数: 指数} 字典。"""
    factors = {}
    d = 2
    while d * d <= n:
        while n % d == 0:
            factors[d] = factors.get(d, 0) + 1
            n //= d
        d += 1
    if n > 1:
        factors[n] = factors.get(n, 0) + 1
    return factors


def _fmt(n: int) -> str:
    return f"{n:,}"


class GCDLCMApp:
    """最大公约数/最小公倍数计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "最大公约数计算器"
        page.window.width = 680
        page.window.height = 700
        page.window.min_width = 520
        page.window.min_height = 540
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.numbers_field = ft.TextField(
            label="输入数字", hint_text="用逗号分隔，如 12,18,24",
            expand=True, border_radius=8, content_padding=10, text_size=14,
        )
        self.gcd_result = ft.Text("", size=18, weight=ft.FontWeight.BOLD,
                                   color=ft.Colors.BLUE_700, font_family=self.font_family)
        self.lcm_result = ft.Text("", size=18, weight=ft.FontWeight.BOLD,
                                   color=ft.Colors.GREEN_700, font_family=self.font_family)

        self.steps_area = ft.TextField(
            label="计算步骤", multiline=True, min_lines=4, max_lines=12,
            read_only=True, text_size=13, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.factor_area = ft.TextField(
            label="质因数分解", multiline=True, min_lines=3, max_lines=8,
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
        input_card = self._make_card("输入数字", ft.Column([
            ft.Text("输入多个正整数（用逗号或空格分隔）", size=12,
                    color=ft.Colors.BLUE_GREY_500),
            ft.Row([
                self.numbers_field,
                ft.ElevatedButton("计算", icon=ft.Icons.CALCULATE,
                                   bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                   on_click=self._on_calc),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=6))

        gcd_card = self._make_card("最大公约数 GCD", self.gcd_result)
        lcm_card = self._make_card("最小公倍数 LCM", self.lcm_result)

        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self._on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self._on_clear)
        btn_row = ft.Row([btn_copy, btn_clear], spacing=8, alignment=ft.MainAxisAlignment.END)

        steps_card = self._make_card("辗转相除法步骤", self.steps_area)
        factor_card = self._make_card("质因数分解", self.factor_area)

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
                        ft.Text("最大公约数计算器", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    input_card, gcd_card, lcm_card, btn_row, steps_card, factor_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_calc(self, e):
        raw = (self.numbers_field.value or '').strip()
        if not raw:
            self._show_status("请输入数字", success=False)
            return

        # 支持逗号和空格分隔
        parts = raw.replace(',', ' ').split()
        try:
            numbers = [int(p) for p in parts]
        except ValueError:
            self._show_status("请输入有效的正整数", success=False)
            return

        if any(n <= 0 for n in numbers):
            self._show_status("所有数字必须为正整数", success=False)
            return
        if len(numbers) < 2:
            self._show_status("至少输入两个数字", success=False)
            return

        g = gcd_multi(numbers)
        l = lcm_multi(numbers)

        self.gcd_result.value = f"GCD({', '.join(map(str, numbers))}) = {_fmt(g)}"
        self.lcm_result.value = f"LCM({', '.join(map(str, numbers))}) = {_fmt(l)}"

        # 辗转相除法步骤（展示前两对）
        all_steps = []
        for i in range(len(numbers) - 1):
            a, b = numbers[i], numbers[i + 1]
            all_steps.append(f"── GCD({a}, {b}) ──")
            all_steps.extend(gcd_steps(a, b))
            if i < len(numbers) - 2:
                all_steps.append("")
        self.steps_area.value = '\n'.join(all_steps)

        # 质因数分解
        factor_lines = []
        for n in numbers:
            f = factorize(n)
            if f:
                expr = ' × '.join(f"{p}" + (f"^{e}" if e > 1 else "") for p, e in sorted(f.items()))
                factor_lines.append(f"{_fmt(n)} = {expr}")
            else:
                factor_lines.append(f"{_fmt(n)} = 1")
        self.factor_area.value = '\n'.join(factor_lines)

        self._show_status(f"GCD={_fmt(g)}，LCM={_fmt(l)}")

    def _on_copy(self, e):
        parts = []
        if self.gcd_result.value:
            parts.append(self.gcd_result.value)
        if self.lcm_result.value:
            parts.append(self.lcm_result.value)
        if not parts:
            self._show_status("没有可复制的内容", success=False)
            return
        self.page.set_clipboard('\n'.join(parts))
        self._show_status("已复制到剪贴板")

    def _on_clear(self, e):
        self.numbers_field.value = ""
        self.gcd_result.value = ""
        self.lcm_result.value = ""
        self.steps_area.value = ""
        self.factor_area.value = ""
        self._show_status("已清空")

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    GCDLCMApp(page)


if __name__ == "__main__":
    ft.app(target=main)
