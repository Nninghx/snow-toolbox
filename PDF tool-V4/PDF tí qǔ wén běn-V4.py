# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import importlib.util
from pathlib import Path

import flet as ft
import fitz  # PyMuPDF：提取PDF文本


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


def extract_text_from_pdf(pdf_path: str) -> list[tuple[int, str]]:
    """提取PDF每页文本，返回 [(页码, 文本), ...] 列表。"""
    results = []
    doc = fitz.open(pdf_path)
    try:
        for i, page in enumerate(doc):
            text = page.get_text("text")
            results.append((i + 1, text))
    finally:
        doc.close()
    return results


class PDFTextExtractorApp:
    """PDF文本提取 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.extracted_pages: list[tuple[int, str]] = []

        page.title = "PDF提取文本"
        page.window.width = 700
        page.window.height = 680
        page.window.min_width = 520
        page.window.min_height = 500
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        page.overlay.append(self.file_picker)

        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                  expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        self.page_selector = ft.Dropdown(
            label="选择页面", value="all", width=160,
            text_size=13, content_padding=8, border_radius=8,
            options=[ft.dropdown.Option("all", "全部页面")],
            on_change=self._on_page_change,
        )
        self.result_area = ft.TextField(
            label="提取结果", multiline=True, min_lines=10, max_lines=20,
            read_only=True, text_size=13, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.stats_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)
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

        option_card = self._make_card("页面选择", ft.Row([
            self.page_selector,
            ft.Text("选择要查看的页面", size=12, color=ft.Colors.BLUE_GREY_500),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        btn_copy = ft.ElevatedButton("复制文本", icon=ft.Icons.COPY_ALL,
                                      bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                      on_click=self._on_copy)
        btn_clear = ft.OutlinedButton("清空结果", icon=ft.Icons.CLEAR,
                                       on_click=self._on_clear)
        btn_export = ft.OutlinedButton("导出为TXT", icon=ft.Icons.SAVE,
                                        on_click=self._on_export)
        button_row = ft.Row([btn_copy, btn_export, btn_clear], spacing=8, wrap=True)

        result_card = self._make_card("提取结果", self.result_area)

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
                        ft.Icon(ft.Icons.TEXT_SNIPPET, size=32, color=ft.Colors.BLUE),
                        ft.Text("PDF提取文本", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    file_card, option_card, button_row, result_card,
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
        self._do_extract()

    def _do_extract(self):
        try:
            self.extracted_pages = extract_text_from_pdf(self.input_file)
        except Exception as err:
            self._show_status(f"提取失败：{err}", success=False)
            return
        options = [ft.dropdown.Option("all", f"全部页面（共{len(self.extracted_pages)}页）")]
        for pg_num, _ in self.extracted_pages:
            options.append(ft.dropdown.Option(str(pg_num), f"第 {pg_num} 页"))
        self.page_selector.options = options
        self.page_selector.value = "all"
        self._refresh_result()
        self._show_status(f"已提取 {len(self.extracted_pages)} 页文本")

    def _on_page_change(self, e):
        self._refresh_result()
        self.page.update()

    def _refresh_result(self):
        sel = self.page_selector.value
        if sel == "all":
            parts = [f"===== 第 {pg} 页 =====\n{text}" for pg, text in self.extracted_pages]
            self.result_area.value = "\n\n".join(parts)
        else:
            pg_num = int(sel)
            for pg, text in self.extracted_pages:
                if pg == pg_num:
                    self.result_area.value = text
                    break
        total_chars = sum(len(t) for _, t in self.extracted_pages)
        self.stats_text.value = f"共 {len(self.extracted_pages)} 页，{total_chars} 个字符"

    def _on_copy(self, e):
        text = (self.result_area.value or '').strip()
        if not text:
            self._show_status("没有可复制的内容", success=False)
            return
        self.page.set_clipboard(text)
        self._show_status("已复制到剪贴板")

    def _on_clear(self, e):
        self.result_area.value = ""
        self._show_status("已清空")

    def _on_export(self, e):
        text = (self.result_area.value or '').strip()
        if not text:
            self._show_status("没有可导出的内容", success=False)
            return
        save_picker = ft.FilePicker(on_result=lambda ev: self._do_export(ev, text))
        self.page.overlay.append(save_picker)
        save_picker.save_file(
            dialog_title="导出为TXT文件",
            file_name="extracted_text.txt",
            allowed_extensions=["txt"],
        )

    def _do_export(self, e, text):
        if not e.path:
            return
        try:
            with open(e.path, 'w', encoding='utf-8') as f:
                f.write(text)
            self._show_status(f"已导出到：{os.path.basename(e.path)}")
        except Exception as err:
            self._show_status(f"导出失败：{err}", success=False)

    def _show_status(self, message, success=True):
        self.stats_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()


def main(page: ft.Page):
    PDFTextExtractorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
