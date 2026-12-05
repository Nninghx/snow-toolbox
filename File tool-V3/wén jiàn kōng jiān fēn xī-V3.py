# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import importlib.util
from pathlib import Path
from collections import defaultdict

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


def scan_directory(folder_path):
    """扫描目录，返回文件列表和子目录大小统计。"""
    files = []  # [(path, size), ...]
    dir_sizes = defaultdict(int)  # {子目录名: 总大小}
    ext_sizes = defaultdict(int)  # {扩展名: 总大小}
    ext_counts = defaultdict(int)

    for root, dirs, fnames in os.walk(folder_path):
        for fname in fnames:
            fpath = os.path.join(root, fname)
            try:
                fsize = os.path.getsize(fpath)
            except OSError:
                continue
            files.append((fpath, fsize))

            # 子目录统计（相对于根目录的第一级）
            rel = os.path.relpath(root, folder_path)
            top_dir = rel.split(os.sep)[0] if rel != '.' else '(根目录)'
            dir_sizes[top_dir] += fsize

            # 扩展名统计
            _, ext = os.path.splitext(fname)
            ext = ext.lower() or '(无扩展名)'
            ext_sizes[ext] += fsize
            ext_counts[ext] += 1

    return files, dict(dir_sizes), dict(ext_sizes), dict(ext_counts)


