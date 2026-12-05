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

# 水印位置预设
POSITIONS = {
    "top_left":     "左上角",
    "top_right":    "右上角",
    "bottom_left":  "左下角",
    "bottom_right": "右下角",
    "center":       "居中",
}

# FFmpeg drawtext 位置映射
POSITION_FILTERS = {
    "top_left":     "x=20:y=20",
    "top_right":    "x=w-tw-20:y=20",
    "bottom_left":  "x=20:y=h-th-20",
    "bottom_right": "x=w-tw-20:y=h-th-20",
    "center":       "x=(w-tw)/2:y=(h-th)/2",
}


class VideoWatermarkApp:
    """视频添加水印工具

    - 在视频上叠加文字水印
    - 支持自定义文字、位置、字号、透明度
    - 使用 FFmpeg drawtext 滤镜实现
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.video_path: str | None = None
        self.watermark_text: str = "水印文字"
        self.position: str = "bottom_right"
        self.font_size: int = 36
        self.opacity: float = 0.5
        self.running = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频添加水印"
        page.window.width = 800
        page.window.height = 680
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
                ft.Icon(ft.Icons.TEXT_FIELDS, size=32, color=ft.Colors.DEEP_ORANGE),
                ft.Text("视频添加水印", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("文字水印叠加到视频画面", size=13,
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

        # --- 水印参数 ---
        self.text_field = ft.TextField(
            label="水印文字", value=self.watermark_text, width=280, text_size=13,
            on_change=self.on_text_change,
        )
        self.position_dropdown = ft.Dropdown(
            label="位置", value=self.position, width=150, text_size=13,
            options=[ft.dropdown.Option(k, v) for k, v in POSITIONS.items()],
            on_change=self.on_position_change,
        )
        self.fontsize_field = ft.TextField(
            label="字号", value="36", width=100, text_size=13,
            on_change=self.on_fontsize_change,
        )
        self.opacity_slider = ft.Slider(
            min=0.1, max=1.0, value=self.opacity, divisions=9,
            label="透明度: {value}", width=250,
            on_change=self.on_opacity_change,
        )
        self.opacity_text = ft.Text(f"透明度: {self.opacity:.1f}",
                                    size=13, color=ft.Colors.DEEP_ORANGE_700, font_family=self.font_family)
        param_card = self._make_card("水印设置", ft.Column([
            ft.Row([self.text_field, self.position_dropdown], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.fontsize_field, self.opacity_text, self.opacity_slider], spacing=12,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=10))

        # --- 操作区 ---
        self.save_button = ft.ElevatedButton(
            "添加水印并保存", icon=ft.Icons.TEXT_FIELDS,
            on_click=self.start_watermark, height=44, disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.DEEP_ORANGE, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(visible=False, width=280, color=ft.Colors.DEEP_ORANGE,
                                       bgcolor=ft.Colors.GREY_200, bar_height=8, border_radius=4)
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        action_row = ft.Row([self.progress, self.progress_text, ft.Container(expand=True), self.save_button],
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
        self.save_button.disabled = not self._is_ffmpeg_available()
        self.show_status(f"已加载: {name}")

    # ==================== 参数事件 ====================

    def on_text_change(self, e):
        self.watermark_text = e.control.value or ""

    def on_position_change(self, e):
        self.position = e.control.value

    def on_fontsize_change(self, e):
        try:
            val = int(e.control.value)
            if 8 <= val <= 200:
                self.font_size = val
        except ValueError:
            pass

    def on_opacity_change(self, e):
        self.opacity = e.control.value
        self.opacity_text.value = f"透明度: {self.opacity:.1f}"
        self.page.update()

    # ==================== 水印执行 ====================

    def start_watermark(self, e):
        if not self.video_path:
            self.show_status("请先选择视频文件", success=False)
            return
        if not self.watermark_text.strip():
            self.show_status("请输入水印文字", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装", success=False)
            return
        self.running = True
        self.save_button.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.progress_text.value = "处理中..."
        self.show_status("正在添加水印...")
        threading.Thread(target=self._watermark_worker, daemon=True).start()

    def _watermark_worker(self):
        try:
            src = Path(self.video_path)
            out_path = str(src.parent / f"{src.stem}_watermark.mp4")

            # 构建 drawtext 滤镜
            pos = POSITION_FILTERS.get(self.position, POSITION_FILTERS["bottom_right"])
            # 转义特殊字符
            escaped_text = self.watermark_text.replace("'", "\\'").replace(":", "\\:")
            alpha_val = self.opacity
            drawtext = (
                f"drawtext=text='{escaped_text}'"
                f":fontsize={self.font_size}"
                f":fontcolor=white@{alpha_val}"
                f":borderw=2:bordercolor=black@{alpha_val}"
                f":{pos}"
            )

            cmd = [
                "ffmpeg", "-y", "-i", self.video_path,
                "-vf", drawtext,
                "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                "-c:a", "copy",
                out_path,
            ]

            result = subprocess.run(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            self.progress.value = 1.0
            self.page.update()

            if result.returncode != 0:
                stderr = result.stderr.decode("utf-8", errors="replace")[-200:]
                raise RuntimeError(f"FFmpeg 错误: {stderr}")

            self.show_status(f"水印添加完成: {os.path.basename(out_path)}")
            self._show_result_dialog("视频添加水印完成",
                                     f"源文件: {src.name}\n"
                                     f"水印文字: {self.watermark_text}\n"
                                     f"位置: {POSITIONS[self.position]}\n"
                                     f"字号: {self.font_size}\n"
                                     f"透明度: {self.opacity:.1f}\n"
                                     f"输出: {out_path}")
        except Exception as err:
            self.show_status(f"水印添加失败: {err}", success=False)
        finally:
            self.running = False
            self.save_button.disabled = False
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
    app = VideoWatermarkApp()
    ft.app(target=app.build)
