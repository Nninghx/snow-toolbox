# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import io
import threading
import importlib.util
from pathlib import Path

import flet as ft
import pikepdf
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont as RLTTFont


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

# 注册项目字体供 reportlab 使用
_RL_FONT_NAME = "AlibabaPuHuiTi-PageNum"
_FONT_PATH = get_project_root() / 'Image' / 'AlibabaPuHuiTi-3-55-Regular.ttf'
if _FONT_PATH.exists():
    pdfmetrics.registerFont(RLTTFont(_RL_FONT_NAME, str(_FONT_PATH)))
else:
    _RL_FONT_NAME = "Helvetica"  # 回退


def create_page_number_overlay(page_width, page_height, page_num, total_pages,
                                position="bottom_center", font_size=12):
    """为单页创建页码叠加层 PDF（内存中）。"""
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(page_width, page_height))
    c.setFont(_RL_FONT_NAME, font_size)

    text = f"{page_num}"
    margin_y = 20 * mm
    margin_x = 15 * mm

    if position == "bottom_left":
        c.drawString(margin_x, margin_y, text)
    elif position == "bottom_right":
        text_w = c.stringWidth(text, _RL_FONT_NAME, font_size)
        c.drawString(page_width - margin_x - text_w, margin_y, text)
    else:  # bottom_center
        text_w = c.stringWidth(text, _RL_FONT_NAME, font_size)
        c.drawString((page_width - text_w) / 2, margin_y, text)

    c.save()
    buf.seek(0)
    return buf


class PDFPageNumberApp:
    """PDF添加页码 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.input_file = None
        self.total_pages = 0

        page.title = "PDF添加页码"
        page.window.width = 620
        page.window.height = 640
        page.window.min_width = 500
        page.window.min_height = 500
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.file_picker = ft.FilePicker(on_result=self._on_file_picked)
        page.overlay.append(self.file_picker)

        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                  expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)

        self.position_group = ft.RadioGroup(
            value="bottom_center",
            content=ft.Row([
                ft.Radio(value="bottom_left", label="左下角"),
                ft.Radio(value="bottom_center", label="底部居中"),
                ft.Radio(value="bottom_right", label="右下角"),
            ], spacing=16),
        )
        self.font_size_slider = ft.Slider(
            min=8, max=36, value=12, divisions=28,
            label="{value}",
            on_change=self._on_size_change,
        )
        self.size_display = ft.Text("12pt", size=14, weight=ft.FontWeight.BOLD,
                                     font_family=self.font_family)

        self.start_num_field = ft.TextField(
            label="起始页码", value="1", width=120, text_size=13,
            content_padding=8, border_radius=8,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.format_group = ft.RadioGroup(
            value="plain",
            content=ft.Row([
                ft.Radio(value="plain", label="纯数字"),
                ft.Radio(value="slash", label="1/N"),
                ft.Radio(value="dash", label="- 1 -"),
            ], spacing=12),
        )

        self.apply_btn = ft.ElevatedButton(
            "添加页码", icon=ft.Icons.LOOKS_ONE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self._on_apply,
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

        position_card = self._make_card("页码位置", self.position_group)

        size_card = self._make_card("字体大小", ft.Row([
            self.font_size_slider, self.size_display,
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))

        option_card = self._make_card("页码选项", ft.Column([
            ft.Row([
                ft.Text("起始页码：", size=13),
                self.start_num_field,
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Text("页码格式：", size=13),
            self.format_group,
        ], spacing=8))

        btn_row = ft.Row([self.apply_btn], alignment=ft.MainAxisAlignment.END)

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
                        ft.Icon(ft.Icons.LOOKS_ONE, size=32, color=ft.Colors.BLUE),
                        ft.Text("PDF添加页码", size=28, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    file_card, position_card, size_card, option_card, btn_row,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_size_change(self, e):
        self.size_display.value = f"{int(self.font_size_slider.value)}pt"
        self.page.update()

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

    def _format_page_num(self, page_num, total_pages):
        fmt = self.format_group.value
        if fmt == "slash":
            return f"{page_num}/{total_pages}"
        elif fmt == "dash":
            return f"- {page_num} -"
        return str(page_num)

    def _on_apply(self, e):
        if not self.input_file:
            self._show_status("请先选择PDF文件", success=False)
            return
        try:
            start_num = int(self.start_num_field.value or "1")
        except ValueError:
            self._show_status("起始页码无效", success=False)
            return

        save_picker = ft.FilePicker(on_result=lambda ev: self._do_save(ev, start_num))
        self.page.overlay.append(save_picker)
        save_picker.save_file(
            dialog_title="保存添加页码的PDF",
            file_name="numbered.pdf",
            allowed_extensions=["pdf"],
        )

    def _do_save(self, e, start_num):
        if not e.path:
            return
        self.apply_btn.disabled = True
        self._show_status("正在添加页码...")

        def worker():
            try:
                font_size = int(self.font_size_slider.value)
                position = self.position_group.value

                with pikepdf.open(self.input_file) as pdf:
                    total = len(pdf.pages)
                    for i, page in enumerate(pdf.pages):
                        page_num = start_num + i
                        display_text = self._format_page_num(page_num, total)
                        box = page.mediabox
                        w = float(box[2]) - float(box[0])
                        h = float(box[3]) - float(box[1])

                        buf = io.BytesIO()
                        c = rl_canvas.Canvas(buf, pagesize=(w, h))
                        c.setFont(_RL_FONT_NAME, font_size)
                        margin_y = 20 * mm
                        margin_x = 15 * mm

                        if position == "bottom_left":
                            c.drawString(margin_x, margin_y, display_text)
                        elif position == "bottom_right":
                            tw = c.stringWidth(display_text, _RL_FONT_NAME, font_size)
                            c.drawString(w - margin_x - tw, margin_y, display_text)
                        else:
                            tw = c.stringWidth(display_text, _RL_FONT_NAME, font_size)
                            c.drawString((w - tw) / 2, margin_y, display_text)
                        c.save()
                        buf.seek(0)

                        overlay_pdf = pikepdf.open(buf)
                        overlay_page = overlay_pdf.pages[0]
                        page.add_overlay(overlay_page)

                    tmp = e.path + ".tmp"
                    pdf.save(tmp)
                    os.replace(tmp, e.path)
                self._show_status(f"已为 {total} 页添加页码")
            except Exception as err:
                self._show_status(f"添加页码失败：{err}", success=False)
            finally:
                self.apply_btn.disabled = False
                self.apply_btn.update()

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
    PDFPageNumberApp(page)


if __name__ == "__main__":
    ft.app(target=main)
