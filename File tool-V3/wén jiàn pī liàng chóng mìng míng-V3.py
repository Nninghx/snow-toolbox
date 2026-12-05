# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import importlib.util
from pathlib import Path
from datetime import datetime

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

# 重命名规则选项
RENAME_RULES = {
    "添加前缀": "prefix",
    "添加后缀": "suffix",
    "前缀+后缀": "prefix_suffix",
    "顺序编号": "sequential",
    "日期+编号": "date_seq",
    "查找替换": "find_replace",
    "转为小写": "lower",
    "转为大写": "upper",
}


class BatchRenameApp:
    def __init__(self):
        self.page = None
        self.target_dir = None
        self.font_family = APP_FONT_FAMILY
        self.preview_items = []

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件批量重命名工具"
        page.window.width = 720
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
            "选择目录",
            ft.Row([
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
                self.dir_text,
                ft.ElevatedButton("浏览", icon=ft.Icons.FOLDER_OPEN, on_click=self.browse_directory),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 规则设置卡片 ---
        self.rule_dropdown = ft.Dropdown(
            label="重命名规则",
            options=[ft.dropdown.Option(k) for k in RENAME_RULES],
            value="添加前缀", on_change=self.on_rule_changed, width=200,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.prefix_field = ft.TextField(
            label="前缀", width=160, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.suffix_field = ft.TextField(
            label="后缀（在扩展名前）", width=160, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.start_num_field = ft.TextField(
            label="起始编号", value="1", width=100, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.find_field = ft.TextField(
            label="查找内容", width=160, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.replace_field = ft.TextField(
            label="替换内容", width=160, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.filter_field = ft.TextField(
            label="文件名过滤（留空=全部，如 *.txt）", width=220, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )

        self.params_row1 = ft.Row([self.prefix_field, self.suffix_field], spacing=12, visible=True)
        self.params_row2 = ft.Row([self.start_num_field], spacing=12, visible=False)
        self.params_row3 = ft.Row([self.find_field, self.replace_field], spacing=12, visible=False)

        rule_card = self._make_card("重命名规则", ft.Column([
            ft.Row([self.rule_dropdown, self.filter_field], spacing=12, wrap=True),
            self.params_row1, self.params_row2, self.params_row3,
        ], spacing=10))

        # --- 预览区 ---
        self.preview_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        self.preview_container = ft.Container(
            content=ft.Column([
                ft.Text("重命名预览", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.preview_list, height=240),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
            visible=False,
        )

        # --- 按钮 + 进度条 ---
        self.preview_btn = ft.ElevatedButton(
            "预览重命名", icon=ft.Icons.PREVIEW, on_click=self.do_preview, height=40,
        )
        self.execute_btn = ft.ElevatedButton(
            "执行重命名", icon=ft.Icons.DRIVE_FILE_RENAME_OUTLINE,
            on_click=self.do_execute, height=40, disabled=True,
            color=ft.Colors.WHITE, bgcolor=ft.Colors.BLUE,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )
        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.DRIVE_FILE_RENAME_OUTLINE, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件批量重命名", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    dir_card, rule_card, self.preview_container, self.progress,
                    ft.Row([self.preview_btn, self.execute_btn],
                           alignment=ft.MainAxisAlignment.END, spacing=12),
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

    def _get_files(self):
        import fnmatch
        pattern = (self.filter_field.value or "").strip()
        files = []
        for entry in sorted(os.scandir(self.target_dir), key=lambda e: e.name):
            if not entry.is_file() or entry.name.startswith('.'):
                continue
            if pattern and not fnmatch.fnmatch(entry.name, pattern):
                continue
            files.append(entry)
        return files

    def _compute_new_name(self, filename, index, total):
        name, ext = os.path.splitext(filename)
        rule = RENAME_RULES[self.rule_dropdown.value]
        if rule == "prefix":
            return f"{self.prefix_field.value or ''}{name}{ext}"
        elif rule == "suffix":
            return f"{name}{self.suffix_field.value or ''}{ext}"
        elif rule == "prefix_suffix":
            return f"{self.prefix_field.value or ''}{name}{self.suffix_field.value or ''}{ext}"
        elif rule == "sequential":
            try:
                start = int(self.start_num_field.value or "1")
            except ValueError:
                start = 1
            width = len(str(start + total - 1))
            return f"{str(start + index).zfill(width)}{ext}"
        elif rule == "date_seq":
            try:
                start = int(self.start_num_field.value or "1")
            except ValueError:
                start = 1
            width = len(str(start + total - 1))
            return f"{datetime.now().strftime('%Y%m%d')}_{str(start + index).zfill(width)}{ext}"
        elif rule == "find_replace":
            find_text = self.find_field.value or ""
            replace_text = self.replace_field.value or ""
            return f"{name.replace(find_text, replace_text) if find_text else name}{ext}"
        elif rule == "lower":
            return f"{name.lower()}{ext.lower()}"
        elif rule == "upper":
            return f"{name.upper()}{ext.upper()}"
        return filename

    def browse_directory(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择要重命名文件的目录")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        self.preview_container.visible = False
        self.execute_btn.disabled = True
        self.preview_items.clear()
        self.page.update()

    def on_rule_changed(self, e):
        rule = RENAME_RULES.get(e.control.value, "prefix")
        self.params_row1.visible = rule in ("prefix", "suffix", "prefix_suffix")
        self.params_row2.visible = rule in ("sequential", "date_seq")
        self.params_row3.visible = rule == "find_replace"
        self.preview_container.visible = False
        self.execute_btn.disabled = True
        self.preview_items.clear()
        self.page.update()

    def do_preview(self, e):
        if not self.target_dir:
            self.show_status("请先选择目录", success=False)
            return
        files = self._get_files()
        if not files:
            self.show_status("目录下没有找到符合条件的文件", success=False)
            return
        self.preview_items = []
        self.preview_list.controls.clear()
        seen_names = set()
        for i, entry in enumerate(files):
            new_name = self._compute_new_name(entry.name, i, len(files))
            conflict = new_name in seen_names or (
                new_name != entry.name and os.path.exists(os.path.join(self.target_dir, new_name)))
            if conflict:
                display_name = f"⚠️ {new_name} (冲突)"
            else:
                display_name = new_name
            seen_names.add(new_name)
            new_path = os.path.join(self.target_dir, new_name)
            self.preview_items.append((entry.path, new_path))
            changed = entry.name != new_name
            color = ft.Colors.BLUE if changed else ft.Colors.BLUE_GREY_400
            self.preview_list.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Text(entry.name, size=12, font_family=self.font_family,
                                width=220, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Icon(ft.Icons.ARROW_FORWARD, size=14, color=ft.Colors.GREEN_400),
                        ft.Text(display_name, size=12, font_family=self.font_family,
                                color=color, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                    ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=ft.padding.symmetric(vertical=3, horizontal=6),
                    border_radius=4, bgcolor=ft.Colors.GREY_50,
                )
            )
        self.preview_container.visible = True
        self.execute_btn.disabled = False
        self.show_status(f"预览完成：共 {len(self.preview_items)} 个文件")
        self.preview_container.update()
        self.execute_btn.update()

    def do_execute(self, e):
        if not self.target_dir or not self.preview_items:
            self.show_status("请先预览重命名结果", success=False)
            return
        self.preview_btn.disabled = True
        self.execute_btn.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.show_status("正在重命名...")
        self.progress.update()
        threading.Thread(target=self._run_rename, daemon=True).start()

    def _run_rename(self):
        total = len(self.preview_items)
        success_count = fail_count = 0
        try:
            for i, (old_path, new_path) in enumerate(self.preview_items):
                try:
                    if old_path != new_path:
                        temp = old_path + ".___tmp___"
                        os.rename(old_path, temp)
                        os.rename(temp, new_path)
                        success_count += 1
                except Exception:
                    fail_count += 1
                self.progress.value = (i + 1) / total
                self.progress.update()
            msg = f"重命名完成：成功 {success_count}" + (f"，失败 {fail_count}" if fail_count else "")
            self.show_status(msg)
            self.show_info("完成", msg)
        except Exception as err:
            self.show_status(f"重命名出错: {err}", success=False)
        finally:
            self.preview_btn.disabled = False
            self.execute_btn.disabled = True
            self.progress.visible = False
            self.preview_items.clear()
            self.preview_container.visible = False
            self.preview_btn.update()
            self.execute_btn.update()
            self.progress.update()
            self.preview_container.update()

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
    app = BatchRenameApp()
    ft.app(target=app.build)
