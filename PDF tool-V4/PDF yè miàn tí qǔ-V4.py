# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import importlib.util
from pathlib import Path

import flet as ft
import pikepdf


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


def parse_page_range(range_str: str, total_pages: int) -> list[int]:
    """解析页码范围字符串（如 '1,3,5-8'），返回 0 基索引列表。"""
    indices = []
    for part in range_str.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            start_s, end_s = part.split('-', 1)
            start = max(int(start_s.strip()), 1)
            end = min(int(end_s.strip()), total_pages)
            indices.extend(range(start - 1, end))
        else:
            pg = int(part)
            if 1 <= pg <= total_pages:
                indices.append(pg - 1)
    return sorted(set(indices))


class PDFPageExtractorApp:
    """PDF页面提取 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.total_pages = 0

        page.title = "PDF页面提取"
        page.window.width = 620
        page.window.height = 620
        page.window.min_width = 480
        page.window.min_height = 480
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        page.overlay.append(self.file_picker)

        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                  expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.stats_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)
        self.range_field = ft.TextField(
            label="页码范围", hint_text="如 1,3,5-8,10",
            expand=True, border_radius=8, content_padding=10, text_size=14,
        )
        self.extract_btn = ft.ElevatedButton(
            "提取页面", icon=ft.Icons.CALL_SPLIT,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self._on_extract,
        )
        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        file_card = self._make_card("PDF文件", ft.Row([
            ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=18, color=ft.Colors.BLUE_GREY_400),
            self.file_text,
            ft.ElevatedButton("选择文件", icon=ft.Icons.UPLOAD_FILE,
                              on_click=self._select_file),
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8))

        range_card = self._make_card("页码范围", ft.Column([
            ft.Text("输入要提取的页码，多个页码用逗号分隔，连续范围用短横线连接",
                    size=12, color=ft.Colors.BLUE_GREY_500),
            self.range_field,
        ], spacing=6))

        btn_row = ft.Row([self.extract_btn], alignment=ft.MainAxisAlignment.END)

        status_bar = ft.Container(
            content=self.stats_text,
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.FILTER_NONE, size=32, color=ft.Colors.BLUE),
                        ft.Text("PDF页面提取", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    file_card, range_card, btn_row,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _select_file(self, e):
        self.file_picker.pick_files(
            dialog_title="选择PDF文件", allow_multiple=False,
            file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["pdf"])

    def _on_file_picked(self, e):
        if not e.files:
            return
        file_path = e.files[0].path
        if not os.path.exists(file_path) or not file_path.lower().endswith('.pdf'):
            self._show_status("请选择有效的PDF文件", success=False)
            return
        self.input_file = file_path
        self.file_text.value = os.path.basename(file_path)
        self.file_text.color = ft.Colors.BLUE_GREY_900
        try:
            with pikepdf.open(file_path) as pdf:
                self.total_pages = len(pdf.pages)
            self._show_status(f"已加载PDF，共 {self.total_pages} 页")
        except Exception as err:
            self._show_status(f"无法读取PDF：{err}", success=False)

    def _on_extract(self, e):
        if not self.input_file:
            self._show_status("请先选择PDF文件", success=False)
            return
        range_str = (self.range_field.value or '').strip()
        if not range_str:
            self._show_status("请输入页码范围", success=False)
            return
        try:
            indices = parse_page_range(range_str, self.total_pages)
        except (ValueError, TypeError):
            self._show_status("页码格式无效，请使用如 1,3,5-8 的格式", success=False)
            return
        if not indices:
            self._show_status("没有有效的页码", success=False)
            return

        save_picker = ft.FilePicker(on_result=lambda ev: self._do_save(ev, indices))
        self.page.overlay.append(save_picker)
        save_picker.save_file(
            dialog_title="保存提取的PDF",
            file_name="extracted_pages.pdf",
            allowed_extensions=["pdf"],
        )

    def _do_save(self, e, indices):
        if not e.path:
            return
        self.extract_btn.disabled = True
        self._show_status("正在提取页面...")

        def worker():
            try:
                with pikepdf.open(self.input_file) as src:
                    dst = pikepdf.new()
                    for idx in indices:
                        dst.pages.append(src.pages[idx])
                    tmp = e.path + ".tmp"
                    dst.save(tmp)
                    os.replace(tmp, e.path)
                self._show_status(f"已提取 {len(indices)} 页到新PDF")
            except Exception as err:
                self._show_status(f"提取失败：{err}", success=False)
            finally:
                self.extract_btn.disabled = False
                self.extract_btn.update()

        threading.Thread(target=worker, daemon=True).start()

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    PDFPageExtractorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
