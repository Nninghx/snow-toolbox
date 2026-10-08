# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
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

# 压缩预设
@dataclass
class CompressPreset:
    key: str
    label: str
    crf: int
    resolution: str | None   # WxH 或 None 表示保持原始
    fps: int | None
    description: str


PRESETS: list[CompressPreset] = [
    CompressPreset("light",   "轻度压缩",   23, None,  None,  "画质几乎无损，体积减小约 20-30%"),
    CompressPreset("medium",  "中度压缩",   28, None,  None,  "画质良好，体积减小约 40-50%"),
    CompressPreset("heavy",   "重度压缩",   33, "1280:720",  None,  "画质一般，体积减小约 60-70%"),
    CompressPreset("extreme", "极限压缩",   38, "854:480",   None,  "画质较低，体积减小约 75-85%"),
    CompressPreset("custom",  "自定义参数",  28, None,  None,  "使用下方自定义参数"),
]

PRESET_BY_KEY = {p.key: p for p in PRESETS}

# 自定义分辨率
CUSTOM_RESOLUTION_OPTIONS = ["保持原始分辨率", "3840×2160 (4K)", "1920×1080 (1080p)", "1280×720 (720p)", "854×480 (480p)", "640×360 (360p)"]
CUSTOM_RESOLUTION_VALUES = [None, "3840:2160", "1920:1080", "1280:720", "854:480", "640:360"]

# 自定义帧率
CUSTOM_FPS_OPTIONS = ["保持原始帧率", "60 fps", "30 fps", "25 fps", "24 fps", "15 fps"]
CUSTOM_FPS_VALUES = [None, 60, 30, 25, 24, 15]

# 编码器
CODEC_OPTIONS = ["H.264 (libx264)", "H.265/HEVC (libx265)", "VP9 (libvpx-vp9)"]
CODEC_VALUES = ["libx264", "libx265", "libvpx-vp9"]


@dataclass
class FileItem:
    path: str
    name: str
    size_bytes: int
    duration: str
    resolution: str
    codec: str


