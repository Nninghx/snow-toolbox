# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import time
import threading
from datetime import datetime, timezone, timedelta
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


# 常用时区列表
TIMEZONES = {
    "UTC (协调世界时)": timezone.utc,
    "北京时间 (UTC+8)": timezone(timedelta(hours=8)),
    "东京时间 (UTC+9)": timezone(timedelta(hours=9)),
    "首尔时间 (UTC+9)": timezone(timedelta(hours=9)),
    "新加坡时间 (UTC+8)": timezone(timedelta(hours=8)),
    "印度时间 (UTC+5:30)": timezone(timedelta(hours=5, minutes=30)),
    "莫斯科时间 (UTC+3)": timezone(timedelta(hours=3)),
    "柏林时间 (UTC+1)": timezone(timedelta(hours=1)),
    "伦敦时间 (UTC+0)": timezone.utc,
    "纽约时间 (UTC-5)": timezone(timedelta(hours=-5)),
    "洛杉矶时间 (UTC-8)": timezone(timedelta(hours=-8)),
    "芝加哥时间 (UTC-6)": timezone(timedelta(hours=-6)),
}


class TimestampConverterApp:
    """时间戳转换 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self._running = True

        page.title = "时间戳转换"
        page.window.width = 740
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 时区选择
        tz_options = list(TIMEZONES.keys())
        self.tz_combo = ft.Dropdown(
            label="时区",
            value=tz_options[1],  # 默认北京时间
            options=[ft.dropdown.Option(tz) for tz in tz_options],
            text_size=13,
            border_radius=8,
            width=280,
        )

        # 当前时间显示
        self.current_time_text = ft.Text(
            "--",
            size=20,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.BLUE_700,
            font_family="Consolas",
        )
        self.current_ts_text = ft.Text(
            "--",
            size=16,
            color=ft.Colors.BLUE_GREY_600,
            font_family="Consolas",
        )

        # 时间戳输入
        self.ts_field = ft.TextField(
            label="Unix 时间戳",
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="例如：1700000000 或 1700000000.123",
            expand=1,
        )

        # 日期时间输入
        self.dt_field = ft.TextField(
            label="日期时间 (YYYY-MM-DD HH:MM:SS)",
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="例如：2024-01-15 10:30:00",
            expand=1,
        )

        # 毫秒复选框
        self.ms_checkbox = ft.Checkbox(value=False, label="毫秒级时间戳")

        # 转换结果
        self.result_area = ft.TextField(
            label="转换结果",
            multiline=True,
            min_lines=4,
            max_lines=8,
            read_only=True,
            text_size=13,
            content_padding=10,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()
        self._start_clock()

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        # 当前时间卡片
        clock_col = ft.Column([
            self.current_time_text,
            self.current_ts_text,
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)
        clock_card = self._make_card("当前时间（自动更新）", clock_col)

        # 时区设置
        tz_card = self._make_card("时区设置", self.tz_combo)

        # 时间戳转日期
        ts_row = ft.Row([self.ts_field], spacing=8)
        ts_card = self._make_card("时间戳 → 日期时间", ts_row)

        # 日期时间转时间戳
        dt_row = ft.Row([self.dt_field], spacing=8)
        dt_card = self._make_card("日期时间 → 时间戳", dt_row)

        # 按钮行
        btn_ts_to_dt = ft.ElevatedButton(
            "时间戳转日期", icon=ft.Icons.ARROW_FORWARD,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_ts_to_dt,
        )
        btn_dt_to_ts = ft.ElevatedButton(
            "日期转时间戳", icon=ft.Icons.ARROW_BACK,
            bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
            on_click=self.on_dt_to_ts,
        )
        btn_now = ft.OutlinedButton("获取当前时间戳", icon=ft.Icons.ACCESS_TIME,
                                     on_click=self.on_get_now)
        self.ms_checkbox_ctrl = self.ms_checkbox
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row(
            [btn_ts_to_dt, btn_dt_to_ts, btn_now, self.ms_checkbox, btn_copy, btn_clear],
            spacing=8, wrap=True,
        )

        # 结果卡片
        result_card = self._make_card("转换结果", self.result_area)

        # 状态栏
        status_bar = ft.Container(
            content=self.status_text,
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([
                    clock_card,
                    tz_card,
                    ts_card,
                    dt_card,
                    button_row,
                    result_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12,
                expand=True,
            ),
        )
        self.page.add(status_bar)

    def _get_tz(self) -> timezone:
        """获取当前选择的时区"""
        key = self.tz_combo.value or list(TIMEZONES.keys())[1]
        return TIMEZONES.get(key, timezone.utc)

    def _start_clock(self):
        """启动时钟更新线程"""
        def clock_loop():
            while self._running:
                try:
                    tz = self._get_tz()
                    now = datetime.now(tz)
                    self.current_time_text.value = now.strftime("%Y-%m-%d %H:%M:%S")
                    self.current_ts_text.value = f"时间戳：{int(now.timestamp())}"
                    self.page.update()
                except Exception:
                    pass
                time.sleep(1)

        t = threading.Thread(target=clock_loop, daemon=True)
        t.start()

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_ts_to_dt(self, e):
        """时间戳转日期时间"""
        ts_str = (self.ts_field.value or "").strip()
        if not ts_str:
            self.show_status("请输入时间戳", success=False)
            return
        try:
            ts = float(ts_str)
            tz = self._get_tz()

            # 如果时间戳看起来像毫秒（大于一个合理的秒数阈值）
            if ts > 1e12:
                ts = ts / 1000.0

            dt = datetime.fromtimestamp(ts, tz=tz)

            lines = [
                f"时间戳：{ts_str}",
                f"日期时间：{dt.strftime('%Y-%m-%d %H:%M:%S')}",
                f"完整格式：{dt.strftime('%Y-%m-%d %H:%M:%S.%f')}",
                f"ISO 8601：{dt.isoformat()}",
                f"时区：{self.tz_combo.value}",
                f"星期：{['周一','周二','周三','周四','周五','周六','周日'][dt.weekday()]}",
            ]
            self.result_area.value = "\n".join(lines)
            self.show_status("转换完成", success=True)
        except ValueError:
            self.show_status("无效的时间戳格式", success=False)
        except OSError:
            self.show_status("时间戳超出有效范围", success=False)
        except Exception as ex:
            self.show_status(f"转换失败：{ex}", success=False)

    def on_dt_to_ts(self, e):
        """日期时间转时间戳"""
        dt_str = (self.dt_field.value or "").strip()
        if not dt_str:
            self.show_status("请输入日期时间", success=False)
            return
        try:
            # 尝试多种格式
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                         "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
                try:
                    dt = datetime.strptime(dt_str, fmt)
                    break
                except ValueError:
                    continue
            else:
                self.show_status("无法识别日期格式，请使用 YYYY-MM-DD HH:MM:SS", success=False)
                return

            tz = self._get_tz()
            dt = dt.replace(tzinfo=tz)
            ts = dt.timestamp()

            if self.ms_checkbox.value:
                ts_display = int(ts * 1000)
            else:
                ts_display = int(ts)

            lines = [
                f"日期时间：{dt_str}",
                f"时间戳（秒）：{int(ts)}",
                f"时间戳（毫秒）：{int(ts * 1000)}",
                f"时区：{self.tz_combo.value}",
                f"ISO 8601：{dt.isoformat()}",
            ]
            self.result_area.value = "\n".join(lines)
            self.show_status("转换完成", success=True)
        except Exception as ex:
            self.show_status(f"转换失败：{ex}", success=False)

    def on_get_now(self, e):
        """获取当前时间戳"""
        tz = self._get_tz()
        now = datetime.now(tz)
        ts = int(now.timestamp())
        self.ts_field.value = str(ts)
        self.dt_field.value = now.strftime("%Y-%m-%d %H:%M:%S")
        self.result_area.value = (
            f"当前时间戳（秒）：{ts}\n"
            f"当前时间戳（毫秒）：{ts * 1000}\n"
            f"当前日期时间：{now.strftime('%Y-%m-%d %H:%M:%S')}"
        )
        self.show_status("已获取当前时间", success=True)

    def on_copy(self, e):
        result = (self.result_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        self.ts_field.value = ""
        self.dt_field.value = ""
        self.result_area.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    TimestampConverterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
