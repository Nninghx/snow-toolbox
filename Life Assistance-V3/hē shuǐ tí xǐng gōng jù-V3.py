# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import threading
from datetime import datetime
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


class WaterReminderApp:
    """喝水提醒工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "喝水提醒"
        page.window.width = 600
        page.window.height = 680
        page.window.min_width = 480
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.daily_target = 2000  # ml
        self.current_intake = 0
        self.is_reminding = False
        self.reminder_interval = 60  # minutes
        self._reminder_thread = None
        self.log_entries: list[str] = []

        self.target_field = ft.TextField(
            label="每日目标(ml)", width=140, value="2000",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
            content_padding=8, border_radius=8,
        )
        self.interval_dd = ft.Dropdown(
            label="提醒间隔", width=120, value="60",
            options=[
                ft.dropdown.Option("30", "30分钟"),
                ft.dropdown.Option("60", "60分钟"),
                ft.dropdown.Option("90", "90分钟"),
                ft.dropdown.Option("120", "120分钟"),
            ],
        )
        self.amount_field = ft.TextField(
            label="饮水量(ml)", width=120, value="250",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=13,
            content_padding=8, border_radius=8,
        )

        self.intake_display = ft.Text("0", size=48, weight=ft.FontWeight.BOLD,
                                       font_family=self.font_family, color=ft.Colors.BLUE_700)
        self.target_display = ft.Text("/ 2000 ml", size=20, font_family=self.font_family,
                                         color=ft.Colors.BLUE_GREY_600)
        self.progress_bar = ft.ProgressBar(value=0, width=400, height=16, color=ft.Colors.CYAN_600,
                                            bgcolor=ft.Colors.GREY_200, border_radius=8)
        self.percentage_text = ft.Text("0%", size=14, font_family=self.font_family,
                                        color=ft.Colors.BLUE_GREY_700)

        self.log_area = ft.TextField(
            label="饮水记录", multiline=True, min_lines=6, max_lines=12,
            read_only=True, text_size=11, content_padding=8, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )
        self.status_text = ft.Text("提醒已停止", size=12, font_family=self.font_family,
                                    color=ft.Colors.GREY_600)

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
        settings_row = ft.Row([self.target_field, self.interval_dd], spacing=8)
        btn_apply = ft.OutlinedButton("应用设置", icon=ft.Icons.SETTINGS, on_click=self.on_apply)
        settings_card = self._make_card("设置", ft.Column([settings_row, btn_apply], spacing=8))

        display_card = self._make_card("今日饮水量", ft.Column([
            ft.Row([
                self.intake_display,
                self.target_display,
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.END,
                alignment=ft.MainAxisAlignment.CENTER),
            ft.Container(self.progress_bar, padding=ft.Padding(0, 8, 0, 4)),
            self.percentage_text,
        ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        quick_btns = ft.Row([
            ft.ElevatedButton("+100ml", on_click=lambda e: self._add_water(100)),
            ft.ElevatedButton("+250ml", on_click=lambda e: self._add_water(250)),
            ft.ElevatedButton("+500ml", on_click=lambda e: self._add_water(500)),
        ], spacing=6, alignment=ft.MainAxisAlignment.CENTER)

        custom_row = ft.Row([
            self.amount_field,
            ft.ElevatedButton("记录饮水", icon=ft.Icons.ADD,
                              bgcolor=ft.Colors.CYAN_600, color=ft.Colors.WHITE,
                              on_click=self.on_add_custom),
        ], spacing=8, alignment=ft.MainAxisAlignment.CENTER)

        record_card = self._make_card("快速记录", ft.Column([quick_btns, custom_row], spacing=8))

        btn_start = ft.ElevatedButton("开始提醒", icon=ft.Icons.NOTIFICATIONS_ACTIVE,
                                       bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
                                       on_click=self.on_start_reminder)
        btn_stop = ft.OutlinedButton("停止提醒", icon=ft.Icons.NOTIFICATIONS_OFF,
                                      on_click=self.on_stop_reminder)
        btn_reset = ft.OutlinedButton("重置今日", icon=ft.Icons.REFRESH, on_click=self.on_reset)

        control_card = self._make_card("提醒控制", ft.Column([
            ft.Row([btn_start, btn_stop, btn_reset], spacing=8, alignment=ft.MainAxisAlignment.CENTER),
            self.status_text,
        ], spacing=6))

        log_card = self._make_card("饮水日志", self.log_area)

        self.page.add(
            ft.Container(
                content=ft.Column([settings_card, display_card, record_card, control_card, log_card],
                                   spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _update_display(self):
        self.intake_display.value = str(self.current_intake)
        self.target_display.value = f"/ {self.daily_target} ml"
        ratio = min(self.current_intake / self.daily_target, 1.0) if self.daily_target > 0 else 0
        self.progress_bar.value = ratio
        pct = int(ratio * 100)
        self.percentage_text.value = f"{pct}%"
        if pct >= 100:
            self.progress_bar.color = ft.Colors.GREEN
            self.percentage_text.value = "🎉 已达标！"
        elif pct >= 50:
            self.progress_bar.color = ft.Colors.CYAN_600
        else:
            self.progress_bar.color = ft.Colors.ORANGE

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def _add_water(self, ml: int):
        self.current_intake += ml
        now = datetime.now().strftime("%H:%M:%S")
        entry = f"[{now}] 饮水 {ml}ml（累计 {self.current_intake}ml）"
        self.log_entries.append(entry)
        self._update_log()
        self._update_display()
        self.page.update()

    def _update_log(self):
        self.log_area.value = '\n'.join(self.log_entries[-50:])

    def on_add_custom(self, e):
        try:
            ml = int(self.amount_field.value)
            if ml <= 0:
                raise ValueError
        except (ValueError, TypeError):
            self.show_status("请输入有效的饮水量", success=False)
            return
        self._add_water(ml)

    def on_apply(self, e):
        try:
            self.daily_target = max(500, int(self.target_field.value or '2000'))
            self.reminder_interval = int(self.interval_dd.value or '60')
            self._update_display()
            self.page.update()
            self.show_status("设置已应用", success=True)
        except ValueError:
            self.show_status("请输入有效的数值", success=False)

    def _reminder_loop(self):
        import time
        while self.is_reminding:
            time.sleep(self.reminder_interval * 60)
            if not self.is_reminding:
                break
            try:
                self.page.snack_bar = ft.SnackBar(
                    ft.Text("💧 该喝水啦！记得补充水分~", font_family=self.font_family, size=14),
                    bgcolor=ft.Colors.CYAN_600, open=True, duration=5000,
                )
                self.page.update()
            except Exception:
                break

    def on_start_reminder(self, e):
        if self.is_reminding:
            self.show_status("提醒已在运行中", success=False)
            return
        self.is_reminding = True
        self.status_text.value = f"提醒运行中（每{self.reminder_interval}分钟提醒一次）"
        self.status_text.color = ft.Colors.GREEN
        self._reminder_thread = threading.Thread(target=self._reminder_loop, daemon=True)
        self._reminder_thread.start()
        self.page.update()

    def on_stop_reminder(self, e):
        self.is_reminding = False
        self.status_text.value = "提醒已停止"
        self.status_text.color = ft.Colors.GREY_600
        self.page.update()

    def on_reset(self, e):
        self.current_intake = 0
        self.log_entries.clear()
        self.log_area.value = ""
        self._update_display()
        self.page.update()
        self.show_status("已重置今日饮水量", success=True)


def main(page: ft.Page):
    WaterReminderApp(page)


if __name__ == "__main__":
    ft.app(target=main)
