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


# ── 矩阵运算函数 ──
def mat_add(a, b):
    return [[a[i][j] + b[i][j] for j in range(len(a[0]))] for i in range(len(a))]

def mat_sub(a, b):
    return [[a[i][j] - b[i][j] for j in range(len(a[0]))] for i in range(len(a))]

def mat_mul(a, b):
    rows_a, cols_a = len(a), len(a[0])
    rows_b, cols_b = len(b), len(b[0])
    if cols_a != rows_b:
        raise ValueError(f"矩阵A列数({cols_a}) ≠ 矩阵B行数({rows_b})，无法相乘")
    result = [[0] * cols_b for _ in range(rows_a)]
    for i in range(rows_a):
        for j in range(cols_b):
            for k in range(cols_a):
                result[i][j] += a[i][k] * b[k][j]
    return result

def mat_transpose(a):
    rows, cols = len(a), len(a[0])
    return [[a[i][j] for i in range(rows)] for j in range(cols)]

def mat_determinant(a):
    """计算方阵行列式（递归展开）。"""
    n = len(a)
    if n == 1:
        return a[0][0]
    if n == 2:
        return a[0][0] * a[1][1] - a[0][1] * a[1][0]
    det = 0
    for j in range(n):
        minor = [[a[i][k] for k in range(n) if k != j] for i in range(1, n)]
        det += ((-1) ** j) * a[0][j] * mat_determinant(minor)
    return det

def fmt_val(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)

def fmt_matrix(m):
    if not m:
        return ""
    lines = []
    for row in m:
        lines.append("  ".join(fmt_val(v) for v in row))
    return "\n".join(lines)


