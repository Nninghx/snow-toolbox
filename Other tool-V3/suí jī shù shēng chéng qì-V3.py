# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import random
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


class RandomNumberApp:
    """随机数生成器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "随机数生成器"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 范围输入
        self.min_field = ft.TextField(
            value="1", label="最小值", width=150, text_size=13,
            content_padding=8, border_radius=8,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.max_field = ft.TextField(
            value="100", label="最大值", width=150, text_size=13,
            content_padding=8, border_radius=8,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.count_field = ft.TextField(
            value="10", label="生成数量", width=150, text_size=13,
            content_padding=8, border_radius=8,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        # 选项
        self.chk_unique = ft.Checkbox(value=False, label="不允许重复")
        self.chk_sort = ft.Checkbox(value=False, label="排序结果")

        # 结果显示
        self.result_area = ft.TextField(
            label="生成结果", multiline=True, min_lines=5, max_lines=10,
            read_only=True, text_size=13,
            content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        # 统计信息
        self.stat_sum = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_600)
        self.stat_avg = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_600)
        self.stat_min = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.ORANGE_600)
        self.stat_max = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_600)

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()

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
        # 范围设置卡片
        range_row = ft.Row([
            self.min_field, self.max_field, self.count_field,
        ], spacing=12, wrap=True)
        range_card = self._make_card("范围设置", range_row)

        # 选项卡片
        options_row = ft.Row([self.chk_unique, self.chk_sort], spacing=16)
        options_card = self._make_card("生成选项", options_row)

        # 按钮行
        btn_generate = ft.ElevatedButton(
            "生成随机数", icon=ft.Icons.CASINO,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_generate,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_generate, btn_copy, btn_clear], spacing=8, wrap=True)

        # 结果卡片
        result_card = self._make_card("生成结果", self.result_area)

        # 统计卡片
        stats_grid = ft.Row([
            ft.Container(
                content=ft.Column([
                    ft.Text("总和", size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family),
                    self.stat_sum,
                ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=10, border_radius=8, bgcolor=ft.Colors.BLUE_50,
                width=120, alignment=ft.alignment.center,
            ),
            ft.Container(
                content=ft.Column([
                    ft.Text("平均值", size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family),
                    self.stat_avg,
                ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=10, border_radius=8, bgcolor=ft.Colors.GREEN_50,
                width=120, alignment=ft.alignment.center,
            ),
            ft.Container(
                content=ft.Column([
                    ft.Text("最小值", size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family),
                    self.stat_min,
                ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=10, border_radius=8, bgcolor=ft.Colors.ORANGE_50,
                width=120, alignment=ft.alignment.center,
            ),
            ft.Container(
                content=ft.Column([
                    ft.Text("最大值", size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family),
                    self.stat_max,
                ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                padding=10, border_radius=8, bgcolor=ft.Colors.RED_50,
                width=120, alignment=ft.alignment.center,
            ),
        ], spacing=8, wrap=True)
        stats_card = self._make_card("统计信息", stats_grid)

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
                    range_card,
                    options_card,
                    button_row,
                    result_card,
                    stats_card,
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

    def on_generate(self, e):
        """生成随机数"""
        try:
            min_val = int(self.min_field.value or "1")
            max_val = int(self.max_field.value or "100")
            count = int(self.count_field.value or "10")
        except ValueError:
            self.show_status("请输入有效的整数", success=False)
            return

        if min_val > max_val:
            self.show_status("最小值不能大于最大值", success=False)
            return

        if count < 1:
            self.show_status("生成数量至少为 1", success=False)
            return

        unique = self.chk_unique.value
        sort = self.chk_sort.value

        try:
            if unique:
                # 不允许重复
                available = max_val - min_val + 1
                if count > available:
                    self.show_status(f"范围内只有 {available} 个不重复的数，无法生成 {count} 个", success=False)
                    return
                numbers = random.sample(range(min_val, max_val + 1), count)
            else:
                # 允许重复
                numbers = [random.randint(min_val, max_val) for _ in range(count)]

            if sort:
                numbers.sort()

            self.result_area.value = '\n'.join(str(n) for n in numbers)

            # 计算统计信息
            self.stat_sum.value = str(sum(numbers))
            self.stat_avg.value = f"{sum(numbers) / len(numbers):.2f}"
            self.stat_min.value = str(min(numbers))
            self.stat_max.value = str(max(numbers))

            self.show_status(f"已生成 {len(numbers)} 个随机数", success=True)

        except Exception as ex:
            self.show_status(f"生成失败：{ex}", success=False)

    def on_copy(self, e):
        """复制结果"""
        result = (self.result_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        """清空"""
        self.result_area.value = ""
        self.stat_sum.value = "0"
        self.stat_avg.value = "0"
        self.stat_min.value = "0"
        self.stat_max.value = "0"
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    RandomNumberApp(page)


if __name__ == "__main__":
    ft.app(target=main)
