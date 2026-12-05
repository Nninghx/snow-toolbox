# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import threading
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlparse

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


class BatchDownloadApp:
    """批量URL下载 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.is_downloading = False

        page.title = "批量URL下载"
        page.window.width = 700
        page.window.height = 680
        page.window.min_width = 560
        page.window.min_height = 540
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.url_text = ft.TextField(
            label="URL列表（每行一个URL）", multiline=True, min_lines=6, max_lines=12,
            text_size=12, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50, value="",
        )
        self.output_field = ft.TextField(
            label="保存目录", width=360, value="",
            text_size=13, content_padding=8, border_radius=8,
        )
        self.progress_bar = ft.ProgressBar(value=0, width=500, color=ft.Colors.BLUE_600)
        self.progress_text = ft.Text("就绪", size=12, font_family=self.font_family,
                                      color=ft.Colors.BLUE_GREY_600)
        self.log_area = ft.TextField(
            label="下载日志", multiline=True, min_lines=6, max_lines=12,
            read_only=True, text_size=11, content_padding=8, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        input_card = self._make_card("URL列表", self.url_text)

        dir_row = ft.Row([
            self.output_field,
            ft.ElevatedButton("选择目录", icon=ft.Icons.FOLDER_OPEN,
                              on_click=self.on_pick_dir),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        btn_start = ft.ElevatedButton(
            "开始下载", icon=ft.Icons.DOWNLOAD,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_start,
        )
        btn_stop = ft.OutlinedButton("停止", icon=ft.Icons.STOP, on_click=self.on_stop)

        controls_card = self._make_card("下载设置", ft.Column([
            dir_row, ft.Row([btn_start, btn_stop], spacing=8),
            self.progress_bar, self.progress_text,
        ], spacing=8))

        log_card = self._make_card("日志", self.log_area)

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, controls_card, log_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _append_log(self, msg):
        current = self.log_area.value or ""
        self.log_area.value = current + msg + "\n"
        self.page.update()

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_pick_dir(self, e):
        def on_result(ev: ft.FilePickerResultEvent):
            if ev.path:
                self.output_field.value = ev.path
                self.page.update()
        picker = ft.FilePicker(on_result=on_result)
        self.page.overlay.append(picker)
        self.page.update()
        picker.get_directory_path()

    def on_stop(self, e):
        self.is_downloading = False
        self._append_log("⛔ 用户手动停止")
        self.show_status("已停止下载", success=False)

    def on_start(self, e):
        urls = [u.strip() for u in (self.url_text.value or "").splitlines() if u.strip()]
        if not urls:
            self.show_status("请输入至少一个URL", success=False)
            return
        output_dir = (self.output_field.value or "").strip()
        if not output_dir:
            self.show_status("请选择保存目录", success=False)
            return

        self.is_downloading = True
        self.log_area.value = ""
        self.progress_bar.value = 0
        self.page.update()

        def download_task():
            success_count = 0
            fail_count = 0
            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

            for i, url in enumerate(urls):
                if not self.is_downloading:
                    break
                self.progress_text.value = f"下载中 {i+1}/{len(urls)}..."
                self.progress_bar.value = (i) / len(urls)
                self.page.update()

                try:
                    parsed = urlparse(url)
                    filename = Path(parsed.path).name or f"file_{i+1}"
                    save_path = Path(output_dir) / filename
                    req = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(req, timeout=30) as resp:
                        data = resp.read()
                    with open(save_path, 'wb') as f:
                        f.write(data)
                    success_count += 1
                    self._append_log(f"✅ [{i+1}] {filename} ({len(data)} 字节)")
                except Exception as ex:
                    fail_count += 1
                    self._append_log(f"❌ [{i+1}] {url[:60]}... - {ex}")

            self.progress_bar.value = 1.0
            self.progress_text.value = f"完成：成功 {success_count}，失败 {fail_count}"
            self.is_downloading = False
            self._append_log(f"\n📊 总计 {len(urls)} 个，成功 {success_count}，失败 {fail_count}")
            self.show_status(f"下载完成，成功 {success_count}，失败 {fail_count}", success=fail_count == 0)

        threading.Thread(target=download_task, daemon=True).start()


def main(page: ft.Page):
    BatchDownloadApp(page)


if __name__ == "__main__":
    ft.app(target=main)
