# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import re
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


class RegexTesterApp:
    """正则表达式测试 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "正则表达式测试"
        page.window.width = 820
        page.window.height = 750
        page.window.min_width = 640
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 正则表达式输入
        self.pattern_field = ft.TextField(
            label="正则表达式",
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="例如：\\d+ 或 [a-zA-Z]+",
            on_change=self._on_pattern_change,
        )

        # 标志位复选框
        self.chk_ignorecase = ft.Checkbox(value=True, label="IGNORECASE (忽略大小写)")
        self.chk_multiline = ft.Checkbox(value=False, label="MULTILINE (多行模式)")
        self.chk_dotall = ft.Checkbox(value=False, label="DOTALL (. 匹配换行)")

        # 测试字符串
        self.test_area = ft.TextField(
            label="测试字符串",
            multiline=True,
            min_lines=4,
            max_lines=8,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要测试的文本...",
            on_change=self._on_pattern_change,
        )

        # 匹配方法
        self.method_combo = ft.Dropdown(
            label="匹配方法",
            value="findall",
            options=[
                ft.dropdown.Option("findall"),
                ft.dropdown.Option("finditer"),
                ft.dropdown.Option("search"),
                ft.dropdown.Option("match"),
                ft.dropdown.Option("sub (替换)"),
            ],
            text_size=13,
            border_radius=8,
            width=160,
        )

        # 替换文本（仅 sub 方法使用）
        self.replace_field = ft.TextField(
            label="替换文本 (sub)",
            text_size=13,
            content_padding=10,
            border_radius=8,
            width=200,
            hint_text="替换为...",
        )

        # 结果区域
        self.result_area = ft.TextField(
            label="匹配结果",
            multiline=True,
            min_lines=6,
            max_lines=12,
            read_only=True,
            text_size=13,
            content_padding=10,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        self.match_count_text = ft.Text("匹配数：0", size=13, weight=ft.FontWeight.BOLD,
                                         font_family=self.font_family)

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        # 正则输入卡片
        pattern_card = self._make_card("正则表达式", self.pattern_field)

        # 标志位卡片
        flags_row = ft.Row([
            self.chk_ignorecase, self.chk_multiline, self.chk_dotall,
        ], spacing=16)
        flags_card = self._make_card("匹配标志", flags_row)

        # 测试字符串卡片
        test_card = self._make_card("测试字符串", self.test_area)

        # 方法设置卡片
        method_row = ft.Row([
            self.method_combo,
            self.replace_field,
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        method_card = self._make_card("匹配设置", method_row)

        # 按钮行
        btn_test = ft.ElevatedButton(
            "执行匹配", icon=ft.Icons.PLAY_ARROW,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_test,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_test, btn_copy, btn_clear], spacing=8, wrap=True)

        # 结果卡片
        result_header = ft.Row([
            ft.Text("匹配结果", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
            self.match_count_text,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

        result_container = ft.Container(
            content=ft.Column([result_header, self.result_area], spacing=8),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

        # 状态栏
        status_bar = ft.Container(
            content=self.status_text,
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([
                    pattern_card,
                    flags_card,
                    test_card,
                    method_card,
                    button_row,
                    result_container,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12,
                expand=True,
            ),
        )
        self.page.add(status_bar)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def _get_flags(self):
        """获取正则标志"""
        flags = 0
        if self.chk_ignorecase.value:
            flags |= re.IGNORECASE
        if self.chk_multiline.value:
            flags |= re.MULTILINE
        if self.chk_dotall.value:
            flags |= re.DOTALL
        return flags

    def _on_pattern_change(self, e):
        """实时匹配（可选）"""
        pass  # 为了性能不自动匹配，用户点击按钮执行

    def on_test(self, e):
        """执行正则匹配"""
        pattern = (self.pattern_field.value or "").strip()
        test_str = self.test_area.value or ""

        if not pattern:
            self.show_status("请输入正则表达式", success=False)
            return
        if not test_str:
            self.show_status("请输入测试字符串", success=False)
            return

        try:
            flags = self._get_flags()
            compiled = re.compile(pattern, flags)
            method = self.method_combo.value

            if method == "findall":
                matches = compiled.findall(test_str)
                self.match_count_text.value = f"匹配数：{len(matches)}"
                lines = []
                for i, m in enumerate(matches, 1):
                    if isinstance(m, tuple):
                        lines.append(f"[{i}] 分组：{m}")
                    else:
                        lines.append(f"[{i}] {m!r}")
                self.result_area.value = "\n".join(lines) if lines else "无匹配结果"

            elif method == "finditer":
                matches = list(compiled.finditer(test_str))
                self.match_count_text.value = f"匹配数：{len(matches)}"
                lines = []
                for i, m in enumerate(matches, 1):
                    start, end = m.span()
                    text = m.group()
                    groups = m.groups()
                    line = f"[{i}] {text!r}  位置：({start}, {end})"
                    if groups:
                        line += f"  分组：{groups}"
                    lines.append(line)
                self.result_area.value = "\n".join(lines) if lines else "无匹配结果"

            elif method == "search":
                m = compiled.search(test_str)
                if m:
                    start, end = m.span()
                    self.match_count_text.value = "匹配数：1"
                    self.result_area.value = (
                        f"匹配文本：{m.group()!r}\n"
                        f"位置：({start}, {end})\n"
                        f"分组：{m.groups() or '无'}"
                    )
                else:
                    self.match_count_text.value = "匹配数：0"
                    self.result_area.value = "无匹配结果"

            elif method == "match":
                m = compiled.match(test_str)
                if m:
                    self.match_count_text.value = "匹配数：1"
                    self.result_area.value = (
                        f"匹配文本：{m.group()!r}\n"
                        f"位置：{m.span()}\n"
                        f"分组：{m.groups() or '无'}"
                    )
                else:
                    self.match_count_text.value = "匹配数：0"
                    self.result_area.value = "字符串开头不匹配该模式"

            elif method == "sub (替换)":
                replacement = self.replace_field.value or ""
                result, count = compiled.subn(replacement, test_str)
                self.match_count_text.value = f"替换次数：{count}"
                self.result_area.value = result if result else "替换结果为空"

            self.show_status("匹配完成", success=True)

        except re.error as ex:
            self.match_count_text.value = "匹配数：--"
            self.result_area.value = f"正则表达式错误：{ex}"
            self.show_status(f"正则错误：{ex}", success=False)
        except Exception as ex:
            self.match_count_text.value = "匹配数：--"
            self.result_area.value = f"执行错误：{ex}"
            self.show_status(f"错误：{ex}", success=False)

    def on_copy(self, e):
        result = (self.result_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        self.pattern_field.value = ""
        self.test_area.value = ""
        self.result_area.value = ""
        self.match_count_text.value = "匹配数：0"
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    RegexTesterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
