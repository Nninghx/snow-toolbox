# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import subprocess
import importlib.util
from pathlib import Path

import flet as ft
from pydub import AudioSegment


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


# ==================== 常量 ====================

INPUT_EXTENSIONS = ["mp3", "wav", "flac", "ogg", "m4a", "aac", "opus", "aiff", "wma", "aif"]


class AudioFadeApp:
    """音频淡入淡出工具

    - 对音频文件应用淡入（Fade In）和淡出（Fade Out）效果
    - 支持自定义淡入/淡出时长（毫秒）
    - 依赖 pydub 的 fade_in / fade_out 方法
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.audio_path: str | None = None
        self.audio: AudioSegment | None = None
        self.fade_in_ms: int = 1000
        self.fade_out_ms: int = 1000
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "音频淡入淡出"
        page.window.width = 800
        page.window.height = 620
        page.window.center()
        page.padding = 16
        page.theme_mode = ft.ThemeMode.LIGHT
        page.scroll = ft.ScrollMode.AUTO

        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        self.file_picker = ft.FilePicker(on_result=self.on_file_picked)
        page.overlay.append(self.file_picker)

        # --- 顶部标题栏 ---
        header = ft.Row(
            [
                ft.Icon(ft.Icons.GRAPHIC_EQ, size=32, color=ft.Colors.ORANGE),
                ft.Text("音频淡入淡出", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("平滑的淡入淡出过渡效果", size=13,
                        color=ft.Colors.BLUE_GREY_500, font_family=self.font_family),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10,
        )

        # --- 文件选择 ---
        self.file_text = ft.Text("未选择文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                 font_family=self.font_family, expand=True,
                                 no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        file_row = ft.Row(
            [
                ft.ElevatedButton("选择音频文件", icon=ft.Icons.AUDIO_FILE, on_click=self.pick_file),
                self.file_text,
            ],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        file_card = self._make_card("音频文件", file_row)

        # --- 淡入淡出参数 ---
        self.fade_in_field = ft.TextField(
            label="淡入时长（毫秒）", value="1000", width=180, text_size=13,
            hint_text="0 ~ 30000", on_change=self.on_fade_in_change,
        )
        self.fade_out_field = ft.TextField(
            label="淡出时长（毫秒）", value="1000", width=180, text_size=13,
            hint_text="0 ~ 30000", on_change=self.on_fade_out_change,
        )
        self.preview_text = ft.Text(
            "淡入: 1000ms · 淡出: 1000ms",
            size=13, color=ft.Colors.ORANGE_700, font_family=self.font_family,
        )
        self.info_text = ft.Text(
            "淡入：音频开头从静音渐变到正常音量\n淡出：音频结尾从正常音量渐变到静音",
            size=12, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family, italic=True,
        )
        param_card = self._make_card("淡入淡出设置", ft.Column([
            ft.Row([self.fade_in_field, self.fade_out_field], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.preview_text, self.info_text,
        ], spacing=8))

        # --- 操作区 ---
        self.apply_button = ft.ElevatedButton(
            "应用淡入淡出并保存", icon=ft.Icons.CHECK_CIRCLE,
            on_click=self.apply_fade, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.ORANGE, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.ORANGE,
                                       bgcolor=ft.Colors.GREY_200, bar_height=8, border_radius=4)
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        action_row = ft.Row([self.progress, self.progress_text, ft.Container(expand=True), self.apply_button],
                            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- 状态栏 ---
        self.status_text = ft.Text("就绪 - 请选择音频文件", size=13,
                                   color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        status_bar = ft.Container(
            content=self.status_text,
            padding=ft.padding.symmetric(vertical=8, horizontal=12),
            bgcolor=ft.Colors.BLUE_GREY_50, border_radius=8,
            border=ft.border.all(1, ft.Colors.GREY_300),
        )

        page.add(header, ft.Divider(thickness=1, opacity=0.3),
                 file_card, param_card, action_row, status_bar)
        return page

    # ==================== UI 辅助 ====================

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

    def show_status(self, message: str, success: bool = True):
        self.status_text.value = message
        self.status_text.color = ft.Colors.BLUE_GREY_700 if success else ft.Colors.RED_700
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True,
        )
        self.page.update()

    # ==================== 文件管理 ====================

    def pick_file(self, e):
        self.file_picker.pick_files(
            dialog_title="选择音频文件", allow_multiple=False,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=INPUT_EXTENSIONS,
        )

    def on_file_picked(self, e: ft.FilePickerResultEvent):
        if not e.files or not e.files[0].path:
            return
        path = e.files[0].path
        try:
            self.audio = AudioSegment.from_file(path)
            self.audio_path = path
            name = os.path.basename(path)
            duration = len(self.audio) / 1000
            self.file_text.value = f"{name}  ({duration:.1f}s, {self.audio.channels}ch, {self.audio.frame_rate}Hz)"
            self.file_text.color = ft.Colors.BLUE_GREY_900
            self.apply_button.disabled = False
            self.show_status(f"已加载: {name}")
        except Exception as err:
            self.show_status(f"加载失败: {err}", success=False)

    # ==================== 参数事件 ====================

    def on_fade_in_change(self, e):
        try:
            val = int(e.control.value)
            if 0 <= val <= 60000:
                self.fade_in_ms = val
                self._update_preview()
        except ValueError:
            pass

    def on_fade_out_change(self, e):
        try:
            val = int(e.control.value)
            if 0 <= val <= 60000:
                self.fade_out_ms = val
                self._update_preview()
        except ValueError:
            pass

    def _update_preview(self):
        self.preview_text.value = f"淡入: {self.fade_in_ms}ms · 淡出: {self.fade_out_ms}ms"
        self.page.update()

    # ==================== 淡入淡出执行 ====================

    def apply_fade(self, e):
        if not self.audio or not self.audio_path:
            self.show_status("请先选择音频文件", success=False)
            return
        audio_duration = len(self.audio)
        if self.fade_in_ms + self.fade_out_ms > audio_duration:
            self.show_status("淡入+淡出时长不能超过音频总时长", success=False)
            return
        self.running = True
        self.apply_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = "处理中..."
        self.show_status("正在应用淡入淡出...")
        threading.Thread(target=self._process_worker, daemon=True).start()

    def _process_worker(self):
        try:
            audio = self.audio
            if self.fade_in_ms > 0:
                audio = audio.fade_in(self.fade_in_ms)
            self.progress.value = 0.5
            self.page.update()

            if self.fade_out_ms > 0:
                audio = audio.fade_out(self.fade_out_ms)
            self.progress.value = 1.0
            self.page.update()

            # 保存
            src = Path(self.audio_path)
            out_path = str(src.parent / f"{src.stem}_fade{src.suffix}")
            export_fmt = src.suffix.lstrip('.').lower()
            if export_fmt in ("mp3", "ogg", "m4a"):
                audio.export(out_path, format=export_fmt, bitrate="192k")
            else:
                audio.export(out_path, format=export_fmt if export_fmt else "wav")

            self.show_status(f"淡入淡出完成，已保存: {os.path.basename(out_path)}")
            self._show_result_dialog("音频淡入淡出完成",
                                     f"源文件: {src.name}\n"
                                     f"淡入: {self.fade_in_ms}ms\n"
                                     f"淡出: {self.fade_out_ms}ms\n"
                                     f"输出: {out_path}")
        except Exception as err:
            self.show_status(f"处理失败: {err}", success=False)
        finally:
            self.running = False
            self.apply_button.disabled = False
            self.progress.visible = False
            self.page.update()

    def _show_result_dialog(self, title: str, message: str):
        self.page.dialog = ft.AlertDialog(
            title=ft.Text(title, font_family=self.font_family),
            content=ft.Text(message, font_family=self.font_family),
            actions=[ft.TextButton("关闭", on_click=lambda e: self._close_dialog())],
        )
        self.page.dialog.open = True
        self.page.update()

    def _close_dialog(self):
        if self.page.dialog:
            self.page.dialog.open = False
            self.page.update()


if __name__ == '__main__':
    app = AudioFadeApp()
    ft.app(target=app.build)
