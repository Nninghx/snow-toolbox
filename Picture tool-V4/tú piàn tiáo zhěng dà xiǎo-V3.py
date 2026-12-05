# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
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

SUPPORTED_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff'}


def resize_image(input_path, output_path, width, height):
    """调整图片尺寸。"""
    img = Image.open(input_path)
    img_resized = img.resize((width, height), Image.LANCZOS)
    img_resized.save(output_path)
    return img.size, img_resized.size


class ImageResizeApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.batch_dir = None
        self.output_dir = None
        self.original_size = None

        page.title = "图片调整大小"
        page.window.width = 640
        page.window.height = 700
        page.window.min_width = 520
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        self.dir_picker = ft.FilePicker(on_result=self._on_dir_picked)
        self.out_dir_picker = ft.FilePicker(on_result=self._on_out_dir_picked)
        self.save_picker = ft.FilePicker(on_result=self._on_save_picked)
        page.overlay.extend([self.file_picker, self.dir_picker, self.out_dir_picker, self.save_picker])

        self.mode_group = ft.RadioGroup(value="single", on_change=self._on_mode_change,
            content=ft.Row([
                ft.Radio(value="single", label="单文件模式",
                         label_style=ft.TextStyle(font_family=self.font_family, size=14)),
                ft.Radio(value="batch", label="批量模式",
                         label_style=ft.TextStyle(font_family=self.font_family, size=14)),
            ], spacing=20))

        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                  font_family=self.font_family, expand=True,
                                  no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.batch_text = ft.Text("未选择目录", size=13, color=ft.Colors.BLUE_GREY_500,
                                   font_family=self.font_family, expand=True,
                                   no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.out_text = ft.Text("未选择目录", size=13, color=ft.Colors.BLUE_GREY_500,
                                 font_family=self.font_family, expand=True,
                                 no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)

        self.resize_mode = ft.RadioGroup(value="pixel", on_change=self._on_resize_mode_change,
            content=ft.Row([
                ft.Radio(value="pixel", label="按像素",
                         label_style=ft.TextStyle(font_family=self.font_family, size=13)),
                ft.Radio(value="percent", label="按百分比",
                         label_style=ft.TextStyle(font_family=self.font_family, size=13)),
            ], spacing=16))

        self.width_field = ft.TextField(label="宽度", value="", width=120, border_radius=8,
                                         content_padding=8, text_size=13,
                                         keyboard_type=ft.KeyboardType.NUMBER)
        self.height_field = ft.TextField(label="高度", value="", width=120, border_radius=8,
                                          content_padding=8, text_size=13,
                                          keyboard_type=ft.KeyboardType.NUMBER)
        self.keep_ratio = ft.Checkbox(value=True, label="保持宽高比")

        self.info_text = ft.Text("", size=13, font_family=self.font_family,
                                  color=ft.Colors.BLUE_GREY_700)
        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)
        self.progress = ft.ProgressBar(visible=False, color=ft.Colors.BLUE,
                                        bgcolor=ft.Colors.GREY_200, bar_height=6,
                                        border_radius=4, expand=True)
        self.progress_text = ft.Text("", size=12, font_family=self.font_family)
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
        self.single_row = ft.Row([
            ft.Icon(ft.Icons.IMAGE, size=18, color=ft.Colors.BLUE_GREY_400),
            self.file_text,
            ft.ElevatedButton("选择文件", icon=ft.Icons.UPLOAD_FILE,
                              on_click=self._select_file),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        self.batch_row = ft.Row([
            ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
            self.batch_text,
            ft.ElevatedButton("选择目录", icon=ft.Icons.FOLDER_OPEN,
                              on_click=self._select_dir),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8, visible=False)

        file_card = self._make_card("图片文件", ft.Column([
            self.mode_group, self.single_row, self.batch_row], spacing=8))

        size_row = ft.Row([
            self.resize_mode, self.width_field, ft.Text("×", size=14), self.height_field,
            self.keep_ratio,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
        size_card = self._make_card("尺寸设置", size_row)

        out_row = ft.Row([
            ft.Icon(ft.Icons.FOLDER_OPEN, size=18, color=ft.Colors.BLUE_GREY_400),
            self.out_text,
            ft.ElevatedButton("选择目录", icon=ft.Icons.FOLDER_OPEN,
                              on_click=self._select_out_dir),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        out_card = self._make_card("输出目录", out_row)

        info_card = self._make_card("文件信息", self.info_text)

        btn_resize = ft.ElevatedButton("开始调整", icon=ft.Icons.RESIZE,
                                        bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                        on_click=self._on_resize, height=40)
        btn_row = ft.Row([
            ft.Row([self.progress, self.progress_text],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8, expand=True),
            btn_resize,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.RESIZE, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片调整大小", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                file_card, size_card, out_card, info_card, btn_row,
            ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=12, expand=True))
        self.page.add(status_bar)

    def _on_mode_change(self, e):
        is_single = self.mode_group.value == "single"
        self.single_row.visible = is_single
        self.batch_row.visible = not is_single
        self.page.update()

    def _on_resize_mode_change(self, e):
        if self.resize_mode.value == "percent":
            self.width_field.label = "宽度百分比"
            self.height_field.label = "高度百分比"
        else:
            self.width_field.label = "宽度"
            self.height_field.label = "高度"
        self.page.update()

    def _select_file(self, e):
        self.file_picker.pick_files(dialog_title="选择图片文件", allow_multiple=False,
                                     allowed_extensions=list(SUPPORTED_EXTS))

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
        img = Image.open(fpath)
        self.original_size = img.size
        self.width_field.value = str(img.size[0])
        self.height_field.value = str(img.size[1])
        self.info_text.value = f"原始尺寸：{img.size[0]} × {img.size[1]}"
        self.page.update()

    def _select_dir(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择图片目录")

    def _on_dir_picked(self, e):
        if not e.path:
            return
        self.batch_dir = e.path
        self.batch_text.value = e.path
        self.batch_text.color = ft.Colors.BLUE_GREY_900
        self.page.update()

    def _select_out_dir(self, e):
        self.out_dir_picker.get_directory_path(dialog_title="选择输出目录")

    def _on_out_dir_picked(self, e):
        if not e.path:
            return
        self.output_dir = e.path
        self.out_text.value = e.path
        self.out_text.color = ft.Colors.BLUE_GREY_900
        self.page.update()

    def _calc_size(self):
        if not self.original_size:
            return None, None
        ow, oh = self.original_size
        if self.resize_mode.value == "percent":
            try:
                pw = float(self.width_field.value or "100")
                ph = float(self.height_field.value or "100")
            except ValueError:
                return None, None
            nw, nh = int(ow * pw / 100), int(oh * ph / 100)
        else:
            try:
                nw = int(self.width_field.value or "0")
                nh = int(self.height_field.value or "0")
            except ValueError:
                return None, None
            if self.keep_ratio.value and nw > 0 and nh > 0:
                ratio = min(nw / ow, nh / oh)
                nw, nh = int(ow * ratio), int(oh * ratio)
        return max(1, nw), max(1, nh)

    def _on_resize(self, e):
        if self.mode_group.value == "single":
            if not self.input_file:
                self.show_status("请先选择文件", success=False)
                return
            nw, nh = self._calc_size()
            if not nw or not nh:
                self.show_status("请输入有效的尺寸", success=False)
                return
            basename = os.path.splitext(os.path.basename(self.input_file))[0]
            ext = os.path.splitext(self.input_file)[1]
            self.save_picker.save_file(dialog_title="保存调整后的图片",
                                        file_name=f"{basename}_resized{ext}",
                                        allowed_extensions=[ext.lstrip('.')])
        else:
            if not self.batch_dir:
                self.show_status("请先选择目录", success=False)
                return
            if not self.output_dir:
                self.show_status("请先选择输出目录", success=False)
                return
            nw, nh = self._calc_size()
            if not nw or not nh:
                self.show_status("请输入有效的尺寸", success=False)
                return
            self.progress.visible = True
            self.progress.value = 0
            threading.Thread(target=self._batch_resize, args=(nw, nh), daemon=True).start()

    def _on_save_picked(self, e):
        if not e.path:
            return
        try:
            nw, nh = self._calc_size()
            old, new = resize_image(self.input_file, e.path, nw, nh)
            self.info_text.value = f"原始尺寸：{old[0]} × {old[1]}\n新尺寸：{new[0]} × {new[1]}"
            self.show_status("调整完成")
        except Exception as err:
            self.show_status(f"调整失败：{err}", success=False)

    def _batch_resize(self, nw, nh):
        try:
            files = [f for f in os.listdir(self.batch_dir)
                     if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS]
            total = len(files)
            if total == 0:
                self.show_status("目录中没有图片文件", success=False)
                return
            success = 0
            for i, fname in enumerate(files):
                inp = os.path.join(self.batch_dir, fname)
                out = os.path.join(self.output_dir, f"resized_{fname}")
                try:
                    resize_image(inp, out, nw, nh)
                    success += 1
                except Exception:
                    pass
                self.progress.value = (i + 1) / total
                self.progress_text.value = f"{i+1}/{total}"
                self.progress.update()
                self.progress_text.update()
            self.show_status(f"批量完成：成功 {success}/{total}")
        except Exception as err:
            self.show_status(f"批量处理失败：{err}", success=False)
        finally:
            self.progress.visible = False
            self.progress.update()

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    ImageResizeApp(page)


if __name__ == "__main__":
    ft.app(target=main)
