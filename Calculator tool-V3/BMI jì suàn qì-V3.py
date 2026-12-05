# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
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

BMI_CATEGORIES = [
    (18.5, "偏瘦", ft.Colors.BLUE_300, "体重偏低，建议加强营养摄入"),
    (24.0, "正常", ft.Colors.GREEN, "体重正常，请继续保持"),
    (28.0, "偏胖", ft.Colors.ORANGE, "体重偏高，建议适当运动"),
    (float('inf'), "肥胖", ft.Colors.RED, "体重过高，建议就医咨询"),
]


class BMICalculatorApp:
    """BMI计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "BMI 计算器"
        page.window.width = 580
        page.window.height = 640
        page.window.min_width = 460
        page.window.min_height = 520
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.height_field = ft.TextField(
            label="身高（cm）", width=200, value="170",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )
        self.weight_field = ft.TextField(
            label="体重（kg）", width=200, value="65",
            keyboard_type=ft.KeyboardType.NUMBER, text_size=14,
            content_padding=10, border_radius=8,
        )

        self.bmi_value = ft.Text("", size=40, weight=ft.FontWeight.BOLD,
                                  font_family=self.font_family, color=ft.Colors.BLUE_GREY_800)
        self.bmi_label = ft.Text("", size=16, weight=ft.FontWeight.BOLD, font_family=self.font_family)
        self.bmi_advice = ft.Text("", size=13, font_family=self.font_family, color=ft.Colors.BLUE_GREY_600)
        self.gauge_bar = ft.ProgressBar(value=0, width=360, height=18, color=ft.Colors.GREEN,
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
        input_row = ft.Row([self.height_field, self.weight_field], spacing=16,
                            alignment=ft.MainAxisAlignment.CENTER)
        btn_calc = ft.ElevatedButton(
            "计算 BMI", icon=ft.Icons.MONITOR_WEIGHT,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_calculate, style=ft.ButtonStyle(
                padding=ft.Padding(24, 12, 24, 12),
            ),
        )
        input_card = self._make_card("输入数据", ft.Column([input_row, btn_calc], spacing=12,
                                                              horizontal_alignment=ft.CrossAxisAlignment.CENTER))

        result_col = ft.Column([
            self.bmi_value,
            self.bmi_label,
            ft.Container(self.gauge_bar, padding=ft.Padding(0, 8, 0, 8)),
            self.bmi_advice,
        ], spacing=6, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        result_card = self._make_card("计算结果", result_col)

        # 参考范围卡片
        ref_rows = [
            ft.Row([ft.Text("BMI 范围", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=100),
                     ft.Text("分类", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family, width=80),
                     ft.Text("健康建议", size=12, weight=ft.FontWeight.BOLD, font_family=self.font_family)],
                    spacing=8),
        ]
        ranges = [
            ("< 18.5", "偏瘦", "增加营养摄入"),
            ("18.5 - 24", "正常", "保持良好习惯"),
            ("24 - 28", "偏胖", "适当运动"),
            ("≥ 28", "肥胖", "就医咨询"),
        ]
        for r, c, a in ranges:
            ref_rows.append(ft.Row([
                ft.Text(r, size=12, font_family=self.font_family, width=100),
                ft.Text(c, size=12, font_family=self.font_family, width=80),
                ft.Text(a, size=12, font_family=self.font_family),
            ], spacing=8))
        ref_card = self._make_card("参考范围（中国标准）", ft.Column(ref_rows, spacing=4))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, result_card, ref_card], spacing=10,
                                   scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_calculate(self, e):
        try:
            height = float(self.height_field.value)
            weight = float(self.weight_field.value)
            if height <= 0 or weight <= 0:
                raise ValueError
        except (ValueError, TypeError):
            self.show_status("请输入有效的身高和体重", success=False)
            return

        bmi = weight / (height / 100) ** 2
        self.bmi_value.value = f"{bmi:.1f}"

        for limit, label, color, advice in BMI_CATEGORIES:
            if bmi < limit:
                self.bmi_label.value = f"分类：{label}"
                self.bmi_label.color = color
                self.bmi_advice.value = advice
                self.gauge_bar.color = color
                # Map BMI to 0-1 range (capped at 40)
                self.gauge_bar.value = min(bmi / 40, 1.0)
                break

        self.page.update()


def main(page: ft.Page):
    BMICalculatorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
