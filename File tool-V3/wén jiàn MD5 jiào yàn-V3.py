# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import hashlib
import threading
import importlib.util
from pathlib import Path

import flet as ft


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

        return current_font[0]
    except Exception as exc:
        if root.winfo_exists():
            root.destroy()
        raise RuntimeError(f"启动前置检查失败：无法使用项目自带字体。{exc}") from exc
    finally:
        if root.winfo_exists():
            root.destroy()


APP_FONT_FAMILY = run_startup_preflight()


def compute_hashes(filepath, chunk_size=8192):
    """分块读取文件并计算 MD5、SHA1、SHA256 哈希值。"""
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            md5.update(chunk)
            sha1.update(chunk)
            sha256.update(chunk)
    return md5.hexdigest(), sha1.hexdigest(), sha256.hexdigest()


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class HashVerifierApp:
    def __init__(self):
        self.page = None
        self.target_file = None
        self.font_family = APP_FONT_FAMILY
        self.current_hashes = {}

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件MD5校验工具"
        page.window.width = 700
        page.window.height = 700
        page.window.center()
        page.padding = 0
        page.theme_mode = ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family=self.font_family)

        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        self.file_picker = ft.FilePicker(on_result=self.on_file_picked)
        page.overlay.append(self.file_picker)

        # --- 文件选择卡片 ---
        self.file_text = ft.Text(
            "未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
            font_family=self.font_family, expand=True,
            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        file_card = self._make_card(
            "选择文件",
            ft.Row([
                ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=18, color=ft.Colors.BLUE_GREY_400),
                self.file_text,
                ft.ElevatedButton("浏览", icon=ft.Icons.FILE_OPEN, on_click=self.browse_file),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 计算按钮 ---
        self.calc_btn = ft.ElevatedButton(
            "计算哈希", icon=ft.Icons.CALCULATE, on_click=self.do_calculate, height=40,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )

        # --- 哈希结果显示 ---
        self.md5_text = ft.TextField(
            label="MD5", readonly=True, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        self.sha1_text = ft.TextField(
            label="SHA1", readonly=True, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        self.sha256_text = ft.TextField(
            label="SHA256", readonly=True, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family, size=13),
        )

        self.copy_md5_btn = ft.IconButton(ft.Icons.CONTENT_COPY, on_click=lambda e: self._copy(self.md5_text.value), tooltip="复制")
        self.copy_sha1_btn = ft.IconButton(ft.Icons.CONTENT_COPY, on_click=lambda e: self._copy(self.sha1_text.value), tooltip="复制")
        self.copy_sha256_btn = ft.IconButton(ft.Icons.CONTENT_COPY, on_click=lambda e: self._copy(self.sha256_text.value), tooltip="复制")

        hash_card = self._make_card("哈希值", ft.Column([
            ft.Row([self.md5_text, self.copy_md5_btn], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.sha1_text, self.copy_sha1_btn], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.sha256_text, self.copy_sha256_btn], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8), visible=False)
        self.hash_card = hash_card

        # --- 校验卡片 ---
        self.verify_input = ft.TextField(
            label="输入预期哈希值进行校验", border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.verify_btn = ft.ElevatedButton(
            "校验", icon=ft.Icons.VERIFIED, on_click=self.do_verify, height=36,
        )
        self.verify_result = ft.Text(
            size=14, weight=ft.FontWeight.BOLD, font_family=self.font_family,
        )
        verify_card = self._make_card("哈希校验", ft.Column([
            ft.Row([self.verify_input, self.verify_btn], spacing=8,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.verify_result,
        ], spacing=8), visible=False)
        self.verify_card = verify_card

        # --- 文件信息 ---
        self.file_info = ft.Text(size=13, color=ft.Colors.BLUE_GREY_700,
                                 font_family=self.font_family)

        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.VERIFIED, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件MD5校验", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    file_card,
                    self.progress,
                    ft.Row([self.calc_btn], alignment=ft.MainAxisAlignment.END),
                    self.file_info,
                    hash_card,
                    verify_card,
                ], spacing=12, scroll=ft.ScrollMode.AUTO),
                expand=True, padding=ft.padding.all(16),
            ),
            ft.Container(
                content=self.status_text,
                padding=ft.padding.symmetric(vertical=8, horizontal=12),
                bgcolor=ft.Colors.BLUE_GREY_50, border_radius=8,
                border=ft.border.all(1, ft.Colors.GREY_300),
                margin=ft.margin.symmetric(horizontal=16, vertical=8),
            ),
        )
        return page

    def _make_card(self, title, content, visible=True):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
            visible=visible,
        )

    def _copy(self, text):
        if text:
            self.page.clipboard.set_data(ft.ClipboardData(text=text))
            self.show_status("已复制到剪贴板")

    def browse_file(self, e):
        self.file_picker.pick_files(dialog_title="选择要校验的文件", allow_multiple=False)

    def on_file_picked(self, e):
        if not e.files:
            return
        self.target_file = e.files[0].path
        self.file_text.value = os.path.basename(self.target_file)
        self.file_text.color = ft.Colors.BLUE_GREY_900
        self.hash_card.visible = False
        self.verify_card.visible = False
        self.page.update()

    def do_calculate(self, e):
        if not self.target_file or not os.path.isfile(self.target_file):
            self.show_status("请先选择有效文件", success=False)
            return

        self.calc_btn.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.hash_card.visible = False
        self.verify_card.visible = False
        self.show_status("正在计算哈希值...")
        self.calc_btn.update()
        threading.Thread(target=self._run_calc, daemon=True).start()

    def _run_calc(self):
        try:
            fpath = self.target_file
            fsize = os.path.getsize(fpath)
            md5, sha1, sha256 = compute_hashes(fpath)

            self.current_hashes = {'md5': md5, 'sha1': sha1, 'sha256': sha256}
            self.md5_text.value = md5
            self.sha1_text.value = sha1
            self.sha256_text.value = sha256
            self.file_info.value = f"文件: {os.path.basename(fpath)}  |  大小: {format_size(fsize)}"

            self.hash_card.visible = True
            self.verify_card.visible = True
            self.verify_result.value = ""
            self.show_status("哈希计算完成")
        except Exception as err:
            self.show_status(f"计算出错: {err}", success=False)
        finally:
            self.calc_btn.disabled = False
            self.progress.visible = False
            self.calc_btn.update()
            self.progress.update()
            self.hash_card.update()
            self.verify_card.update()
            self.file_info.update()
            self.verify_result.update()

    def do_verify(self, e):
        expected = (self.verify_input.value or "").strip().lower()
        if not expected:
            self.show_status("请输入预期哈希值", success=False)
            return
        if not self.current_hashes:
            self.show_status("请先计算哈希值", success=False)
            return

        matched = any(v == expected for v in self.current_hashes.values())
        if matched:
            self.verify_result.value = "✓ 校验通过 - 哈希值匹配！"
            self.verify_result.color = ft.Colors.GREEN
            self.show_status("校验通过！")
        else:
            self.verify_result.value = "✗ 校验失败 - 哈希值不匹配！"
            self.verify_result.color = ft.Colors.RED
            self.show_status("校验失败！", success=False)
        self.verify_result.update()

    def show_status(self, message: str, success: bool = True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True,
        )
        self.page.update()

    def show_info(self, title: str, message: str):
        self.page.dialog = ft.AlertDialog(
            title=ft.Text(title, font_family=self.font_family),
            content=ft.Text(message, font_family=self.font_family),
            actions=[ft.TextButton("关闭", on_click=lambda e: self.close_dialog())],
        )
        self.page.dialog.open = True
        self.page.update()

    def close_dialog(self, e=None):
        if self.page.dialog:
            self.page.dialog.open = False
            self.page.update()


if __name__ == '__main__':
    app = HashVerifierApp()
    ft.app(target=app.build)
