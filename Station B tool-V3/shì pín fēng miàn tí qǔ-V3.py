# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import json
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


def fetch_bilibili_cover(bvid: str) -> str:
    """通过 BV 号获取 Bilibili 视频封面 URL"""
    url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode('utf-8'))
    if data.get("code") != 0:
        raise ValueError(data.get("message", "未知错误"))
    return data["data"]["pic"]


class BiliCoverApp:
    """视频封面提取 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "B站视频封面提取"
        page.window.width = 640
        page.window.height = 620
        page.window.min_width = 500
        page.window.min_height = 500
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.bvid_field = ft.TextField(
            label="BV号（如 BV1xx411c7mD）", width=360, value="",
            text_size=14, content_padding=10, border_radius=8,
        )
        self.cover_url_text = ft.Text("", size=12, font_family=self.font_family,
                                       color=ft.Colors.BLUE_GREY_600, no_wrap=False)
        self.cover_image = ft.Image(width=480, height=270, fit=ft.ImageFit.CONTAIN,
                                     border_radius=8)
        self.cover_image.visible = False
        self.cover_url = ""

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
            "提取封面", icon=ft.Icons.IMAGE_SEARCH,
            bgcolor=ft.Colors.PINK_600, color=ft.Colors.WHITE,
            on_click=self.on_extract,
        )
        input_card = self._make_card("输入BV号", ft.Column([
            ft.Row([self.bvid_field, btn_extract], spacing=8,
                    alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=8))

        btn_save = ft.OutlinedButton("保存封面图片", icon=ft.Icons.SAVE,
                                      on_click=self.on_save)
        result_card = self._make_card("封面预览", ft.Column([
            ft.Container(self.cover_image, alignment=ft.alignment.center),
            self.cover_url_text,
            ft.Row([btn_save], alignment=ft.MainAxisAlignment.CENTER),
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

    def on_extract(self, e):
        bvid = (self.bvid_field.value or "").strip()
        if not bvid:
            self.show_status("请输入BV号", success=False)
            return
        if not bvid.startswith("BV"):
            bvid = "BV" + bvid
        try:
            cover_url = fetch_bilibili_cover(bvid)
            self.cover_url = cover_url
            self.cover_image.src = cover_url
            self.cover_image.visible = True
            self.cover_url_text.value = f"封面URL：{cover_url}"
            self.show_status("封面提取成功", success=True)
        except urllib.error.URLError as ex:
            self.show_status(f"网络错误：{ex.reason}", success=False)
        except (ValueError, KeyError, json.JSONDecodeError) as ex:
            self.show_status(f"提取失败：{ex}", success=False)

    def on_save(self, e):
        if not self.cover_url:
            self.show_status("请先提取封面", success=False)
            return
        try:
            import tempfile, os
            bvid = (self.bvid_field.value or "").strip()
            save_path = str(Path(tempfile.gettempdir()) / f"{bvid}_cover.jpg")
            headers = {"User-Agent": "Mozilla/5.0"}
            req = urllib.request.Request(self.cover_url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                with open(save_path, 'wb') as f:
                    f.write(resp.read())
            self.show_status(f"封面已保存至：{save_path}", success=True)
        except Exception as ex:
            self.show_status(f"保存失败：{ex}", success=False)


def main(page: ft.Page):
    BiliCoverApp(page)


if __name__ == "__main__":
    ft.app(target=main)
