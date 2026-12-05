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


def solve_linear(a: float, b: float) -> str:
    """求解 ax + b = 0，返回解题过程和结果。"""
    lines = [f"方程：{a}x + {b} = 0"]
    if a == 0:
        if b == 0:
            lines.append("0 = 0，方程有无穷多解")
        else:
            lines.append(f"{b} = 0，矛盾，方程无解")
    else:
        x = -b / a
        lines.append(f"移项：{a}x = {-b}")
        lines.append(f"两边除以 {a}：x = {-b}/{a}")
        lines.append(f"x = {_fmt(x)}")
    return '\n'.join(lines)


def solve_quadratic(a: float, b: float, c: float) -> str:
    """求解 ax² + bx + c = 0，返回解题过程和结果。"""
    lines = [f"方程：{a}x² + {b}x + {c} = 0"]
    if a == 0:
        lines.append("a=0，退化为一次方程")
        lines.append(solve_linear(b, c))
        return '\n'.join(lines)

    discriminant = b * b - 4 * a * c
    lines.append(f"判别式 Δ = b² - 4ac = {b}² - 4×{a}×{c} = {_fmt(discriminant)}")

    if discriminant > 0:
        sqrt_d = math.sqrt(discriminant)
        x1 = (-b + sqrt_d) / (2 * a)
        x2 = (-b - sqrt_d) / (2 * a)
        lines.append(f"Δ > 0，有两个不等实数根：")
        lines.append(f"x₁ = (-{b} + √{_fmt(discriminant)}) / (2×{a}) = {_fmt(x1)}")
        lines.append(f"x₂ = (-{b} - √{_fmt(discriminant)}) / (2×{a}) = {_fmt(x2)}")
    elif discriminant == 0:
        x = -b / (2 * a)
        lines.append(f"Δ = 0，有两个相等实数根：")
        lines.append(f"x₁ = x₂ = -{b} / (2×{a}) = {_fmt(x)}")
    else:
        real = -b / (2 * a)
        imag = math.sqrt(-discriminant) / (2 * a)
        lines.append(f"Δ < 0，无实数根，有两个共轭复数根：")
        lines.append(f"x₁ = {_fmt(real)} + {_fmt(abs(imag))}i")
        lines.append(f"x₂ = {_fmt(real)} - {_fmt(abs(imag))}i")
    return '\n'.join(lines)


def _fmt(v: float) -> str:
    """格式化数值：整数去掉小数点。"""
    if v == int(v):
        return str(int(v))
    return f"{v:.6g}"


class EquationSolverApp:
    """方程求解器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "方程求解器"
        page.window.width = 680
        page.window.height = 720
        page.window.min_width = 520
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 一次方程系数
        self.la = ft.TextField(label="a", value="2", width=100, border_radius=8,
                                content_padding=8, text_size=14,
                                keyboard_type=ft.KeyboardType.NUMBER)
        self.lb = ft.TextField(label="b", value="-6", width=100, border_radius=8,
                                content_padding=8, text_size=14,
                                keyboard_type=ft.KeyboardType.NUMBER)

        # 二次方程系数
        self.qa = ft.TextField(label="a", value="1", width=100, border_radius=8,
                                content_padding=8, text_size=14,
                                keyboard_type=ft.KeyboardType.NUMBER)
        self.qb = ft.TextField(label="b", value="-5", width=100, border_radius=8,
                                content_padding=8, text_size=14,
                                keyboard_type=ft.KeyboardType.NUMBER)
        self.qc = ft.TextField(label="c", value="6", width=100, border_radius=8,
                                content_padding=8, text_size=14,
                                keyboard_type=ft.KeyboardType.NUMBER)

        self.result_area = ft.TextField(
            label="求解结果", multiline=True, min_lines=5, max_lines=15,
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
        linear_card = self._make_card("一次方程 ax + b = 0", ft.Column([
            ft.Row([
                ft.Text("a ="), self.la,
                ft.Text("b ="), self.lb,
                ft.ElevatedButton("求解", icon=ft.Icons.PLAY_ARROW,
                                   bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                   on_click=self._on_solve_linear),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8))

        quad_card = self._make_card("二次方程 ax² + bx + c = 0", ft.Column([
            ft.Row([
                ft.Text("a ="), self.qa,
                ft.Text("b ="), self.qb,
                ft.Text("c ="), self.qc,
                ft.ElevatedButton("求解", icon=ft.Icons.PLAY_ARROW,
                                   bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                   on_click=self._on_solve_quadratic),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True),
        ], spacing=8))

        result_card = self._make_card("求解过程", self.result_area)

        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self._on_copy)
        btn_row = ft.Row([btn_copy], alignment=ft.MainAxisAlignment.END)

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
                        ft.Text("方程求解器", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    linear_card, quad_card, result_card, btn_row,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _parse_float(self, field, name):
        try:
            return float(field.value or "0")
        except ValueError:
            raise ValueError(f"系数 {name} 无效")

    def _on_solve_linear(self, e):
        try:
            a = self._parse_float(self.la, 'a')
            b = self._parse_float(self.lb, 'b')
        except ValueError as err:
            self._show_status(str(err), success=False)
            return
        result = solve_linear(a, b)
        self.result_area.value = result
        self._show_status("一次方程求解完成")

    def _on_solve_quadratic(self, e):
        try:
            a = self._parse_float(self.qa, 'a')
            b = self._parse_float(self.qb, 'b')
            c = self._parse_float(self.qc, 'c')
        except ValueError as err:
            self._show_status(str(err), success=False)
            return
        result = solve_quadratic(a, b, c)
        self.result_area.value = result
        self._show_status("二次方程求解完成")

    def _on_copy(self, e):
        text = (self.result_area.value or '').strip()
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
    EquationSolverApp(page)


if __name__ == "__main__":
    ft.app(target=main)
