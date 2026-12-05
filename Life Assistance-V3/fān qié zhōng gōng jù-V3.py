# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import threading
from pathlib import Path

import flet as ft


def get_project_root():
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_base_class_path():
    base_py = get_project_root() / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


def run_startup_preflight():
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
        font_family = current_font[0]
        icon_path = str(base._get_project_root() / 'Image' / 'icon.ico')
        return font_family, icon_path
    finally:
        try:
            if root.winfo_exists():
                root.destroy()
        except Exception:
            pass


APP_FONT_FAMILY, APP_ICON_PATH = run_startup_preflight()

# 默认番茄钟时长（分钟）
DEFAULT_WORK = 25
DEFAULT_SHORT_BREAK = 5
DEFAULT_LONG_BREAK = 15


class PomodoroApp:
    """番茄钟 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "番茄钟"
        page.window.width = 560
        page.window.height = 680
        page.window.min_width = 440
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 状态变量
        self.remaining_seconds = DEFAULT_WORK * 60
        self.total_seconds = DEFAULT_WORK * 60
        self.is_running = False
        self.mode = "work"  # work / short_break / long_break
        self.session_count = 0
        self.work_duration = DEFAULT_WORK
        self.short_break_duration = DEFAULT_SHORT_BREAK
        self.long_break_duration = DEFAULT_LONG_BREAK
        self._timer_thread = None

        # 控件
        self.time_display = ft.Text("25:00", size=60, weight=ft.FontWeight.BOLD,
                                     font_family=self.font_family, color=ft.Colors.RED_700,
                                     text_align=ft.TextAlign.RIGHT)
        self.mode_text = ft.Text("🍅 工作时间", size=16, font_family=self.font_family,
                                  color=ft.Colors.BLUE_GREY_700)
        self.session_text = ft.Text("已完成 0 个番茄", size=13, font_family=self.font_family,
                                     color=ft.Colors.BLUE_GREY_600)
        self.progress_ring = ft.ProgressBar(value=0, width=400, height=12, color=ft.Colors.RED_500,
                                             bgcolor=ft.Colors.GREY_200, border_radius=8)

        self.work_field = ft.TextField(label="工作（分钟）", width=100, value=str(DEFAULT_WORK),
                                        keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
                                        content_padding=8, border_radius=8)
        self.short_field = ft.TextField(label="短休息", width=100, value=str(DEFAULT_SHORT_BREAK),
                                         keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
                                         content_padding=8, border_radius=8)
        self.long_field = ft.TextField(label="长休息", width=100, value=str(DEFAULT_LONG_BREAK),
                                        keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
                                        content_padding=8, border_radius=8)

        self._build_ui()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10, bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        timer_card = self._make_card("计时器", ft.Column([
            self.mode_text,
            ft.Container(self.time_display, alignment=ft.alignment.center),
            ft.Container(self.progress_ring, padding=ft.Padding(0, 4, 0, 4)),
            self.session_text,
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        btn_start = ft.ElevatedButton("开始", icon=ft.Icons.PLAY_ARROW,
                                       bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                       on_click=self.on_start)
        btn_pause = ft.ElevatedButton("暂停", icon=ft.Icons.PAUSE,
                                       bgcolor=ft.Colors.ORANGE_600, color=ft.Colors.WHITE,
                                       on_click=self.on_pause)
        btn_reset = ft.OutlinedButton("重置", icon=ft.Icons.REFRESH, on_click=self.on_reset)
        btn_skip = ft.OutlinedButton("跳过", icon=ft.Icons.SKIP_NEXT, on_click=self.on_skip)

        controls_card = self._make_card("控制", ft.Row([btn_start, btn_pause, btn_reset, btn_skip],
                                                          spacing=8, wrap=True, alignment=ft.MainAxisAlignment.CENTER))

        settings_row = ft.Row([self.work_field, self.short_field, self.long_field], spacing=8)
        btn_apply = ft.OutlinedButton("应用设置", icon=ft.Icons.SETTINGS, on_click=self.on_apply_settings)
        settings_card = self._make_card("设置", ft.Column([settings_row, btn_apply], spacing=8))

        self.page.add(
            ft.Container(
                content=ft.Column([timer_card, controls_card, settings_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _format_time(self, seconds):
        m, s = divmod(seconds, 60)
        return f"{m:02d}:{s:02d}"

    def _update_display(self):
        self.time_display.value = self._format_time(self.remaining_seconds)
        progress = 1 - (self.remaining_seconds / self.total_seconds) if self.total_seconds > 0 else 0
        self.progress_ring.value = progress
        mode_labels = {"work": "🍅 工作时间", "short_break": "☕ 短休息", "long_break": "🌴 长休息"}
        self.mode_text.value = mode_labels.get(self.mode, "")
        if self.mode == "work":
            self.progress_ring.color = ft.Colors.RED_500
            self.time_display.color = ft.Colors.RED_700
        else:
            self.progress_ring.color = ft.Colors.GREEN_500
            self.time_display.color = ft.Colors.GREEN_700
        self.session_text.value = f"已完成 {self.session_count} 个番茄"

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def _timer_loop(self):
        import time
        while self.is_running and self.remaining_seconds > 0:
            time.sleep(1)
            if not self.is_running:
                break
            self.remaining_seconds -= 1
            self._update_display()
            try:
                self.page.update()
            except Exception:
                break

        if self.is_running and self.remaining_seconds <= 0:
            self._on_timer_complete()

    def _on_timer_complete(self):
        self.is_running = False
        if self.mode == "work":
            self.session_count += 1
            if self.session_count % 4 == 0:
                self.mode = "long_break"
                self.total_seconds = self.long_break_duration * 60
            else:
                self.mode = "short_break"
                self.total_seconds = self.short_break_duration * 60
        else:
            self.mode = "work"
            self.total_seconds = self.work_duration * 60

        self.remaining_seconds = self.total_seconds
        self._update_display()
        try:
            self.page.snack_bar = ft.SnackBar(
                ft.Text("⏰ 时间到！", font_family=self.font_family),
                bgcolor=ft.Colors.BLUE_600, open=True,
            )
            self.page.update()
        except Exception:
            pass

    def on_start(self, e):
        if self.is_running:
            return
        self.is_running = True
        self._timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self._timer_thread.start()

    def on_pause(self, e):
        self.is_running = False

    def on_reset(self, e):
        self.is_running = False
        self.mode = "work"
        self.total_seconds = self.work_duration * 60
        self.remaining_seconds = self.total_seconds
        self._update_display()
        self.page.update()

    def on_skip(self, e):
        self.is_running = False
        self.remaining_seconds = 0
        self._on_timer_complete()

    def on_apply_settings(self, e):
        try:
            self.work_duration = max(1, int(self.work_field.value or '25'))
            self.short_break_duration = max(1, int(self.short_field.value or '5'))
            self.long_break_duration = max(1, int(self.long_field.value or '15'))
            self.on_reset(e)
            self.show_status("设置已应用", success=True)
        except ValueError:
            self.show_status("请输入有效的分钟数", success=False)


def main(page: ft.Page):
    PomodoroApp(page)


if __name__ == "__main__":
    ft.app(target=main)
