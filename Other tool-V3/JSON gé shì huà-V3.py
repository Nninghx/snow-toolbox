# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import json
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


class JSONFormatterApp:
    """JSON 格式化工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "JSON 格式化工具"
        page.window.width = 800
        page.window.height = 750
        page.window.min_width = 600
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 缩进设置
        self.indent_combo = ft.Dropdown(
            label="缩进",
            value="4",
            options=[
                ft.dropdown.Option("2"),
                ft.dropdown.Option("4"),
                ft.dropdown.Option("Tab"),
            ],
            text_size=13,
            border_radius=8,
            width=120,
        )

        # 排序键
        self.sort_keys_chk = ft.Checkbox(value=False, label="按键排序")

        # 确保 ASCII
        self.ensure_ascii_chk = ft.Checkbox(value=False, label="保留 Unicode 字符")

        # 输入输出
        self.input_area = ft.TextField(
            label="输入 JSON",
            multiline=True,
            min_lines=6,
            max_lines=12,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入 JSON 字符串...",
        )

        self.output_area = ft.TextField(
            label="输出结果",
            multiline=True,
            min_lines=6,
            max_lines=12,
            read_only=True,
            text_size=13,
            content_padding=10,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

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
        # 设置卡片
        settings_row = ft.Row([
            self.indent_combo,
            self.sort_keys_chk,
            self.ensure_ascii_chk,
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        settings_card = self._make_card("格式化设置", settings_row)

        # 输入卡片
        input_card = self._make_card("输入 JSON", self.input_area)

        # 按钮行
        btn_beautify = ft.ElevatedButton(
            "美化 (Beautify)", icon=ft.Icons.AUTO_FIX_HIGH,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_beautify,
        )
        btn_minify = ft.ElevatedButton(
            "压缩 (Minify)", icon=ft.Icons.COMPRESS,
            bgcolor=ft.Colors.ORANGE_600, color=ft.Colors.WHITE,
            on_click=self.on_minify,
        )
        btn_validate = ft.ElevatedButton(
            "验证 (Validate)", icon=ft.Icons.CHECK_CIRCLE,
            bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
            on_click=self.on_validate,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)
        btn_swap = ft.OutlinedButton("输出→输入", icon=ft.Icons.SWAP_VERT,
                                      on_click=self.on_swap)

        button_row = ft.Row(
            [btn_beautify, btn_minify, btn_validate, btn_copy, btn_swap, btn_clear],
            spacing=8, wrap=True,
        )

        # 输出卡片
        output_card = self._make_card("输出结果", self.output_area)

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
                    settings_card,
                    input_card,
                    button_row,
                    output_card,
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

    def _get_indent(self):
        """获取缩进值"""
        val = self.indent_combo.value
        if val == "Tab":
            return "\t"
        return int(val or 4)

    def _parse_input(self):
        """解析输入 JSON，返回 (data, error_msg)"""
        text = (self.input_area.value or "").strip()
        if not text:
            return None, "请输入 JSON 内容"
        try:
            data = json.loads(text)
            return data, None
        except json.JSONDecodeError as ex:
            line = ex.lineno
            col = ex.colno
            return None, f"JSON 解析错误（第 {line} 行，第 {col} 列）：{ex.msg}"

    def on_beautify(self, e):
        """美化 JSON"""
        data, error = self._parse_input()
        if error:
            self.show_status(error, success=False)
            return
        try:
            indent = self._get_indent()
            sort_keys = self.sort_keys_chk.value
            ensure_ascii = not self.ensure_ascii_chk.value
            formatted = json.dumps(data, indent=indent, sort_keys=sort_keys,
                                    ensure_ascii=ensure_ascii)
            self.output_area.value = formatted
            self.show_status("JSON 美化完成", success=True)
        except Exception as ex:
            self.show_status(f"格式化失败：{ex}", success=False)

    def on_minify(self, e):
        """压缩 JSON"""
        data, error = self._parse_input()
        if error:
            self.show_status(error, success=False)
            return
        try:
            ensure_ascii = not self.ensure_ascii_chk.value
            minified = json.dumps(data, separators=(',', ':'), ensure_ascii=ensure_ascii)
            self.output_area.value = minified
            self.show_status("JSON 压缩完成", success=True)
        except Exception as ex:
            self.show_status(f"压缩失败：{ex}", success=False)

    def on_validate(self, e):
        """验证 JSON"""
        data, error = self._parse_input()
        if error:
            self.output_area.value = f"❌ 无效的 JSON\n\n{error}"
            self.show_status("JSON 验证失败", success=False)
            return
        obj_type = type(data).__name__
        size = len(json.dumps(data, ensure_ascii=False))
        info = f"✅ 有效的 JSON\n\n类型：{obj_type}\n字符数：{size}"
        if isinstance(data, dict):
            info += f"\n键数量：{len(data)}"
        elif isinstance(data, list):
            info += f"\n元素数量：{len(data)}"
        self.output_area.value = info
        self.show_status("JSON 验证通过", success=True)

    def on_copy(self, e):
        result = (self.output_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_swap(self, e):
        """将输出内容移入输入"""
        result = (self.output_area.value or "").strip()
        if result:
            self.input_area.value = result
            self.output_area.value = ""
            self.show_status("已将输出移至输入", success=True)

    def on_clear(self, e):
        self.input_area.value = ""
        self.output_area.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    JSONFormatterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
