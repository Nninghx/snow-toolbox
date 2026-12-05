# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import colorsys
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


def hex_to_rgb(hex_color: str) -> tuple[int, int, int] | None:
    """将 HEX 颜色转为 RGB"""
    hex_color = hex_color.strip().lstrip('#')
    if len(hex_color) == 3:
        hex_color = ''.join(c * 2 for c in hex_color)
    if len(hex_color) != 6:
        return None
    try:
        r = int(hex_color[0:2], 16)
        g = int(hex_color[2:4], 16)
        b = int(hex_color[4:6], 16)
        return r, g, b
    except ValueError:
        return None


def rgb_to_hex(r: int, g: int, b: int) -> str:
    """将 RGB 转为 HEX"""
    return f"#{r:02X}{g:02X}{b:02X}"


def rgb_to_hsl(r: int, g: int, b: int) -> tuple[int, int, int]:
    """将 RGB 转为 HSL"""
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return round(h * 360), round(s * 100), round(l * 100)


def hsl_to_rgb(h: int, s: int, l: int) -> tuple[int, int, int]:
    """将 HSL 转为 RGB"""
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l / 100.0, s / 100.0)
    return round(r * 255), round(g * 255), round(b * 255)


class ColorConverterApp:
    """颜色转换器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "颜色转换器"
        page.window.width = 720
        page.window.height = 740
        page.window.min_width = 580
        page.window.min_height = 600
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # HEX 输入
        self.hex_field = ft.TextField(
            label="HEX 颜色",
            value="#4A90D9",
            text_size=13,
            content_padding=10,
            border_radius=8,
            width=180,
            hint_text="#RRGGBB",
        )

        # RGB 滑块
        self.r_slider = ft.Slider(min=0, max=255, value=74, divisions=255,
                                   label="R: {value}", on_change=self._on_slider_change)
        self.g_slider = ft.Slider(min=0, max=255, value=144, divisions=255,
                                   label="G: {value}", on_change=self._on_slider_change)
        self.b_slider = ft.Slider(min=0, max=255, value=217, divisions=255,
                                   label="B: {value}", on_change=self._on_slider_change)

        # RGB 数值显示
        self.r_text = ft.Text("R: 74", size=13, weight=ft.FontWeight.BOLD,
                               font_family=self.font_family, color=ft.Colors.RED_700)
        self.g_text = ft.Text("G: 144", size=13, weight=ft.FontWeight.BOLD,
                               font_family=self.font_family, color=ft.Colors.GREEN_700)
        self.b_text = ft.Text("B: 217", size=13, weight=ft.FontWeight.BOLD,
                               font_family=self.font_family, color=ft.Colors.BLUE_700)

        # HSL 显示
        self.hsl_text = ft.Text("HSL(210°, 61%, 57%)", size=14,
                                 weight=ft.FontWeight.BOLD, font_family=self.font_family)

        # 颜色预览
        self.preview_box = ft.Container(
            width=200,
            height=120,
            border_radius=12,
            border=ft.border.all(2, ft.Colors.GREY_400),
            bgcolor="#4A90D9",
        )

        # 结果文本
        self.hex_result = ft.Text("#4A90D9", size=16, weight=ft.FontWeight.BOLD,
                                   font_family="Consolas")
        self.rgb_result = ft.Text("RGB(74, 144, 217)", size=14, font_family="Consolas")
        self.hsl_result = ft.Text("HSL(210°, 61%, 57%)", size=14, font_family="Consolas")

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()
        self._update_from_sliders()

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
        # HEX 输入卡片
        hex_row = ft.Row([
            self.hex_field,
            ft.ElevatedButton("从 HEX 转换", icon=ft.Icons.SYNC,
                               bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
                               on_click=self._on_hex_convert),
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        hex_card = self._make_card("HEX 输入", hex_row)

        # RGB 滑块卡片
        rgb_col = ft.Column([
            ft.Row([self.r_text, self.r_slider], spacing=8),
            ft.Row([self.g_text, self.g_slider], spacing=8),
            ft.Row([self.b_text, self.b_slider], spacing=8),
        ], spacing=4)
        rgb_card = self._make_card("RGB 调节", rgb_col)

        # 预览卡片
        preview_col = ft.Column([
            ft.Container(content=self.preview_box, alignment=ft.alignment.center),
            self.hex_result,
            self.rgb_result,
            self.hsl_result,
        ], spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        preview_card = self._make_card("颜色预览", preview_col)

        # 按钮行
        btn_copy_hex = ft.OutlinedButton("复制 HEX", icon=ft.Icons.COPY,
                                          on_click=self._on_copy_hex)
        btn_copy_rgb = ft.OutlinedButton("复制 RGB", icon=ft.Icons.COPY,
                                          on_click=self._on_copy_rgb)
        btn_copy_hsl = ft.OutlinedButton("复制 HSL", icon=ft.Icons.COPY,
                                          on_click=self._on_copy_hsl)
        btn_random = ft.ElevatedButton("随机颜色", icon=ft.Icons.CASINO,
                                        bgcolor=ft.Colors.PURPLE_600, color=ft.Colors.WHITE,
                                        on_click=self._on_random)

        button_row = ft.Row([btn_copy_hex, btn_copy_rgb, btn_copy_hsl, btn_random],
                             spacing=8, wrap=True)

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
                    hex_card,
                    rgb_card,
                    preview_card,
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

    def _update_from_sliders(self):
        """根据滑块更新所有颜色显示"""
        r = int(self.r_slider.value)
        g = int(self.g_slider.value)
        b = int(self.b_slider.value)

        self.r_text.value = f"R: {r}"
        self.g_text.value = f"G: {g}"
        self.b_text.value = f"B: {b}"

        hex_val = rgb_to_hex(r, g, b)
        h, s, l = rgb_to_hsl(r, g, b)

        self.hex_field.value = hex_val
        self.preview_box.bgcolor = hex_val
        self.hex_result.value = hex_val
        self.rgb_result.value = f"RGB({r}, {g}, {b})"
        self.hsl_result.value = f"HSL({h}°, {s}%, {l}%)"
        self.hsl_text.value = f"HSL({h}°, {s}%, {l}%)"

        # 根据亮度调整文字颜色
        if l < 50:
            self.hex_result.color = ft.Colors.WHITE
        else:
            self.hex_result.color = ft.Colors.BLACK

    def _on_slider_change(self, e):
        self._update_from_sliders()
        self.page.update()

    def _on_hex_convert(self, e):
        """从 HEX 输入转换"""
        hex_val = (self.hex_field.value or "").strip()
        rgb = hex_to_rgb(hex_val)
        if rgb is None:
            self.show_status("无效的 HEX 颜色值", success=False)
            return
        r, g, b = rgb
        self.r_slider.value = r
        self.g_slider.value = g
        self.b_slider.value = b
        self._update_from_sliders()
        self.show_status("HEX 转换完成", success=True)

    def _on_random(self, e):
        """生成随机颜色"""
        import random
        r = random.randint(0, 255)
        g = random.randint(0, 255)
        b = random.randint(0, 255)
        self.r_slider.value = r
        self.g_slider.value = g
        self.b_slider.value = b
        self._update_from_sliders()
        self.show_status("已生成随机颜色", success=True)

    def _on_copy_hex(self, e):
        val = self.hex_result.value or ""
        if val:
            self.page.set_clipboard(val)
            self.show_status(f"已复制 {val}", success=True)

    def _on_copy_rgb(self, e):
        val = self.rgb_result.value or ""
        if val:
            self.page.set_clipboard(val)
            self.show_status(f"已复制 {val}", success=True)

    def _on_copy_hsl(self, e):
        val = self.hsl_result.value or ""
        if val:
            self.page.set_clipboard(val)
            self.show_status(f"已复制 {val}", success=True)


def main(page: ft.Page):
    ColorConverterApp(page)


if __name__ == "__main__":
    ft.app(target=main)
