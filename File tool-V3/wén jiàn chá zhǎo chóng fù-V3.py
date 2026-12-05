# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import hashlib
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


def compute_md5(filepath, chunk_size=8192):
    """分块读取文件并计算 MD5 哈希值。"""
    h = hashlib.md5()
    with open(filepath, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def format_size(size_bytes):
    """将字节数格式化为可读大小字符串。"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class DuplicateFinderApp:
    def __init__(self):
        self.page = None
        self.target_dir = None
        self.font_family = APP_FONT_FAMILY
        self.duplicates = {}  # {md5: [(path, size), ...]}
        self._scanning = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件查找重复工具"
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
        self.recursive_check = ft.Checkbox(
            label="递归扫描子文件夹", value=True,
            label_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        dir_card = self._make_card(
            "选择目录",
            ft.Column([
                ft.Row([
                    ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
                    self.dir_text,
                    ft.ElevatedButton("浏览", icon=ft.Icons.FOLDER_OPEN, on_click=self.browse_directory),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                self.recursive_check,
            ], spacing=6),
        )

        # --- 操作按钮 ---
        self.scan_btn = ft.ElevatedButton(
            "扫描重复文件", icon=ft.Icons.SEARCH, on_click=self.do_scan, height=40,
        )
        self.delete_btn = ft.ElevatedButton(
            "删除选中重复项", icon=ft.Icons.DELETE_SWEEP,
            on_click=self.do_delete, height=40, disabled=True,
            color=ft.Colors.WHITE, bgcolor=ft.Colors.RED,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )
        self.scan_stats = ft.Text(size=13, color=ft.Colors.BLUE_GREY_700,
                                  font_family=self.font_family)

        # --- 结果列表 ---
        self.result_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        result_card = ft.Container(
            content=ft.Column([
                ft.Row([
                    ft.Text("扫描结果", size=13, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                    self.scan_stats,
                ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Container(content=self.result_list, height=380),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

        # --- 状态栏 ---
        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.FIND_REPLACE, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件查找重复", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    dir_card,
                    ft.Row([self.progress, self.delete_btn], spacing=12,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    ft.Row([self.scan_btn], alignment=ft.MainAxisAlignment.END),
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
        self.dir_picker.get_directory_path(dialog_title="选择要扫描的目录")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        self.result_list.controls.clear()
        self.delete_btn.disabled = True
        self.duplicates.clear()
        self.page.update()

    def do_scan(self, e):
        if not self.target_dir:
            self.show_status("请先选择目录", success=False)
            return
        if self._scanning:
            return
        self._scanning = True
        self.scan_btn.disabled = True
        self.delete_btn.disabled = True
        self.progress.visible = True
        self.progress.value = None  # indeterminate
        self.result_list.controls.clear()
        self.duplicates.clear()
        self.show_status("正在扫描文件...")
        self.scan_btn.update()
        threading.Thread(target=self._run_scan, daemon=True).start()

    def _run_scan(self):
        try:
            # 第一步：按文件大小分组（快速预筛选）
            size_groups = defaultdict(list)
            if self.recursive_check.value:
                for root, dirs, files in os.walk(self.target_dir):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        try:
                            fsize = os.path.getsize(fpath)
                            if fsize > 0:
                                size_groups[fsize].append(fpath)
                        except OSError:
                            continue
            else:
                for entry in os.scandir(self.target_dir):
                    if entry.is_file():
                        try:
                            fsize = entry.stat().st_size
                            if fsize > 0:
                                size_groups[fsize].append(entry.path)
                        except OSError:
                            continue

            # 第二步：对同大小文件计算 MD5
            hash_groups = defaultdict(list)
            candidates = [f for group in size_groups.values() if len(group) > 1 for f in group]
            total = len(candidates)

            for i, fpath in enumerate(candidates):
                try:
                    md5 = compute_md5(fpath)
                    fsize = os.path.getsize(fpath)
                    hash_groups[md5].append((fpath, fsize))
                except Exception:
                    continue
                if total > 0:
                    self.progress.value = (i + 1) / total
                    self.progress.update()

            # 筛选出有重复的组
            self.duplicates = {h: files for h, files in hash_groups.items() if len(files) > 1}

            # 显示结果
            self.result_list.controls.clear()
            dup_count = sum(len(v) - 1 for v in self.duplicates.values())
            total_files = sum(len(v) for v in self.duplicates.values())

            for md5_hash, files in self.duplicates.items():
                size = files[0][1]
                header = ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.WARNING_AMBER, size=16, color=ft.Colors.ORANGE),
                        ft.Text(f"MD5: {md5_hash[:12]}... | 大小: {format_size(size)} | "
                                f"重复: {len(files)} 个文件",
                                size=12, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family, color=ft.Colors.ORANGE_800),
                    ], spacing=6),
                    padding=ft.padding.symmetric(vertical=4, horizontal=8),
                    bgcolor=ft.Colors.ORANGE_50, border_radius=4,
                )
                self.result_list.controls.append(header)

                for j, (fpath, fsize) in enumerate(files):
                    keep_first = (j == 0)
                    cb = ft.Checkbox(
                        value=False if not keep_first else False,
                        label_style=ft.TextStyle(font_family=self.font_family, size=12),
                    )
                    self.result_list.controls.append(
                        ft.Container(
                            content=ft.Row([
                                cb,
                                ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=14,
                                        color=ft.Colors.GREEN if keep_first else ft.Colors.BLUE_GREY_400),
                                ft.Text(
                                    ("保留 " if keep_first else "        ") + fpath,
                                    size=12, font_family=self.font_family,
                                    expand=True, no_wrap=True,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                    color=ft.Colors.GREEN_800 if keep_first else ft.Colors.BLUE_GREY_700,
                                ),
                            ], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                            padding=ft.padding.symmetric(vertical=2, horizontal=12),
                            data=(cb, fpath),
                        )
                    )

            stats = f"共发现 {len(self.duplicates)} 组重复，涉及 {total_files} 个文件，" \
                    f"可删除 {dup_count} 个重复项"
            self.scan_stats.value = stats
            self.scan_stats.update()

            self.delete_btn.disabled = len(self.duplicates) == 0
            self.show_status(stats)
        except Exception as err:
            self.show_status(f"扫描出错: {err}", success=False)
        finally:
            self._scanning = False
            self.scan_btn.disabled = False
            self.progress.visible = False
            self.scan_btn.update()
            self.delete_btn.update()
            self.progress.update()

    def do_delete(self, e):
        if not self.duplicates:
            return
        # 收集选中的文件
        selected = []
        for ctrl in self.result_list.controls:
            if hasattr(ctrl, 'data') and ctrl.data:
                cb, fpath = ctrl.data
                if cb.value:
                    selected.append(fpath)

        if not selected:
            self.show_status("请勾选要删除的重复文件", success=False)
            return

        self.delete_btn.disabled = True
        self.show_status(f"正在删除 {len(selected)} 个文件...")
        threading.Thread(target=self._run_delete, args=(selected,), daemon=True).start()

    def _run_delete(self, selected):
        success = fail = 0
        try:
            for fpath in selected:
                try:
                    os.remove(fpath)
                    success += 1
                except Exception:
                    fail += 1
            msg = f"删除完成：成功 {success}" + (f"，失败 {fail}" if fail else "")
            self.show_status(msg)
            self.show_info("完成", msg)
        except Exception as err:
            self.show_status(f"删除出错: {err}", success=False)
        finally:
            self.delete_btn.disabled = False
            self.delete_btn.update()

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
    app = DuplicateFinderApp()
    ft.app(target=app.build)
