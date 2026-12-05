# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import fnmatch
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


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class FileSearchApp:
    def __init__(self):
        self.page = None
        self.target_dir = None
        self.font_family = APP_FONT_FAMILY
        self._searching = False
        self._cancelled = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件搜索工具"
        page.window.width = 750
        page.window.height = 780
        page.window.center()
        page.padding = 0
        page.theme_mode = ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family=self.font_family)

        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        self.dir_picker = ft.FilePicker(on_result=self.on_dir_picked)
        page.overlay.append(self.dir_picker)

        # --- 目录选择卡片 ---
        self.dir_text = ft.Text(
            "未选择目录", size=13, color=ft.Colors.BLUE_GREY_500,
            font_family=self.font_family, expand=True,
            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        dir_card = self._make_card(
            "搜索目录",
            ft.Row([
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
                self.dir_text,
                ft.ElevatedButton("浏览", icon=ft.Icons.FOLDER_OPEN, on_click=self.browse_directory),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 搜索条件卡片 ---
        self.name_pattern = ft.TextField(
            label="文件名模式（如 *.py, test*.txt）", width=300, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.content_search = ft.TextField(
            label="文件内容搜索（可选）", width=300, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.recursive_check = ft.Checkbox(
            label="递归搜索子文件夹", value=True,
            label_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        self.case_sensitive = ft.Checkbox(
            label="区分大小写", value=False,
            label_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        search_card = self._make_card("搜索条件", ft.Column([
            ft.Row([self.name_pattern, self.content_search], spacing=12, wrap=True),
            ft.Row([self.recursive_check, self.case_sensitive], spacing=16),
        ], spacing=10))

        # --- 操作按钮 ---
        self.search_btn = ft.ElevatedButton(
            "搜索", icon=ft.Icons.SEARCH, on_click=self.do_search, height=40,
        )
        self.cancel_btn = ft.ElevatedButton(
            "取消", icon=ft.Icons.CANCEL, on_click=self.do_cancel, height=40,
            visible=False, color=ft.Colors.WHITE, bgcolor=ft.Colors.RED,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )
        self.search_stats = ft.Text(size=13, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        # --- 结果列表 ---
        self.result_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        result_card = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("搜索结果", size=13, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                    self.search_stats,
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Container(content=self.result_list, height=360),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.SEARCH, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件搜索", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    dir_card, search_card,
                    ft.Row([self.progress], spacing=12,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Row([self.cancel_btn, self.search_btn],
                           alignment=ft.MainAxisAlignment.END, spacing=12),
                    result_card,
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

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def browse_directory(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择搜索目录")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        self.result_list.controls.clear()
        self.page.update()

    def do_cancel(self, e):
        self._cancelled = True
        self.show_status("正在取消搜索...")

    def _match_content(self, filepath, search_text, case_sensitive):
        """检查文件内容是否包含搜索文本。"""
        encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
        for enc in encodings:
            try:
                with open(filepath, 'r', encoding=enc, errors='strict') as f:
                    content = f.read()
                if case_sensitive:
                    return search_text in content
                else:
                    return search_text.lower() in content.lower()
            except (UnicodeDecodeError, UnicodeError):
                continue
            except Exception:
                return False
        return False

    def do_search(self, e):
        if not self.target_dir:
            self.show_status("请先选择搜索目录", success=False)
            return
        name_pat = (self.name_pattern.value or "").strip()
        content_text = (self.content_search.value or "").strip()
        if not name_pat and not content_text:
            self.show_status("请输入文件名模式或内容搜索关键词", success=False)
            return

        self._searching = True
        self._cancelled = False
        self.search_btn.disabled = True
        self.cancel_btn.visible = True
        self.progress.visible = True
        self.progress.value = None
        self.result_list.controls.clear()
        self.search_stats.value = "搜索中..."
        self.show_status("正在搜索...")
        self.search_btn.update()
        self.cancel_btn.update()
        threading.Thread(
            target=self._run_search,
            args=(name_pat, content_text),
            daemon=True,
        ).start()

    def _run_search(self, name_pat, content_text):
        results = []
        try:
            case_sensitive = self.case_sensitive.value
            recursive = self.recursive_check.value

            if recursive:
                walker = os.walk(self.target_dir)
            else:
                walker = [(self.target_dir, [], os.listdir(self.target_dir))]

            for root, dirs, files in walker:
                if self._cancelled:
                    break
                for fname in files:
                    if self._cancelled:
                        break
                    fpath = os.path.join(root, fname)

                    # 文件名匹配
                    if name_pat:
                        if case_sensitive:
                            if not fnmatch.fnmatchcase(fname, name_pat):
                                continue
                        else:
                            if not fnmatch.fnmatch(fname.lower(), name_pat.lower()):
                                continue

                    # 内容匹配
                    if content_text:
                        if not self._match_content(fpath, content_text, case_sensitive):
                            continue

                    try:
                        fsize = os.path.getsize(fpath)
                    except OSError:
                        fsize = 0
                    results.append((fpath, fsize))

                    # 每找到10个结果更新一次UI
                    if len(results) % 10 == 0:
                        self._append_results(results[-10:])

            # 追加剩余结果
            remainder = len(results) % 10
            if remainder:
                self._append_results(results[-remainder:])

            stats = f"搜索完成：找到 {len(results)} 个匹配文件"
            if self._cancelled:
                stats += "（已取消）"
            self.search_stats.value = stats
            self.search_stats.update()
            self.show_status(stats)
        except Exception as err:
            self.show_status(f"搜索出错: {err}", success=False)
        finally:
            self._searching = False
            self.search_btn.disabled = False
            self.cancel_btn.visible = False
            self.progress.visible = False
            self.search_btn.update()
            self.cancel_btn.update()
            self.progress.update()

    def _append_results(self, items):
        for fpath, fsize in items:
            self.result_list.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=14,
                                color=ft.Colors.BLUE_GREY_400),
                        ft.Text(fpath, size=12, font_family=self.font_family,
                                expand=True, no_wrap=True,
                                overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Text(format_size(fsize), size=11,
                                font_family=self.font_family,
                                color=ft.Colors.BLUE_GREY_500),
                    ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=ft.padding.symmetric(vertical=3, horizontal=6),
                    border_radius=4, bgcolor=ft.Colors.GREY_50,
                )
            )
        self.result_list.update()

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
    app = FileSearchApp()
    ft.app(target=app.build)
