# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import threading
import subprocess
import tempfile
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
    duration_str: str
    resolution: str


class VideoMergeApp:
    """视频合并工具

    - 支持将多个视频文件按顺序拼接为一个
    - 支持拖拽排序（上移/下移按钮）
    - 支持复制流模式（不重新编码，极速合并）
    - 输出格式可选 MP4/MKV/AVI
    - 依赖系统 FFmpeg
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.items: list[FileItem] = []
        self.running = False

        # 输出设置
        self.output_format: str = "mp4"
        self.output_dir: str | None = None
        self.output_filename: str = "merged_video"
        self.use_stream_copy: bool = True

        # 统计
        self.success_count = 0
        self.failed_count = 0

    def build(self, page: ft.Page):
        self.page = page
        page.title = "视频合并"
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
                ft.Icon(ft.Icons.MERGE_TYPE, size=32, color=ft.Colors.GREEN),
                ft.Text("视频合并", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text(
                    "多段视频拼接 · 支持排序 · 极速合并模式",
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

        # --- 文件列表（带排序按钮）---
        self.items_column = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO, expand=True)
        self.empty_hint = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.MOVIE, size=56, color=ft.Colors.GREY_300),
                    ft.Text("还没有视频文件", size=14, color=ft.Colors.GREY_500,
                            font_family=self.font_family),
                    ft.Text("添加多个视频文件，按顺序排列后合并", size=12,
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
        list_card = self._make_card_expand("待合并文件（按顺序排列，可用 ↑↓ 调整顺序）", list_container)

        # --- 合并设置 ---
        self.format_dropdown = ft.Dropdown(
            label="输出格式",
            value=self.output_format,
            width=200,
            text_size=13,
            options=[
                ft.dropdown.Option("mp4", "MP4  (H.264 + AAC)"),
                ft.dropdown.Option("mkv", "MKV  (H.264 + AAC)"),
                ft.dropdown.Option("avi", "AVI  (H.264 + MP3)"),
            ],
            on_change=self.on_format_change,
        )
        self.stream_copy_switch = ft.Switch(
            label="极速模式（不重新编码，要求所有视频格式/分辨率/帧率一致）",
            value=self.use_stream_copy,
            on_change=self.on_stream_copy_change,
        )
        self.filename_field = ft.TextField(
            label="输出文件名（不含扩展名）",
            value=self.output_filename,
            width=280,
            text_size=13,
            on_change=self.on_filename_change,
        )

        settings_card = self._make_card(
            "合并设置",
            ft.Column([
                ft.Row([self.format_dropdown, self.filename_field], spacing=10,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.stream_copy_switch,
            ], spacing=10),
        )

        # --- 输出设置 ---
        self.output_dir_text = ft.Text(
            "未选择（默认与第一个文件同目录）",
            size=13, color=ft.Colors.BLUE_GREY_500, font_family=self.font_family,
            expand=True, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        output_dir_row = ft.Row(
            [
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.GREEN_400),
                self.output_dir_text,
                ft.OutlinedButton("选择输出目录", icon=ft.Icons.FOLDER_OPEN,
                                  on_click=lambda e: self.output_dir_picker.get_directory_path(
                                      dialog_title="选择输出目录")),
                ft.TextButton("清除", icon=ft.Icons.CLEAR, on_click=self.clear_output_dir),
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        )
        output_card = self._make_card("输出设置", output_dir_row)

        # --- 操作区 ---
        self.merge_button = ft.ElevatedButton(
            "开始合并",
            icon=ft.Icons.MERGE_TYPE,
            on_click=self.start_merge,
            height=44,
            disabled=True,
            style=ft.ButtonStyle(bgcolor=ft.Colors.GREEN, color=ft.Colors.WHITE),
        )
        self.progress = ft.ProgressBar(
            visible=False, width=280,
            color=ft.Colors.GREEN, bgcolor=ft.Colors.GREY_200,
            bar_height=8, border_radius=4,
        )
        self.progress_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_700,
                                     font_family=self.font_family)

        action_row = ft.Row(
            [self.progress, self.progress_text, ft.Container(expand=True), self.merge_button],
            spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        # --- 状态栏 ---
        self.status_text = ft.Text(
            "就绪 - 请添加视频文件（至少 2 个）",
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
            settings_card,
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
            color=ft.Colors.GREEN_800, font_family=self.font_family,
        )
        return ft.Container(
            content=self.stat_text,
            padding=ft.padding.symmetric(horizontal=12, vertical=6),
            bgcolor=ft.Colors.GREEN_50,
            border_radius=6,
            border=ft.border.all(1, ft.Colors.GREEN_200),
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
            self.ffmpeg_status.value = "⚠️ 未检测到 FFmpeg，无法合并。请安装：winget install Gyan.FFmpeg"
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
            dialog_title="选择视频文件（可多选，按添加顺序排列）",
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

                loaded.append(FileItem(
                    path=p, name=os.path.basename(p),
                    size_bytes=os.path.getsize(p),
                    duration_str=duration_str, resolution=resolution,
                ))
                existing.add(p)
            except Exception as err:
                failed.append(f"{os.path.basename(p)}: {err}")

        self.items.extend(loaded)
        self.running = False
        self._refresh_list()
        self._update_stat()
        self._update_merge_button()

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
        self._update_merge_button()
        self.show_status("已清空列表")

    def remove_item(self, index: int):
        if 0 <= index < len(self.items):
            removed = self.items.pop(index)
            self._refresh_list()
            self._update_stat()
            self._update_merge_button()
            self.show_status(f"已移除: {removed.name}")

    def move_item(self, index: int, direction: int):
        """移动列表项位置。direction: -1=上移, 1=下移"""
        new_index = index + direction
        if 0 <= index < len(self.items) and 0 <= new_index < len(self.items):
            self.items[index], self.items[new_index] = self.items[new_index], self.items[index]
            self._refresh_list()
            self.show_status(f"已调整顺序: {self.items[index].name}")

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
                        bgcolor=ft.Colors.GREEN, border_radius=10,
                        width=24, height=24, alignment=ft.alignment.center,
                    ),
                    ft.Container(
                        content=ft.Text(ext, size=10, weight=ft.FontWeight.BOLD,
                                        color=ft.Colors.GREEN_800, font_family=self.font_family),
                        bgcolor=ft.Colors.GREEN_100, border_radius=4,
                        padding=ft.padding.symmetric(horizontal=6, vertical=2),
                    ),
                    ft.Text(item.name, size=13, expand=True, no_wrap=True,
                            overflow=ft.TextOverflow.ELLIPSIS,
                            color=ft.Colors.BLUE_GREY_900, font_family=self.font_family),
                    ft.Text(item.duration_str, size=12, width=75,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.Text(item.resolution, size=12, width=90,
                            color=ft.Colors.BLUE_GREY_600, font_family="Consolas"),
                    ft.Text(size_str, size=12, width=80,
                            color=ft.Colors.BLUE_GREY_700, font_family="Consolas"),
                    ft.IconButton(
                        icon=ft.Icons.ARROW_UPWARD, icon_size=18,
                        icon_color=ft.Colors.BLUE_400, tooltip="上移",
                        on_click=lambda e, i=index: self.move_item(i, -1),
                        disabled=(index == 0),
                    ),
                    ft.IconButton(
                        icon=ft.Icons.ARROW_DOWNWARD, icon_size=18,
                        icon_color=ft.Colors.BLUE_400, tooltip="下移",
                        on_click=lambda e, i=index: self.move_item(i, 1),
                        disabled=(index == len(self.items) - 1),
                    ),
                    ft.IconButton(icon=ft.Icons.DELETE_OUTLINE, icon_size=18,
                                  icon_color=ft.Colors.RED_400, tooltip="移除",
                                  on_click=lambda e, i=index: self.remove_item(i)),
                ],
                spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.padding.symmetric(horizontal=10, vertical=6),
            border_radius=6, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREEN_100), ink=True,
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

    def _update_merge_button(self):
        self.merge_button.disabled = (len(self.items) < 2) or self.running
        self.page.update()

    # ==================== 参数事件 ====================

    def on_format_change(self, e):
        self.output_format = e.control.value

    def on_stream_copy_change(self, e):
        self.use_stream_copy = e.control.value

    def clear_output_dir(self, e):
        self.output_dir = None
        self.output_dir_text.value = "未选择（默认与第一个文件同目录）"
        self.output_dir_text.color = ft.Colors.BLUE_GREY_500
        self.page.update()

    def on_filename_change(self, e):
        self.output_filename = e.control.value or "merged_video"

    # ==================== 合并执行 ====================

    def _compute_output_path(self) -> str:
        filename = f"{self.output_filename}.{self.output_format}"
        if self.output_dir:
            return os.path.join(self.output_dir, filename)
        # 默认与第一个文件同目录
        if self.items:
            return os.path.join(os.path.dirname(self.items[0].path), filename)
        return filename

    def start_merge(self, e):
        if len(self.items) < 2:
            self.show_status("请至少添加 2 个视频文件", success=False)
            return
        if not self._is_ffmpeg_available():
            self.show_status("FFmpeg 未安装。请安装：winget install Gyan.FFmpeg", success=False)
            return

        out_path = self._compute_output_path()
        if self.output_dir:
            try:
                os.makedirs(self.output_dir, exist_ok=True)
            except Exception as err:
                self.show_status(f"无法创建输出目录: {err}", success=False)
                return

        self.running = True
        self.merge_button.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.progress_text.value = "正在合并..."
        self.show_status("开始合并...")

        threading.Thread(target=self._merge_worker, args=(out_path,), daemon=True).start()

    def _merge_worker(self, out_path: str):
        try:
            self._merge_videos(out_path)
            self.progress.value = 1
            self.progress_text.value = "合并完成 ✓"
            self.show_status("视频合并完成")

            # 计算输出文件大小
            out_size = os.path.getsize(out_path) if os.path.exists(out_path) else 0
            total_input = sum(it.size_bytes for it in self.items)
            ratio = (out_size / total_input * 100) if total_input > 0 else 0

            self._show_result_dialog(
                "视频合并完成",
                f"合并文件数: {len(self.items)}\n"
                f"输出文件: {os.path.basename(out_path)}\n"
                f"输出大小: {self._format_size(out_size)}\n"
                f"压缩比: {ratio:.1f}%\n"
                f"模式: {'极速（不重编码）' if self.use_stream_copy else '重新编码'}\n"
                f"输出路径: {out_path}"
            )
        except Exception as err:
            self.progress_text.value = f"合并失败: {err}"
            self.show_status(f"合并失败: {err}", success=False)
        finally:
            self.running = False
            self._update_merge_button()
            self.page.update()

    def _merge_videos(self, out_path: str):
        """使用 FFmpeg concat demuxer 合并视频。"""
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)

        if self.use_stream_copy:
            # 使用 concat demuxer + stream copy（极速模式）
            # 创建临时文件列表
            list_file = os.path.join(tempfile.gettempdir(), "video_merge_list.txt")
            with open(list_file, "w", encoding="utf-8") as f:
                for item in self.items:
                    # 路径中的单引号需要转义
                    escaped_path = item.path.replace("'", "'\\''")
                    f.write(f"file '{escaped_path}'\n")

            cmd = [
                "ffmpeg", "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", list_file,
                "-c", "copy",
                out_path,
            ]

            try:
                result = subprocess.run(
                    cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode != 0:
                    stderr_text = result.stderr.decode("utf-8", errors="replace")[-300:]
                    raise RuntimeError(f"FFmpeg 错误: {stderr_text}")
            finally:
                # 清理临时文件
                if os.path.exists(list_file):
                    os.remove(list_file)
        else:
            # 重新编码模式（兼容不同格式/分辨率）
            # 构建 filter_complex
            n = len(self.items)
            inputs = []
            filter_parts = []

            for i, item in enumerate(self.items):
                inputs.extend(["-i", item.path])
                filter_parts.append(f"[{i}:v:0][{i}:a:0]")

            filter_complex = "".join(filter_parts) + f"concat=n={n}:v=1:a=1[outv][outa]"

            cmd = ["ffmpeg", "-y"] + inputs + [
                "-filter_complex", filter_complex,
                "-map", "[outv]", "-map", "[outa]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k",
                out_path,
            ]

            result = subprocess.run(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode != 0:
                stderr_text = result.stderr.decode("utf-8", errors="replace")[-300:]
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
    app = VideoMergeApp()
    ft.app(target=app.build)
