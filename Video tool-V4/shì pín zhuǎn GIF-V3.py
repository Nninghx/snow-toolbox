# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import subprocess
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


# ==================== 常量 ====================

VIDEO_EXTENSIONS = ["mp4", "avi", "mkv", "mov", "wmv", "flv", "webm", "ts", "vob", "m4v", "mpg", "mpeg"]


class VideoToGifApp:
    """视频转 GIF 工具

    - 将视频片段转换为高质量 GIF 动图
    - 支持设置起始时间、时长、帧率、宽度
    - 使用 FFmpeg palette 生成技术保证质量
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.video_path: str | None = None
        self.start_time: str = "00:00:00"
        self.duration: str = "5"
        self.fps: int = 15
        self.width: int = 480
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频转 GIF"
        page.window.width = 800
        page.window.height = 650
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
                ft.Icon(ft.Icons.GIF, size=32, color=ft.Colors.PINK),
                ft.Text("视频转 GIF", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("高质量 GIF 动图生成", size=13,
                        color=ft.Colors.BLUE_GREY_500, font_family=self.font_family),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10,
        )

        # FFmpeg 检查
        self.ffmpeg_status = ft.Text("", size=12, font_family=self.font_family)
        self._check_ffmpeg_ui()

        # --- 文件选择 ---
        self.file_text = ft.Text("未选择视频", size=13, color=ft.Colors.BLUE_GREY_500,
                                 font_family=self.font_family, expand=True,
                                 no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        file_row = ft.Row(
            [
                ft.ElevatedButton("选择视频文件", icon=ft.Icons.VIDEO_FILE, on_click=self.pick_file),
                self.file_text,
            ],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        file_card = self._make_card("视频文件", file_row)

        # --- 转换参数 ---
        self.start_field = ft.TextField(
            label="起始时间", value="00:00:00", width=140, text_size=13,
            hint_text="HH:MM:SS",
        )
        self.duration_field = ft.TextField(
            label="时长（秒）", value="5", width=120, text_size=13,
            hint_text="1 ~ 30",
        )
        self.fps_slider = ft.Slider(
            min=5, max=30, value=self.fps, divisions=25,
            label="帧率: {value} fps", width=250,
            on_change=self.on_fps_change,
        )
        self.width_field = ft.TextField(
            label="输出宽度（px）", value="480", width=140, text_size=13,
            hint_text="100 ~ 1920",
        )
        self.fps_text = ft.Text(f"帧率: {self.fps} fps",
                                size=13, color=ft.Colors.PINK_700, font_family=self.font_family)
        param_card = self._make_card("转换设置", ft.Column([
            ft.Row([self.start_field, self.duration_field, self.width_field], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.fps_text, self.fps_slider], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=8))

        # --- 操作区 ---
        self.convert_button = ft.ElevatedButton(
            "开始转换", icon=ft.Icons.GIF,
            on_click=self.start_convert, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.PINK, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.PINK,
                                       bgcolor=ft.Colors.GREY_200, bar_height=8, border_radius=4)
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        action_row = ft.Row([self.progress, self.progress_text, ft.Container(expand=True), self.convert_button],
                            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- 状态栏 ---
        self.status_text = ft.Text("就绪 - 请选择视频文件", size=13,
                                   color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        status_bar = ft.Container(
            content=ft.Column([self.ffmpeg_status, self.status_text], spacing=4),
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

    def _check_ffmpeg_ui(self):
        if self._is_ffmpeg_available():
            self.ffmpeg_status.value = "✅ FFmpeg 已就绪"
            self.ffmpeg_status.color = ft.Colors.GREEN_700
        else:
            self.ffmpeg_status.value = "⚠️ 未检测到 FFmpeg。请安装：winget install Gyan.FFmpeg"
            self.ffmpeg_status.color = ft.Colors.RED_700

    @staticmethod
    def _is_ffmpeg_available() -> bool:
        try:
            subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    # ==================== 文件管理 ====================

    def pick_file(self, e):
        self.file_picker.pick_files(
            dialog_title="选择视频文件", allow_multiple=False,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=VIDEO_EXTENSIONS,
        )

    def on_file_picked(self, e: ft.FilePickerResultEvent):
        if not e.files or not e.files[0].path:
            return
        path = e.files[0].path
        self.video_path = path
        name = os.path.basename(path)
        size_mb = os.path.getsize(path) / (1024 * 1024)
        self.file_text.value = f"{name}  ({size_mb:.1f} MB)"
        self.file_text.color = ft.Colors.BLUE_GREY_900
        self.convert_button.disabled = not self._is_ffmpeg_available()
        self.show_status(f"已加载: {name}")

    def on_fps_change(self, e):
        self.fps = int(e.control.value)
        self.fps_text.value = f"帧率: {self.fps} fps"
        self.page.update()

    # ==================== 转换执行 ====================

    def start_convert(self, e):
        if not self.video_path:
            self.show_status("请先选择视频文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装", success=False)
            return
        try:
            duration = float(self.duration_field.value)
            if duration <= 0:
                raise ValueError("时长必须大于 0")
        except ValueError:
            self.show_status("时长格式错误", success=False)
            return

        self.running = True
        self.convert_button.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.progress_text.value = "转换中（两步：调色板生成 + GIF 合成）..."
        self.show_status("正在生成 GIF...")
        threading.Thread(target=self._convert_worker, daemon=True).start()

    def _convert_worker(self):
        try:
            src = Path(self.video_path)
            out_path = str(src.parent / f"{src.stem}.gif")
            start = self.start_field.value or "00:00:00"
            duration = self.duration_field.value or "5"
            fps = self.fps
            width = self.width_field.value or "480"

            # Step 1: 生成调色板
            palette_path = str(src.parent / f"{src.stem}_palette.png")
            palette_cmd = [
                "ffmpeg", "-y",
                "-ss", start, "-t", duration,
                "-i", self.video_path,
                "-vf", f"fps={fps},scale={width}:-1:flags=lanczos,palettegen=max_colors=256",
                palette_path,
            ]
            result = subprocess.run(
                palette_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode != 0:
                raise RuntimeError("调色板生成失败")

            self.progress.value = 0.5
            self.progress_text.value = "调色板已生成，正在合成 GIF..."
            self.page.update()

            # Step 2: 使用调色板合成 GIF
            gif_cmd = [
                "ffmpeg", "-y",
                "-ss", start, "-t", duration,
                "-i", self.video_path,
                "-i", palette_path,
                "-lavfi", f"fps={fps},scale={width}:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer",
                out_path,
            ]
            result = subprocess.run(
                gif_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            # 清理调色板临时文件
            if os.path.exists(palette_path):
                os.remove(palette_path)

            self.progress.value = 1.0
            self.page.update()

            if result.returncode != 0:
                stderr = result.stderr.decode("utf-8", errors="replace")[-200:]
                raise RuntimeError(f"FFmpeg 错误: {stderr}")

            gif_size = os.path.getsize(out_path) / (1024 * 1024)
            self.show_status(f"GIF 生成完成: {os.path.basename(out_path)} ({gif_size:.1f} MB)")
            self._show_result_dialog("视频转 GIF 完成",
                                     f"源文件: {src.name}\n"
                                     f"起始: {start} · 时长: {duration}s\n"
                                     f"帧率: {fps} · 宽度: {width}px\n"
                                     f"输出大小: {gif_size:.1f} MB\n"
                                     f"输出: {out_path}")
        except Exception as err:
            self.show_status(f"转换失败: {err}", success=False)
        finally:
            self.running = False
            self.convert_button.disabled = False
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
    app = VideoToGifApp()
    ft.app(target=app.build)
