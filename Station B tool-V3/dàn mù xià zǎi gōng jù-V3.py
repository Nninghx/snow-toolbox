# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import json
import re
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


def extract_bvid(text: str) -> str:
    """从URL或文本中提取BV号"""
    m = re.search(r'(BV\w{10})', text)
    if m:
        return m.group(1)
    raise ValueError("无法识别有效的BV号")


def get_cid(bvid: str) -> int:
    """获取视频 CID"""
    url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode('utf-8'))
    if data.get("code") != 0:
        raise ValueError(data.get("message", "获取CID失败"))
    return data["data"]["cid"]


def fetch_danmaku(cid: int) -> list[str]:
    """获取弹幕列表（XML格式解析）"""
    url = f"https://comment.bilibili.com/{cid}.xml"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
               "Accept-Encoding": "identity"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
    # 尝试解码
    text = raw.decode('utf-8', errors='ignore')
    # 正则提取弹幕内容 <d ...>text</d>
    items = re.findall(r'<d [^>]*>([^<]*)</d>', text)
    return items


class DanmakuApp:
    """弹幕下载工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "B站弹幕下载工具"
        page.window.width = 660
        page.window.height = 680
        page.window.min_width = 520
        page.window.min_height = 540
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.input_field = ft.TextField(
            label="BV号或视频链接", width=360, value="",
            text_size=14, content_padding=10, border_radius=8,
        )
        self.danmaku_text = ft.TextField(
            label="弹幕内容", multiline=True, min_lines=8, max_lines=20,
            read_only=True, text_size=12, content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.count_text = ft.Text("", size=12, font_family=self.font_family,
                                   color=ft.Colors.BLUE_GREY_600)
        self.danmaku_list: list[str] = []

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
        btn_download = ft.ElevatedButton(
            "下载弹幕", icon=ft.Icons.DOWNLOAD,
            bgcolor=ft.Colors.PINK_600, color=ft.Colors.WHITE,
            on_click=self.on_download,
        )
        input_card = self._make_card("输入", ft.Column([
            ft.Row([self.input_field, btn_download], spacing=8,
                    alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=8))

        btn_save_txt = ft.OutlinedButton("保存TXT", icon=ft.Icons.SAVE, on_click=self.on_save_txt)
        btn_copy = ft.OutlinedButton("复制全部", icon=ft.Icons.COPY_ALL, on_click=self.on_copy)
        btn_card = ft.Row([btn_save_txt, btn_copy], spacing=8)

        result_card = self._make_card("弹幕列表", ft.Column([
            self.count_text, self.danmaku_text, btn_card,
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

    def on_download(self, e):
        text = (self.input_field.value or "").strip()
        if not text:
            self.show_status("请输入BV号或视频链接", success=False)
            return
        try:
            bvid = extract_bvid(text)
            cid = get_cid(bvid)
            self.danmaku_list = fetch_danmaku(cid)
            if not self.danmaku_list:
                self.show_status("未获取到弹幕", success=False)
                return
            self.danmaku_text.value = '\n'.join(self.danmaku_list[:500])
            self.count_text.value = f"共获取 {len(self.danmaku_list)} 条弹幕（显示前500条）"
            self.show_status(f"成功获取 {len(self.danmaku_list)} 条弹幕", success=True)
        except urllib.error.URLError as ex:
            self.show_status(f"网络错误：{ex.reason}", success=False)
        except (ValueError, KeyError, json.JSONDecodeError) as ex:
            self.show_status(f"下载失败：{ex}", success=False)

    def on_save_txt(self, e):
        if not self.danmaku_list:
            self.show_status("请先下载弹幕", success=False)
            return
        try:
            import tempfile
            save_path = str(Path(tempfile.gettempdir()) / "danmaku_output.txt")
            with open(save_path, 'w', encoding='utf-8') as f:
                f.write('\n'.join(self.danmaku_list))
            self.show_status(f"弹幕已保存至：{save_path}", success=True)
        except Exception as ex:
            self.show_status(f"保存失败：{ex}", success=False)

    def on_copy(self, e):
        text = (self.danmaku_text.value or "").strip()
        if not text:
            self.show_status("没有可复制的弹幕", success=False)
            return
        self.page.set_clipboard(text)
        self.show_status("弹幕已复制到剪贴板", success=True)


def main(page: ft.Page):
    DanmakuApp(page)


if __name__ == "__main__":
    ft.app(target=main)
