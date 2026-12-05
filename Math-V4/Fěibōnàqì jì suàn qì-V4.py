# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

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


def fibonacci_sequence(n: int) -> list[int]:
    """生成前 n 项斐波那契数列（F1=1, F2=1, F3=2, ...）。"""
    if n <= 0:
        return []
    if n == 1:
        return [1]
    seq = [1, 1]
    for _ in range(2, n):
        seq.append(seq[-1] + seq[-2])
    return seq


def fibonacci_nth(n: int) -> int:
    """返回第 n 项斐波那契数。"""
    if n <= 0:
        return 0
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


class FibonacciApp:
    """斐波那契计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "斐波那契计算器"
        page.window.width = 680
        page.window.height = 700
        page.window.min_width = 500
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.term_field = ft.TextField(
            label="项数 N", hint_text="输入正整数",
            width=160, border_radius=8, content_padding=10, text_size=14,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.nth_field = ft.TextField(
            label="查看第 N 项", hint_text="输入项号",
            width=160, border_radius=8, content_padding=10, text_size=14,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.nth_result = ft.Text("", size=14, weight=ft.FontWeight.BOLD,
                                   font_family=self.font_family)

        self.seq_area = ft.TextField(
            label="斐波那契数列", multiline=True, min_lines=6, max_lines=15,
            read_only=True, text_size=13, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.sum_text = ft.Text("", size=13, color=ft.Colors.BLUE_GREY_700,
                                 font_family=self.font_family)
        self.ratio_text = ft.Text("", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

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
        gen_card = self._make_card("生成数列", ft.Column([
            ft.Row([
                self.term_field,
                ft.ElevatedButton("生成", icon=ft.Icons.PLAY_ARROW,
                                   bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                   on_click=self._on_generate),
                ft.OutlinedButton("复制", icon=ft.Icons.COPY_ALL,
                                   on_click=self._on_copy),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8))

        nth_card = self._make_card("查看第N项", ft.Column([
            ft.Row([
                self.nth_field,
                ft.ElevatedButton("计算", icon=ft.Icons.SEARCH,
                                   bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                   on_click=self._on_nth),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.nth_result,
        ], spacing=8))

        result_card = self._make_card("数列结果", ft.Column([
            self.seq_area,
            self.sum_text,
            self.ratio_text,
        ], spacing=6))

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
                        ft.Icon(ft.Icons.FUNCTIONS, size=32, color=ft.Colors.BLUE),
                        ft.Text("斐波那契计算器", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    gen_card, nth_card, result_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_generate(self, e):
        raw = (self.term_field.value or '').strip()
        if not raw:
            self._show_status("请输入项数", success=False)
            return
        try:
            n = int(raw)
            if n < 1 or n > 500:
                self._show_status("项数范围：1-500", success=False)
                return
        except ValueError:
            self._show_status("请输入有效的正整数", success=False)
            return

        seq = fibonacci_sequence(n)
        lines = []
        for i, val in enumerate(seq):
            lines.append(f"F({i + 1}) = {val}")
        self.seq_area.value = '\n'.join(lines)

        total = sum(seq)
        self.sum_text.value = f"前 {n} 项之和：{total}"

        if n >= 2:
            ratio = seq[-1] / seq[-2] if seq[-2] != 0 else 0
            golden = (1 + 5 ** 0.5) / 2
            self.ratio_text.value = (
                f"末两项比值：F({n})/F({n - 1}) = {ratio:.10f}  "
                f"（黄金比例 φ ≈ {golden:.10f}）"
            )
        else:
            self.ratio_text.value = ""

        self._show_status(f"已生成前 {n} 项斐波那契数列")

    def _on_nth(self, e):
        raw = (self.nth_field.value or '').strip()
        if not raw:
            self._show_status("请输入项号", success=False)
            return
        try:
            n = int(raw)
            if n < 1 or n > 10000:
                self._show_status("项号范围：1-10000", success=False)
                return
        except ValueError:
            self._show_status("请输入有效的正整数", success=False)
            return

        val = fibonacci_nth(n)
        val_str = str(val)
        if len(val_str) > 200:
            display = val_str[:100] + f"...（共{len(val_str)}位数字）"
        else:
            display = val_str
        self.nth_result.value = f"F({n}) = {display}"
        self.nth_result.color = ft.Colors.BLUE_700
        self._show_status(f"已计算第 {n} 项")

    def _on_copy(self, e):
        text = (self.seq_area.value or '').strip()
        if not text:
            self._show_status("没有可复制的内容", success=False)
            return
        self.page.set_clipboard(text)
        self._show_status("已复制到剪贴板")

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    FibonacciApp(page)


if __name__ == "__main__":
    ft.app(target=main)
