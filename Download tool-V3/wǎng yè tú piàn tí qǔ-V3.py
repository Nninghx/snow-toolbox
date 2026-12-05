# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import re
import threading
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urljoin, urlparse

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


def extract_image_urls(page_url: str) -> list[str]:
    """从网页中提取所有图片URL"""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    req = urllib.request.Request(page_url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode('utf-8', errors='ignore')

    # 匹配 img src、data-src、data-original 等属性
    patterns = [
        r'<img[^>]+src=["\']([^"\']+)["\']',
        r'<img[^>]+data-src=["\']([^"\']+)["\']',
        r'<img[^>]+data-original=["\']([^"\']+)["\']',
    ]
    urls = set()
    for pattern in patterns:
        for match in re.finditer(pattern, html, re.IGNORECASE):
            img_url = match.group(1).strip()
            if img_url.startswith('//'):
                img_url = 'https:' + img_url
            elif img_url.startswith('/'):
                img_url = urljoin(page_url, img_url)
            if img_url.startswith('http'):
                urls.add(img_url)

    return sorted(urls)


class WebImageExtractorApp:
    """网页图片提取 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.image_urls: list[str] = []

        page.title = "网页图片提取"
        page.window.width = 680
        page.window.height = 700
        page.window.min_width = 540
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.url_field = ft.TextField(
            label="网页URL", width=400, value="",
            text_size=14, content_padding=10, border_radius=8,
        )
        self.url_list = ft.TextField(
            label="提取的图片URL", multiline=True, min_lines=8, max_lines=16,
            read_only=True, text_size=11, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.count_text = ft.Text("", size=12, font_family=self.font_family,
                                   color=ft.Colors.BLUE_GREY_600)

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
        btn_extract = ft.ElevatedButton(
            "提取图片", icon=ft.Icons.IMAGE_SEARCH,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_extract,
        )
        input_card = self._make_card("输入网页URL", ft.Column([
            ft.Row([self.url_field, btn_extract], spacing=8,
                    alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=8))

        btn_copy = ft.OutlinedButton("复制全部URL", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_save = ft.OutlinedButton("保存URL列表", icon=ft.Icons.SAVE,
                                      on_click=self.on_save)

        result_card = self._make_card("图片URL列表", ft.Column([
            self.count_text, self.url_list,
            ft.Row([btn_copy, btn_save], spacing=8, alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=6))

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

    def on_extract(self, e):
        url = (self.url_field.value or "").strip()
        if not url:
            self.show_status("请输入网页URL", success=False)
            return
        if not url.startswith("http"):
            url = "https://" + url

        try:
            self.image_urls = extract_image_urls(url)
            if not self.image_urls:
                self.show_status("未找到任何图片URL", success=False)
                return
            self.url_list.value = '\n'.join(self.image_urls)
            self.count_text.value = f"共提取 {len(self.image_urls)} 张图片URL"
            self.show_status(f"成功提取 {len(self.image_urls)} 张图片", success=True)
        except urllib.error.URLError as ex:
            self.show_status(f"网络错误：{ex.reason}", success=False)
        except Exception as ex:
            self.show_status(f"提取失败：{ex}", success=False)

    def on_copy(self, e):
        text = (self.url_list.value or "").strip()
        if not text:
            self.show_status("没有可复制的URL", success=False)
            return
        self.page.set_clipboard(text)
        self.show_status("URL列表已复制", success=True)

    def on_save(self, e):
        if not self.image_urls:
            self.show_status("请先提取图片URL", success=False)
            return
        try:
            import tempfile
            save_path = str(Path(tempfile.gettempdir()) / "image_urls.txt")
            with open(save_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(self.image_urls))
            self.show_status(f"URL列表已保存至：{save_path}", success=True)
        except Exception as ex:
            self.show_status(f"保存失败：{ex}", success=False)


def main(page: ft.Page):
    WebImageExtractorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
