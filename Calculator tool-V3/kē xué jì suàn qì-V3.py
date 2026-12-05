# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import math
import ast
import operator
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


# 允许的数学函数白名单
_MATH_FUNCS = {
    'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
    'asin': math.asin, 'acos': math.acos, 'atan': math.atan,
    'log': math.log10, 'ln': math.log, 'sqrt': math.sqrt,
    'abs': abs, 'factorial': math.factorial,
}
_MATH_CONSTS = {'pi': math.pi, 'e': math.e}
_BIN_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node):
    """递归解析 AST 节点，仅允许白名单操作"""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _MATH_CONSTS:
        return _MATH_CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fname = node.func.id
        if fname in _MATH_FUNCS:
            args = [_eval_node(a) for a in node.args]
            return _MATH_FUNCS[fname](*args)
    raise ValueError(f"不允许的操作：{ast.dump(node)}")


def safe_eval(expr: str) -> str:
    """使用 AST 安全计算数学表达式，不使用 eval"""
    expr = expr.replace('^', '**')
    expr = expr.replace('×', '*').replace('÷', '/')
    try:
        tree = ast.parse(expr, mode='eval')
        result = _eval_node(tree)
        if isinstance(result, float):
            if result == int(result) and abs(result) < 1e15:
                return str(int(result))
            return f"{result:.10g}"
        return str(result)
    except ZeroDivisionError:
        return "错误：除数不能为零"
    except (ValueError, TypeError, SyntaxError):
        return "错误：表达式无效"


class ScientificCalculatorApp:
    """科学计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "科学计算器"
        page.window.width = 520
        page.window.height = 700
        page.window.min_width = 420
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.expr_field = ft.TextField(
            label="表达式", multiline=False, value="",
            text_size=18, content_padding=12, border_radius=8,
            read_only=True, text_align=ft.TextAlign.RIGHT,
            bgcolor=ft.Colors.WHITE,
        )
        self.result_text = ft.Text("0", size=28, weight=ft.FontWeight.BOLD,
                                    font_family=self.font_family, color=ft.Colors.BLUE_GREY_800,
                                    text_align=ft.TextAlign.RIGHT, width=440)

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

    def _make_btn(self, text, on_click, color=None, width=80, height=44):
        bg = color or ft.Colors.GREY_200
        fg = ft.Colors.WHITE if color else ft.Colors.BLUE_GREY_800
        return ft.ElevatedButton(
            text, width=width, height=height,
            bgcolor=bg, color=fg,
            on_click=on_click,
            style=ft.ButtonStyle(padding=ft.Padding(4, 4, 4, 4)),
        )

    def _build_ui(self):
        display_card = self._make_card("计算器", ft.Column([
            self.expr_field, self.result_text,
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.END))

        # 科学函数行
        sci_row1 = ft.Row([
            self._make_btn("sin", lambda e: self._append("sin(")),
            self._make_btn("cos", lambda e: self._append("cos(")),
            self._make_btn("tan", lambda e: self._append("tan(")),
            self._make_btn("log", lambda e: self._append("log(")),
            self._make_btn("ln", lambda e: self._append("ln(")),
            self._make_btn("√", lambda e: self._append("sqrt(")),
        ], spacing=4, wrap=True)

        sci_row2 = ft.Row([
            self._make_btn("π", lambda e: self._append("pi")),
            self._make_btn("e", lambda e: self._append("e")),
            self._make_btn("n!", lambda e: self._append("factorial(")),
            self._make_btn("^", lambda e: self._append("^")),
            self._make_btn("(", lambda e: self._append("(")),
            self._make_btn(")", lambda e: self._append(")")),
        ], spacing=4, wrap=True)

        sci_card = self._make_card("科学函数", ft.Column([sci_row1, sci_row2], spacing=4))

        # 数字键盘
        def num_row(btns):
            return ft.Row(btns, spacing=4)

        row789 = num_row([
            self._make_btn("7", lambda e: self._append("7"), width=80),
            self._make_btn("8", lambda e: self._append("8"), width=80),
            self._make_btn("9", lambda e: self._append("9"), width=80),
            self._make_btn("÷", lambda e: self._append("÷"), ft.Colors.ORANGE, width=80),
            self._make_btn("C", self._on_clear, ft.Colors.RED, width=80),
        ])
        row456 = num_row([
            self._make_btn("4", lambda e: self._append("4"), width=80),
            self._make_btn("5", lambda e: self._append("5"), width=80),
            self._make_btn("6", lambda e: self._append("6"), width=80),
            self._make_btn("×", lambda e: self._append("×"), ft.Colors.ORANGE, width=80),
            self._make_btn("⌫", self._on_backspace, ft.Colors.RED_300, width=80),
        ])
        row123 = num_row([
            self._make_btn("1", lambda e: self._append("1"), width=80),
            self._make_btn("2", lambda e: self._append("2"), width=80),
            self._make_btn("3", lambda e: self._append("3"), width=80),
            self._make_btn("-", lambda e: self._append("-"), ft.Colors.ORANGE, width=80),
            self._make_btn("=", self._on_equals, ft.Colors.BLUE_600, width=80),
        ])
        row0dot = num_row([
            self._make_btn("0", lambda e: self._append("0"), width=80),
            self._make_btn(".", lambda e: self._append("."), width=80),
            self._make_btn("00", lambda e: self._append("00"), width=80),
            self._make_btn("+", lambda e: self._append("+"), ft.Colors.ORANGE, width=80),
            self._make_btn("复制", self._on_copy, ft.Colors.TEAL, width=80),
        ])

        numpad_card = self._make_card("数字键盘", ft.Column([row789, row456, row123, row0dot], spacing=4))

        self.page.add(
            ft.Container(
                content=ft.Column([display_card, sci_card, numpad_card], spacing=8,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _append(self, text):
        self.expr_field.value = (self.expr_field.value or "") + text
        self.page.update()

    def _on_clear(self, e):
        self.expr_field.value = ""
        self.result_text.value = "0"
        self.page.update()

    def _on_backspace(self, e):
        val = self.expr_field.value or ""
        self.expr_field.value = val[:-1] if val else ""
        self.page.update()

    def _on_equals(self, e):
        expr = self.expr_field.value or ""
        if not expr.strip():
            return
        result = safe_eval(expr)
        self.result_text.value = result
        self.page.update()

    def _on_copy(self, e):
        val = self.result_text.value or "0"
        self.page.set_clipboard(val)
        self.page.snack_bar = ft.SnackBar(
            ft.Text("结果已复制", font_family=self.font_family),
            bgcolor=ft.Colors.GREEN, open=True,
        )
        self.page.update()

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    ScientificCalculatorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
