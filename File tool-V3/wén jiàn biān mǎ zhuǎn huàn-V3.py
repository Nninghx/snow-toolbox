# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import shutil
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

# 支持的编码列表
ENCODING_OPTIONS = [
    ("UTF-8", "utf-8"),
    ("UTF-8 BOM", "utf-8-sig"),
    ("GBK", "gbk"),
    ("GB2312", "gb2312"),
    ("GB18030", "gb18030"),
    ("Big5", "big5"),
    ("Shift-JIS", "shift_jis"),
    ("EUC-JP", "euc-jp"),
    ("EUC-KR", "euc-kr"),
    ("ISO-8859-1", "iso-8859-1"),
    ("Windows-1252", "windows-1252"),
    ("ASCII", "ascii"),
]

ENCODING_NAMES = [e[0] for e in ENCODING_OPTIONS]
ENCODING_MAP = {e[0]: e[1] for e in ENCODING_OPTIONS}


class EncodingConverterApp:
    def __init__(self):
        self.page = None
        self.target_path = None
        self.is_folder = False
        self.font_family = APP_FONT_FAMILY
        self._busy = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件编码转换工具"
        page.window.width = 680
        page.window.height = 720
        page.window.center()
        page.padding = 0
        page.theme_mode = ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family=self.font_family)

        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        self.file_picker = ft.FilePicker(on_result=self.on_file_picked)
        self.dir_picker = ft.FilePicker(on_result=self.on_dir_picked)
        page.overlay.extend([self.file_picker, self.dir_picker])

        # --- 文件/目录选择卡片 ---
        self.path_text = ft.Text(
            "未选择目标", size=13, color=ft.Colors.BLUE_GREY_500,
            font_family=self.font_family, expand=True,
            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        target_card = self._make_card(
            "选择目标",
            ft.Row([
                ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=18, color=ft.Colors.BLUE_GREY_400),
                self.path_text,
                ft.ElevatedButton("文件", icon=ft.Icons.INSERT_DRIVE_FILE,
                                  on_click=self.browse_file, height=36),
                ft.ElevatedButton("文件夹", icon=ft.Icons.FOLDER,
                                  on_click=self.browse_folder, height=36),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 编码设置卡片 ---
        self.source_enc = ft.Dropdown(
            label="源编码", options=[ft.dropdown.Option(n) for n in ENCODING_NAMES],
            value="GBK", width=200,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.target_enc = ft.Dropdown(
            label="目标编码", options=[ft.dropdown.Option(n) for n in ENCODING_NAMES],
            value="UTF-8", width=200,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.filter_field = ft.TextField(
            label="文件过滤（留空=全部文本文件，如 *.txt,*.py）",
            width=300, border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.backup_check = ft.Checkbox(
            label="转换前备份原文件", value=True,
            label_style=ft.TextStyle(font_family=self.font_family, size=13),
        )
        enc_card = self._make_card("编码设置", ft.Column([
            ft.Row([
                self.source_enc,
                ft.Icon(ft.Icons.ARROW_FORWARD, size=20, color=ft.Colors.BLUE_GREY_400),
                self.target_enc,
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.filter_field], spacing=12),
            self.backup_check,
        ], spacing=10))

        # --- 操作按钮 ---
        self.convert_btn = ft.ElevatedButton(
            "开始转换", icon=ft.Icons.SWAP_HORIZ, on_click=self.do_convert, height=40,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )

        # --- 日志区 ---
        self.log_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        log_card = ft.Container(
            content=ft.Column([
                ft.Text("转换日志", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.log_list, height=260),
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
                        ft.Icon(ft.Icons.SWAP_HORIZ, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件编码转换", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    target_card, enc_card,
                    self.progress,
                    ft.Row([self.convert_btn], alignment=ft.MainAxisAlignment.END),
                    log_card,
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

    def browse_file(self, e):
        self.file_picker.pick_files(dialog_title="选择文件", allow_multiple=False)

    def on_file_picked(self, e):
        if not e.files:
            return
        self.target_path = e.files[0].path
        self.is_folder = False
        self.path_text.value = os.path.basename(self.target_path)
        self.path_text.color = ft.Colors.BLUE_GREY_900
        self.log_list.controls.clear()
        self.page.update()

    def browse_folder(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择文件夹")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_path = e.path
        self.is_folder = True
        self.path_text.value = e.path
        self.path_text.color = ft.Colors.BLUE_GREY_900
        self.log_list.controls.clear()
        self.page.update()

    def _get_target_files(self):
        """获取需要转换的文件列表。"""
        import fnmatch
        patterns = [p.strip() for p in (self.filter_field.value or "").split(',') if p.strip()]

        if not self.is_folder:
            return [self.target_path]

        files = []
        for root, dirs, fnames in os.walk(self.target_path):
            for fname in fnames:
                if patterns:
                    if not any(fnmatch.fnmatch(fname, p) for p in patterns):
                        continue
                fpath = os.path.join(root, fname)
                files.append(fpath)
        return files

    def _convert_file(self, filepath, src_enc, dst_enc, backup):
        """转换单个文件编码。"""
        # 读取
        with open(filepath, 'r', encoding=src_enc) as f:
            content = f.read()

        # 备份
        if backup:
            shutil.copy2(filepath, filepath + '.bak')

        # 写入
        with open(filepath, 'w', encoding=dst_enc) as f:
            f.write(content)

    def do_convert(self, e):
        if not self.target_path:
            self.show_status("请先选择文件或文件夹", success=False)
            return
        if self._busy:
            return

        src_enc_name = self.source_enc.value
        dst_enc_name = self.target_enc.value
        if src_enc_name == dst_enc_name:
            self.show_status("源编码和目标编码相同，无需转换", success=False)
            return

        src_enc = ENCODING_MAP[src_enc_name]
        dst_enc = ENCODING_MAP[dst_enc_name]
        backup = self.backup_check.value

        files = self._get_target_files()
        if not files:
            self.show_status("没有找到需要转换的文件", success=False)
            return

        self._busy = True
        self.convert_btn.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.log_list.controls.clear()
        self.show_status(f"正在转换 {len(files)} 个文件...")
        self.convert_btn.update()
        threading.Thread(
            target=self._run_convert,
            args=(files, src_enc, dst_enc, backup),
            daemon=True,
        ).start()

    def _run_convert(self, files, src_enc, dst_enc, backup):
        total = len(files)
        success_count = fail_count = 0
        try:
            for i, fpath in enumerate(files):
                fname = os.path.relpath(fpath, self.target_path if self.is_folder else os.path.dirname(fpath))
                try:
                    self._convert_file(fpath, src_enc, dst_enc, backup)
                    success_count += 1
                    self._add_log(f"✓ {fname}", ft.Colors.GREEN)
                except Exception as err:
                    fail_count += 1
                    self._add_log(f"✗ {fname}: {err}", ft.Colors.RED)

                self.progress.value = (i + 1) / total
                self.progress.update()

            msg = f"转换完成：成功 {success_count}" + (f"，失败 {fail_count}" if fail_count else "")
            self.show_status(msg)
            self.show_info("完成", msg)
        except Exception as err:
            self.show_status(f"转换出错: {err}", success=False)
        finally:
            self._busy = False
            self.convert_btn.disabled = False
            self.progress.visible = False
            self.convert_btn.update()
            self.progress.update()

    def _add_log(self, text, color):
        self.log_list.controls.append(
            ft.Text(text, size=12, font_family=self.font_family, color=color)
        )
        self.log_list.update()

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
    app = EncodingConverterApp()
    ft.app(target=app.build)
