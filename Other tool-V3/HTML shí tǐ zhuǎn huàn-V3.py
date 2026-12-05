# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import html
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


class HTMLEntityToolApp:
    """HTML 实体转换 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "HTML 实体转换"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 转换模式
        self.mode_group = ft.RadioGroup(
            value="encode",
            content=ft.Row([
                ft.Radio(value="encode", label="编码 (文本 → HTML 实体)"),
                ft.Radio(value="decode", label="解码 (HTML 实体 → 文本)"),
            ], spacing=16),
        )

        # 选项
        self.chk_quote = ft.Checkbox(value=True, label="转换引号 (\" → &quot;)")

        # 输入输出区域
        self.input_area = ft.TextField(
            label="输入内容",
            multiline=True,
            min_lines=5,
            max_lines=8,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要转换的文本...",
        )

        self.output_area = ft.TextField(
            label="输出结果",
            multiline=True,
            min_lines=5,
            max_lines=8,
            read_only=True,
            text_size=13,
            content_padding=10,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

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
        # 模式设置卡片
        mode_card = self._make_card("转换模式", 
            ft.Column([self.mode_group, self.chk_quote], spacing=8)
        )

        # 输入卡片
        input_card = self._make_card("输入内容", self.input_area)

        # 按钮行
        btn_convert = ft.ElevatedButton(
            "转换", icon=ft.Icons.TRANSFORM,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_convert,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_swap = ft.OutlinedButton("输入→输出", icon=ft.Icons.SWAP_VERT,
                                      on_click=self.on_swap)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_convert, btn_copy, btn_swap, btn_clear], spacing=8, wrap=True)

        # 输出卡片
        output_card = self._make_card("输出结果", self.output_area)

        # 常用实体参考
        ref_text = ft.Text(
            "常用实体：&amp;(&) &lt;(<) &gt;(>) &quot;(\") &#39;(') &nbsp;(空格)",
            size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family,
        )
        ref_card = self._make_card("参考", ref_text)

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
                    mode_card,
                    input_card,
                    button_row,
                    output_card,
                    ref_card,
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

    def on_convert(self, e):
        """执行转换"""
        text = self.input_area.value or ""
        if not text:
            self.show_status("请输入要转换的内容", success=False)
            return

        mode = self.mode_group.value

        try:
            if mode == "encode":
                # 编码为 HTML 实体
                result = html.escape(text, quote=self.chk_quote.value)
                self.output_area.value = result
                self.show_status("编码完成", success=True)
            else:
                # 解码 HTML 实体
                result = html.unescape(text)
                self.output_area.value = result
                self.show_status("解码完成", success=True)
        except Exception as ex:
            self.show_status(f"转换失败：{ex}", success=False)

    def on_copy(self, e):
        """复制结果到剪贴板"""
        result = (self.output_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_swap(self, e):
        """将输出内容移到输入"""
        result = self.output_area.value or ""
        if not result:
            self.show_status("输出为空", success=False)
            return
        self.input_area.value = result
        self.output_area.value = ""
        self.show_status("已将输出移至输入", success=True)

    def on_clear(self, e):
        """清空所有"""
        self.input_area.value = ""
        self.output_area.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    HTMLEntityToolApp(page)


if __name__ == "__main__":
    ft.app(target=main)
