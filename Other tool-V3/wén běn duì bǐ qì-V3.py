# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import difflib
import importlib.util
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


class TextDiffToolApp:
    """文本对比器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "文本对比器"
        page.window.width = 900
        page.window.height = 720
        page.window.min_width = 700
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 输入区域
        self.text_left = ft.TextField(
            label="原始文本",
            multiline=True,
            min_lines=8,
            max_lines=12,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入原始文本...",
        )

        self.text_right = ft.TextField(
            label="修改后文本",
            multiline=True,
            min_lines=8,
            max_lines=12,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入修改后的文本...",
        )

        # 对比结果区域
        self.diff_result = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)

        # 统计信息
        self.stat_added = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.GREEN_700)
        self.stat_removed = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.RED_700)
        self.stat_unchanged = ft.Text("0", size=14, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_GREY_700)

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
        # 输入卡片（左右并排）
        input_row = ft.Row([
            ft.Expand(child=self._make_card("原始文本", self.text_left)),
            ft.Expand(child=self._make_card("修改后文本", self.text_right)),
        ], spacing=8)

        # 按钮行
        btn_compare = ft.ElevatedButton(
            "对比", icon=ft.Icons.COMPARE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_compare,
        )
        btn_swap = ft.OutlinedButton("交换", icon=ft.Icons.SWAP_HORIZ,
                                      on_click=self.on_swap)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_compare, btn_swap, btn_clear], spacing=8)

        # 统计卡片
        stats_row = ft.Row([
            ft.Container(
                content=ft.Row([
                    ft.Text("新增行：", size=12, font_family=self.font_family),
                    self.stat_added,
                ], spacing=4),
                padding=8,
                border_radius=8,
                bgcolor=ft.Colors.GREEN_50,
            ),
            ft.Container(
                content=ft.Row([
                    ft.Text("删除行：", size=12, font_family=self.font_family),
                    self.stat_removed,
                ], spacing=4),
                padding=8,
                border_radius=8,
                bgcolor=ft.Colors.RED_50,
            ),
            ft.Container(
                content=ft.Row([
                    ft.Text("未变行：", size=12, font_family=self.font_family),
                    self.stat_unchanged,
                ], spacing=4),
                padding=8,
                border_radius=8,
                bgcolor=ft.Colors.GREY_50,
            ),
        ], spacing=8)

        # 对比结果卡片
        diff_card = self._make_card("对比结果", 
            ft.Container(
                content=self.diff_result,
                max_height=300,
            )
        )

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
                    input_row,
                    button_row,
                    stats_row,
                    diff_card,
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

    def on_compare(self, e):
        """对比两段文本"""
        text1 = self.text_left.value or ""
        text2 = self.text_right.value or ""

        if not text1 and not text2:
            self.show_status("请输入要对比的文本", success=False)
            return

        lines1 = text1.splitlines()
        lines2 = text2.splitlines()

        # 使用 difflib 进行对比
        differ = difflib.unified_diff(lines1, lines2, lineterm='', n=0)
        
        self.diff_result.controls.clear()
        added_count = 0
        removed_count = 0
        unchanged_count = 0

        for line in differ:
            if line.startswith('+++') or line.startswith('---') or line.startswith('@@'):
                continue
            
            if line.startswith('+'):
                # 新增行
                added_count += 1
                self.diff_result.controls.append(
                    ft.Container(
                        content=ft.Text(line, size=12, font_family="Consolas", color=ft.Colors.GREEN_900),
                        padding=ft.Padding(4, 2, 4, 2),
                        bgcolor=ft.Colors.GREEN_100,
                        border_radius=4,
                    )
                )
            elif line.startswith('-'):
                # 删除行
                removed_count += 1
                self.diff_result.controls.append(
                    ft.Container(
                        content=ft.Text(line, size=12, font_family="Consolas", color=ft.Colors.RED_900),
                        padding=ft.Padding(4, 2, 4, 2),
                        bgcolor=ft.Colors.RED_100,
                        border_radius=4,
                    )
                )
            else:
                # 未变行
                unchanged_count += 1
                self.diff_result.controls.append(
                    ft.Container(
                        content=ft.Text(line, size=12, font_family="Consolas", color=ft.Colors.BLUE_GREY_700),
                        padding=ft.Padding(4, 2, 4, 2),
                    )
                )

        self.stat_added.value = str(added_count)
        self.stat_removed.value = str(removed_count)
        self.stat_unchanged.value = str(unchanged_count)

        if added_count == 0 and removed_count == 0:
            self.show_status("两段文本完全相同", success=True)
        else:
            self.show_status(f"对比完成：新增 {added_count} 行，删除 {removed_count} 行", success=True)

    def on_swap(self, e):
        """交换左右文本"""
        temp = self.text_left.value
        self.text_left.value = self.text_right.value
        self.text_right.value = temp
        self.show_status("已交换文本", success=True)

    def on_clear(self, e):
        """清空所有输入和结果"""
        self.text_left.value = ""
        self.text_right.value = ""
        self.diff_result.controls.clear()
        self.stat_added.value = "0"
        self.stat_removed.value = "0"
        self.stat_unchanged.value = "0"
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    TextDiffToolApp(page)


if __name__ == "__main__":
    ft.app(target=main)
