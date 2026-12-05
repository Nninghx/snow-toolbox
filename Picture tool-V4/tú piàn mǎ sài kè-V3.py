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


def apply_mosaic(img, block_size):
    """对整张图片应用马赛克效果。"""
    w, h = img.size
    small = img.resize((w // block_size, h // block_size), Image.NEAREST)
    result = small.resize((w, h), Image.NEAREST)
    return result


class MosaicApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.current_img = None

        page.title = "图片马赛克"
        page.window.width = 620
        page.window.height = 620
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
        self.block_slider = ft.Slider(min=2, max=50, value=10, divisions=48,
                                       label="{value}", on_change=self._on_block_change)
        self.block_display = ft.Text("10", size=14, weight=ft.FontWeight.BOLD,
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

        block_row = ft.Row([
            ft.Text("马赛克块大小：", size=13, font_family=self.font_family),
            self.block_slider, self.block_display,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        block_card = self._make_card("马赛克设置", block_row)

        info_card = self._make_card("图片信息", self.info_text)

        btn_apply = ft.ElevatedButton("应用马赛克", icon=ft.Icons.BLUR_ON,
                                       bgcolor=ft.Colors.ORANGE_600, color=ft.Colors.WHITE,
                                       on_click=self._apply)
        btn_reset = ft.OutlinedButton("重置原图", icon=ft.Icons.RESTORE,
                                       on_click=self._reset)
        btn_save = ft.ElevatedButton("保存结果", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_reset, btn_apply, btn_save], spacing=8,
                          alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.BLUR_ON, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片马赛克", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, block_card, info_card, btn_row,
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
        self.current_img = Image.open(fpath).copy()
        self.info_text.value = f"尺寸：{self.current_img.size[0]} × {self.current_img.size[1]}"
        self.page.update()

    def _on_block_change(self, e):
        self.block_display.value = str(int(self.block_slider.value))
        self.page.update()

    def _apply(self, e):
        if not self.current_img:
            self.show_status("请先选择图片", success=False)
            return
        block = int(self.block_slider.value)
        self.current_img = apply_mosaic(self.current_img, block)
        self.show_status(f"已应用 {block}px 马赛克")
        self.page.update()

    def _reset(self, e):
        if not self.input_file:
            self.show_status("请先选择图片", success=False)
            return
        self.current_img = Image.open(self.input_file).copy()
        self.show_status("已重置为原图")
        self.page.update()

    def _on_save(self, e):
        if not self.current_img:
            self.show_status("请先选择图片", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        self.save_picker.save_file(dialog_title="保存马赛克图片",
                                    file_name=f"{basename}_mosaic{ext}",
                                    allowed_extensions=[ext.lstrip('.')])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            img = self.current_img
            if e.path.lower().endswith(('.jpg', '.jpeg')) and img.mode == 'RGBA':
                img = img.convert('RGB')
            img.save(e.path)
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
    MosaicApp(page)


if __name__ == "__main__":
    ft.app(target=main)
