# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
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


class AudioInfoApp:
    """音频信息查看工具

    - 显示音频文件的详细元数据
    - 包括：时长、声道、采样率、采样宽度、比特率、文件大小
    - 使用 pydub 读取属性并格式化展示
    """

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY
        self.audio_path: str | None = None

    def build(self, page: ft.Page):
        self.page = page
        page.title = "音频信息查看"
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
                ft.Icon(ft.Icons.INFO_OUTLINE, size=32, color=ft.Colors.INDIGO),
                ft.Text("音频信息查看", size=28, weight=ft.FontWeight.BOLD, font_family=self.font_family),
                ft.Container(width=8),
                ft.Text("查看音频文件的详细元数据", size=13,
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

        # --- 信息显示区 ---
        self.info_column = ft.Column(spacing=8)
        self.empty_hint = ft.Container(
            content=ft.Column(
                [
                    ft.Icon(ft.Icons.LIBRARY_MUSIC, size=56, color=ft.Colors.GREY_300),
                    ft.Text("请选择音频文件查看详细信息", size=14,
                            color=ft.Colors.GREY_500, font_family=self.font_family),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=6,
            ),
            height=180, alignment=ft.alignment.center,
            border_radius=8, bgcolor=ft.Colors.GREY_50,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )
        self.info_card = self._make_card("音频信息", ft.Column([self.empty_hint, self.info_column], spacing=6))

        # --- 状态栏 ---
        self.status_text = ft.Text("就绪 - 请选择音频文件", size=13,
                                   color=ft.Colors.BLUE_GREY_700, font_family=self.font_family)
        status_bar = ft.Container(
            content=self.status_text,
            padding=ft.padding.symmetric(vertical=8, horizontal=12),
            bgcolor=ft.Colors.BLUE_GREY_50, border_radius=8,
            border=ft.border.all(1, ft.Colors.GREY_300),
        )

        page.add(header, ft.Divider(thickness=1, opacity=0.3), file_card, self.info_card, status_bar)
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

    def _make_info_item(self, icon, label, value):
        return ft.Container(
            content=ft.Row([
                ft.Icon(icon, size=20, color=ft.Colors.INDIGO_400),
                ft.Text(f"{label}:", size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family, width=100),
                ft.Text(value, size=13, color=ft.Colors.BLUE_GREY_900, font_family="Consolas"),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=ft.padding.symmetric(horizontal=10, vertical=8),
            border_radius=6, bgcolor=ft.Colors.INDIGO_50,
            border=ft.border.all(1, ft.Colors.INDIGO_100),
        )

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
            audio = AudioSegment.from_file(path)
            self.audio_path = path
            name = os.path.basename(path)
            file_size = os.path.getsize(path)

            self.file_text.value = name
            self.file_text.color = ft.Colors.BLUE_GREY_900

            # 计算属性
            duration_sec = len(audio) / 1000
            mins, secs = divmod(duration_sec, 60)
            hours, mins = divmod(mins, 60)
            duration_str = f"{int(hours):02d}:{int(mins):02d}:{secs:05.2f}"
            channels_str = f"{audio.channels} {'单声道' if audio.channels == 1 else '立体声' if audio.channels == 2 else '多声道'}"
            sample_rate_str = f"{audio.frame_rate:,} Hz"
            sample_width_str = f"{audio.sample_width * 8} bit ({audio.sample_width} bytes)"
            try:
                avg_dbfs = audio.dBFS
                peak_dbfs = audio.max_dBFS
            except Exception:
                avg_dbfs = peak_dbfs = float('nan')
            avg_rms_str = f"{avg_dbfs:.1f} dBFS" if avg_dbfs == avg_dbfs else "--"
            peak_str = f"{peak_dbfs:.1f} dBFS" if peak_dbfs == peak_dbfs else "--"
            # 估算比特率
            if duration_sec > 0:
                bitrate_kbps = (file_size * 8) / duration_sec / 1000
                bitrate_str = f"{bitrate_kbps:.0f} kbps"
            else:
                bitrate_str = "--"
            size_str = self._format_size(file_size)
            ext = Path(path).suffix.lstrip('.').upper()

            # 更新信息列表
            self.empty_hint.visible = False
            self.info_column.controls.clear()
            items = [
                (ft.Icons.MUSIC_NOTE, "文件名", name),
                (ft.Icons.FORMAT_LIST_NUMBERED, "格式", ext),
                (ft.Icons.TIMER, "时长", duration_str),
                (ft.Icons.SURROUND_SOUND, "声道", channels_str),
                (ft.Icons.GRAPHIC_EQ, "采样率", sample_rate_str),
                (ft.Icons.STRAIGHTEN, "采样宽度", sample_width_str),
                (ft.Icons.SPEED, "比特率", bitrate_str),
                (ft.Icons.VOLUME_UP, "平均响度", avg_rms_str),
                (ft.Icons.VOLUME_UP, "峰值响度", peak_str),
                (ft.Icons.FOLDER, "文件大小", size_str),
                (ft.Icons.LINK, "文件路径", path),
            ]
            for icon, label, value in items:
                self.info_column.controls.append(self._make_info_item(icon, label, value))

            self.page.update()
            self.show_status(f"已加载: {name}")
        except Exception as err:
            self.show_status(f"加载失败: {err}", success=False)

    @staticmethod
    def _format_size(n: int) -> str:
        if n < 1024:
            return f"{n} B"
        if n < 1024 ** 2:
            return f"{n / 1024:.1f} KB"
        return f"{n / 1024 ** 2:.2f} MB"


if __name__ == '__main__':
    app = AudioInfoApp()
    ft.app(target=app.build)
