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


@dataclass
class FileItem:
    path: str
    name: str
    size_bytes: int
    duration_sec: float
    duration_str: str
    resolution: str


def _seconds_to_hms(seconds: float) -> str:
    """将秒数转换为 HH:MM:SS.ss 格式。"""
    if seconds < 0:
        seconds = 0
    hours = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{mins:02d}:{secs:05.2f}"


def _hms_to_seconds(hms: str) -> float:
    """将 HH:MM:SS 或 MM:SS 或 SS 格式转换为秒数。"""
    parts = hms.strip().split(":")
    try:
        if len(parts) == 3:
            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
        elif len(parts) == 2:
            return float(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 1:
            return float(parts[0])
    except ValueError:
        pass
    return 0.0


class VideoClipApp:
    """视频剪辑工具

    - 支持按时间段裁剪视频（精确到 0.01 秒）
    - 支持批量裁剪（对多个文件应用相同的时间段）
    - 显示视频时长信息，方便设置裁剪范围
    - 支持复制流模式（不重新编码，极速裁剪）
    - 依赖系统 FFmpeg
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.items: list[FileItem] = []
        self.running = False

        # 裁剪参数
        self.start_time: str = "00:00:00.00"
        self.end_time: str = ""  # 空表示到结尾
        self.use_stream_copy: bool = True  # 默认使用复制流模式
        self.output_dir: str | None = None
        self.filename_suffix: str = "_clipped"

        # 统计
        self.success_count = 0
        self.failed_count = 0

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频剪辑"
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
                ft.Icon(ft.Icons.CONTENT_CUT, size=32, color=ft.Colors.BLUE),
                ft.Text("视频剪辑", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text(
                    "按时间段裁剪 · 精确到 0.01 秒 · 支持批量",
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
        list_card = self._make_card_expand("待剪辑文件", list_container)

        # --- 裁剪参数设置 ---
        self.start_time_field = ft.TextField(
            label="开始时间",
            value=self.start_time,
            width=160,
            text_size=13,
            hint_text="HH:MM:SS.ss",
            on_change=self.on_start_time_change,
        )
        self.end_time_field = ft.TextField(
            label="结束时间",
            value=self.end_time,
            width=160,
            text_size=13,
            hint_text="留空表示到结尾",
            on_change=self.on_end_time_change,
        )
        self.duration_preview = ft.Text(
            "裁剪时长: --",
            size=13, color=ft.Colors.BLUE_GREY_700, font_family=self.font_family,
        )

        time_row = ft.Row(
            [
                ft.Column([
                    ft.Text("时间格式: HH:MM:SS.ss 或 MM:SS 或 秒数", size=11,
                            color=ft.Colors.BLUE_GREY_500, font_family=self.font_family),
                    ft.Row([self.start_time_field, ft.Text("→", size=18), self.end_time_field],
                           spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    self.duration_preview,
                ], spacing=6),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        self.stream_copy_switch = ft.Switch(
            label="极速模式（不重新编码，精确到关键帧）",
            value=self.use_stream_copy,
            on_change=self.on_stream_copy_change,
        )

        clip_card = self._make_card(
            "裁剪参数（对所有文件统一应用）",
            ft.Column([time_row, self.stream_copy_switch], spacing=12),
        )

        # --- 输出设置 ---
        self.output_dir_text = ft.Text(
            "未选择（默认与源文件同目录）",
            size=13, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family,
            expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        output_dir_row = ft.Row(
            [
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_400),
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
            ft.Column([output_dir_row, ft.Row([self.suffix_field], spacing=10)], spacing=10),
        )

        # --- 操作区 ---
        self.clip_button = ft.ElevatedButton(
            "开始剪辑",
            icon=ft.Icons.CONTENT_CUT,
            on_click=self.start_clip,
            height=44,
            disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.BLUE, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(
            visible=False, width=280,
            color=ft.Colors.BLUE, bgcolor=ft.Colors.GREY_200,
            bar_height=8, border_radius=4,
        )
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700,
                                     font_family=self.font_family)

        action_row = ft.Row(
            [self.progress, self.progress_text, ft.Container(expand=True), self.clip_button],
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
            clip_card,
            output_card,
            action_row,
            status_bar,
        )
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
            color=ft.Colors.BLUE_800, font_family=self.font_family,
        )
        return ft.Container(
            content=self.stat_text,
            padding=ft.padding.symmetric(horizontal=12, vertical=6),
            bgcolor=ft.Colors.BLUE_50,
            border_radius=6,
            border=ft.border.all(1, ft.Colors.BLUE_200),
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
            self.ffmpeg_status.value = "⚠️ 未检测到 FFmpeg，无法剪辑。请安装：winget install Gyan.FFmpeg"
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
                duration_str = _seconds_to_hms(duration_sec)

                width = video_stream.get("width", 0) if video_stream else 0
                height = video_stream.get("height", 0) if video_stream else 0
                resolution = f"{width}×{height}" if width and height else "未知"

                loaded.append(FileItem(
                    path=p, name=os.path.basename(p),
                    size_bytes=os.path.getsize(p),
                    duration_sec=duration_sec, duration_str=duration_str,
                    resolution=resolution,
                ))
                existing.add(p)
            except Exception as err:
                failed.append(f"{os.path.basename(p)}: {err}")

        self.items.extend(loaded)
        self.running = False
        self._refresh_list()
        self._update_stat()
        self._update_clip_button()
        self._update_duration_preview()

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
        self._update_clip_button()
        self.show_status("已清空列表")

    def remove_item(self, index: int):
        if 0 <= index < len(self.items):
            removed = self.items.pop(index)
            self._refresh_list()
            self._update_stat()
            self._update_clip_button()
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
                        bgcolor=ft.Colors.BLUE, border_radius=10,
                        width=24, height=24, alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text(ext, size=10, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.BLUE_800, font_family=self.font_family),
                        bgcolor=ft.Colors.BLUE_100, border_radius=4,
                        padding=ft.padding.symmetric(horizontal=6, vertical=2),
                    ),
                    ft.Text(item.name, size=13, expand=True, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            color=ft.Colors.BLUE_GREY_900, font_family=self.font_family),
                    ft.Text(item.duration_str, size=12, width=90,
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
            border=ft.border.all(1, ft.Colors.BLUE_100), ink=True,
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

    def _update_clip_button(self):
        self.clip_button.disabled = (len(self.items) == 0) or self.running
        self.page.update()

    # ==================== 参数事件 ====================

    def on_start_time_change(self, e):
        self.start_time = e.control.value or "00:00:00.00"
        self._update_duration_preview()

    def on_end_time_change(self, e):
        self.end_time = e.control.value or ""
        self._update_duration_preview()

    def on_stream_copy_change(self, e):
        self.use_stream_copy = e.control.value

    def clear_output_dir(self, e):
        self.output_dir = None
        self.output_dir_text.value = "未选择（默认与源文件同目录）"
        self.output_dir_text.color = ft.Colors.BLUE_GREY_500
        self.page.update()

    def on_suffix_change(self, e):
        self.filename_suffix = e.control.value or ""

    def _update_duration_preview(self):
        start_sec = _hms_to_seconds(self.start_time)
        if self.end_time:
            end_sec = _hms_to_seconds(self.end_time)
            if end_sec > start_sec:
                clip_duration = end_sec - start_sec
                self.duration_preview.value = f"裁剪时长: {_seconds_to_hms(clip_duration)}"
            else:
                self.duration_preview.value = "裁剪时长: 无效（结束时间需大于开始时间）"
                self.duration_preview.color = ft.Colors.RED_700
        else:
            # 计算从开始时间到第一个文件结尾的时长
            if self.items:
                clip_duration = self.items[0].duration_sec - start_sec
                if clip_duration > 0:
                    self.duration_preview.value = f"裁剪时长: 约 {_seconds_to_hms(clip_duration)}（到文件结尾）"
                else:
                    self.duration_preview.value = "裁剪时长: 无效（开始时间超出视频长度）"
                    self.duration_preview.color = ft.Colors.RED_700
            else:
                self.duration_preview.value = "裁剪时长: 到文件结尾"
        self.duration_preview.color = ft.Colors.BLUE_GREY_700
        self.page.update()

    # ==================== 剪辑执行 ====================

    def _compute_output_path(self, item: FileItem) -> str:
        src_stem = Path(item.path).stem
        ext = Path(item.path).suffix.lstrip('.')
        new_name = f"{src_stem}{self.filename_suffix}.{ext}"
        if self.output_dir:
            return os.path.join(self.output_dir, new_name)
        return os.path.join(os.path.dirname(item.path), new_name)

    def start_clip(self, e):
        if not self.items:
            self.show_status("请先添加视频文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装。请安装：winget install Gyan.FFmpeg", success=False)
            return

        # 验证时间格式
        start_sec = _hms_to_seconds(self.start_time)
        end_sec = _hms_to_seconds(self.end_time) if self.end_time else None
        if end_sec is not None and end_sec <= start_sec:
            self.show_status("结束时间必须大于开始时间", success=False)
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
        self.clip_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = f"0 / {len(self.items)}"
        self.show_status("开始剪辑...")

        snapshot = list(self.items)
        threading.Thread(target=self._clip_worker, args=(snapshot, start_sec, end_sec), daemon=True).start()

    def _clip_worker(self, items: list[FileItem], start_sec: float, end_sec: float | None):
        total = len(items)

        for idx, item in enumerate(items):
            try:
                out_path = self._compute_output_path(item)
                self._clip_single(item, out_path, start_sec, end_sec)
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

        msg = f"剪辑完成：成功 {self.success_count} 个，失败 {self.failed_count} 个"
        self.show_status(msg, success=(self.failed_count == 0))
        self._show_result_dialog(
            "视频剪辑完成",
            f"总文件数: {total}\n"
            f"成功: {self.success_count}\n"
            f"失败: {self.failed_count}\n"
            f"开始时间: {_seconds_to_hms(start_sec)}\n"
            f"结束时间: {_seconds_to_hms(end_sec) if end_sec else '到结尾'}\n"
            f"模式: {'极速（不重编码）' if self.use_stream_copy else '精确（重新编码）'}\n"
            f"输出目录: {self.output_dir or '（与源文件同目录）'}"
        )
        self._update_clip_button()

    def _clip_single(self, item: FileItem, out_path: str, start_sec: float, end_sec: float | None):
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        cmd = ["ffmpeg", "-y"]

        # 使用 -ss 在 -i 之前可以加速（seek）
        if start_sec > 0:
            cmd.extend(["-ss", _seconds_to_hms(start_sec)])

        cmd.extend(["-i", item.path])

        # 设置结束时间（使用 -t 指定时长）
        if end_sec is not None:
            duration = end_sec - start_sec
            cmd.extend(["-t", _seconds_to_hms(duration)])

        if self.use_stream_copy:
            cmd.extend(["-c", "copy"])
        else:
            # 重新编码模式
            cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "23",
                        "-c:a", "aac", "-b:a", "128k"])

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
    app = VideoClipApp()
    ft.app(target=app.build)
