# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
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

# 待检测的编码列表（按优先级排列）
ENCODINGS_TO_TRY = [
    ('utf-8-sig', 'UTF-8 (带 BOM)'),
    ('utf-8', 'UTF-8'),
    ('gbk', 'GBK (简体中文)'),
    ('gb2312', 'GB2312 (简体中文)'),
    ('gb18030', 'GB18030 (简体中文)'),
    ('big5', 'Big5 (繁体中文)'),
    ('shift_jis', 'Shift-JIS (日文)'),
    ('euc-jp', 'EUC-JP (日文)'),
    ('euc-kr', 'EUC-KR (韩文)'),
    ('iso-8859-1', 'ISO-8859-1 (Latin-1)'),
    ('iso-8859-15', 'ISO-8859-15 (Latin-9)'),
    ('windows-1252', 'Windows-1252 (西欧)'),
    ('ascii', 'ASCII'),
]


def detect_encoding(filepath, sample_size=65536):
    """通过暴力尝试多种编码来检测文件编码。返回 [(编码名, 描述, 成功, 错误率), ...]"""
    with open(filepath, 'rb') as f:
        raw = f.read(sample_size)

    if not raw:
        return [('unknown', '空文件', False, 0)]

    results = []
    for enc, desc in ENCODINGS_TO_TRY:
        try:
            text = raw.decode(enc)
            # 计算"可疑字符"比例（替换字符、控制字符等）
            suspicious = sum(1 for c in text if c in '\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0e\x0f'
                             or (ord(c) > 127 and enc == 'ascii'))
            error_rate = suspicious / max(len(text), 1)
            results.append((enc, desc, True, error_rate))
        except (UnicodeDecodeError, UnicodeError):
            results.append((enc, desc, False, 1.0))

    return results


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


