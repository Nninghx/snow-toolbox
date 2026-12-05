# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import importlib.util
from pathlib import Path

import flet as ft
from PIL import Image, ImageDraw, ImageFont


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


def add_watermark(img, text, position, opacity, font_size, tiled, font_family):
    """为图片添加文字水印。"""
    if img.mode != 'RGBA':
        img = img.convert('RGBA')
    overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    try:
        font = ImageFont.truetype(font_family, font_size)
    except Exception:
        font = ImageFont.load_default()

    alpha = int(255 * opacity / 100)
    color = (255, 255, 255, alpha)

    if tiled:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        for y in range(0, img.size[1], th + 20):
            for x in range(0, img.size[0], tw + 40):
                draw.text((x, y), text, font=font, fill=color)
    else:
        positions = {
            "左上": (10, 10),
            "右上": (img.size[0] - 200, 10),
            "左下": (10, img.size[1] - 50),
            "右下": (img.size[0] - 200, img.size[1] - 50),
            "居中": (img.size[0] // 2 - 100, img.size[1] // 2),
        }
        pos = positions.get(position, (10, 10))
        draw.text(pos, text, font=font, fill=color)

    result = Image.alpha_composite(img, overlay)
    return result


class WatermarkApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None

        page.title = "图片加水印"
        page.window.width = 640
        page.window.height = 680
        page.window.min_width = 520
        page.window.min_height = 560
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
        self.text_field = ft.TextField(label="水印文字", value="版权所有", width=300,
                                        border_radius=8, content_padding=8, text_size=13)
        self.position_dropdown = ft.Dropdown(
            label="位置", value="右下", width=140, border_radius=8, text_size=13,
            options=[ft.dropdown.Option(p) for p in ["左上", "右上", "左下", "右下", "居中"]])
        self.opacity_slider = ft.Slider(min=10, max=100, value=50, divisions=90,
                                         label="{value}%", on_change=self._on_opacity_change)
        self.opacity_display = ft.Text("50", size=13, weight=ft.FontWeight.BOLD,
                                        font_family=self.font_family)
        self.font_size_field = ft.TextField(label="字体大小", value="40", width=100,
                                             border_radius=8, content_padding=8, text_size=13,
                                             keyboard_type=ft.KeyboardType.NUMBER)
        self.tiled_check = ft.Checkbox(value=False, label="平铺水印")

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)
        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8), padding=12, border_radius=10, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200))

    def _build_ui(self):
        file_row = ft.Row([
            ft.Icon(ft.Icons.IMAGE, size=18, color=ft.Colors.BLUE_GREY_400),
            self.file_text,
            ft.ElevatedButton("选择文件", icon=ft.Icons.UPLOAD_FILE,
                              on_click=self._select_file),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        file_card = self._make_card("图片文件", file_row)

        setting_col = ft.Column([
            self.text_field,
            ft.Row([self.position_dropdown, self.font_size_field], spacing=12),
            ft.Row([
                ft.Text("透明度：", size=13, font_family=self.font_family),
                self.opacity_slider, self.opacity_display,
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.tiled_check,
        ], spacing=8)
        setting_card = self._make_card("水印设置", setting_col)

        btn_save = ft.ElevatedButton("保存水印图片", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_save], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.WATER_DROP, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片加水印", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, setting_card, btn_row,
            ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=12, expand=True))
        self.page.add(status_bar)

    def _select_file(self, e):
        self.file_picker.pick_files(dialog_title="选择图片文件", allow_multiple=False,
                                     allowed_extensions=["jpg", "jpeg", "png", "webp", "bmp"])

    def _on_file_picked(self, e):
        if not e.files:
            return
        fpath = e.files[0].path
        if not os.path.exists(fpath):
            self.show_status("文件不存在", success=False)
            return
        self.input_file = fpath
        self.file_text.value = os.path.basename(fpath)
        self.file_text.color = ft.Colors.BLUE_GREY_900
        self.page.update()

    def _on_opacity_change(self, e):
        self.opacity_display.value = str(int(self.opacity_slider.value))
        self.page.update()

    def _on_save(self, e):
        if not self.input_file:
            self.show_status("请先选择图片", success=False)
            return
        text = self.text_field.value.strip()
        if not text:
            self.show_status("请输入水印文字", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        self.save_picker.save_file(dialog_title="保存水印图片",
                                    file_name=f"{basename}_watermark{ext}",
                                    allowed_extensions=[ext.lstrip('.')])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            img = Image.open(self.input_file)
            try:
                font_size = int(self.font_size_field.value or "40")
            except ValueError:
                font_size = 40
            result = add_watermark(
                img, self.text_field.value.strip(),
                self.position_dropdown.value,
                int(self.opacity_slider.value), font_size,
                self.tiled_check.value, self.font_family)
            if e.path.lower().endswith(('.jpg', '.jpeg')):
                result = result.convert('RGB')
            result.save(e.path)
            self.show_status("水印添加完成")
        except Exception as err:
            self.show_status(f"添加水印失败：{err}", success=False)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    WatermarkApp(page)


if __name__ == "__main__":
    ft.app(target=main)
