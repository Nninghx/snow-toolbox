# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import os
import urllib.request
import urllib.error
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


class CoverDownloaderApp:
    """视频封面下载 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "视频封面下载"
        page.window.width = 640
        page.window.height = 640
        page.window.min_width = 500
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.url_field = ft.TextField(
            label="图片URL", width=400, value="",
            text_size=14, content_padding=10, border_radius=8,
        )
        self.preview_image = ft.Image(width=480, height=270, fit=ft.ImageFit.CONTAIN, border_radius=8)
        self.preview_image.visible = False
        self.save_path_text = ft.Text("", size=12, font_family=self.font_family,
                                       color=ft.Colors.BLUE_GREY_600)
        self.progress_bar = ft.ProgressBar(value=0, width=400, color=ft.Colors.BLUE_600)
        self.progress_bar.visible = False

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
        btn_preview = ft.OutlinedButton("预览", icon=ft.Icons.PREVIEW, on_click=self.on_preview)
        btn_download = ft.ElevatedButton(
            "下载保存", icon=ft.Icons.DOWNLOAD,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_download,
        )
        input_card = self._make_card("输入图片URL", ft.Column([
            ft.Row([self.url_field, btn_preview], spacing=8),
            ft.Row([btn_download], alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=8))

        result_card = self._make_card("预览与下载", ft.Column([
            ft.Container(self.preview_image, alignment=ft.alignment.center),
            self.progress_bar,
            self.save_path_text,
        ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, result_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_preview(self, e):
        url = (self.url_field.value or "").strip()
        if not url:
            self.show_status("请输入图片URL", success=False)
            return
        self.preview_image.src = url
        self.preview_image.visible = True
        self.page.update()

    def on_download(self, e):
        url = (self.url_field.value or "").strip()
        if not url:
            self.show_status("请输入图片URL", success=False)
            return

        try:
            # 确定保存路径
            import tempfile
            ext = ".jpg"
            if ".png" in url.lower():
                ext = ".png"
            elif ".webp" in url.lower():
                ext = ".webp"
            save_dir = Path(tempfile.gettempdir())
            save_path = save_dir / f"cover_{hash(url) % 99999}{ext}"

            self.progress_bar.visible = True
            self.progress_bar.value = 0
            self.page.update()

            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                total = int(resp.headers.get('Content-Length', 0))
                data = b''
                downloaded = 0
                while True:
                    chunk = resp.read(8192)
                    if not chunk:
                        break
                    data += chunk
                    downloaded += len(chunk)
                    if total > 0:
                        self.progress_bar.value = downloaded / total
                        self.page.update()

            with open(save_path, 'wb') as f:
                f.write(data)

            self.progress_bar.value = 1.0
            self.save_path_text.value = f"已保存至：{save_path}"
            self.show_status(f"图片下载成功（{len(data)} 字节）", success=True)
        except urllib.error.URLError as ex:
            self.show_status(f"网络错误：{ex.reason}", success=False)
        except Exception as ex:
            self.show_status(f"下载失败：{ex}", success=False)
        finally:
            self.progress_bar.visible = False
            self.page.update()


def main(page: ft.Page):
    CoverDownloaderApp(page)


if __name__ == "__main__":
    ft.app(target=main)