class VideoCompressApp:
    """视频压缩工具

    - 支持多种压缩预设（轻度/中度/重度/极限）
    - 自定义 CRF、分辨率、帧率、编码器
    - 批量压缩，显示压缩前后体积对比
    - 依赖系统 FFmpeg
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.items: list[FileItem] = []
        self.running = False

        # 压缩参数
        self.current_preset: CompressPreset = PRESET_BY_KEY["medium"]
        self.custom_crf: int = 28
        self.custom_resolution: str | None = None
        self.custom_fps: int | None = None
        self.custom_codec: str = "libx264"
        self.output_dir: str | None = None
        self.filename_suffix: str = "_compressed"

        # 统计
        self.success_count = 0
        self.failed_count = 0
        self.total_saved_bytes = 0

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频压缩"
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
                ft.Icon(ft.Icons.COMPRESS, size=32, color=ft.Colors.ORANGE),
                ft.Text("视频压缩", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text(
                    "一键压缩 · 多种预设 · 自定义参数 · 批量处理",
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
        list_card = self._make_card_expand("待压缩文件", list_container)

        # --- 压缩预设 ---
        self.preset_dropdown = ft.Dropdown(
            label="压缩预设",
            value=self.current_preset.key,
            width=260,
            text_size=13,
            options=[ft.dropdown.Option(p.key, f"{p.label}  —  {p.description}") for p in PRESETS],
            on_change=self.on_preset_change,
        )
        self.preset_info = ft.Text(
            self.current_preset.description,
            size=12, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family, italic=True,
        )
        preset_card = self._make_card("压缩预设", ft.Column([self.preset_dropdown, self.preset_info], spacing=6))

        # --- 自定义参数（仅自定义模式可用）---
        self.crf_slider = ft.Slider(
            min=18, max=51, value=self.custom_crf, divisions=33,
            label="CRF: {value}",
            on_change=self.on_crf_change,
        )
        self.crf_label = ft.Text(
            f"CRF: {self.custom_crf}（越小画质越好，体积越大）",
            size=12, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family,
        )
        self.resolution_dropdown = ft.Dropdown(
            label="分辨率", value=CUSTOM_RESOLUTION_OPTIONS[0], width=220, text_size=13,
            options=[ft.dropdown.Option(s, s) for s in CUSTOM_RESOLUTION_OPTIONS],
            on_change=self.on_resolution_change,
        )
        self.fps_dropdown = ft.Dropdown(
            label="帧率", value=CUSTOM_FPS_OPTIONS[0], width=160, text_size=13,
            options=[ft.dropdown.Option(s, s) for s in CUSTOM_FPS_OPTIONS],
            on_change=self.on_fps_change,
        )
        self.codec_dropdown = ft.Dropdown(
            label="编码器", value=CODEC_OPTIONS[0], width=220, text_size=13,
            options=[ft.dropdown.Option(c, c) for c in CODEC_OPTIONS],
            on_change=self.on_codec_change,
        )

        custom_row = ft.Row(
            [self.resolution_dropdown, self.fps_dropdown, self.codec_dropdown],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True,
        )
        self.custom_params_card = self._make_card(
            "自定义参数",
            ft.Column([self.crf_label, self.crf_slider, custom_row], spacing=8),
        )

        # --- 输出设置 ---
        self.output_dir_text = ft.Text(
            "未选择（默认与源文件同目录）",
            size=13, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family,
            expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        output_dir_row = ft.Row(
            [
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.ORANGE_400),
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
        output_row = ft.Row(
            [output_dir_row, ft.Row([self.suffix_field], spacing=10)],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True,
        )
        output_card = self._make_card("输出设置", ft.Column([output_row], spacing=10))

        # --- 操作区 ---
        self.compress_button = ft.ElevatedButton(
            "开始压缩",
            icon=ft.Icons.COMPRESS,
            on_click=self.start_compress,
            height=44,
            disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.ORANGE, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(
            visible=False, width=280,
            color=ft.Colors.ORANGE, bgcolor=ft.Colors.GREY_200,
            bar_height=8, border_radius=4,
        )
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700,
                                     font_family=self.font_family)

        action_row = ft.Row(
            [self.progress, self.progress_text, ft.Container(expand=True), self.compress_button],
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
            preset_card,
            self.custom_params_card,
            output_card,
            action_row,
            status_bar,
        )
        self._update_custom_params_visibility()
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
            color=ft.Colors.ORANGE_800, font_family=self.font_family,
        )
        return ft.Container(
            content=self.stat_text,
            padding=ft.padding.symmetric(horizontal=12, vertical=6),
            bgcolor=ft.Colors.ORANGE_50,
            border_radius=6,
            border=ft.border.all(1, ft.Colors.ORANGE_200),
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
            self.ffmpeg_status.value = "⚠️ 未检测到 FFmpeg，无法压缩。请安装：winget install Gyan.FFmpeg"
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
        import json
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {}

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
                for s in info.get("streams", []):
                    if s.get("codec_type") == "video":
                        video_stream = s
                        break

                duration_sec = float(info.get("format", {}).get("duration", 0))
                mins, secs = divmod(int(duration_sec), 60)
                hours, mins = divmod(mins, 60)
                duration_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

                width = video_stream.get("width", 0) if video_stream else 0
                height = video_stream.get("height", 0) if video_stream else 0
                resolution = f"{width}×{height}" if width and height else "未知"
                codec = video_stream.get("codec_name", "未知") if video_stream else "未知"

                loaded.append(FileItem(
                    path=p, name=os.path.basename(p),
                    size_bytes=os.path.getsize(p),
                    duration=duration_str, resolution=resolution, codec=codec,
                ))
                existing.add(p)
            except Exception as err:
                failed.append(f"{os.path.basename(p)}: {err}")

        self.items.extend(loaded)
        self.running = False
        self._refresh_list()
        self._update_stat()
        self._update_compress_button()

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
        self._update_compress_button()
        self.show_status("已清空列表")

    def remove_item(self, index: int):
        if 0 <= index < len(self.items):
            removed = self.items.pop(index)
            self._refresh_list()
            self._update_stat()
            self._update_compress_button()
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

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Text(str(index + 1), size=11, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.WHITE, font_family=self.font_family),
                        bgcolor=ft.Colors.ORANGE, border_radius=10,
                        width=24, height=24, alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text(ext, size=10, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.ORANGE_800, font_family=self.font_family),
                        bgcolor=ft.Colors.ORANGE_100, border_radius=4,
                        padding=ft.padding.symmetric(horizontal=6, vertical=2),
                    ),
                    ft.Text(item.name, size=13, expand=True, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            color=ft.Colors.BLUE_GREY_900, font_family=self.font_family),
                    ft.Text(item.duration, size=12, width=75,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.Text(item.resolution, size=12, width=90,
                            color=ft.Colors.BLUE_GREY_600, font_family="Consolas"),
                    ft.Text(size_str, size=12, width=80,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=18,
                                  icon_color=ft.Colors.RED_400, tooltip="移除",
                                  on_click=lambda e, i=index: self.remove_item(i)),
                ],
                spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.padding.symmetric(horizontal=10, vertical=6),
            border_radius=6, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.ORANGE_100), ink=True,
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

    def _update_compress_button(self):
        self.compress_button.disabled = (len(self.items) == 0) or self.running
        self.page.update()

    # ==================== 参数事件 ====================

    def on_preset_change(self, e):
        key = e.control.value
        preset = PRESET_BY_KEY.get(key)
        if preset:
            self.current_preset = preset
            self.preset_info.value = preset.description
            self._update_custom_params_visibility()
            self.page.update()

    def on_crf_change(self, e):
        self.custom_crf = int(e.control.value)
        self.crf_label.value = f"CRF: {self.custom_crf}（越小画质越好，体积越大）"
        self.page.update()

    def on_resolution_change(self, e):
        idx = CUSTOM_RESOLUTION_OPTIONS.index(e.control.value) if e.control.value in CUSTOM_RESOLUTION_OPTIONS else 0
        self.custom_resolution = CUSTOM_RESOLUTION_VALUES[idx]

    def on_fps_change(self, e):
        idx = CUSTOM_FPS_OPTIONS.index(e.control.value) if e.control.value in CUSTOM_FPS_OPTIONS else 0
        self.custom_fps = CUSTOM_FPS_VALUES[idx]

    def on_codec_change(self, e):
        idx = CODEC_OPTIONS.index(e.control.value) if e.control.value in CODEC_OPTIONS else 0
        self.custom_codec = CODEC_VALUES[idx]

    def clear_output_dir(self, e):
        self.output_dir = None
        self.output_dir_text.value = "未选择（默认与源文件同目录）"
        self.output_dir_text.color = ft.Colors.BLUE_GREY_500
        self.page.update()

    def on_suffix_change(self, e):
        self.filename_suffix = e.control.value or ""

    def _update_custom_params_visibility(self):
        is_custom = self.current_preset.key == "custom"
        self.custom_params_card.visible = is_custom
        self.page.update()

    # ==================== 压缩执行 ====================

    def _get_compress_params(self) -> tuple[int, str | None, int | None, str]:
        """返回 (crf, resolution, fps, codec)。"""
        if self.current_preset.key == "custom":
            return self.custom_crf, self.custom_resolution, self.custom_fps, self.custom_codec
        return self.current_preset.crf, self.current_preset.resolution, self.current_preset.fps, "libx264"

    def _compute_output_path(self, item: FileItem) -> str:
        src_stem = Path(item.path).stem
        new_name = f"{src_stem}{self.filename_suffix}.mp4"
        if self.output_dir:
            return os.path.join(self.output_dir, new_name)
        return os.path.join(os.path.dirname(item.path), new_name)

    def start_compress(self, e):
        if not self.items:
            self.show_status("请先添加视频文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装。请安装：winget install Gyan.FFmpeg", success=False)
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
        self.total_saved_bytes = 0
        self.compress_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = f"0 / {len(self.items)}"
        self.show_status("开始压缩...")

        snapshot = list(self.items)
        threading.Thread(target=self._compress_worker, args=(snapshot,), daemon=True).start()

    def _compress_worker(self, items: list[FileItem]):
        crf, resolution, fps, codec = self._get_compress_params()
        total = len(items)

        for idx, item in enumerate(items):
            try:
                out_path = self._compute_output_path(item)
                original_size = item.size_bytes
                self._compress_single(item, out_path, crf, resolution, fps, codec)
                new_size = os.path.getsize(out_path) if os.path.exists(out_path) else original_size
                saved = original_size - new_size
                if saved > 0:
                    self.total_saved_bytes += saved
                self.success_count += 1
                self.progress.value = (idx + 1) / total
                ratio = (1 - new_size / original_size) * 100 if original_size > 0 else 0
                self.progress_text.value = (
                    f"{idx + 1} / {total}  ✓ {item.name}  "
                    f"({self._format_size(original_size)} → {self._format_size(new_size)}, -{ratio:.0f}%)"
                )
            except Exception as err:
                self.failed_count += 1
                self.progress_text.value = f"{idx + 1} / {total}  ✗ {item.name}: {err}"
            self.page.update()

        self.running = False
        self.progress.value = 1
        self.page.update()

        msg = f"压缩完成：成功 {self.success_count} 个，失败 {self.failed_count} 个"
        self.show_status(msg, success=(self.failed_count == 0))
        self._show_result_dialog(
            "视频压缩完成",
            f"总文件数: {total}\n"
            f"成功: {self.success_count}\n"
            f"失败: {self.failed_count}\n"
            f"压缩预设: {self.current_preset.label}\n"
            f"共节省: {self._format_size(self.total_saved_bytes)}\n"
            f"输出目录: {self.output_dir or '（与源文件同目录）'}"
        )
        self._update_compress_button()

    def _compress_single(self, item: FileItem, out_path: str, crf: int,
                         resolution: str | None, fps: int | None, codec: str):
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        cmd = ["ffmpeg", "-y", "-i", item.path, "-c:v", codec, "-crf", str(crf),
               "-preset", "medium", "-c:a", "aac", "-b:a", "128k"]

        if resolution:
            cmd.extend(["-s", resolution.replace(":", "x")])
        if fps:
            cmd.extend(["-r", str(fps)])

        # VP9 需要特殊参数
        if codec == "libvpx-vp9":
            cmd.extend(["-b:v", "0"])

        cmd.append(out_path)

        result = subprocess.run(
            cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            stderr_text = result.stderr.decode("utf-8", errors="replace")[-200:]
            raise RuntimeError(f"FFmpeg 错误: {stderr_text}")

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
    app = VideoCompressApp()
    ft.app(target=app.build)
