# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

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


class BaseConverterApp:
    """进制转换器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "进制转换器"
        page.window.width = 750
        page.window.height = 720
        page.window.min_width = 580
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 输入进制选择
        self.input_base = ft.Dropdown(
            label="输入进制",
            value="10",
            options=[
                ft.dropdown.Option("2", text="二进制 (Binary)"),
                ft.dropdown.Option("8", text="八进制 (Octal)"),
                ft.dropdown.Option("10", text="十进制 (Decimal)"),
                ft.dropdown.Option("16", text="十六进制 (Hexadecimal)"),
            ],
            text_size=13,
            border_radius=8,
            width=200,
        )

        # 输入字段
        self.input_field = ft.TextField(
            label="输入数值",
            text_size=14,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要转换的数值...",
        )

        # 输出结果
        self.result_binary = ft.TextField(
            label="二进制 (Binary)", read_only=True, text_size=13,
            content_padding=10, border_radius=8, bgcolor=ft.Colors.GREY_50,
        )
        self.result_octal = ft.TextField(
            label="八进制 (Octal)", read_only=True, text_size=13,
            content_padding=10, border_radius=8, bgcolor=ft.Colors.GREY_50,
        )
        self.result_decimal = ft.TextField(
            label="十进制 (Decimal)", read_only=True, text_size=13,
            content_padding=10, border_radius=8, bgcolor=ft.Colors.GREY_50,
        )
        self.result_hex = ft.TextField(
            label="十六进制 (Hexadecimal)", read_only=True, text_size=13,
            content_padding=10, border_radius=8, bgcolor=ft.Colors.GREY_50,
        )

        # 二进制可视化
        self.bit_display = ft.Column(spacing=4, scroll=ft.ScrollMode.AUTO)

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
        input_row = ft.Row([self.input_base, ft.Expand(child=self.input_field)], spacing=12)
        input_card = self._make_card("输入数值", input_row)

        # 按钮行
        btn_convert = ft.ElevatedButton(
            "转换", icon=ft.Icons.SYNC_ALT,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_convert,
        )
        btn_copy_bin = ft.OutlinedButton("复制二进制", icon=ft.Icons.COPY,
                                          on_click=self.on_copy_binary)
        btn_copy_dec = ft.OutlinedButton("复制十进制", icon=ft.Icons.COPY,
                                          on_click=self.on_copy_decimal)
        btn_copy_hex = ft.OutlinedButton("复制十六进制", icon=ft.Icons.COPY,
                                          on_click=self.on_copy_hex)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_convert, btn_copy_bin, btn_copy_dec, btn_copy_hex, btn_clear], 
                            spacing=8, wrap=True)

        # 转换结果卡片
        results_col = ft.Column([
            self.result_binary,
            self.result_octal,
            self.result_decimal,
            self.result_hex,
        ], spacing=8)
        result_card = self._make_card("转换结果", results_col)

        # 二进制位可视化卡片
        bit_card = self._make_card("二进制位可视化", 
            ft.Container(
                content=self.bit_display,
                max_height=150,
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
                    input_card,
                    button_row,
                    result_card,
                    bit_card,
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

    def on_convert(self, e):
        """执行进制转换"""
        input_text = (self.input_field.value or "").strip()
        if not input_text:
            self.show_status("请输入要转换的数值", success=False)
            return

        base = int(self.input_base.value)

        try:
            # 转换为十进制整数
            decimal_val = int(input_text, base)

            # 转换为各进制
            self.result_binary.value = bin(decimal_val)[2:]  # 去掉 '0b' 前缀
            self.result_octal.value = oct(decimal_val)[2:]   # 去掉 '0o' 前缀
            self.result_decimal.value = str(decimal_val)
            self.result_hex.value = hex(decimal_val)[2:].upper()  # 去掉 '0x' 前缀并大写

            # 二进制位可视化
            self._update_bit_display(decimal_val)

            self.show_status("转换完成", success=True)

        except ValueError:
            self.show_status(f"输入不是有效的{self._get_base_name(base)}数值", success=False)
        except Exception as ex:
            self.show_status(f"转换失败：{ex}", success=False)

    def _get_base_name(self, base):
        """获取进制名称"""
        names = {2: "二进制", 8: "八进制", 10: "十进制", 16: "十六进制"}
        return names.get(base, f"{base}进制")

    def _update_bit_display(self, decimal_val):
        """更新二进制位可视化"""
        self.bit_display.controls.clear()

        if decimal_val == 0:
            self.bit_display.controls.append(
                ft.Text("0", size=16, font_family="Consolas", weight=ft.FontWeight.BOLD)
            )
            return

        # 获取二进制字符串
        binary_str = bin(decimal_val)[2:]
        
        # 如果位数太多，只显示前 32 位
        if len(binary_str) > 32:
            binary_str = binary_str[:32] + "..."

        # 按 4 位分组显示
        bits = []
        for i, bit in enumerate(binary_str):
            if i > 0 and i % 4 == 0:
                bits.append(ft.Text(" ", size=16, font_family="Consolas"))
            color = ft.Colors.BLUE_700 if bit == '1' else ft.Colors.GREY_500
            bits.append(ft.Text(bit, size=16, font_family="Consolas", 
                               weight=ft.FontWeight.BOLD, color=color))

        self.bit_display.controls.append(
            ft.Row(bits, spacing=2, wrap=True)
        )

        # 显示位数信息
        self.bit_display.controls.append(
            ft.Text(f"共 {len(bin(decimal_val)[2:])} 位", 
                   size=11, color=ft.Colors.BLUE_GREY_600, font_family=self.font_family)
        )

    def on_copy_binary(self, e):
        """复制二进制结果"""
        result = self.result_binary.value
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("二进制结果已复制", success=True)

    def on_copy_decimal(self, e):
        """复制十进制结果"""
        result = self.result_decimal.value
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("十进制结果已复制", success=True)

    def on_copy_hex(self, e):
        """复制十六进制结果"""
        result = self.result_hex.value
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("十六进制结果已复制", success=True)

    def on_clear(self, e):
        """清空"""
        self.input_field.value = ""
        self.result_binary.value = ""
        self.result_octal.value = ""
        self.result_decimal.value = ""
        self.result_hex.value = ""
        self.bit_display.controls.clear()
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    BaseConverterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
