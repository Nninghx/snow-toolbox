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


class AudioNoiseReductionApp:
    """音频降噪工具

    - 使用噪声门限（Noise Gate）原理：低于阈值的声音被降低
    - 支持调节降噪强度（dB）
    - 依赖 pydub 进行音频处理
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.audio_path: str | None = None
        self.audio: AudioSegment | None = None
        self.threshold_db: float = -40.0
        self.reduction_db: float = -20.0
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "音频降噪"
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
                ft.Icon(ft.Icons.VOLUME_OFF, size=32, color=ft.Colors.TEAL),
                ft.Text("音频降噪", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("噪声门限降噪 · 降低低于阈值的声音", size=13,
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

        # --- 降噪参数 ---
        self.threshold_slider = ft.Slider(
            min=-60, max=-10, value=self.threshold_db, divisions=50,
            label="阈值: {value} dB", width=400,
            on_change=self.on_threshold_change,
        )
        self.reduction_slider = ft.Slider(
            min=-40, max=0, value=self.reduction_db, divisions=40,
            label="降噪量: {value} dB", width=400,
            on_change=self.on_reduction_change,
        )
        self.threshold_text = ft.Text(f"噪声门限: {self.threshold_db:.0f} dB",
                                      size=13, color=ft.Colors.TEAL_700, font_family=self.font_family)
        self.reduction_text = ft.Text(f"降噪强度: {self.reduction_db:.0f} dB",
                                      size=13, color=ft.Colors.TEAL_700, font_family=self.font_family)
        self.info_text = ft.Text(
            "原理：低于门限的声音会被降低指定分贝，高于门限的声音保持不变",
            size=12, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family, italic=True,
        )
        param_card = self._make_card("降噪参数", ft.Column([
            self.threshold_text, self.threshold_slider,
            self.reduction_text, self.reduction_slider,
            self.info_text,
        ], spacing=6))

        # --- 操作区 ---
        self.apply_button = ft.ElevatedButton(
            "应用降噪并保存", icon=ft.Icons.CHECK_CIRCLE,
            on_click=self.apply_noise_reduction, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.TEAL, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.TEAL,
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

    def on_threshold_change(self, e):
        self.threshold_db = e.control.value
        self.threshold_text.value = f"噪声门限: {self.threshold_db:.0f} dB"
        self.page.update()

    def on_reduction_change(self, e):
        self.reduction_db = e.control.value
        self.reduction_text.value = f"降噪强度: {self.reduction_db:.0f} dB"
        self.page.update()

    # ==================== 降噪执行 ====================

    def apply_noise_reduction(self, e):
        if not self.audio or not self.audio_path:
            self.show_status("请先选择音频文件", success=False)
            return
        self.running = True
        self.apply_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = "处理中..."
        self.show_status("正在降噪处理...")
        threading.Thread(target=self._process_worker, daemon=True).start()

    def _process_worker(self):
        try:
            audio = self.audio
            threshold = self.threshold_db
            reduction = self.reduction_db

            # 噪声门限：逐段检测，低于阈值的部分降低音量
            chunk_ms = 50  # 50ms 一段
            processed = AudioSegment.empty()
            total_chunks = max(1, len(audio) // chunk_ms)

            for i in range(0, len(audio), chunk_ms):
                chunk = audio[i:i + chunk_ms]
                if chunk.dBFS < threshold:
                    chunk = chunk.apply_gain(reduction)
                processed += chunk
                if i % (chunk_ms * 10) == 0:
                    self.progress.value = min(1.0, (i + chunk_ms) / len(audio))
                    self.page.update()

            self.progress.value = 1.0
            self.page.update()

            # 保存
            src = Path(self.audio_path)
            out_path = str(src.parent / f"{src.stem}_denoised{src.suffix}")
            export_fmt = src.suffix.lstrip('.').lower()
            if export_fmt in ("mp3", "ogg", "m4a"):
                processed.export(out_path, format=export_fmt, bitrate="192k")
            else:
                processed.export(out_path, format=export_fmt if export_fmt else "wav")

            self.show_status(f"降噪完成，已保存: {os.path.basename(out_path)}")
            self._show_result_dialog("音频降噪完成",
                                     f"源文件: {src.name}\n"
                                     f"噪声门限: {threshold:.0f} dB\n"
                                     f"降噪强度: {reduction:.0f} dB\n"
                                     f"输出: {out_path}")
        except Exception as err:
            self.show_status(f"降噪失败: {err}", success=False)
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
    app = AudioNoiseReductionApp()
    ft.app(target=app.build)
