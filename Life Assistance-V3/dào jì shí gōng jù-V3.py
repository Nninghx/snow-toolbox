# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import threading
import winsound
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

PRESETS = [("5分钟", 300), ("10分钟", 600), ("30分钟", 1800), ("1小时", 3600)]


class CountdownApp:
    """倒计时工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "倒计时工具"
        page.window.width = 540
        page.window.height = 640
        page.window.min_width = 420
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.remaining = 0
        self.total = 0
        self.is_running = False
        self._timer_thread = None

        self.hour_field = ft.TextField(label="时", width=80, value="0",
                                        keyboard_type=ft.KeyboardType.NUMBER, text_size=16,
                                        content_padding=8, border_radius=8, text_align=ft.TextAlign.CENTER)
        self.min_field = ft.TextField(label="分", width=80, value="5",
                                       keyboard_type=ft.KeyboardType.NUMBER, text_size=16,
                                       content_padding=8, border_radius=8, text_align=ft.TextAlign.CENTER)
        self.sec_field = ft.TextField(label="秒", width=80, value="0",
                                       keyboard_type=ft.KeyboardType.NUMBER, text_size=16,
                                       content_padding=8, border_radius=8, text_align=ft.TextAlign.CENTER)

        self.time_display = ft.Text("00:05:00", size=56, weight=ft.FontWeight.BOLD,
                                     font_family=self.font_family, color=ft.Colors.BLUE_GREY_800,
                                     text_align=ft.TextAlign.RIGHT)
        self.progress_ring = ft.ProgressBar(value=0, width=380, height=12, color=ft.Colors.BLUE_600,
                                             bgcolor=ft.Colors.GREY_200, border_radius=8)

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
        input_row = ft.Row([
            self.hour_field, ft.Text(":", size=20), self.min_field,
            ft.Text(":", size=20), self.sec_field,
        ], spacing=4, alignment=ft.MainAxisAlignment.CENTER, vertical_alignment=ft.CrossAxisAlignment.CENTER)

        preset_btns = [
            ft.OutlinedButton(label, on_click=lambda e, s=sec: self._set_time(s))
            for label, sec in PRESETS
        ]
        preset_row = ft.Row(preset_btns, spacing=6, wrap=True, alignment=ft.MainAxisAlignment.CENTER)

        btn_set = ft.ElevatedButton("设定时间", icon=ft.Icons.TIMER,
                                     bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                                     on_click=self.on_set_time)
        input_card = self._make_card("设置倒计时", ft.Column([input_row, preset_row, btn_set], spacing=8,
                                                                horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        timer_card = self._make_card("倒计时", ft.Column([
            ft.Container(self.time_display, alignment=ft.alignment.center),
            ft.Container(self.progress_ring, padding=ft.Padding(0, 4, 0, 4)),
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        btn_start = ft.ElevatedButton("开始", icon=ft.Icons.PLAY_ARROW,
                                       bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                       on_click=self.on_start)
        btn_pause = ft.ElevatedButton("暂停", icon=ft.Icons.PAUSE,
                                       bgcolor=ft.Colors.ORANGE_600, color=ft.Colors.WHITE,
                                       on_click=self.on_pause)
        btn_reset = ft.OutlinedButton("重置", icon=ft.Icons.REFRESH, on_click=self.on_reset)

        controls_card = self._make_card("控制", ft.Row([btn_start, btn_pause, btn_reset],
                                                          spacing=8, alignment=ft.MainAxisAlignment.CENTER))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, timer_card, controls_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _set_time(self, seconds):
        self.total = seconds
        self.remaining = seconds
        self._update_display()
        self.page.update()

    def _format_time(self, seconds):
        h, remainder = divmod(seconds, 3600)
        m, s = divmod(remainder, 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    def _update_display(self):
        self.time_display.value = self._format_time(self.remaining)
        if self.total > 0:
            self.progress_ring.value = 1 - (self.remaining / self.total)
        else:
            self.progress_ring.value = 0
        if self.remaining <= 10 and self.remaining > 0:
            self.time_display.color = ft.Colors.RED_700
        else:
            self.time_display.color = ft.Colors.BLUE_GREY_800

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_set_time(self, e):
        try:
            h = int(self.hour_field.value or '0')
            m = int(self.min_field.value or '0')
            s = int(self.sec_field.value or '0')
            total = h * 3600 + m * 60 + s
            if total <= 0:
                self.show_status("请设置大于0的时间", success=False)
                return
            self.total = total
            self.remaining = total
            self._update_display()
            self.page.update()
        except ValueError:
            self.show_status("请输入有效的数值", success=False)

    def _timer_loop(self):
        import time
        while self.is_running and self.remaining > 0:
            time.sleep(1)
            if not self.is_running:
                break
            self.remaining -= 1
            self._update_display()
            try:
                self.page.update()
            except Exception:
                break

        if self.is_running and self.remaining <= 0:
            self.is_running = False
            try:
                winsound.Beep(1000, 2000)
            except Exception:
                pass
            try:
                self.page.snack_bar = ft.SnackBar(
                    ft.Text("⏰ 倒计时结束！", font_family=self.font_family, size=16),
                    bgcolor=ft.Colors.RED_600, open=True,
                )
                self.page.update()
            except Exception:
                pass

    def on_start(self, e):
        if self.is_running or self.remaining <= 0:
            return
        self.is_running = True
        self._timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self._timer_thread.start()

    def on_pause(self, e):
        self.is_running = False

    def on_reset(self, e):
        self.is_running = False
        self.remaining = self.total
        self._update_display()
        self.page.update()


def main(page: ft.Page):
    CountdownApp(page)


if __name__ == "__main__":
    ft.app(target=main)