class MatrixCalcApp:
    """矩阵运算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "矩阵运算器"
        page.window.width = 720
        page.window.height = 780
        page.window.min_width = 560
        page.window.min_height = 600
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.size_selector = ft.Dropdown(
            label="矩阵维度", value="3", width=100, text_size=13,
            content_padding=8, border_radius=8,
            options=[ft.dropdown.Option(str(i), f"{i}×{i}") for i in range(2, 5)],
            on_change=self._on_size_change,
        )
        self.size = 3
        self.fields_a: list[list[ft.TextField]] = []
        self.fields_b: list[list[ft.TextField]] = []
        self.result_text = ft.Text("", size=14, font_family=self.font_family,
                                    weight=ft.FontWeight.BOLD)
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

    def _make_field(self, default="0"):
        return ft.TextField(
            value=default, width=60, text_size=13, content_padding=6,
            border_radius=6, text_align=ft.TextAlign.CENTER,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

    def _build_grid(self, size, default="0"):
        fields = []
        rows = []
        for i in range(size):
            row_fields = []
            for j in range(size):
                f = self._make_field(default)
                row_fields.append(f)
            fields.append(row_fields)
            rows.append(ft.Row(row_fields, spacing=4))
        return fields, ft.Column(rows, spacing=4)

    def _build_ui(self):
        self.fields_a, grid_a = self._build_grid(self.size)
        self.fields_b, grid_b = self._build_grid(self.size)

        size_card = self._make_card("矩阵维度", ft.Row([
            self.size_selector,
            ft.ElevatedButton("清空", icon=ft.Icons.CLEAR,
                               on_click=self._on_clear),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        self.mat_a_container = grid_a
        self.mat_b_container = grid_b
        card_a = self._make_card("矩阵 A", self.mat_a_container)
        card_b = self._make_card("矩阵 B", self.mat_b_container)

        btn_add = ft.ElevatedButton("A + B", on_click=self._on_add,
                                     bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE)
        btn_sub = ft.ElevatedButton("A - B", on_click=self._on_sub,
                                     bgcolor=ft.Colors.BLUE_400, color=ft.Colors.WHITE)
        btn_mul = ft.ElevatedButton("A × B", on_click=self._on_mul,
                                     bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE)
        btn_ta = ft.OutlinedButton("Aᵀ 转置", on_click=self._on_trans_a)
        btn_tb = ft.OutlinedButton("Bᵀ 转置", on_click=self._on_trans_b)
        btn_det_a = ft.OutlinedButton("|A| 行列式", on_click=self._on_det_a)
        btn_det_b = ft.OutlinedButton("|B| 行列式", on_click=self._on_det_b)

        ops_card = self._make_card("运算", ft.Column([
            ft.Row([btn_add, btn_sub, btn_mul], spacing=8, wrap=True),
            ft.Row([btn_ta, btn_tb, btn_det_a, btn_det_b], spacing=8, wrap=True),
        ], spacing=8))

        result_card = self._make_card("运算结果", self.result_text)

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
                        ft.Icon(ft.Icons.GRID_ON, size=32, color=ft.Colors.BLUE),
                        ft.Text("矩阵运算器", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    size_card,
                    ft.Row([card_a, card_b], spacing=10, vertical_alignment=ft.CrossAxisAlignment.START),
                    ops_card, result_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_size_change(self, e):
        self.size = int(self.size_selector.value)
        self.fields_a, grid_a = self._build_grid(self.size)
        self.fields_b, grid_b = self._build_grid(self.size)
        self.mat_a_container.content = grid_a
        self.mat_b_container.content = grid_b
        self.result_text.value = ""
        self.page.update()

    def _read_matrix(self, fields):
        matrix = []
        for row in fields:
            vals = []
            for f in row:
                try:
                    vals.append(float(f.value or "0"))
                except ValueError:
                    raise ValueError(f"无效数值：{f.value}")
            matrix.append(vals)
        return matrix

    def _on_clear(self, e):
        for fields in [self.fields_a, self.fields_b]:
            for row in fields:
                for f in row:
                    f.value = "0"
                    f.update()
        self.result_text.value = ""
        self._show_status("已清空")

    def _on_add(self, e):
        try:
            a = self._read_matrix(self.fields_a)
            b = self._read_matrix(self.fields_b)
            result = mat_add(a, b)
            self.result_text.value = f"A + B =\n{fmt_matrix(result)}"
            self._show_status("矩阵加法完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_sub(self, e):
        try:
            a = self._read_matrix(self.fields_a)
            b = self._read_matrix(self.fields_b)
            result = mat_sub(a, b)
            self.result_text.value = f"A - B =\n{fmt_matrix(result)}"
            self._show_status("矩阵减法完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_mul(self, e):
        try:
            a = self._read_matrix(self.fields_a)
            b = self._read_matrix(self.fields_b)
            result = mat_mul(a, b)
            self.result_text.value = f"A × B =\n{fmt_matrix(result)}"
            self._show_status("矩阵乘法完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_trans_a(self, e):
        try:
            a = self._read_matrix(self.fields_a)
            result = mat_transpose(a)
            self.result_text.value = f"Aᵀ =\n{fmt_matrix(result)}"
            self._show_status("A 转置完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_trans_b(self, e):
        try:
            b = self._read_matrix(self.fields_b)
            result = mat_transpose(b)
            self.result_text.value = f"Bᵀ =\n{fmt_matrix(result)}"
            self._show_status("B 转置完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_det_a(self, e):
        try:
            a = self._read_matrix(self.fields_a)
            d = mat_determinant(a)
            self.result_text.value = f"|A| = {fmt_val(d)}"
            self._show_status("A 行列式计算完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _on_det_b(self, e):
        try:
            b = self._read_matrix(self.fields_b)
            d = mat_determinant(b)
            self.result_text.value = f"|B| = {fmt_val(d)}"
            self._show_status("B 行列式计算完成")
        except Exception as err:
            self._show_status(f"运算出错：{err}", success=False)

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    MatrixCalcApp(page)


if __name__ == "__main__":
    ft.app(target=main)
