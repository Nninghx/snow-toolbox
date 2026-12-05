# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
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


def stitch_images(image_paths, direction, gap, bg_color=(255, 255, 255)):
    """拼接多张图片。direction: 'vertical' 或 'horizontal'。"""
    images = [Image.open(p) for p in image_paths]
    if not images:
        return None

    if direction == 'vertical':
        max_w = max(img.size[0] for img in images)
        total_h = sum(img.size[1] for img in images) + gap * (len(images) - 1)
        result = Image.new('RGB', (max_w, total_h), bg_color)
        y = 0
        for img in images:
            if img.mode != 'RGB':
                img = img.convert('RGB')
            result.paste(img, (0, y))
            y += img.size[1] + gap
    else:
        max_h = max(img.size[1] for img in images)
        total_w = sum(img.size[0] for img in images) + gap * (len(images) - 1)
        result = Image.new('RGB', (total_w, max_h), bg_color)
        x = 0
        for img in images:
            if img.mode != 'RGB':
                img = img.convert('RGB')
            result.paste(img, (x, 0))
            x += img.size[0] + gap

    return result


class StitchApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.image_files = []

        page.title = "图片拼接长图"
        page.window.width = 660
        page.window.height = 680
        page.window.min_width = 540
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_files_picked)
        self.save_picker = ft.FilePicker(on_result=self._on_save_picked)
        page.overlay.extend([self.file_picker, self.save_picker])

        self.file_list = ft.ListView(height=160, spacing=2)
        self.direction_group = ft.RadioGroup(value="vertical",
            content=ft.Row([
                ft.Radio(value="vertical", label="垂直拼接",
                         label_style=ft.TextStyle(font_family=self.font_family, size=13)),
                ft.Radio(value="horizontal", label="水平拼接",
                         label_style=ft.TextStyle(font_family=self.font_family, size=13)),
            ], spacing=16))
        self.gap_field = ft.TextField(label="间距（像素）", value="0", width=120,
                                       border_radius=8, content_padding=8, text_size=13,
                                       keyboard_type=ft.KeyboardType.NUMBER)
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
        btn_select = ft.ElevatedButton("选择多张图片", icon=ft.Icons.ADD_PHOTO_ALTERNATE,
                                        on_click=self._select_files)
        btn_clear = ft.OutlinedButton("清空列表", icon=ft.Icons.CLEAR,
                                       on_click=self._clear_list)
        file_header = ft.Row([btn_select, btn_clear], spacing=8)
        file_card = self._make_card("图片列表", ft.Column([file_header, self.file_list], spacing=8))

        setting_row = ft.Row([self.direction_group, self.gap_field],
                              spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        setting_card = self._make_card("拼接设置", setting_row)

        btn_save = ft.ElevatedButton("保存拼接图", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_save], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.VIEW_COLUMN, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片拼接长图", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, setting_card, btn_row,
            ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=12, expand=True))
        self.page.add(status_bar)

    def _select_files(self, e):
        self.file_picker.pick_files(dialog_title="选择多张图片", allow_multiple=True,
                                     allowed_extensions=["jpg", "jpeg", "png", "webp", "bmp"])

    def _on_files_picked(self, e):
        if not e.files:
            return
        for f in e.files:
            if f.path and os.path.exists(f.path):
                self.image_files.append(f.path)
        self._refresh_list()
        self.show_status(f"已选择 {len(self.image_files)} 张图片")

    def _refresh_list(self):
        self.file_list.controls.clear()
        for i, fpath in enumerate(self.image_files):
            row = ft.Row([
                ft.Text(f"{i+1}.", size=12, font_family=self.font_family, width=30),
                ft.Text(os.path.basename(fpath), size=12, font_family=self.font_family,
                        expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
            ])
            self.file_list.controls.append(row)
        self.page.update()

    def _clear_list(self, e):
        self.image_files.clear()
        self.file_list.controls.clear()
        self.show_status("已清空列表")
        self.page.update()

    def _on_save(self, e):
        if len(self.image_files) < 2:
            self.show_status("请至少选择 2 张图片", success=False)
            return
        self.save_picker.save_file(dialog_title="保存拼接图", file_name="stitched.png",
                                    allowed_extensions=["png"])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            try:
                gap = max(0, int(self.gap_field.value or "0"))
            except ValueError:
                gap = 0
            result = stitch_images(self.image_files, self.direction_group.value, gap)
            if result:
                result.save(e.path)
                self.show_status(f"拼接完成，尺寸：{result.size[0]} × {result.size[1]}")
            else:
                self.show_status("拼接失败", success=False)
        except Exception as err:
            self.show_status(f"拼接失败：{err}", success=False)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    StitchApp(page)


if __name__ == "__main__":
    ft.app(target=main)
