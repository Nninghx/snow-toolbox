# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import re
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


class WordCounterApp:
    """字数统计器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "字数统计器"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 输入区域
        self.input_area = ft.TextField(
            label="输入文本",
            multiline=True,
            min_lines=8,
            max_lines=12,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要统计的文本...",
            on_change=self.on_text_change,
        )

        # 统计结果显示
        self.stat_total = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_600)
        self.stat_chinese = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_600)
        self.stat_english = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_600)
        self.stat_digits = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.ORANGE_600)
        self.stat_lines = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.PURPLE_600)
        self.stat_paragraphs = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.TEAL_600)
        self.stat_spaces = ft.Text("0", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.GREY_600)
        self.stat_reading_time = ft.Text("0 秒", size=20, weight=ft.FontWeight.BOLD, color=ft.Colors.PINK_600)

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()

    def _make_stat_card(self, title, stat_text):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family),
                stat_text,
            ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
            width=150,
            height=80,
            alignment=ft.alignment.center,
        )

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
        # 输入卡片
        input_card = self._make_card("输入文本", self.input_area)

        # 统计结果卡片网格
        stats_grid = ft.Row([
            ft.Column([
                ft.Row([
                    self._make_stat_card("总字符数", self.stat_total),
                    self._make_stat_card("中文字符", self.stat_chinese),
                ], spacing=8),
                ft.Row([
                    self._make_stat_card("英文单词", self.stat_english),
                    self._make_stat_card("数字", self.stat_digits),
                ], spacing=8),
            ], spacing=8),
            ft.Column([
                ft.Row([
                    self._make_stat_card("行数", self.stat_lines),
                    self._make_stat_card("段落数", self.stat_paragraphs),
                ], spacing=8),
                ft.Row([
                    self._make_stat_card("空格数", self.stat_spaces),
                    self._make_stat_card("阅读时间", self.stat_reading_time),
                ], spacing=8),
            ], spacing=8),
        ], spacing=8)

        stats_card = self._make_card("统计结果", stats_grid)

        # 按钮行
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)
        button_row = ft.Row([btn_clear], spacing=8)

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
                    input_card,
                    stats_card,
                    button_row,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12,
                expand=True,
            ),
        )
        self.page.add(status_bar)

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_text_change(self, e):
        """实时统计文本信息"""
        text = self.input_area.value or ""

        # 总字符数
        self.stat_total.value = str(len(text))

        # 中文字符数
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
        self.stat_chinese.value = str(chinese_chars)

        # 英文单词数
        english_words = len(re.findall(r'[a-zA-Z]+', text))
        self.stat_english.value = str(english_words)

        # 数字个数
        digits = len(re.findall(r'\d', text))
        self.stat_digits.value = str(digits)

        # 行数
        lines = text.split('\n')
        self.stat_lines.value = str(len(lines))

        # 段落数（以空行分隔）
        paragraphs = len([p for p in text.split('\n\n') if p.strip()])
        if paragraphs == 0 and text.strip():
            paragraphs = 1
        self.stat_paragraphs.value = str(paragraphs)

        # 空格数
        spaces = text.count(' ')
        self.stat_spaces.value = str(spaces)

        # 阅读时间（按每分钟 300 字计算）
        total_chars = len(text.replace(' ', '').replace('\n', ''))
        reading_minutes = total_chars / 300
        if reading_minutes < 1:
            reading_time = f"{int(reading_minutes * 60)} 秒"
        else:
            reading_time = f"{reading_minutes:.1f} 分钟"
        self.stat_reading_time.value = reading_time

        self.page.update()

    def on_clear(self, e):
        """清空输入"""
        self.input_area.value = ""
        self.on_text_change(None)
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    WordCounterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
