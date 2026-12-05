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


class TextReplaceToolApp:
    """文本替换工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "文本替换工具"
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
            min_lines=6,
            max_lines=10,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要处理的文本...",
        )

        # 查找和替换输入
        self.find_field = ft.TextField(
            label="查找内容", width=250, text_size=13,
            content_padding=8, border_radius=8,
        )
        self.replace_field = ft.TextField(
            label="替换为", width=250, text_size=13,
            content_padding=8, border_radius=8,
        )

        # 选项
        self.chk_case = ft.Checkbox(value=True, label="区分大小写")
        self.chk_whole = ft.Checkbox(value=False, label="全词匹配")
        self.chk_regex = ft.Checkbox(value=False, label="正则表达式")

        # 结果显示
        self.result_area = ft.TextField(
            label="替换结果", multiline=True, min_lines=6, max_lines=10,
            read_only=True, text_size=13,
            content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        # 匹配计数
        self.match_count = ft.Text("匹配数：0", size=13, weight=ft.FontWeight.BOLD,
                                    color=ft.Colors.BLUE_600, font_family=self.font_family)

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
        # 输入卡片
        input_card = self._make_card("输入文本", self.input_area)

        # 查找替换卡片
        search_row = ft.Row([self.find_field, self.replace_field], spacing=12, wrap=True)
        options_row = ft.Row([self.chk_case, self.chk_whole, self.chk_regex], spacing=16)
        search_card = self._make_card("查找与替换", 
            ft.Column([search_row, options_row], spacing=8)
        )

        # 按钮行
        btn_count = ft.OutlinedButton("统计匹配", icon=ft.Icons.SEARCH,
                                       on_click=self.on_count)
        btn_replace_one = ft.ElevatedButton(
            "替换首个", icon=ft.Icons.FIND_REPLACE,
            bgcolor=ft.Colors.ORANGE_600, color=ft.Colors.WHITE,
            on_click=self.on_replace_one,
        )
        btn_replace_all = ft.ElevatedButton(
            "全部替换", icon=ft.Icons.REPLACE_TEXT,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_replace_all,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_count, btn_replace_one, btn_replace_all, btn_copy, btn_clear], 
                            spacing=8, wrap=True)

        # 结果卡片
        result_card = self._make_card(
            ft.Row([ft.Text("替换结果", size=13, weight=ft.FontWeight.BOLD,
                           color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                    self.match_count], spacing=12),
            self.result_area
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
                    input_card,
                    search_card,
                    button_row,
                    result_card,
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

    def _build_pattern(self, find_text):
        """根据选项构建正则表达式模式"""
        if self.chk_regex.value:
            pattern = find_text
        else:
            pattern = re.escape(find_text)

        if self.chk_whole.value:
            pattern = r'\b' + pattern + r'\b'

        flags = 0 if self.chk_case.value else re.IGNORECASE
        return re.compile(pattern, flags)

    def on_count(self, e):
        """统计匹配数"""
        text = self.input_area.value or ""
        find_text = self.find_field.value or ""

        if not find_text:
            self.show_status("请输入查找内容", success=False)
            return

        try:
            pattern = self._build_pattern(find_text)
            matches = pattern.findall(text)
            count = len(matches)
            self.match_count.value = f"匹配数：{count}"
            self.show_status(f"找到 {count} 个匹配项", success=True)
        except re.error as ex:
            self.show_status(f"正则表达式错误：{ex}", success=False)
        except Exception as ex:
            self.show_status(f"统计失败：{ex}", success=False)

    def on_replace_one(self, e):
        """替换首个匹配"""
        text = self.input_area.value or ""
        find_text = self.find_field.value or ""
        replace_text = self.replace_field.value or ""

        if not find_text:
            self.show_status("请输入查找内容", success=False)
            return

        try:
            pattern = self._build_pattern(find_text)
            result, count = pattern.subn(replace_text, text, count=1)
            self.result_area.value = result
            if count > 0:
                self.show_status("已替换首个匹配项", success=True)
            else:
                self.show_status("未找到匹配项", success=False)
        except re.error as ex:
            self.show_status(f"正则表达式错误：{ex}", success=False)
        except Exception as ex:
            self.show_status(f"替换失败：{ex}", success=False)

    def on_replace_all(self, e):
        """全部替换"""
        text = self.input_area.value or ""
        find_text = self.find_field.value or ""
        replace_text = self.replace_field.value or ""

        if not find_text:
            self.show_status("请输入查找内容", success=False)
            return

        try:
            pattern = self._build_pattern(find_text)
            result, count = pattern.subn(replace_text, text)
            self.result_area.value = result
            self.match_count.value = f"匹配数：{count}"
            if count > 0:
                self.show_status(f"已替换 {count} 个匹配项", success=True)
            else:
                self.show_status("未找到匹配项", success=False)
        except re.error as ex:
            self.show_status(f"正则表达式错误：{ex}", success=False)
        except Exception as ex:
            self.show_status(f"替换失败：{ex}", success=False)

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
        self.input_area.value = ""
        self.result_area.value = ""
        self.find_field.value = ""
        self.replace_field.value = ""
        self.match_count.value = "匹配数：0"
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    TextReplaceToolApp(page)


if __name__ == "__main__":
    ft.app(target=main)
