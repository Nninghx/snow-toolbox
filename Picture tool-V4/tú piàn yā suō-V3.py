# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import io
import importlib.util
from pathlib import Path

import flet as ft
from PIL import Image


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

SUPPORTED_EXTS = ['.jpg', '.jpeg', '.png']


def compress_image(input_path, output_path, quality):
    """压缩图片，返回原始大小和压缩后大小。"""
    img = Image.open(input_path)
    original_size = os.path.getsize(input_path)
    ext = os.path.splitext(input_path)[1].lower()

    if ext in ('.jpg', '.jpeg'):
        if img.mode == 'RGBA':
            img = img.convert('RGB')
        img.save(output_path, 'JPEG', quality=quality, optimize=True)
    elif ext == '.png':
        img.save(output_path, 'PNG', optimize=True)
    else:
        img.save(output_path, quality=quality, optimize=True)

    compressed_size = os.path.getsize(output_path)
    return original_size, compressed_size


def format_size(size_bytes):
    """格式化文件大小。"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.2f} MB"


class ImageCompressApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None

        page.title = "图片压缩"
        page.window.width = 620
        page.window.height = 640
        page.window.min_width = 500
        page.window.min_height = 500
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        self.save_picker = ft.FilePicker(on_result=self._on_save_picked)
        page.overlay.extend([self.file_picker, self.save_picker])

        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                  font_family=self.font_family, expand=True,
                                  no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.quality_slider = ft.Slider(min=1, max=100, value=75, divisions=99,
                                         label="{value}", on_change=self._on_quality_change)
        self.quality_display = ft.Text("75", size=14, weight=ft.FontWeight.BOLD,
                                        font_family=self.font_family)
        self.info_text = ft.Text("", size=13, font_family=self.font_family,
                                  color=ft.Colors.BLUE_GREY_700)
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
            padding=12, border_radius=10, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        file_row = ft.Row([
            ft.Icon(ft.Icons.IMAGE, size=18, color=ft.Colors.BLUE_GREY_400),
            self.file_text,
            ft.ElevatedButton("选择文件", icon=ft.Icons.UPLOAD_FILE,
                              on_click=self._select_file),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        file_card = self._make_card("图片文件", file_row)

        quality_row = ft.Row([
            ft.Text("压缩质量：", size=13, font_family=self.font_family),
            self.quality_slider,
            self.quality_display,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        quality_card = self._make_card("压缩设置", quality_row)

        info_card = self._make_card("文件信息", self.info_text)

        btn_compress = ft.ElevatedButton(
            "压缩并保存", icon=ft.Icons.SAVE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self._on_compress)
        btn_row = ft.Row([btn_compress], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(
            content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.COMPRESS, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片压缩", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, quality_card, info_card, btn_row,
            ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=12, expand=True))
        self.page.add(status_bar)

    def _select_file(self, e):
        self.file_picker.pick_files(dialog_title="选择图片文件", allow_multiple=False,
                                     allowed_extensions=["jpg", "jpeg", "png"])

    def _on_file_picked(self, e):
        if not e.files:
            return
        fpath = e.files[0].path
        if not os.path.exists(fpath):
            self.show_status("文件不存在", success=False)
            return
        ext = os.path.splitext(fpath)[1].lower()
        if ext not in SUPPORTED_EXTS:
            self.show_status("仅支持 JPG/PNG 格式", success=False)
            return
        self.input_file = fpath
        self.file_text.value = os.path.basename(fpath)
        self.file_text.color = ft.Colors.BLUE_GREY_900
        size_str = format_size(os.path.getsize(fpath))
        img = Image.open(fpath)
        self.info_text.value = f"文件名：{os.path.basename(fpath)}\n原始大小：{size_str}\n分辨率：{img.size[0]} x {img.size[1]}"
        self.page.update()

    def _on_quality_change(self, e):
        self.quality_display.value = str(int(self.quality_slider.value))
        self.page.update()

    def _on_compress(self, e):
        if not self.input_file:
            self.show_status("请先选择图片文件", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        self.save_picker.save_file(
            dialog_title="保存压缩后的图片",
            file_name=f"{basename}_compressed{ext}",
            allowed_extensions=[ext.lstrip('.')])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            quality = int(self.quality_slider.value)
            original, compressed = compress_image(self.input_file, e.path, quality)
            ratio = (1 - compressed / original) * 100 if original > 0 else 0
            self.info_text.value += (
                f"\n压缩后大小：{format_size(compressed)}"
                f"\n压缩率：{ratio:.1f}%")
            self.show_status(f"压缩完成，节省 {ratio:.1f}%")
        except Exception as err:
            self.show_status(f"压缩失败：{err}", success=False)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    ImageCompressApp(page)


if __name__ == "__main__":
    ft.app(target=main)
