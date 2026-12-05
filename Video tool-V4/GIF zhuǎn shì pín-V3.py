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

OUTPUT_FORMATS = {
    "mp4":  "MP4  (H.264)",
    "avi":  "AVI",
    "mkv":  "MKV",
    "webm": "WebM  (VP9)",
}


class GifToVideoApp:
    """GIF 转视频工具

    - 将 GIF 动图转换为 MP4 / AVI / MKV / WebM 视频
    - 使用 FFmpeg 实现转换
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.gif_path: str | None = None
        self.output_format: str = "mp4"
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "GIF 转视频"
        page.window.width = 800
        page.window.height = 580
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
                ft.Icon(ft.Icons.VIDEO_LIBRARY, size=32, color=ft.Colors.CYAN),
                ft.Text("GIF 转视频", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("将 GIF 动图转换为视频文件", size=13,
                        color=ft.Colors.BLUE_GREY_500, font_family=self.font_family),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10,
        )

        # FFmpeg 检查
        self.ffmpeg_status = ft.Text("", size=12, font_family=self.font_family)
        self._check_ffmpeg_ui()

        # --- 文件选择 ---
        self.file_text = ft.Text("未选择 GIF 文件", size=13, color=ft.Colors.BLUE_GREY_500,
                                 font_family=self.font_family, expand=True,
                                 no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS)
        file_row = ft.Row(
            [
                ft.ElevatedButton("选择 GIF 文件", icon=ft.Icons.GIF, on_click=self.pick_file),
                self.file_text,
            ],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
        file_card = self._make_card("GIF 文件", file_row)

        # --- 转换参数 ---
        self.format_dropdown = ft.Dropdown(
            label="输出格式", value=self.output_format, width=200, text_size=13,
            options=[ft.dropdown.Option(k, v) for k, v in OUTPUT_FORMATS.items()],
            on_change=self.on_format_change,
        )
        param_card = self._make_card("转换设置", ft.Row(
            [self.format_dropdown], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ))

        # --- 操作区 ---
        self.convert_button = ft.ElevatedButton(
            "开始转换", icon=ft.Icons.VIDEO_FILE,
            on_click=self.start_convert, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.CYAN, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.CYAN,
                                       bgcolor=ft.Colors.GREY_200, bar_height=8, border_radius=4)
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        action_row = ft.Row([self.progress, self.progress_text, ft.Container(expand=True), self.convert_button],
                            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        # --- 状态栏 ---
        self.status_text = ft.Text("就绪 - 请选择 GIF 文件", size=13,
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
            dialog_title="选择 GIF 文件", allow_multiple=False,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["gif"],
        )

    def on_file_picked(self, e: ft.FilePickerResultEvent):
        if not e.files or not e.files[0].path:
            return
        path = e.files[0].path
        if not path.lower().endswith('.gif'):
            self.show_status("请选择 .gif 文件", success=False)
            return
        self.gif_path = path
        name = os.path.basename(path)
        size_kb = os.path.getsize(path) / 1024
        self.file_text.value = f"{name}  ({size_kb:.1f} KB)"
        self.file_text.color = ft.Colors.BLUE_GREY_900
        self.convert_button.disabled = not self._is_ffmpeg_available()
        self.show_status(f"已加载: {name}")

    def on_format_change(self, e):
        self.output_format = e.control.value

    # ==================== 转换执行 ====================

    def start_convert(self, e):
        if not self.gif_path:
            self.show_status("请先选择 GIF 文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装", success=False)
            return
        self.running = True
        self.convert_button.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.progress_text.value = "转换中..."
        self.show_status("正在转换...")
        threading.Thread(target=self._convert_worker, daemon=True).start()

    def _convert_worker(self):
        try:
            src = Path(self.gif_path)
            fmt = self.output_format
            out_path = str(src.parent / f"{src.stem}.{fmt}")

            cmd = ["ffmpeg", "-y", "-ignore_loop", "0", "-i", self.gif_path]

            # 根据格式设置编码参数
            if fmt == "mp4":
                # GIF 尺寸可能为奇数，用 pad 确保 H.264 兼容
                cmd.extend([
                    "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                    "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                    "-pix_fmt", "yuv420p",
                ])
            elif fmt == "avi":
                cmd.extend(["-c:v", "mpeg4", "-q:v", "5"])
            elif fmt == "mkv":
                cmd.extend(["-c:v", "libx264", "-crf", "23"])
            elif fmt == "webm":
                cmd.extend(["-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0"])

            cmd.extend(["-shortest", out_path])

            result = subprocess.run(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            self.progress.value = 1.0
            self.page.update()

            if result.returncode != 0:
                stderr = result.stderr.decode("utf-8", errors="replace")[-200:]
                raise RuntimeError(f"FFmpeg 错误: {stderr}")

            out_size = os.path.getsize(out_path) / 1024
            self.show_status(f"转换完成: {os.path.basename(out_path)} ({out_size:.1f} KB)")
            self._show_result_dialog("GIF 转视频完成",
                                     f"源文件: {src.name}\n"
                                     f"输出格式: {OUTPUT_FORMATS[fmt]}\n"
                                     f"输出大小: {out_size:.1f} KB\n"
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
    app = GifToVideoApp()
    ft.app(target=app.build)