class SpaceAnalyzerApp:
    def __init__(self):
        self.page = None
        self.target_dir = None
        self.font_family = APP_FONT_FAMILY
        self._scanning = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件空间分析工具"
        page.window.width = 800
        page.window.height = 820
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
            "选择目录",
            ft.Row([
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
                self.dir_text,
                ft.ElevatedButton("浏览", icon=ft.Icons.FOLDER_OPEN, on_click=self.browse_directory),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 操作按钮 ---
        self.scan_btn = ft.ElevatedButton(
            "扫描分析", icon=ft.Icons.ANALYTICS, on_click=self.do_scan, height=40,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )

        # --- 总览卡片 ---
        self.summary_text = ft.Text(size=14, font_family=self.font_family,
                                    color=ft.Colors.BLUE_GREY_800)
        summary_card = self._make_card("总览", self.summary_text)

        # --- 最大文件列表 ---
        self.top_files_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        top_files_card = ft.Container(
            content=ft.Column([
                ft.Text("最大文件 TOP 20", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.top_files_list, height=260),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

        # --- 目录大小分布 ---
        self.dir_size_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        dir_size_card = ft.Container(
            content=ft.Column([
                ft.Text("子目录大小分布", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.dir_size_list, height=200),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

        # --- 扩展名统计 ---
        self.ext_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        ext_card = ft.Container(
            content=ft.Column([
                ft.Text("文件类型统计", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.ext_list, height=180),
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
                        ft.Icon(ft.Icons.ANALYTICS, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件空间分析", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    dir_card,
                    self.progress,
                    ft.Row([self.scan_btn], alignment=ft.MainAxisAlignment.END),
                    summary_card,
                    top_files_card,
                    dir_size_card,
                    ext_card,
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

    def _make_bar(self, label, size_bytes, max_size, max_width=400):
        """创建大小条形图组件。"""
        ratio = size_bytes / max_size if max_size > 0 else 0
        bar_width = max(int(ratio * max_width), 2)
        return ft.Container(
            content=ft.Row([
                ft.Text(label, size=11, font_family=self.font_family,
                        width=120, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Container(
                    width=bar_width, height=16,
                    bgcolor=ft.Colors.BLUE_300, border_radius=3,
                ),
                ft.Text(format_size(size_bytes), size=11, font_family=self.font_family,
                        color=ft.Colors.BLUE_GREY_600),
            ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.padding.symmetric(vertical=2),
        )

    def browse_directory(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择要分析的目录")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        self.page.update()

    def do_scan(self, e):
        if not self.target_dir:
            self.show_status("请先选择目录", success=False)
            return
        if self._scanning:
            return

        self._scanning = True
        self.scan_btn.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.top_files_list.controls.clear()
        self.dir_size_list.controls.clear()
        self.ext_list.controls.clear()
        self.summary_text.value = "正在扫描..."
        self.show_status("正在分析目录...")
        self.scan_btn.update()
        threading.Thread(target=self._run_scan, daemon=True).start()

    def _run_scan(self):
        try:
            files, dir_sizes, ext_sizes, ext_counts = scan_directory(self.target_dir)

            total_size = sum(s for _, s in files)
            total_files = len(files)

            # 总览
            self.summary_text.value = (
                f"目录: {self.target_dir}\n"
                f"总大小: {format_size(total_size)}  |  "
                f"文件数: {total_files}  |  "
                f"子目录数: {len(dir_sizes) - (1 if '(根目录)' in dir_sizes else 0)}"
            )
            self.summary_text.update()

            # TOP 20 最大文件
            sorted_files = sorted(files, key=lambda x: x[1], reverse=True)[:20]
            max_file_size = sorted_files[0][1] if sorted_files else 1

            self.top_files_list.controls.clear()
            for rank, (fpath, fsize) in enumerate(sorted_files, 1):
                rel_path = os.path.relpath(fpath, self.target_dir)
                ratio = fsize / max_file_size if max_file_size > 0 else 0
                bar_width = max(int(ratio * 200), 2)
                self.top_files_list.controls.append(
                    ft.Container(
                        content=ft.Row([
                            ft.Text(f"#{rank}", size=11, font_family=self.font_family,
                                    width=30, color=ft.Colors.BLUE_GREY_500),
                            ft.Container(
                                width=bar_width, height=14,
                                bgcolor=ft.Colors.BLUE_300 if rank <= 5 else ft.Colors.BLUE_200,
                                border_radius=3,
                            ),
                            ft.Text(format_size(fsize), size=11, font_family=self.font_family,
                                    width=80, color=ft.Colors.BLUE_GREY_600),
                            ft.Text(rel_path, size=11, font_family=self.font_family,
                                    expand=True, no_wrap=True,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.padding.symmetric(vertical=2, horizontal=4),
                        border_radius=4,
                        bgcolor=ft.Colors.RED_50 if rank <= 3 else ft.Colors.GREY_50,
                    )
                )
            self.top_files_list.update()

            # 子目录大小分布
            sorted_dirs = sorted(dir_sizes.items(), key=lambda x: x[1], reverse=True)
            max_dir_size = sorted_dirs[0][1] if sorted_dirs else 1

            self.dir_size_list.controls.clear()
            for dir_name, dir_size in sorted_dirs:
                self.dir_size_list.controls.append(
                    self._make_bar(dir_name, dir_size, max_dir_size)
                )
            self.dir_size_list.update()

            # 扩展名统计
            sorted_exts = sorted(ext_sizes.items(), key=lambda x: x[1], reverse=True)
            max_ext_size = sorted_exts[0][1] if sorted_exts else 1

            self.ext_list.controls.clear()
            for ext, ext_size in sorted_exts[:15]:
                count = ext_counts.get(ext, 0)
                ratio = ext_size / max_ext_size if max_ext_size > 0 else 0
                bar_width = max(int(ratio * 200), 2)
                self.ext_list.controls.append(
                    ft.Container(
                        content=ft.Row([
                            ft.Text(ext, size=11, font_family=self.font_family,
                                    width=80, no_wrap=True),
                            ft.Container(
                                width=bar_width, height=14,
                                bgcolor=ft.Colors.TEAL_300, border_radius=3,
                            ),
                            ft.Text(f"{format_size(ext_size)} ({count}个)",
                                    size=11, font_family=self.font_family,
                                    color=ft.Colors.BLUE_GREY_600),
                        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.padding.symmetric(vertical=2, horizontal=4),
                        border_radius=4, bgcolor=ft.Colors.GREY_50,
                    )
                )
            self.ext_list.update()

            self.show_status(f"分析完成：{total_files} 个文件，总大小 {format_size(total_size)}")
        except Exception as err:
            self.show_status(f"分析出错: {err}", success=False)
        finally:
            self._scanning = False
            self.scan_btn.disabled = False
            self.progress.visible = False
            self.scan_btn.update()
            self.progress.update()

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
    app = SpaceAnalyzerApp()
    ft.app(target=app.build)
