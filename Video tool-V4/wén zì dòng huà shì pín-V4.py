# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import json
import threading
import subprocess
import importlib.util
from pathlib import Path
from dataclasses import dataclass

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


# OpenCV 使用前必须设置的 FFmpeg 抓取选项（在任何 cv2 导入之前）
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'threads;1'

# 允许导入同目录下的 text_video_engine 子模块包
sys.path.insert(0, str(Path(__file__).resolve().parent))

import io
import base64
import time
import numpy as np
import cv2
from PIL import Image

from text_video_engine.timeline import Timeline, TimelineSegment, WordTiming
from text_video_engine.styles import STYLES_PRESET, get_style, get_resolution
from text_video_engine.animations import randomize_all, randomize_segment, ANIMATION_REGISTRY
from text_video_engine.renderer import FrameRenderer
from text_video_engine.exporter import VideoExporter, find_ffmpeg
from text_video_engine.asr import ASREngine, check_whisper_available, install_whisper, parse_srt


# ======================================================================
# 预览渲染分辨率（短边 480px，保证速度）
# ======================================================================
PREVIEW_SHORT_EDGE = 480


class TextVideoApp:
    """文字动画视频生成器 - Flet GUI"""

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY

        # State
        self.timeline = Timeline()
        self.style = get_style("极简白")
        self.audio_path: str | None = None
        self.renderer: FrameRenderer | None = None
        self.preview_renderer: FrameRenderer | None = None

        # Playback
        self.is_playing = False
        self.current_time = 0.0
        self._play_thread = None

        # Export
        self.is_exporting = False
        self._cancel_export = False

        # ASR
        self.asr_engine = ASREngine()

        # Selected segment
        self._selected_seg_idx = -1

    # ------------------------------------------------------------------
    # Build UI
    # ------------------------------------------------------------------

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文字动画视频生成器"
        page.window.width = 1280
        page.window.height = 720
        page.window.center()
        page.padding = 16
        page.theme_mode = ft.ThemeMode.LIGHT

        # 设置窗口图标
        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        # ----- File pickers -----
        self.audio_picker = ft.FilePicker(on_result=self._on_audio_picked)
        self.text_picker = ft.FilePicker(on_result=self._on_text_picked)
        self.save_picker = ft.FilePicker(on_result=self._on_save_picked)
        self.export_dir_picker = ft.FilePicker(on_result=self._on_export_dir_picked)
        page.overlay.extend([self.audio_picker, self.text_picker,
                             self.save_picker, self.export_dir_picker])

        # ----- LEFT PANEL -----
        self.text_input = ft.TextField(
            label="文字稿",
            hint_text="在此粘贴或输入文字...\n每行一段",
            multiline=True,
            min_lines=5,
            max_lines=10,
            expand=True,
            text_style=ft.TextStyle(font_family=self.font_family, size=13),
        )

        self.audio_status = ft.Text("未导入音频", size=11, color=ft.Colors.GREY_600,
                                    font_family=self.font_family)

        self.asr_button = ft.ElevatedButton(
            "ASR 语音对齐",
            icon=ft.Icons.RECORD_VOICE_OVER,
            on_click=self._start_asr,
            style=ft.ButtonStyle(bgcolor=ft.Colors.BLUE_700, color=ft.Colors.WHITE),
        )

        self.segment_list = ft.ListView(spacing=2, expand=True)

        left_panel = ft.Container(
            width=300,
            padding=10,
            bgcolor=ft.Colors.GREY_100,
            border_radius=8,
            content=ft.Column([
                self.text_input,
                ft.Row([
                    ft.ElevatedButton("导入文字", icon=ft.Icons.TEXT_SNIPPET,
                                      on_click=self._pick_text_file),
                    ft.ElevatedButton("导入音频", icon=ft.Icons.AUDIO_FILE,
                                      on_click=self._pick_audio),
                ], spacing=6, wrap=True),
                self.audio_status,
                self.asr_button,
                ft.Divider(height=8),
                ft.Text("片段列表", size=12, weight=ft.FontWeight.BOLD,
                        font_family=self.font_family),
                self.segment_list,
            ], expand=True, spacing=8),
        )

        # ----- CENTER PANEL -----
        self.preview_image = ft.Image(
            src="",
            width=640, height=360,
            fit=ft.ImageFit.CONTAIN,
            border_radius=8,
        )

        self.play_button = ft.IconButton(
            ft.Icons.PLAY_ARROW,
            on_click=self._toggle_playback,
            icon_size=36,
        )
        self.time_display = ft.Text("00:00.0 / 00:00.0", size=12,
                                    font_family=self.font_family)

        self.timeline_slider = ft.Slider(
            min=0, max=1000, value=0, divisions=1000,
            on_change=self._on_slider_change,
            active_color=ft.Colors.BLUE_700,
            expand=True,
        )

        self.progress_bar = ft.ProgressBar(width=400, visible=False)
        self.progress_text = ft.Text("", size=11, visible=False,
                                     font_family=self.font_family)

        center_panel = ft.Container(
            expand=True,
            padding=10,
            bgcolor=ft.Colors.GREY_50,
            border_radius=8,
            content=ft.Column([
                ft.Row([self.preview_image], alignment=ft.MainAxisAlignment.CENTER),
                ft.Row([
                    self.play_button,
                    self.time_display,
                ], alignment=ft.MainAxisAlignment.CENTER, spacing=12),
                ft.Row([self.timeline_slider], alignment=ft.MainAxisAlignment.CENTER),
                self.progress_bar,
                self.progress_text,
            ], alignment=ft.MainAxisAlignment.CENTER, spacing=12),
        )

        # ----- RIGHT PANEL -----
        self.style_dropdown = ft.Dropdown(
            label="视觉风格",
            options=[ft.dropdown.Option(name) for name in STYLES_PRESET.keys()],
            value="极简白",
            on_change=self._on_style_change,
            text_style=ft.TextStyle(font_family=self.font_family),
            dense=True,
        )

        self.mood_dropdown = ft.Dropdown(
            label="氛围模式",
            options=[ft.dropdown.Option(m) for m in ["简洁", "专业", "活泼", "炫技", "全部"]],
            value="专业",
            text_style=ft.TextStyle(font_family=self.font_family),
            dense=True,
        )

        self.ratio_dropdown = ft.Dropdown(
            label="画面比例",
            options=[ft.dropdown.Option(r) for r in ["16:9", "9:16", "4:3", "3:4", "1:1", "4:5", "21:9"]],
            value="16:9",
            on_change=self._on_export_setting_change,
            text_style=ft.TextStyle(font_family=self.font_family),
            dense=True,
        )

        self.resolution_dropdown = ft.Dropdown(
            label="分辨率",
            options=[ft.dropdown.Option(r) for r in ["720p", "1080p", "1440p", "4K"]],
            value="1080p",
            on_change=self._on_export_setting_change,
            text_style=ft.TextStyle(font_family=self.font_family),
            dense=True,
        )

        self.fps_dropdown = ft.Dropdown(
            label="帧率",
            options=[ft.dropdown.Option(str(f)) for f in [24, 30, 60]],
            value="30",
            on_change=self._on_export_setting_change,
            text_style=ft.TextStyle(font_family=self.font_family),
            dense=True,
        )

        self.cancel_button = ft.OutlinedButton(
            "取消导出", visible=False, on_click=self._cancel_export_fn,
            icon=ft.Icons.CANCEL,
        )

        self.ffmpeg_status = ft.Text("", size=11, font_family=self.font_family)

        right_panel = ft.Container(
            width=320,
            padding=10,
            bgcolor=ft.Colors.GREY_100,
            border_radius=8,
            content=ft.Column([
                self.style_dropdown,
                self.mood_dropdown,
                ft.ElevatedButton("一键随机", icon=ft.Icons.SHUFFLE,
                                  on_click=self._randomize_all),
                ft.Divider(height=12),
                ft.Text("导出设置", size=12, weight=ft.FontWeight.BOLD,
                        font_family=self.font_family),
                self.ratio_dropdown,
                self.resolution_dropdown,
                self.fps_dropdown,
                ft.Divider(height=12),
                ft.ElevatedButton("导出 MP4", icon=ft.Icons.VIDEO_FILE,
                                  on_click=self._export_mp4,
                                  style=ft.ButtonStyle(
                                      bgcolor=ft.Colors.GREEN_700,
                                      color=ft.Colors.WHITE)),
                ft.OutlinedButton("导出 PNG 序列", icon=ft.Icons.IMAGE,
                                  on_click=self._export_png),
                self.cancel_button,
                ft.Divider(height=8),
                self.ffmpeg_status,
            ], spacing=8, scroll=ft.ScrollMode.AUTO),
        )

        # ----- Main layout -----
        page.add(
            ft.Row(
                [left_panel, center_panel, right_panel],
                expand=True,
                spacing=12,
            )
        )

        # ----- Init checks -----
        self._check_ffmpeg()
        self._rebuild_preview_renderer()
        self._update_preview()

    # ------------------------------------------------------------------
    # FFmpeg status
    # ------------------------------------------------------------------

    def _check_ffmpeg(self):
        """Check FFmpeg availability and update status indicator."""
        def _check():
            path = find_ffmpeg()
            if path:
                self.ffmpeg_status.value = f"✓ FFmpeg: {Path(path).name}"
                self.ffmpeg_status.color = ft.Colors.GREEN_800
            else:
                self.ffmpeg_status.value = "✗ 未找到 FFmpeg — 导出 MP4 不可用"
                self.ffmpeg_status.color = ft.Colors.RED_700
            self.page.update()
        self._run_in_thread(_check)

    # ------------------------------------------------------------------
    # File pickers handlers
    # ------------------------------------------------------------------

    def _pick_audio(self, e):
        self.audio_picker.pick_files(
            dialog_title="选择音频文件",
            allowed_extensions=["mp3", "wav", "m4a", "flac", "ogg", "wma"],
            allow_multiple=False,
        )

    def _on_audio_picked(self, result: ft.FilePickerResultEvent):
        if not result.files:
            return
        f = result.files[0]
        self.audio_path = f.path
        name = Path(f.path).name
        size_mb = f.size / (1024 * 1024) if f.size else 0
        self.audio_status.value = f"🎵 {name} ({size_mb:.1f} MB)"
        self.audio_status.color = ft.Colors.BLUE_800
        self.page.update()

    def _pick_text_file(self, e):
        self.text_picker.pick_files(
            dialog_title="选择文字/字幕文件",
            allowed_extensions=["txt", "srt"],
            allow_multiple=False,
        )

    def _on_text_picked(self, result: ft.FilePickerResultEvent):
        if not result.files:
            return
        f = result.files[0]
        ext = Path(f.path).suffix.lower()
        if ext == ".srt":
            segments = parse_srt(f.path)
            if segments:
                self.timeline.segments = segments
                self.timeline.total_duration = segments[-1].end
                # Populate text input with segment texts
                self.text_input.value = "\n".join(s.text for s in segments)
                self._refresh_segment_list()
                self._rebuild_preview_renderer()
                self._update_preview()
                self._show_snack(f"已导入 SRT 字幕: {len(segments)} 个片段")
        else:
            try:
                content = Path(f.path).read_text(encoding='utf-8')
            except UnicodeDecodeError:
                content = Path(f.path).read_text(encoding='gbk', errors='replace')
            self.text_input.value = content
            self.page.update()
            self._show_snack("已导入文字文件")

    # ------------------------------------------------------------------
    # ASR
    # ------------------------------------------------------------------

    def _start_asr(self, e):
        text = (self.text_input.value or "").strip()
        if not self.audio_path:
            self._show_snack("请先导入音频文件", is_error=True)
            return
        if not text:
            self._show_snack("请先输入或导入文字稿", is_error=True)
            return
        if not check_whisper_available():
            self._show_install_dialog()
            return

        self.asr_button.disabled = True
        self.asr_button.text = "ASR 对齐中..."
        self.progress_bar.visible = True
        self.progress_bar.value = None  # Indeterminate
        self.progress_text.value = "正在进行语音识别与文字对齐，请稍候..."
        self.progress_text.visible = True
        self.page.update()

        def _do_asr():
            try:
                segments = self.asr_engine.align_text(self.audio_path, text)
                self.timeline.segments = segments
                if segments:
                    self.timeline.total_duration = segments[-1].end
                self._refresh_segment_list()
                self._rebuild_preview_renderer()
                self.current_time = 0.0
                self._update_preview()
                self._show_snack(f"ASR 对齐完成: {len(segments)} 个片段")
            except Exception as ex:
                self._show_snack(f"ASR 失败: {ex}", is_error=True)
            finally:
                self.asr_button.disabled = False
                self.asr_button.text = "ASR 语音对齐"
                self.progress_bar.visible = False
                self.progress_text.visible = False
                self.page.update()

        self._run_in_thread(_do_asr)

    def _show_install_dialog(self):
        """Show dialog offering to install faster-whisper."""
        def _do_install(e):
            dlg.open = False
            self.page.update()
            self.progress_bar.visible = True
            self.progress_bar.value = None
            self.progress_text.value = "正在安装 faster-whisper..."
            self.progress_text.visible = True
            self.page.update()

            def _install():
                ok = install_whisper()
                self.progress_bar.visible = False
                self.progress_text.visible = False
                if ok:
                    self._show_snack("faster-whisper 安装成功，请重新点击 ASR 按钮")
                else:
                    self._show_snack("安装失败，请手动运行: pip install faster-whisper",
                                     is_error=True)
                self.page.update()
            self._run_in_thread(_install)

        dlg = ft.AlertDialog(
            modal=True,
            title=ft.Text("缺少 faster-whisper", font_family=self.font_family),
            content=ft.Text(
                "ASR 语音对齐功能需要 faster-whisper 库。\n"
                "是否现在自动安装？（约需 200MB 下载）",
                font_family=self.font_family,
            ),
            actions=[
                ft.TextButton("取消", on_click=lambda e: self._close_dialog(dlg)),
                ft.ElevatedButton("安装", on_click=_do_install),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        self.page.open(dlg)

    def _close_dialog(self, dlg):
        dlg.open = False
        self.page.update()

    # ------------------------------------------------------------------
    # Segment list
    # ------------------------------------------------------------------

    def _refresh_segment_list(self):
        """Rebuild segment list from timeline."""
        self.segment_list.controls.clear()
        for i, seg in enumerate(self.timeline.segments):
            time_str = f"{self._fmt_time(seg.start)} - {self._fmt_time(seg.end)}"
            text_preview = seg.text[:20] + ("..." if len(seg.text) > 20 else "")
            lock_icon = ft.Icons.LOCK if seg.locked else ft.Icons.LOCK_OPEN
            tile = ft.Container(
                content=ft.Row([
                    ft.Text(f"#{i+1}", size=10, color=ft.Colors.GREY_600, width=24,
                            font_family=self.font_family),
                    ft.Column([
                        ft.Text(text_preview, size=11, font_family=self.font_family,
                                max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                        ft.Text(time_str, size=9, color=ft.Colors.GREY_600,
                                font_family=self.font_family),
                    ], spacing=1, expand=True),
                    ft.IconButton(lock_icon, icon_size=16,
                                  on_click=lambda e, idx=i: self._toggle_lock(idx)),
                ], spacing=4),
                padding=4,
                border_radius=4,
                bgcolor=ft.Colors.BLUE_50 if i == self._selected_seg_idx else None,
                on_click=lambda e, idx=i: self._on_segment_click(idx),
                ink=True,
            )
            self.segment_list.controls.append(tile)
        self.page.update()

    def _on_segment_click(self, idx: int):
        """Select segment and jump preview to its start."""
        self._selected_seg_idx = idx
        seg = self.timeline.segments[idx]
        self.current_time = seg.start
        self._refresh_segment_list()
        self._update_preview()

    def _toggle_lock(self, idx: int):
        """Toggle lock state of a segment."""
        seg = self.timeline.segments[idx]
        seg.locked = not seg.locked
        self._refresh_segment_list()

    # ------------------------------------------------------------------
    # Preview rendering
    # ------------------------------------------------------------------

    def _rebuild_preview_renderer(self):
        """Build a low-res FrameRenderer for preview."""
        ratio = self.ratio_dropdown.value if self.page else "16:9"
        fps = int(self.fps_dropdown.value) if self.page else 30
        # Compute preview dimensions (short edge = PREVIEW_SHORT_EDGE)
        full_w, full_h = get_resolution(ratio, "1080p")
        scale = PREVIEW_SHORT_EDGE / min(full_w, full_h)
        pw = int(full_w * scale) // 2 * 2  # even
        ph = int(full_h * scale) // 2 * 2
        self.preview_renderer = FrameRenderer(
            timeline=self.timeline,
            style=self.style,
            width=pw,
            height=ph,
            fps=fps,
            project_root=str(get_project_root()),
        )

    def _update_preview(self):
        """Render current frame and update preview image."""
        if not self.preview_renderer:
            return
        try:
            frame = self.preview_renderer.render_frame(self.current_time)
            b64 = self._frame_to_base64(frame)
            self.preview_image.src = f"data:image/png;base64,{b64}"
            # Update time display and slider
            total = self.timeline.total_duration
            self.time_display.value = f"{self._fmt_time(self.current_time)} / {self._fmt_time(total)}"
            if total > 0:
                self.timeline_slider.value = int((self.current_time / total) * 1000)
            else:
                self.timeline_slider.value = 0
            self.page.update()
        except Exception:
            pass  # Silent fail for preview — non-critical

    def _frame_to_base64(self, frame: np.ndarray) -> str:
        """Convert BGR numpy frame to base64 PNG string for ft.Image."""
        if frame.shape[2] == 4:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGRA2RGB)
        else:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        return base64.b64encode(buffer.getvalue()).decode('utf-8')

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------

    def _toggle_playback(self, e):
        if self.is_playing:
            self.is_playing = False
            self.play_button.icon = ft.Icons.PLAY_ARROW
            self.page.update()
        else:
            if self.timeline.total_duration <= 0:
                self._show_snack("请先导入文字并完成 ASR 对齐", is_error=True)
                return
            if self.current_time >= self.timeline.total_duration:
                self.current_time = 0.0
            self.is_playing = True
            self.play_button.icon = ft.Icons.PAUSE
            self.page.update()
            self._play_thread = threading.Thread(target=self._play_loop, daemon=True)
            self._play_thread.start()

    def _play_loop(self):
        """Background playback loop rendering frames at fps rate."""
        fps = int(self.fps_dropdown.value) if self.page else 30
        frame_interval = 1.0 / fps
        total = self.timeline.total_duration

        while self.is_playing and self.current_time < total:
            t0 = time.perf_counter()
            try:
                frame = self.preview_renderer.render_frame(self.current_time)
                b64 = self._frame_to_base64(frame)
                self.preview_image.src = f"data:image/png;base64,{b64}"
                self.time_display.value = (
                    f"{self._fmt_time(self.current_time)} / {self._fmt_time(total)}"
                )
                if total > 0:
                    self.timeline_slider.value = int((self.current_time / total) * 1000)
                self.page.update()
            except Exception:
                break

            self.current_time += frame_interval
            # Maintain fps timing
            elapsed = time.perf_counter() - t0
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        self.is_playing = False
        self.play_button.icon = ft.Icons.PLAY_ARROW
        self.page.update()

    def _on_slider_change(self, e):
        """Scrub timeline via slider."""
        total = self.timeline.total_duration
        if total <= 0:
            return
        self.current_time = (self.timeline_slider.value / 1000.0) * total
        self._update_preview()

    # ------------------------------------------------------------------
    # Style & randomize
    # ------------------------------------------------------------------

    def _on_style_change(self, e):
        self.style = get_style(self.style_dropdown.value)
        self.timeline.style_name = self.style_dropdown.value
        self._rebuild_preview_renderer()
        self._update_preview()

    def _randomize_all(self, e):
        mood = self.mood_dropdown.value or "专业"
        self.timeline.mood = mood
        if not self.timeline.segments:
            # If no segments yet, create from text
            self._build_segments_from_text()
        randomize_all(self.timeline, mood)
        self._refresh_segment_list()
        self._rebuild_preview_renderer()
        self._update_preview()
        self._show_snack(f"已随机动画部品 (氛围: {mood})")

    def _on_export_setting_change(self, e):
        """Rebuild preview renderer when export settings change."""
        self.timeline.fps = int(self.fps_dropdown.value)
        self.timeline.aspect_ratio = self.ratio_dropdown.value
        self.timeline.resolution = self.resolution_dropdown.value
        self._rebuild_preview_renderer()
        self._update_preview()

    def _build_segments_from_text(self):
        """Build timeline segments from text input (no ASR, estimate timing)."""
        text = (self.text_input.value or "").strip()
        if not text:
            return
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        segments = []
        current_time = 0.0
        for idx, line in enumerate(lines):
            duration = max(len(line) * 0.3, 1.5)
            segments.append(TimelineSegment(
                index=idx,
                text=line,
                words=[],
                start=current_time,
                end=current_time + duration,
            ))
            current_time += duration
        self.timeline.segments = segments
        self.timeline.total_duration = current_time
        self._refresh_segment_list()

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def _export_mp4(self, e):
        if not self.timeline.segments:
            self._show_snack("没有可导出的片段，请先输入文字并对齐", is_error=True)
            return
        if not find_ffmpeg():
            self._show_snack("未找到 FFmpeg，无法导出 MP4", is_error=True)
            return
        self.save_picker.save_file(
            dialog_title="保存视频文件",
            file_name="output.mp4",
            allowed_extensions=["mp4"],
        )

    def _on_save_picked(self, result: ft.FilePickerResultEvent):
        if not result.path:
            return
        output_path = result.path
        if not output_path.lower().endswith('.mp4'):
            output_path += '.mp4'
        self._start_export_mp4(output_path)

    def _make_progress_cb(self):
        """创建节流进度回调。

        每帧更新数值，但 page.update() 最多每 0.1s 推送一次，最后一帧强制刷新。
        避免逐帧全量刷新压垮 Flet 主事件循环，导致进度条卡在 0 不动。
        """
        state = {"last": 0.0}

        def progress_cb(current, total):
            if total <= 0:
                return
            self.progress_bar.value = current / total
            pct = int(current / total * 100)
            self.progress_text.value = f"导出中... {pct}% ({current}/{total} 帧)"
            now = time.monotonic()
            if current >= total - 1 or (now - state["last"]) >= 0.1:
                state["last"] = now
                self.page.update()

        return progress_cb

    def _start_export_mp4(self, output_path: str):
        """Run MP4 export in background thread."""
        self.is_exporting = True
        self._cancel_export = False
        self.cancel_button.visible = True
        self.progress_bar.visible = True
        self.progress_bar.value = 0
        self.progress_text.value = "正在导出 MP4..."
        self.progress_text.visible = True
        self.page.update()

        ratio = self.ratio_dropdown.value
        res = self.resolution_dropdown.value
        fps = int(self.fps_dropdown.value)
        width, height = get_resolution(ratio, res)
        timeline = self.timeline
        timeline.fps = fps

        def _do_export():
            try:
                renderer = FrameRenderer(
                    timeline=timeline,
                    style=self.style,
                    width=width,
                    height=height,
                    fps=fps,
                    project_root=str(get_project_root()),
                )
                exporter = VideoExporter(renderer, self.audio_path)

                progress_cb = self._make_progress_cb()

                ok = exporter.export_mp4(
                    output_path,
                    progress_cb=progress_cb,
                    cancel_flag=lambda: self._cancel_export,
                )
                if ok:
                    self._show_snack(f"MP4 导出成功: {Path(output_path).name}")
                else:
                    self._show_snack("导出已取消", is_error=True)
            except Exception as ex:
                self._show_snack(f"导出失败: {ex}", is_error=True)
            finally:
                self.is_exporting = False
                self.cancel_button.visible = False
                self.progress_bar.visible = False
                self.progress_text.visible = False
                self.page.update()

        self._run_in_thread(_do_export)

    def _export_png(self, e):
        if not self.timeline.segments:
            self._show_snack("没有可导出的片段，请先输入文字并对齐", is_error=True)
            return
        self.export_dir_picker.get_directory_path(
            dialog_title="选择 PNG 序列输出目录",
        )

    def _on_export_dir_picked(self, result: ft.FilePickerResultEvent):
        if not result.path:
            return
        self._start_export_png(result.path)

    def _start_export_png(self, output_dir: str):
        """Run PNG sequence export in background thread."""
        self.is_exporting = True
        self._cancel_export = False
        self.cancel_button.visible = True
        self.progress_bar.visible = True
        self.progress_bar.value = 0
        self.progress_text.value = "正在导出 PNG 序列..."
        self.progress_text.visible = True
        self.page.update()

        ratio = self.ratio_dropdown.value
        res = self.resolution_dropdown.value
        fps = int(self.fps_dropdown.value)
        width, height = get_resolution(ratio, res)
        timeline = self.timeline
        timeline.fps = fps

        def _do_export():
            try:
                renderer = FrameRenderer(
                    timeline=timeline,
                    style=self.style,
                    width=width,
                    height=height,
                    fps=fps,
                    project_root=str(get_project_root()),
                )
                exporter = VideoExporter(renderer, self.audio_path)

                progress_cb = self._make_progress_cb()

                ok = exporter.export_png_sequence(
                    output_dir,
                    transparent=False,
                    progress_cb=progress_cb,
                    cancel_flag=lambda: self._cancel_export,
                )
                if ok:
                    self._show_snack(f"PNG 序列导出成功: {output_dir}")
                else:
                    self._show_snack("导出已取消", is_error=True)
            except Exception as ex:
                self._show_snack(f"导出失败: {ex}", is_error=True)
            finally:
                self.is_exporting = False
                self.cancel_button.visible = False
                self.progress_bar.visible = False
                self.progress_text.visible = False
                self.page.update()

        self._run_in_thread(_do_export)

    def _cancel_export_fn(self, e):
        """Cancel ongoing export."""
        self._cancel_export = True
        self._show_snack("正在取消导出...")

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    def _run_in_thread(self, target_fn, *args):
        """Run function in daemon thread with error handling."""
        def wrapper():
            try:
                target_fn(*args)
            except Exception as ex:
                self._show_snack(f"错误: {ex}", is_error=True)
        t = threading.Thread(target=wrapper, daemon=True)
        t.start()

    def _show_snack(self, message: str, is_error: bool = False):
        """Show a snack bar notification."""
        self.page.snack_bar = ft.SnackBar(
            content=ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.RED_700 if is_error else ft.Colors.GREEN_800,
        )
        self.page.snack_bar.open = True
        self.page.update()

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        """Format seconds to MM:SS.d"""
        if seconds < 0:
            seconds = 0
        m = int(seconds) // 60
        s = seconds - m * 60
        return f"{m:02d}:{s:04.1f}"


if __name__ == '__main__':
    app = TextVideoApp()
    ft.app(target=app.build)
