# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import hashlib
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


class TextHashToolApp:
    """文本哈希计算 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "文本哈希计算"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 输入区域
        self.input_area = ft.TextField(
            label="输入文本",
            multiline=True,
            min_lines=6,
            max_lines=10,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要计算哈希的文本...",
        )

        # 哈希算法选择
        self.chk_md5 = ft.Checkbox(value=True, label="MD5")
        self.chk_sha1 = ft.Checkbox(value=True, label="SHA1")
        self.chk_sha256 = ft.Checkbox(value=True, label="SHA256")
        self.chk_sha512 = ft.Checkbox(value=False, label="SHA512")

        # 结果显示
        self.result_md5 = ft.TextField(label="MD5", read_only=True, text_size=12, border_radius=8)
        self.result_sha1 = ft.TextField(label="SHA1", read_only=True, text_size=12, border_radius=8)
        self.result_sha256 = ft.TextField(label="SHA256", read_only=True, text_size=12, border_radius=8)
        self.result_sha512 = ft.TextField(label="SHA512", read_only=True, text_size=12, border_radius=8, multiline=True, min_lines=2, max_lines=3)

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
        # 输入卡片
        input_card = self._make_card("输入文本", self.input_area)

        # 算法选择卡片
        charset_col = ft.Column([
            ft.Row([self.chk_md5, self.chk_sha1], spacing=16),
            ft.Row([self.chk_sha256, self.chk_sha512], spacing=16),
        ], spacing=4)
        algo_card = self._make_card("哈希算法", charset_col)

        # 按钮行
        btn_calc = ft.ElevatedButton(
            "计算哈希", icon=ft.Icons.CALCULATE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_calculate,
        )
        btn_copy_all = ft.OutlinedButton("复制全部", icon=ft.Icons.COPY_ALL,
                                          on_click=self.on_copy_all)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_calc, btn_copy_all, btn_clear], spacing=8, wrap=True)

        # 结果卡片
        result_col = ft.Column([
            self.result_md5,
            self.result_sha1,
            self.result_sha256,
            self.result_sha512,
        ], spacing=8)
        result_card = self._make_card("计算结果", result_col)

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
                    input_card,
                    algo_card,
                    button_row,
                    result_card,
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

    def _copy_to_clipboard(self, text):
        """复制文本到剪贴板"""
        self.page.set_clipboard(text)

    def on_calculate(self, e):
        """计算文本的哈希值"""
        text = self.input_area.value or ""
        if not text:
            self.show_status("请输入要计算哈希的文本", success=False)
            return

        if not any([self.chk_md5.value, self.chk_sha1.value, 
                    self.chk_sha256.value, self.chk_sha512.value]):
            self.show_status("请至少选择一种哈希算法", success=False)
            return

        try:
            text_bytes = text.encode('utf-8')
            
            if self.chk_md5.value:
                self.result_md5.value = hashlib.md5(text_bytes).hexdigest()
                self.result_md5.visible = True
            else:
                self.result_md5.visible = False

            if self.chk_sha1.value:
                self.result_sha1.value = hashlib.sha1(text_bytes).hexdigest()
                self.result_sha1.visible = True
            else:
                self.result_sha1.visible = False

            if self.chk_sha256.value:
                self.result_sha256.value = hashlib.sha256(text_bytes).hexdigest()
                self.result_sha256.visible = True
            else:
                self.result_sha256.visible = False

            if self.chk_sha512.value:
                self.result_sha512.value = hashlib.sha512(text_bytes).hexdigest()
                self.result_sha512.visible = True
            else:
                self.result_sha512.visible = False

            self.show_status("哈希计算完成", success=True)
        except Exception as ex:
            self.show_status(f"计算失败：{ex}", success=False)

    def on_copy_all(self, e):
        """复制所有可见的哈希结果"""
        results = []
        if self.result_md5.visible and self.result_md5.value:
            results.append(f"MD5: {self.result_md5.value}")
        if self.result_sha1.visible and self.result_sha1.value:
            results.append(f"SHA1: {self.result_sha1.value}")
        if self.result_sha256.visible and self.result_sha256.value:
            results.append(f"SHA256: {self.result_sha256.value}")
        if self.result_sha512.visible and self.result_sha512.value:
            results.append(f"SHA512: {self.result_sha512.value}")

        if not results:
            self.show_status("没有可复制的结果", success=False)
            return

        self._copy_to_clipboard('\n'.join(results))
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        """清空所有输入和结果"""
        self.input_area.value = ""
        self.result_md5.value = ""
        self.result_sha1.value = ""
        self.result_sha256.value = ""
        self.result_sha512.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    TextHashToolApp(page)


if __name__ == "__main__":
    ft.app(target=main)