class EncodingDetectorApp:
    def __init__(self):
        self.page = None
        self.target_file = None
        self.font_family = APP_FONT_FAMILY

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件编码检测工具"
        page.window.width = 680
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
        self.path_input = ft.TextField(
            label="或手动输入文件路径", border_radius=8,
            text_style=ft.TextStyle(font_family=self.font_family),
            on_submit=self.on_path_submit,
        )
        file_card = self._make_card(
            "选择文件",
            ft.Column([
                ft.Row([
                    ft.Icon(ft.Icons.INSERT_DRIVE_FILE, size=18, color=ft.Colors.BLUE_GREY_400),
                    self.file_text,
                    ft.ElevatedButton("浏览", icon=ft.Icons.FILE_OPEN,
                                      on_click=self.browse_file),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                self.path_input,
            ], spacing=8),
        )

        # --- 检测按钮 ---
        self.detect_btn = ft.ElevatedButton(
            "检测编码", icon=ft.Icons.FIND_IN_PAGE, on_click=self.do_detect, height=40,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )

        # --- 结果区 ---
        self.result_column = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)
        self.result_container = ft.Container(
            content=ft.Column([
                ft.Text("检测结果", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                ft.Container(content=self.result_column, height=380),
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
            visible=False,
        )

        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.FIND_IN_PAGE, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件编码检测", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    file_card,
                    self.progress,
                    ft.Row([self.detect_btn], alignment=ft.MainAxisAlignment.END),
                    self.result_container,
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
        self.file_picker.pick_files(dialog_title="选择要检测编码的文件", allow_multiple=False)

    def on_file_picked(self, e):
        if not e.files:
            return
        self.target_file = e.files[0].path
        self.file_text.value = os.path.basename(self.target_file)
        self.file_text.color = ft.Colors.BLUE_GREY_900
        self.result_container.visible = False
        self.page.update()

    def on_path_submit(self, e):
        path = (e.control.value or "").strip()
        if path and os.path.isfile(path):
            self.target_file = path
            self.file_text.value = os.path.basename(path)
            self.file_text.color = ft.Colors.BLUE_GREY_900
            self.result_container.visible = False
            self.page.update()
        else:
            self.show_status("路径无效或文件不存在", success=False)

    def do_detect(self, e):
        if not self.target_file or not os.path.isfile(self.target_file):
            self.show_status("请先选择有效文件", success=False)
            return

        self.detect_btn.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.result_container.visible = False
        self.show_status("正在检测编码...")
        self.detect_btn.update()
        threading.Thread(target=self._run_detect, daemon=True).start()

    def _run_detect(self):
        try:
            fpath = self.target_file
            fsize = os.path.getsize(fpath)
            results = detect_encoding(fpath)

            self.result_column.controls.clear()

            # 文件基本信息
            self.result_column.controls.append(
                ft.Container(
                    content=ft.Row([
                        ft.Icon(ft.Icons.INFO_OUTLINE, size=16, color=ft.Colors.BLUE),
                        ft.Text(f"文件: {os.path.basename(fpath)}  |  大小: {format_size(fsize)}",
                                size=13, font_family=self.font_family, color=ft.Colors.BLUE_800),
                    ], spacing=6),
                    padding=ft.padding.all(8), bgcolor=ft.Colors.BLUE_50, border_radius=6,
                )
            )

            # 最佳匹配
            best = None
            for enc, desc, success, error_rate in results:
                if success and error_rate < 0.01:
                    best = (enc, desc)
                    break

            if best:
                confidence = "高" if best[0].startswith('utf-8') or best[0] == 'ascii' else "中"
                self.result_column.controls.append(
                    ft.Container(
                        content=ft.Column([
                            ft.Text("最可能的编码", size=12, weight=ft.FontWeight.BOLD,
                                    font_family=self.font_family, color=ft.Colors.GREEN_800),
                            ft.Row([
                                ft.Icon(ft.Icons.CHECK_CIRCLE, size=20, color=ft.Colors.GREEN),
                                ft.Text(f"{best[1]} ({best[0]})", size=16,
                                        weight=ft.FontWeight.BOLD,
                                        font_family=self.font_family, color=ft.Colors.GREEN_900),
                                ft.Text(f"置信度: {confidence}", size=12,
                                        font_family=self.font_family, color=ft.Colors.GREEN_700),
                            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        ], spacing=4),
                        padding=ft.padding.all(10), bgcolor=ft.Colors.GREEN_50, border_radius=6,
                        border=ft.border.all(1, ft.Colors.GREEN_200),
                    )
                )
            else:
                self.result_column.controls.append(
                    ft.Container(
                        content=ft.Text("未能确定明确的编码，以下编码均可部分读取",
                                        size=13, font_family=self.font_family,
                                        color=ft.Colors.ORANGE_800),
                        padding=ft.padding.all(8), bgcolor=ft.Colors.ORANGE_50, border_radius=6,
                    )
                )

            # 详细列表
            self.result_column.controls.append(
                ft.Text("所有编码检测结果:", size=12, weight=ft.FontWeight.BOLD,
                        font_family=self.font_family, color=ft.Colors.BLUE_GREY_700),
            )

            for enc, desc, success, error_rate in results:
                status_icon = ft.Icons.CHECK if success else ft.Icons.CLOSE
                status_color = ft.Colors.GREEN if success else ft.Colors.RED
                conf_text = ""
                if success:
                    if error_rate == 0:
                        conf_text = "完美匹配"
                    elif error_rate < 0.01:
                        conf_text = "高置信度"
                    elif error_rate < 0.1:
                        conf_text = "中置信度"
                    else:
                        conf_text = "低置信度"

                self.result_column.controls.append(
                    ft.Container(
                        content=ft.Row([
                            ft.Icon(status_icon, size=16, color=status_color),
                            ft.Text(f"{desc}", size=12, font_family=self.font_family,
                                    width=200, color=ft.Colors.BLUE_GREY_800),
                            ft.Text(f"({enc})", size=11, font_family=self.font_family,
                                    color=ft.Colors.BLUE_GREY_500, width=120),
                            ft.Text(conf_text, size=11, font_family=self.font_family,
                                    color=status_color),
                        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.padding.symmetric(vertical=3, horizontal=8),
                        border_radius=4,
                        bgcolor=ft.Colors.GREEN_50 if success else ft.Colors.RED_50,
                    )
                )

            self.result_container.visible = True
            best_msg = f"检测完成 - 最可能: {best[1]}" if best else "检测完成 - 未确定编码"
            self.show_status(best_msg)
        except Exception as err:
            self.show_status(f"检测出错: {err}", success=False)
        finally:
            self.detect_btn.disabled = False
            self.progress.visible = False
            self.detect_btn.update()
            self.progress.update()
            self.result_container.update()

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
    app = EncodingDetectorApp()
    ft.app(target=app.build)
