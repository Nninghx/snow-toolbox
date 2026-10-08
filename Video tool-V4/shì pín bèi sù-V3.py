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


# ==================== 常量定义 ====================

INPUT_EXTENSIONS = ["mp4", "avi", "mkv", "mov", "wmv", "flv", "webm", "ts", "vob", "m4v", "mpg", "mpeg"]

# 倍速预设
SPEED_PRESETS = ["0.5x", "0.75x", "1.25x", "1.5x", "2.0x", "2.5x", "3.0x", "4.0x", "自定义"]
SPEED_VALUES = [0.5, 0.75, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, None]

# 输出格式
OUTPUT_FORMATS = {
    "keep": "保持源格式",
    "mp4":  "MP4  (H.264 + AAC)",
    "mkv":  "MKV  (H.264 + AAC)",
    "avi":  "AVI  (H.264 + MP3)",
}


@dataclass
class FileItem:
    path: str
    name: str
    size_bytes: int
    duration_sec: float
    duration_str: str
    resolution: str
    fps: float
    has_audio: bool


class VideoSpeedApp:
    """视频倍速工具

    - 提高视频倍速时同步提升帧率，保持视觉流畅
    - 例如：原视频 10 分钟 30fps，2x 加速后变为 5 分钟 60fps
    - 支持 0.5x ~ 4.0x 倍速预设 + 自定义倍速
    - 音频同步变速（不变调）
    - 依赖系统 FFmpeg
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.items: list[FileItem] = []
        self.running = False

        # 倍速设置
        self.speed: float = 2.0
        self.custom_speed: float = 2.0
        self.output_format_key: str = "mp4"
        self.keep_audio: bool = True
        self.output_dir: str | None = None
        self.filename_suffix: str = "_speed"

        # 统计
        self.success_count = 0
        self.failed_count = 0

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频倍速"
        page.window.width = 1080
        page.window.height = 820
        page.window.center()
        page.padding = 16
        page.theme_mode = ft.ThemeMode.LIGHT

        # 设置窗口图标
        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        # 文件选择器
        self.file_picker = ft.FilePicker(on_result=self.on_files_picked)
        self.input_dir_picker = ft.FilePicker(on_result=self.on_input_dir_picked)
        self.output_dir_picker = ft.FilePicker(on_result=self.on_output_dir_picked)
        page.overlay.extend([self.file_picker, self.input_dir_picker, self.output_dir_picker])

        # --- 顶部标题栏 ---
        header = ft.Row(
            [
                ft.Icon(ft.Icons.FAST_FORWARD, size=32, color=ft.Colors.RED),
                ft.Text("视频倍速", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text(
                    "加速视频 · 同步提升帧率 · 保持流畅",
                    size=13,
                    color=ft.Colors.BLUE_GREY_500,
                    font_family=self.font_family,
                ),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=10,
        )

        # FFmpeg 检查
        self.ffmpeg_status = ft.Text("", size=12, font_family=self.font_family)
        self._check_ffmpeg_ui()

        # --- 文件列表工具栏 ---
        list_toolbar = ft.Row(
            [
                ft.ElevatedButton("添加视频文件", icon=ft.Icons.ADD, on_click=self.pick_files),
                ft.OutlinedButton("添加整个文件夹", icon=ft.Icons.FOLDER_OPEN, on_click=self.pick_folder),
                ft.OutlinedButton(
                    "清空列表", icon=ft.Icons.DELETE_SWEEP, on_click=self.clear_list,
                    style=ft.ButtonStyle(color=ft.Colors.RED_700),
                ),
                ft.Container(expand=True),
                self._make_stat_label(),
            ],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        # --- 文件列表 ---
        self.items_column = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self.empty_hint = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.MOVIE, size=56, color=ft.Colors.GREY_300),
                    ft.Text("还没有视频文件", size=14, color=ft.Colors.GREY_500,
                            font_family=self.font_family),
                    ft.Text(f"支持批量导入: {', '.join(INPUT_EXTENSIONS[:6])} 等", size=12,
                            color=ft.Colors.GREY_400, font_family=self.font_family),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
            ),
            height=150,
            alignment=ft.alignment.center,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )
        list_container = ft.Container(
            content=ft.Column([self.empty_hint, self.items_column], spacing=6),
            padding=ft.padding.all(8),
            border_radius=8,
            expand=True,
        )
        list_card = self._make_card_expand("待处理文件", list_container)

        # --- 倍速设置 ---
        self.speed_dropdown = ft.Dropdown(
            label="倍速",
            value="2.0x",
            width=140,
            text_size=13,
            options=[ft.dropdown.Option(s, s) for s in SPEED_PRESETS],
            on_change=self.on_speed_change,
        )
        self.custom_speed_field = ft.TextField(
            label="自定义倍速",
            value="2.0",
            width=120,
            text_size=13,
            hint_text="0.25 ~ 10.0",
            disabled=True,
            on_change=self.on_custom_speed_change,
        )

        # 效果预览
        self.preview_text = ft.Text(
            "效果预览: --",
            size=13, color=ft.Colors.RED_700, font_family=self.font_family,
        )
        self.preview_detail = ft.Text(
            "",
            size=12, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family, italic=True,
        )

        self.keep_audio_switch = ft.Switch(
            label="保留音频（同步变速不变调）",
            value=self.keep_audio,
            on_change=self.on_keep_audio_change,
        )

        speed_card = self._make_card(
            "倍速设置（帧率同步提升，保持流畅）",
            ft.Column([
                ft.Row([self.speed_dropdown, self.custom_speed_field],
                       spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.preview_text,
                self.preview_detail,
                self.keep_audio_switch,
            ], spacing=8),
        )

        # --- 输出设置 ---
        self.format_dropdown = ft.Dropdown(
            label="输出格式",
            value=self.output_format_key,
            width=200,
            text_size=13,
            options=[ft.dropdown.Option(k, v) for k, v in OUTPUT_FORMATS.items()],
            on_change=self.on_format_change,
        )
        self.output_dir_text = ft.Text(
            "未选择（默认与源文件同目录）",
            size=13, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family,
            expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        output_dir_row = ft.Row(
            [
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.RED_400),
                self.output_dir_text,
                ft.OutlinedButton("选择输出目录", icon=ft.Icons.FOLDER_OPEN,
                                  on_click=lambda e: self.output_dir_picker.get_directory_path(
                                      dialog_title="选择输出目录")),
                ft.TextButton("清除", icon=ft.Icons.CLEAR, on_click=self.clear_output_dir),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        )
        self.suffix_field = ft.TextField(
            label="文件名后缀", value=self.filename_suffix, width=180, text_size=13,
            on_change=self.on_suffix_change,
        )
        output_card = self._make_card(
            "输出设置",
            ft.Column([
                ft.Row([self.format_dropdown, self.suffix_field], spacing=10,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                output_dir_row,
            ], spacing=10),
        )

        # --- 操作区 ---
        self.speed_button = ft.ElevatedButton(
            "开始加速",
            icon=ft.Icons.FAST_FORWARD,
            on_click=self.start_speed,
            height=44,
            disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.RED, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(
            visible=False, width=280,
            color=ft.Colors.RED, bgcolor=ft.Colors.GREY_200,
            bar_height=8, border_radius=4,
        )
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700,
                                     font_family=self.font_family)

        action_row = ft.Row(
            [self.progress, self.progress_text, ft.Container(expand=True), self.speed_button],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        # --- 状态栏 ---
        self.status_text = ft.Text(
            "就绪 - 请添加视频文件",
            size=13, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family,
        )
        status_bar = ft.Container(
            content=ft.Column([self.ffmpeg_status, self.status_text], spacing=4),
            padding=ft.padding.symmetric(vertical=8, horizontal=12),
            bgcolor=ft.Colors.BLUE_GREY_50,
            border_radius=8,
            border=ft.border.all(1, ft.Colors.GREY_300),
        )

        page.add(
            header,
            ft.Divider(thickness=1, opacity=0.3),
            list_toolbar,
            list_card,
            speed_card,
            output_card,
            action_row,
            status_bar,
        )
        self._update_preview()
        return page

    # ==================== UI 辅助 ====================

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                    content,
                ],
                spacing=8,
            ),
            padding=ft.padding.all(12),
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _make_card_expand(self, title, content):
        return ft.Container(
            content=ft.Column(
                [
                    ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                            color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                    content,
                ],
                spacing=8,
                expand=True,
            ),
            padding=ft.padding.all(12),
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
            expand=True,
        )

    def _make_stat_label(self):
        self.stat_text = ft.Text(
            "共 0 个文件 · 0.00 MB",
            size=13, weight=ft.FontWeight.BOLD,
            color=ft.Colors.RED_800, font_family=self.font_family,
        )
        return ft.Container(
            content=self.stat_text,
            padding=ft.padding.symmetric(horizontal=12, vertical=6),
            bgcolor=ft.Colors.RED_50,
            border_radius=6,
            border=ft.border.all(1, ft.Colors.RED_200),
        )

    def show_status(self, message: str, success: bool = True):
        self.status_text.value = message
        self.status_text.color = ft.Colors.BLUE_GREY_700 if success else ft.Colors.RED_700
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def _check_ffmpeg_ui(self):
        if self._is_ffmpeg_available():
            self.ffmpeg_status.value = "✅ FFmpeg 已就绪"
            self.ffmpeg_status.color = ft.Colors.GREEN_700
        else:
            self.ffmpeg_status.value = "⚠️ 未检测到 FFmpeg，无法处理。请安装：winget install Gyan.FFmpeg"
            self.ffmpeg_status.color = ft.Colors.RED_700

    @staticmethod
    def _is_ffmpeg_available() -> bool:
        try:
            subprocess.run(
                ["ffmpeg", "-version"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                check=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    # ==================== 文件管理 ====================

    def pick_files(self, e):
        self.file_picker.pick_files(
            dialog_title="选择视频文件（可多选）",
            allow_multiple=True,
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=INPUT_EXTENSIONS,
        )

    def pick_folder(self, e):
        self.input_dir_picker.get_directory_path(dialog_title="选择包含视频的文件夹")

    def on_files_picked(self, e: ft.FilePickerResultEvent):
        if not e.files:
            return
        paths = [f.path for f in e.files if f.path]
        self._add_paths(paths)

    def on_input_dir_picked(self, e: ft.FilePickerResultEvent):
        if not e.path or not os.path.isdir(e.path):
            return
        paths = []
        for name in sorted(os.listdir(e.path)):
            full = os.path.join(e.path, name)
            if os.path.isfile(full) and Path(name).suffix.lstrip('.').lower() in INPUT_EXTENSIONS:
                paths.append(full)
        if not paths:
            self.show_status(f"文件夹中没有找到支持的视频: {e.path}", success=False)
            return
        self._add_paths(paths)

    def on_output_dir_picked(self, e: ft.FilePickerResultEvent):
        if not e.path:
            return
        self.output_dir = e.path
        self.output_dir_text.value = e.path
        self.output_dir_text.color = ft.Colors.BLUE_GREY_900
        self.page.update()
        self.show_status(f"输出目录: {e.path}")

    def _add_paths(self, paths: list[str]):
        if not paths:
            return
        self.show_status(f"正在加载 {len(paths)} 个文件...")
        self.running = True
        threading.Thread(target=self._load_worker, args=(paths,), daemon=True).start()

    def _probe_video(self, path: str) -> dict:
        cmd = [
            "ffprobe", "-v", "quiet",
            "-print_format", "json",
            "-show_format", "-show_streams",
            path,
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            return {}
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {}

    def _parse_fps(self, video_stream: dict) -> float:
        """从视频流信息中解析帧率。"""
        # 优先使用 r_frame_rate（真实帧率）
        r_fps = video_stream.get("r_frame_rate", "")
        if r_fps and "/" in r_fps:
            num, den = r_fps.split("/")
            if float(den) > 0:
                return float(num) / float(den)
        elif r_fps:
            try:
                return float(r_fps)
            except ValueError:
                pass
        # 回退到 avg_frame_rate
        avg_fps = video_stream.get("avg_frame_rate", "")
        if avg_fps and "/" in avg_fps:
            num, den = avg_fps.split("/")
            if float(den) > 0:
                return float(num) / float(den)
        return 30.0  # 默认 30fps

    def _load_worker(self, paths: list[str]):
        loaded: list[FileItem] = []
        failed: list[str] = []
        existing = {it.path for it in self.items}

        for p in paths:
            if p in existing or not os.path.isfile(p):
                continue
            try:
                info = self._probe_video(p)
                video_stream = None
                has_audio = False
                for s in info.get("streams", []):
                    if s.get("codec_type") == "video" and video_stream is None:
                        video_stream = s
                    if s.get("codec_type") == "audio":
                        has_audio = True

                duration_sec = float(info.get("format", {}).get("duration", 0))
                hours = int(duration_sec // 3600)
                mins = int((duration_sec % 3600) // 60)
                secs = int(duration_sec % 60)
                duration_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

                width = video_stream.get("width", 0) if video_stream else 0
                height = video_stream.get("height", 0) if video_stream else 0
                resolution = f"{width}×{height}" if width and height else "未知"
                fps = self._parse_fps(video_stream) if video_stream else 30.0

                loaded.append(FileItem(
                    path=p, name=os.path.basename(p),
                    size_bytes=os.path.getsize(p),
                    duration_sec=duration_sec, duration_str=duration_str,
                    resolution=resolution, fps=fps, has_audio=has_audio,
                ))
                existing.add(p)
            except Exception as err:
                failed.append(f"{os.path.basename(p)}: {err}")

        self.items.extend(loaded)
        self.running = False
        self._refresh_list()
        self._update_stat()
        self._update_speed_button()
        self._update_preview()

        if failed:
            self.show_status(f"已加载 {len(loaded)} 个，{len(failed)} 个失败", success=False)
        else:
            self.show_status(f"已加载 {len(loaded)} 个视频文件")

    def clear_list(self, e):
        if not self.items:
            return
        self.items.clear()
        self._refresh_list()
        self._update_stat()
        self._update_speed_button()
        self._update_preview()
        self.show_status("已清空列表")

    def remove_item(self, index: int):
        if 0 <= index < len(self.items):
            removed = self.items.pop(index)
            self._refresh_list()
            self._update_stat()
            self._update_speed_button()
            self._update_preview()
            self.show_status(f"已移除: {removed.name}")

    # ==================== 列表 UI ====================

    def _refresh_list(self):
        self.items_column.controls.clear()
        if not self.items:
            self.empty_hint.visible = True
        else:
            self.empty_hint.visible = False
            for idx, item in enumerate(self.items):
                self.items_column.controls.append(self._build_row(idx, item))
        self.page.update()

    def _build_row(self, index: int, item: FileItem) -> ft.Control:
        size_str = self._format_size(item.size_bytes)
        ext = Path(item.path).suffix.lstrip('.').upper()
        audio_icon = "🔊" if item.has_audio else "🔇"
        fps_str = f"{item.fps:.1f}fps"

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Text(str(index + 1), size=11, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.WHITE, font_family=self.font_family),
                        bgcolor=ft.Colors.RED, border_radius=10,
                        width=24, height=24, alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text(ext, size=10, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.RED_800, font_family=self.font_family),
                        bgcolor=ft.Colors.RED_100, border_radius=4,
                        padding=ft.padding.symmetric(horizontal=6, vertical=2),
                    ),
                    ft.Text(item.name, size=13, expand=True, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            color=ft.Colors.BLUE_GREY_900, font_family=self.font_family),
                    ft.Text(item.duration_str, size=12, width=75,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.Text(item.resolution, size=12, width=90,
                            color=ft.Colors.BLUE_GREY_600, font_family="Consolas"),
                    ft.Text(fps_str, size=12, width=65,
                            color=ft.Colors.RED_600, font_family="Consolas",
                            weight=ft.FontWeight.BOLD),
                    ft.Text(audio_icon, size=14, width=28,
                            text_align=ft.TextAlign.CENTER),
                    ft.Text(size_str, size=12, width=75,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=18,
                                  icon_color=ft.Colors.RED_400, tooltip="移除",
                                  on_click=lambda e, i=index: self.remove_item(i)),
                ],
                spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.padding.symmetric(horizontal=10, vertical=6),
            border_radius=6, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.RED_100), ink=True,
        )

    @staticmethod
    def _format_size(n: int) -> str:
        if n < 1024:
            return f"{n} B"
        if n < 1024 ** 2:
            return f"{n / 1024:.1f} KB"
        if n < 1024 ** 3:
            return f"{n / 1024 ** 2:.2f} MB"
        return f"{n / 1024 ** 3:.2f} GB"

    def _update_stat(self):
        n = len(self.items)
        total_size = sum(it.size_bytes for it in self.items)
        self.stat_text.value = f"共 {n} 个文件 · {self._format_size(total_size)}"
        self.page.update()

    def _update_speed_button(self):
        self.speed_button.disabled = (len(self.items) == 0) or self.running
        self.page.update()

    # ==================== 参数事件 ====================

    def on_speed_change(self, e):
        val = e.control.value
        if val == "自定义":
            self.speed = self.custom_speed
            self.custom_speed_field.disabled = False
        else:
            # 解析 "2.0x" -> 2.0
            self.speed = float(val.replace("x", ""))
            self.custom_speed_field.disabled = True
        self._update_preview()

    def on_custom_speed_change(self, e):
        try:
            val = float(e.control.value)
            if 0.25 <= val <= 10.0:
                self.custom_speed = val
                self.speed = val
                self._update_preview()
        except ValueError:
            pass

    def on_keep_audio_change(self, e):
        self.keep_audio = e.control.value

    def on_format_change(self, e):
        self.output_format_key = e.control.value

    def clear_output_dir(self, e):
        self.output_dir = None
        self.output_dir_text.value = "未选择（默认与源文件同目录）"
        self.output_dir_text.color = ft.Colors.BLUE_GREY_500
        self.page.update()

    def on_suffix_change(self, e):
        self.filename_suffix = e.control.value or ""

    def _update_preview(self):
        """更新效果预览文本。"""
        if not self.items:
            self.preview_text.value = "效果预览: 添加文件后显示"
            self.preview_detail.value = "原理: 倍速提升时帧率同步提升，保持视觉流畅度"
        else:
            item = self.items[0]
            new_duration = item.duration_sec / self.speed
            new_fps = item.fps * self.speed

            # 格式化时长
            hours = int(new_duration // 3600)
            mins = int((new_duration % 3600) // 60)
            secs = int(new_duration % 60)
            new_duration_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

            self.preview_text.value = (
                f"效果预览: {item.duration_str} → {new_duration_str}  "
                f"({self.speed:.2f}x)"
            )
            self.preview_detail.value = (
                f"帧率: {item.fps:.1f}fps → {new_fps:.1f}fps  "
                f"| 时长: {item.duration_str} → {new_duration_str}  "
                f"| 音频: {'同步变速' if self.keep_audio and item.has_audio else '无'}"
            )
        self.page.update()

    # ==================== 倍速执行 ====================

    def _compute_output_path(self, item: FileItem) -> str:
        src_stem = Path(item.path).stem
        fmt_key = self.output_format_key
        if fmt_key == "keep":
            ext = Path(item.path).suffix.lstrip('.')
        else:
            ext = fmt_key
        new_name = f"{src_stem}{self.filename_suffix}.{ext}"
        if self.output_dir:
            return os.path.join(self.output_dir, new_name)
        return os.path.join(os.path.dirname(item.path), new_name)

    def start_speed(self, e):
        if not self.items:
            self.show_status("请先添加视频文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装。请安装：winget install Gyan.FFmpeg", success=False)
            return
        if self.speed <= 0:
            self.show_status("倍速必须大于 0", success=False)
            return

        if self.output_dir:
            try:
                os.makedirs(self.output_dir, exist_ok=True)
            except Exception as err:
                self.show_status(f"无法创建输出目录: {err}", success=False)
                return

        self.running = True
        self.success_count = 0
        self.failed_count = 0
        self.speed_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = f"0 / {len(self.items)}"
        self.show_status(f"开始加速 ({self.speed:.2f}x)...")

        snapshot = list(self.items)
        threading.Thread(target=self._speed_worker, args=(snapshot,), daemon=True).start()

    def _speed_worker(self, items: list[FileItem]):
        total = len(items)

        for idx, item in enumerate(items):
            try:
                out_path = self._compute_output_path(item)
                self._speed_single(item, out_path)
                self.success_count += 1
                self.progress.value = (idx + 1) / total
                self.progress_text.value = f"{idx + 1} / {total}  ✓ {item.name}"
            except Exception as err:
                self.failed_count += 1
                self.progress_text.value = f"{idx + 1} / {total}  ✗ {item.name}: {err}"
            self.page.update()

        self.running = False
        self.progress.value = 1
        self.page.update()

        msg = f"加速完成：成功 {self.success_count} 个，失败 {self.failed_count} 个"
        self.show_status(msg, success=(self.failed_count == 0))
        self._show_result_dialog(
            "视频倍速完成",
            f"总文件数: {total}\n"
            f"成功: {self.success_count}\n"
            f"失败: {self.failed_count}\n"
            f"倍速: {self.speed:.2f}x\n"
            f"帧率同步提升: 是\n"
            f"音频处理: {'同步变速' if self.keep_audio else '已去除'}\n"
            f"输出目录: {self.output_dir or '（与源文件同目录）'}"
        )
        self._update_speed_button()

    def _speed_single(self, item: FileItem, out_path: str):
        """使用 FFmpeg 执行视频倍速，同步提升帧率。

        核心原理：
        - setpts=PTS/speed  → 视频时间戳压缩，实现倍速播放
        - fps=原始帧率*倍速 → 同步提升帧率，保持视觉流畅
        - atempo=speed     → 音频同步变速（不变调）

        例如：原始 10 分钟 30fps，2x 加速后 → 5 分钟 60fps
        """
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        speed = self.speed
        new_fps = item.fps * speed

        cmd = ["ffmpeg", "-y", "-i", item.path]

        # 构建视频滤镜：setpts 加速 + fps 提升帧率
        # setpts=PTS/N 使视频播放速度变为 N 倍
        # fps=N 设置输出帧率为 N fps
        video_filter = f"setpts=PTS/{speed},fps={new_fps:.4f}"
        cmd.extend(["-vf", video_filter])

        # 音频处理
        if self.keep_audio and item.has_audio:
            # atempo 范围是 0.5~2.0，超过需要链式处理
            audio_filter = self._build_atempo_filter(speed)
            cmd.extend(["-af", audio_filter])
        else:
            cmd.extend(["-an"])  # 去除音频

        # 输出编码
        cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "23"])
        if self.keep_audio and item.has_audio:
            cmd.extend(["-c:a", "aac", "-b:a", "128k"])

        cmd.append(out_path)

        result = subprocess.run(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            stderr_text = result.stderr.decode("utf-8", errors="replace")[-200:]
            raise RuntimeError(f"FFmpeg 错误: {stderr_text}")

    @staticmethod
    def _build_atempo_filter(speed: float) -> str:
        """构建 atempo 滤镜链。

        atempo 参数范围是 0.5~100.0（FFmpeg 4.2+），
        但为了兼容旧版本，对 >2.0 的情况使用链式处理。
        """
        if speed < 0.5:
            # 慢速：使用 atempo 下限 0.5 多次叠加
            filters = []
            remaining = speed
            while remaining < 0.5:
                filters.append("atempo=0.5")
                remaining /= 0.5
            filters.append(f"atempo={remaining:.4f}")
            return ",".join(filters)
        elif speed > 2.0:
            # 快速：链式处理，每段最多 2.0x
            filters = []
            remaining = speed
            while remaining > 2.0:
                filters.append("atempo=2.0")
                remaining /= 2.0
            filters.append(f"atempo={remaining:.4f}")
            return ",".join(filters)
        else:
            return f"atempo={speed:.4f}"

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
    app = VideoSpeedApp()
    ft.app(target=app.build)
