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


class AudioSilenceApp:
    """音频添加静音工具

    - 在音频指定位置插入一段静音
    - 可自定义插入位置（秒）和静音时长（秒）
    - 使用 pydub AudioSegment.silent() 和切片实现
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.audio_path: str | None = None
        self.audio: AudioSegment | None = None
        self.position_sec: float = 0.0
        self.duration_sec: float = 1.0
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "音频添加静音"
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
                ft.Icon(ft.Icons.VOLUME_MUTE, size=32, color=ft.Colors.BLUE_GREY),
                ft.Text("音频添加静音", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("在指定位置插入静音段", size=13,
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

        # --- 静音参数 ---
        self.position_field = ft.TextField(
            label="插入位置（秒）", value="0.0", width=180, text_size=13,
            hint_text="0.0 ~ 音频末尾", on_change=self.on_position_change,
        )
        self.duration_field = ft.TextField(
            label="静音时长（秒）", value="1.0", width=180, text_size=13,
            hint_text="0.1 ~ 60.0", on_change=self.on_duration_change,
        )
        self.preview_text = ft.Text("在 0.0s 处插入 1.0s 静音",
                                    size=13, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        self.info_text = ft.Text(
            "静音会在指定位置插入，原音频内容向后推移",
            size=12, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family, italic=True,
        )
        param_card = self._make_card("静音设置", ft.Column([
            ft.Row([self.position_field, self.duration_field], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.preview_text, self.info_text,
        ], spacing=8))

        # --- 操作区 ---
        self.apply_button = ft.ElevatedButton(
            "插入静音并保存", icon=ft.Icons.CHECK_CIRCLE,
            on_click=self.apply_silence, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.BLUE_GREY, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.BLUE_GREY,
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

    def on_position_change(self, e):
        try:
            val = float(e.control.value)
            if val >= 0:
                self.position_sec = val
                self._update_preview()
        except ValueError:
            pass

    def on_duration_change(self, e):
        try:
            val = float(e.control.value)
            if val > 0:
                self.duration_sec = val
                self._update_preview()
        except ValueError:
            pass

    def _update_preview(self):
        self.preview_text.value = f"在 {self.position_sec:.1f}s 处插入 {self.duration_sec:.1f}s 静音"
        self.page.update()

    # ==================== 静音插入执行 ====================

    def apply_silence(self, e):
        if not self.audio or not self.audio_path:
            self.show_status("请先选择音频文件", success=False)
            return
        audio_duration_sec = len(self.audio) / 1000
        if self.position_sec > audio_duration_sec:
            self.show_status(f"插入位置超过音频长度（{audio_duration_sec:.1f}s）", success=False)
            return
        self.running = True
        self.apply_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = "处理中..."
        self.show_status("正在插入静音...")
        threading.Thread(target=self._process_worker, daemon=True).start()

    def _process_worker(self):
        try:
            audio = self.audio
            pos_ms = int(self.position_sec * 1000)
            dur_ms = int(self.duration_sec * 1000)

            silence = AudioSegment.silent(duration=dur_ms, frame_rate=audio.frame_rate)
            result = audio[:pos_ms] + silence + audio[pos_ms:]
            self.progress.value = 1.0
            self.page.update()

            # 保存
            src = Path(self.audio_path)
            out_path = str(src.parent / f"{src.stem}_silence{src.suffix}")
            export_fmt = src.suffix.lstrip('.').lower()
            if export_fmt in ("mp3", "ogg", "m4a"):
                result.export(out_path, format=export_fmt, bitrate="192k")
            else:
                result.export(out_path, format=export_fmt if export_fmt else "wav")

            new_duration = len(result) / 1000
            self.show_status(f"静音插入完成，已保存: {os.path.basename(out_path)}")
            self._show_result_dialog("音频添加静音完成",
                                     f"源文件: {src.name}\n"
                                     f"插入位置: {self.position_sec:.1f}s\n"
                                     f"静音时长: {self.duration_sec:.1f}s\n"
                                     f"新时长: {new_duration:.1f}s\n"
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
    app = AudioSilenceApp()
    ft.app(target=app.build)
