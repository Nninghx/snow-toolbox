# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import re
import importlib.util
from datetime import datetime
from pathlib import Path

import flet as ft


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

SUPPORTED_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif', '.tiff'}


def generate_new_name(original_name, rule, prefix, suffix, start_num, date_str):
    """根据规则生成新文件名。"""
    name, ext = os.path.splitext(original_name)
    if rule == "prefix":
        return f"{prefix}{name}{ext}"
    elif rule == "suffix":
        return f"{name}{suffix}{ext}"
    elif rule == "sequence":
        return f"{prefix}{start_num:04d}{ext}"
    elif rule == "date":
        return f"{date_str}_{start_num:04d}{ext}"
    elif rule == "replace":
        new_name = re.sub(prefix, suffix, name)
        return f"{new_name}{ext}"
    return original_name


class BatchRenameApp:
    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_dir = None
        self.files = []

        page.title = "图片批量重命名"
        page.window.width = 700
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 600
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.dir_picker = ft.FilePicker(on_result=self._on_dir_picked)
        page.overlay.append(self.dir_picker)

        self.dir_text = ft.Text("未选择目录", size=13, color=ft.Colors.BLUE_GREY_500,
                                 font_family=self.font_family, expand=True,
                                 no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)

        self.rule_group = ft.RadioGroup(value="prefix", on_change=self._on_rule_change,
            content=ft.Row([
                ft.Radio(value="prefix", label="添加前缀",
                         label_style=ft.TextStyle(font_family=self.font_family, size=12)),
                ft.Radio(value="suffix", label="添加后缀",
                         label_style=ft.TextStyle(font_family=self.font_family, size=12)),
                ft.Radio(value="sequence", label="序号命名",
                         label_style=ft.TextStyle(font_family=self.font_family, size=12)),
                ft.Radio(value="date", label="日期+序号",
                         label_style=ft.TextStyle(font_family=self.font_family, size=12)),
                ft.Radio(value="replace", label="查找替换",
                         label_style=ft.TextStyle(font_family=self.font_family, size=12)),
            ], spacing=12, wrap=True))

        self.prefix_field = ft.TextField(label="前缀/查找内容", value="", width=200,
                                          border_radius=8, content_padding=8, text_size=13)
        self.suffix_field = ft.TextField(label="后缀/替换内容", value="", width=200,
                                          border_radius=8, content_padding=8, text_size=13)
        self.start_num_field = ft.TextField(label="起始序号", value="1", width=100,
                                             border_radius=8, content_padding=8, text_size=13,
                                             keyboard_type=ft.KeyboardType.NUMBER)

        self.preview_list = ft.ListView(height=260, spacing=2)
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
        dir_row = ft.Row([
            ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
            self.dir_text,
            ft.ElevatedButton("选择目录", icon=ft.Icons.FOLDER_OPEN,
                              on_click=self._select_dir),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        dir_card = self._make_card("图片目录", dir_row)

        rule_card = self._make_card("重命名规则", self.rule_group)

        setting_row = ft.Row([self.prefix_field, self.suffix_field, self.start_num_field],
                              spacing=12, wrap=True)
        setting_card = self._make_card("规则设置", setting_row)

        btn_preview = ft.OutlinedButton("预览结果", icon=ft.Icons.PREVIEW,
                                         on_click=self._preview)
        btn_execute = ft.ElevatedButton("执行重命名", icon=ft.Icons.CHECK,
                                         bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                         on_click=self._execute)
        btn_row = ft.Row([btn_preview, btn_execute], spacing=8, alignment=ft.MainAxisAlignment.END)

        preview_card = self._make_card("预览列表", self.preview_list)

        status_bar = ft.Container(content=self.status_text, padding=ft.Padding(12, 6, 12, 6),
                                   bgcolor=ft.Colors.WHITE,
                                   border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)))

        self.page.add(ft.Container(
            content=ft.Column([
                ft.Row([ft.Icon(ft.Icons.DRIVE_FILE_RENAME_OUTLINE, size=32, color=ft.Colors.BLUE),
                        ft.Text("图片批量重命名", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family)],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                ft.Divider(thickness=1, opacity=0.3),
                dir_card, rule_card, setting_card, btn_row, preview_card,
            ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
            padding=12, expand=True))
        self.page.add(status_bar)

    def _select_dir(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择图片目录")

    def _on_dir_picked(self, e):
        if not e.path:
            return
        self.input_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        self.files = sorted([f for f in os.listdir(e.path)
                             if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS])
        self.show_status(f"找到 {len(self.files)} 个图片文件")
        self.page.update()

    def _on_rule_change(self, e):
        self.page.update()

    def _get_start_num(self):
        try:
            return max(1, int(self.start_num_field.value or "1"))
        except ValueError:
            return 1

    def _preview(self, e):
        if not self.files:
            self.show_status("请先选择目录", success=False)
            return
        self.preview_list.controls.clear()
        rule = self.rule_group.value
        prefix = self.prefix_field.value
        suffix = self.suffix_field.value
        start = self._get_start_num()
        date_str = datetime.now().strftime("%Y%m%d")

        for i, fname in enumerate(self.files):
            new_name = generate_new_name(fname, rule, prefix, suffix, start + i, date_str)
            row = ft.Row([
                ft.Text(fname, size=12, font_family=self.font_family, expand=True,
                        no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Icon(ft.Icons.ARROW_FORWARD, size=14, color=ft.Colors.BLUE_GREY_400),
                ft.Text(new_name, size=12, font_family=self.font_family, color=ft.Colors.BLUE,
                        expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=8)
            self.preview_list.controls.append(row)
        self.page.update()

    def _execute(self, e):
        if not self.input_dir or not self.files:
            self.show_status("请先选择目录", success=False)
            return
        rule = self.rule_group.value
        prefix = self.prefix_field.value
        suffix = self.suffix_field.value
        start = self._get_start_num()
        date_str = datetime.now().strftime("%Y%m%d")

        success = 0
        for i, fname in enumerate(self.files):
            new_name = generate_new_name(fname, rule, prefix, suffix, start + i, date_str)
            old_path = os.path.join(self.input_dir, fname)
            new_path = os.path.join(self.input_dir, new_name)
            try:
                if old_path != new_path:
                    os.rename(old_path, new_path)
                success += 1
            except Exception:
                pass
        self.show_status(f"重命名完成：成功 {success}/{len(self.files)}")
        # 刷新文件列表
        self.files = sorted([f for f in os.listdir(self.input_dir)
                             if os.path.splitext(f)[1].lower() in SUPPORTED_EXTS])
        self.preview_list.controls.clear()
        self.page.update()

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True)
        self.page.update()


def main(page: ft.Page):
    BatchRenameApp(page)


if __name__ == "__main__":
    ft.app(target=main)
