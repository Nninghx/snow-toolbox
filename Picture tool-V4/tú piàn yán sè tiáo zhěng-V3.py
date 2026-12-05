# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import importlib.util
from pathlib import Path

import flet as ft
from PIL import Image, ImageEnhance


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


def adjust_image(img, brightness, contrast, saturation):
    """调整亮度、对比度、饱和度。值范围 -100 到 100。"""
    # 转换为 0.0 ~ 2.0 的增强因子
    b_factor = 1.0 + brightness / 100.0
    c_factor = 1.0 + contrast / 100.0
    s_factor = 1.0 + saturation / 100.0

    img = ImageEnhance.Brightness(img).enhance(b_factor)
    img = ImageEnhance.Contrast(img).enhance(c_factor)
    img = ImageEnhance.Color(img).enhance(s_factor)
    return img


class ColorAdjustApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.original_img = None

        page.title = "图片颜色调整"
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

        self.brightness_slider = ft.Slider(min=-100, max=100, value=0, divisions=200,
                                            label="{value}", on_change=self._on_slider_change)
        self.brightness_display = ft.Text("0", size=13, weight=ft.FontWeight.BOLD,
                                           font_family=self.font_family, width=40)

        self.contrast_slider = ft.Slider(min=-100, max=100, value=0, divisions=200,
                                          label="{value}", on_change=self._on_slider_change)
        self.contrast_display = ft.Text("0", size=13, weight=ft.FontWeight.BOLD,
                                         font_family=self.font_family, width=40)

        self.saturation_slider = ft.Slider(min=-100, max=100, value=0, divisions=200,
                                            label="{value}", on_change=self._on_slider_change)
        self.saturation_display = ft.Text("0", size=13, weight=ft.FontWeight.BOLD,
                                           font_family=self.font_family, width=40)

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

        adjust_col = ft.Column([
            ft.Row([ft.Text("亮度：", size=13, font_family=self.font_family, width=60),
                    self.brightness_slider, self.brightness_display],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Text("对比度：", size=13, font_family=self.font_family, width=60),
                    self.contrast_slider, self.contrast_display],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Text("饱和度：", size=13, font_family=self.font_family, width=60),
                    self.saturation_slider, self.saturation_display],
                   spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8)
        adjust_card = self._make_card("颜色调整", adjust_col)

        btn_reset = ft.OutlinedButton("重置", icon=ft.Icons.RESTORE,
                                       on_click=self._reset)
        btn_save = ft.ElevatedButton("保存结果", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_reset, btn_save], spacing=8, alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.PALETTE, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片颜色调整", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, adjust_card, btn_row,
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
        self.original_img = Image.open(fpath).copy()
        self.page.update()

    def _on_slider_change(self, e):
        self.brightness_display.value = str(int(self.brightness_slider.value))
        self.contrast_display.value = str(int(self.contrast_slider.value))
        self.saturation_display.value = str(int(self.saturation_slider.value))
        self.page.update()

    def _reset(self, e):
        self.brightness_slider.value = 0
        self.contrast_slider.value = 0
        self.saturation_slider.value = 0
        self.brightness_display.value = "0"
        self.contrast_display.value = "0"
        self.saturation_display.value = "0"
        self.show_status("已重置所有参数")
        self.page.update()

    def _on_save(self, e):
        if not self.original_img:
            self.show_status("请先选择图片", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        self.save_picker.save_file(dialog_title="保存调整后的图片",
                                    file_name=f"{basename}_adjusted{ext}",
                                    allowed_extensions=[ext.lstrip('.')])

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            result = adjust_image(
                self.original_img.copy(),
                int(self.brightness_slider.value),
                int(self.contrast_slider.value),
                int(self.saturation_slider.value))
            if e.path.lower().endswith(('.jpg', '.jpeg')) and result.mode == 'RGBA':
                result = result.convert('RGB')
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
    ColorAdjustApp(page)


if __name__ == "__main__":
    ft.app(target=main)
