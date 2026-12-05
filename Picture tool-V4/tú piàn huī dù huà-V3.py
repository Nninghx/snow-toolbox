# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import importlib.util
from pathlib import Path

import flet as ft
from PIL import Image, ImageOps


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


def to_grayscale(img):
    """转换为灰度图。"""
    return ImageOps.grayscale(img).convert('RGB')


def to_black_white(img, threshold):
    """转换为黑白二值图。"""
    gray = ImageOps.grayscale(img)
    bw = gray.point(lambda x: 255 if x >= threshold else 0, '1')
    return bw.convert('RGB')


def to_sepia(img):
    """转换为复古棕褐色。"""
    gray = ImageOps.grayscale(img)
    sepia = Image.merge('RGB', (
        gray.point(lambda x: min(255, int(x * 1.2))),
        gray.point(lambda x: int(x * 0.95)),
        gray.point(lambda x: int(x * 0.75)),
    ))
    return sepia


class GrayscaleApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.original_img = None
        self.current_img = None
        self.current_filter = "无"

        page.title = "图片灰度化"
        page.window.width = 620
        page.window.height = 660
        page.window.min_width = 500
        page.window.min_height = 540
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
        self.threshold_slider = ft.Slider(min=0, max=255, value=128, divisions=255,
                                           label="{value}", on_change=self._on_threshold_change)
        self.threshold_display = ft.Text("128", size=13, weight=ft.FontWeight.BOLD,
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

        filter_btns = ft.Row([
            ft.ElevatedButton("灰度", icon=ft.Icons.FILTER_B_AND_W,
                              on_click=lambda e: self._apply_filter("grayscale")),
            ft.ElevatedButton("黑白", icon=ft.Icons.CONTRAST,
                              on_click=lambda e: self._apply_filter("bw")),
            ft.ElevatedButton("复古", icon=ft.Icons.WB_SUNNY,
                              on_click=lambda e: self._apply_filter("sepia")),
            ft.OutlinedButton("原图", icon=ft.Icons.RESTORE,
                               on_click=lambda e: self._apply_filter("original")),
        ], spacing=8, wrap=True)
        filter_card = self._make_card("滤镜选择", filter_btns)

        threshold_row = ft.Row([
            ft.Text("黑白阈值：", size=13, font_family=self.font_family),
            self.threshold_slider, self.threshold_display,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        threshold_card = self._make_card("黑白阈值设置", threshold_row)

        info_card = self._make_card("当前状态", self.info_text)

        btn_save = ft.ElevatedButton("保存结果", icon=ft.Icons.SAVE,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_save)
        btn_row = ft.Row([btn_save], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.FILTER_B_AND_W, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片灰度化", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, filter_card, threshold_card, info_card, btn_row,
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
        self.current_img = self.original_img.copy()
        self.current_filter = "无"
        self.info_text.value = f"尺寸：{self.original_img.size[0]} × {self.original_img.size[1]}\n当前滤镜：无"
        self.page.update()

    def _on_threshold_change(self, e):
        self.threshold_display.value = str(int(self.threshold_slider.value))
        # 如果当前是黑白模式，实时更新
        if self.current_filter == "bw" and self.original_img:
            self.current_img = to_black_white(self.original_img, int(self.threshold_slider.value))
        self.page.update()

    def _apply_filter(self, filter_type):
        if not self.original_img:
            self.show_status("请先选择图片", success=False)
            return
        self.current_filter = filter_type
        if filter_type == "grayscale":
            self.current_img = to_grayscale(self.original_img)
            label = "灰度"
        elif filter_type == "bw":
            self.current_img = to_black_white(self.original_img, int(self.threshold_slider.value))
            label = "黑白"
        elif filter_type == "sepia":
            self.current_img = to_sepia(self.original_img)
            label = "复古"
        else:
            self.current_img = self.original_img.copy()
            label = "无"
        self.info_text.value = f"尺寸：{self.original_img.size[0]} × {self.original_img.size[1]}\n当前滤镜：{label}"
        self.show_status(f"已应用{label}滤镜")
        self.page.update()

    def _on_save(self, e):
        if not self.current_img:
            self.show_status("请先选择图片", success=False)
            return
        basename = os.path.splitext(os.path.basename(self.input_file))[0]
        ext = os.path.splitext(self.input_file)[1]
        suffix = {"grayscale": "_gray", "bw": "_bw", "sepia": "_sepia"}.get(self.current_filter, "")
        self.save_picker.save_file(dialog_title="保存处理后的图片",
                                    file_name=f"{basename}{suffix}{ext}",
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
    GrayscaleApp(page)


if __name__ == "__main__":
    ft.app(target=main)
