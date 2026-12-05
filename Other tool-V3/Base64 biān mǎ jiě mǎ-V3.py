# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import base64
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


class Base64ToolApp:
    """Base64 编码解码 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "Base64 编码解码"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 编码选择
        self.encoding_combo = ft.Dropdown(
            label="编码方式",
            value="utf-8",
            options=[
                ft.dropdown.Option("utf-8"),
                ft.dropdown.Option("gbk"),
                ft.dropdown.Option("ascii"),
                ft.dropdown.Option("latin-1"),
            ],
            text_size=13,
            border_radius=8,
            width=150,
        )

        # 输入输出区域
        self.input_area = ft.TextField(
            label="输入内容",
            multiline=True,
            min_lines=5,
            max_lines=8,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要编码/解码的文本，或选择文件...",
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
        # 设置卡片
        settings_card = self._make_card("编码设置", self.encoding_combo)

        # 输入卡片
        input_card = self._make_card("输入内容", self.input_area)

        # 按钮行
        btn_encode = ft.ElevatedButton(
            "编码 (Encode)", icon=ft.Icons.LOCK,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_encode,
        )
        btn_decode = ft.ElevatedButton(
            "解码 (Decode)", icon=ft.Icons.LOCK_OPEN,
            bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
            on_click=self.on_decode,
        )
        btn_encode_file = ft.OutlinedButton(
            "编码文件", icon=ft.Icons.UPLOAD_FILE,
            on_click=self.on_encode_file,
        )
        btn_decode_file = ft.OutlinedButton(
            "解码到文件", icon=ft.Icons.DOWNLOAD,
            on_click=self.on_decode_file,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row(
            [btn_encode, btn_decode, btn_encode_file, btn_decode_file, btn_copy, btn_clear],
            spacing=8, wrap=True,
        )

        # 输出卡片
        output_card = self._make_card("输出结果", self.output_area)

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
                    settings_card,
                    input_card,
                    button_row,
                    output_card,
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

    def on_encode(self, e):
        """将输入文本编码为 Base64"""
        text = (self.input_area.value or "").strip()
        if not text:
            self.show_status("请输入要编码的内容", success=False)
            return
        try:
            encoding = self.encoding_combo.value or "utf-8"
            encoded = base64.b64encode(text.encode(encoding)).decode("ascii")
            self.output_area.value = encoded
            self.show_status(f"编码完成（{encoding}）", success=True)
        except Exception as ex:
            self.show_status(f"编码失败：{ex}", success=False)

    def on_decode(self, e):
        """将 Base64 解码为文本"""
        text = (self.input_area.value or "").strip()
        if not text:
            self.show_status("请输入要解码的 Base64 内容", success=False)
            return
        try:
            encoding = self.encoding_combo.value or "utf-8"
            decoded = base64.b64decode(text).decode(encoding)
            self.output_area.value = decoded
            self.show_status(f"解码完成（{encoding}）", success=True)
        except base64.binascii.Error:
            self.show_status("解码失败：输入不是有效的 Base64 字符串", success=False)
        except UnicodeDecodeError:
            self.show_status("解码失败：字节数据无法用所选编码解析", success=False)
        except Exception as ex:
            self.show_status(f"解码失败：{ex}", success=False)

    def on_encode_file(self, e):
        """选择文件并编码为 Base64"""
        def pick_result(result: ft.FilePickerResultEvent):
            if result.files:
                file_path = result.files[0].path
                try:
                    with open(file_path, "rb") as f:
                        data = f.read()
                    encoded = base64.b64encode(data).decode("ascii")
                    self.input_area.value = encoded
                    self.show_status(f"已加载文件：{result.files[0].name}", success=True)
                except Exception as ex:
                    self.show_status(f"读取文件失败：{ex}", success=False)

        picker = ft.FilePicker(on_result=pick_result)
        self.page.overlay.append(picker)
        picker.pick_files(allow_multiple=False)
        self.page.update()

    def on_decode_file(self, e):
        """将 Base64 解码并保存到文件"""
        text = (self.input_area.value or "").strip()
        if not text:
            self.show_status("请输入要解码的 Base64 内容", success=False)
            return

        def save_result(result: ft.FilePickerResultEvent):
            if result.path:
                try:
                    decoded = base64.b64decode(text)
                    with open(result.path, "wb") as f:
                        f.write(decoded)
                    self.show_status(f"已保存到：{result.path}", success=True)
                except Exception as ex:
                    self.show_status(f"保存失败：{ex}", success=False)

        dialog = ft.FilePicker(on_result=save_result)
        self.page.overlay.append(dialog)
        dialog.save_file(file_name="decoded_output.bin")
        self.page.update()

    def on_copy(self, e):
        result = (self.output_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        self.input_area.value = ""
        self.output_area.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    Base64ToolApp(page)


if __name__ == "__main__":
    ft.app(target=main)
