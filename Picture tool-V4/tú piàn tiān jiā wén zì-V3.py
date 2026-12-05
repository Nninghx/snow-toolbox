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


def add_text_to_image(img, text, x, y, font_size, color_rgb, font_family):
    """在图片上添加文字。"""
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(font_family, font_size)
    except Exception:
        font = ImageFont.load_default()
    draw.text((x, y), text, font=font, fill=color_rgb)
    return img


def parse_color(color_str):
    """解析颜色字符串为 RGB 元组。"""
    color_str = color_str.strip()
    if color_str.startswith('#') and len(color_str) == 7:
        return tuple(int(color_str[i:i+2], 16) for i in (1, 3, 5))
    colors = {
        "黑色": (0, 0, 0), "白色": (255, 255, 255),
        "红色": (255, 0, 0), "蓝色": (0, 0, 255),
        "绿色": (0, 128, 0), "黄色": (255, 255, 0),
    }
    return colors.get(color_str, (0, 0, 0))


class AddTextApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None

        page.title = "图片添加文字"
        page.window.width = 640
        page.window.height = 700
        page.window.min_width = 520
        page.window.min_height = 580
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
        self.text_field = ft.TextField(label="要添加的文字", value="", multiline=True,
                                        min_lines=2, max_lines=4, width=400,
                                        border_radius=8, content_padding=8, text_size=13)
        self.x_field = ft.TextField(label="X 坐标", value="10", width=100, border_radius=8,
                                     content_padding=8, text_size=13,
                                     keyboard_type=ft.KeyboardType.NUMBER)
        self.y_field = ft.TextField(label="Y 坐标", value="10", width=100, border_radius=8,
                                     content_padding=8, text_size=13,
                                     keyboard_type=ft.KeyboardType.NUMBER)
        self.font_size_field = ft.TextField(label="字体大小", value="32", width=100,
                                             border_radius=8, content_padding=8, text_size=13,
                                             keyboard_type=ft.KeyboardType.NUMBER)
        self.color_dropdown = ft.Dropdown(
            label="文字颜色", value="黑色", width=140, border_radius=8, text_size=13,
            options=[ft.dropdown.Option(c) for c in ["黑色", "白色", "红色", "蓝色", "绿色", "黄色"]])
        self.custom_color = ft.TextField(label="自定义颜色 (#RRGGBB)", value="", width=160,
                                          border_radius=8, content_padding=8, text_size=13)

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

        text_card = self._make_card("文字内容", self.text_field)

        pos_col = ft.Column([
            ft.Row([self.x_field, self.y_field], spacing=12),
            ft.Row([self.font_size_field, self.color_dropdown], spacing=12),
            self.custom_color,
        ], spacing=8)
        pos_card = self._make_card("位置与样式", pos_col)

        btn_save = ft.ElevatedButton("保存结果", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_save], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.TEXT_FIELDS, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片添加文字", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, text_card, pos_card, btn_row,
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

    def _on_save(self, e):
        if not self.input_file:
            self.show_status("请先选择图片", success=False)
            return
        text = self.text_field.value.strip()
        if not text:
            self.show_status("请输入要添加的文字", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        self.save_picker.save_file(dialog_title="保存添加文字后的图片",
                                    file_name=f"{basename}_text{ext}",
                                    allowed_extensions=[ext.lstrip('.')])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            img = Image.open(self.input_file).copy()
            if img.mode != 'RGB':
                img = img.convert('RGB')

            try:
                x = int(self.x_field.value or "10")
                y = int(self.y_field.value or "10")
                font_size = int(self.font_size_field.value or "32")
            except ValueError:
                self.show_status("请输入有效的数值", success=False)
                return

            custom = self.custom_color.value.strip()
            if custom:
                color = parse_color(custom)
            else:
                color = parse_color(self.color_dropdown.value)

            result = add_text_to_image(img, self.text_field.value.strip(),
                                        x, y, font_size, color, self.font_family)
            result.save(e.path)
            self.show_status("保存完成")
        except Exception as err:
            self.show_status(f"保存失败：{err}", success=False)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    AddTextApp(page)


if __name__ == "__main__":
    ft.app(target=main)
