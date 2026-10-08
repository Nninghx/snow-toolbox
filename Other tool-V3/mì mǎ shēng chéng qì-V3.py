# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import secrets
import string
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


# 易混淆字符集合
AMBIGUOUS_CHARS = 'il1LoO0'


def generate_password(length: int, use_upper: bool, use_lower: bool,
                      use_digits: bool, use_special: bool,
                      exclude_ambiguous: bool) -> str:
    """根据参数生成一个随机密码。"""
    pool = ''
    if use_upper:
        pool += string.ascii_uppercase
    if use_lower:
        pool += string.ascii_lowercase
    if use_digits:
        pool += string.digits
    if use_special:
        pool += '!@#$%^&*()-_=+[]{}|;:,.<>?'

    if not pool:
        return ''

    if exclude_ambiguous:
        pool = ''.join(c for c in pool if c not in AMBIGUOUS_CHARS)
        if not pool:
            return ''

    return ''.join(secrets.choice(pool) for _ in range(length))


def evaluate_strength(length: int, has_upper: bool, has_lower: bool,
                      has_digits: bool, has_special: bool) -> tuple[str, str]:
    """评估密码强度，返回 (等级名称, 颜色)。"""
    score = 0
    if length >= 8:
        score += 1
    if length >= 12:
        score += 1
    if length >= 16:
        score += 1
    if has_upper:
        score += 1
    if has_lower:
        score += 1
    if has_digits:
        score += 1
    if has_special:
        score += 1

    if score <= 2:
        return '弱', ft.Colors.RED
    elif score <= 4:
        return '中', ft.Colors.ORANGE
    elif score <= 5:
        return '强', ft.Colors.BLUE
    else:
        return '极强', ft.Colors.GREEN


class PasswordGeneratorApp:
    """密码生成器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.history: list[str] = []

        page.title = "密码生成器"
        page.window.width = 680
        page.window.height = 700
        page.window.min_width = 520
        page.window.min_height = 560
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 控件声明
        self.length_slider = ft.Slider(
            min=4, max=64, value=16, divisions=60,
            label="{value}",
            on_change=self._on_length_change,
        )
        self.length_display = ft.Text("16", size=14, weight=ft.FontWeight.BOLD,
                                       font_family=self.font_family)

        self.chk_upper = ft.Checkbox(value=True, label="大写字母 (A-Z)")
        self.chk_lower = ft.Checkbox(value=True, label="小写字母 (a-z)")
        self.chk_digits = ft.Checkbox(value=True, label="数字 (0-9)")
        self.chk_special = ft.Checkbox(value=False, label="特殊符号 (!@#$...)")
        self.chk_exclude = ft.Checkbox(value=True, label="排除易混淆字符 (i/l/1/L/o/0/O)")

        self.count_field = ft.TextField(
            value="5", label="生成数量", width=120, text_size=13,
            content_padding=8, border_radius=8,
            keyboard_type=ft.KeyboardType.NUMBER,
        )

        self.strength_text = ft.Text("强度：--", size=13, weight=ft.FontWeight.BOLD,
                                      font_family=self.font_family)
        self.strength_bar = ft.ProgressBar(value=0, width=200, color=ft.Colors.GREY_400)

        self.result_area = ft.TextField(
            label="生成结果", multiline=True, min_lines=6, max_lines=10,
            read_only=True, text_size=13,
            content_padding=10, border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        self._build_ui()
        self._update_strength()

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
            border=ft.Border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        # 长度设置卡片
        length_row = ft.Row([
            ft.Text("密码长度：", size=13, font_family=self.font_family),
            self.length_slider,
            self.length_display,
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        length_card = self._make_card("密码长度", length_row)

        # 字符集卡片
        charset_col = ft.Column([
            ft.Row([self.chk_upper, self.chk_lower], spacing=16),
            ft.Row([self.chk_digits, self.chk_special], spacing=16),
            self.chk_exclude,
        ], spacing=4)
        charset_card = self._make_card("字符集", charset_col)

        # 数量与强度卡片
        option_row = ft.Row([
            self.count_field,
            ft.Column([
                self.strength_text,
                self.strength_bar,
            ], spacing=4),
        ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        option_card = self._make_card("生成选项", option_row)

        # 按钮行
        btn_generate = ft.ElevatedButton(
            "生成密码", icon=ft.Icons.REFRESH,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_generate,
        )
        btn_copy = ft.OutlinedButton("复制全部", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy_all)
        btn_clear = ft.OutlinedButton("清空结果", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_generate, btn_copy, btn_clear], spacing=8, wrap=True)

        # 结果卡片
        result_card = self._make_card("生成结果", self.result_area)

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
                    length_card,
                    charset_card,
                    option_card,
                    button_row,
                    result_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12,
                expand=True,
            ),
        )
        self.page.add(status_bar)

    def _on_length_change(self, e):
        self.length_display.value = str(int(self.length_slider.value))
        self._update_strength()
        self.page.update()

    def _update_strength(self):
        """更新密码强度指示器。"""
        length = int(self.length_slider.value)
        label, color = evaluate_strength(
            length, self.chk_upper.value, self.chk_lower.value,
            self.chk_digits.value, self.chk_special.value,
        )
        self.strength_text.value = f"强度：{label}"
        self.strength_text.color = color
        self.strength_bar.color = color

        # 进度条比例：弱=0.25, 中=0.5, 强=0.75, 极强=1.0
        ratio = {'弱': 0.25, '中': 0.5, '强': 0.75, '极强': 1.0}.get(label, 0.25)
        self.strength_bar.value = ratio

    def _get_checked_options(self) -> tuple[bool, bool, bool, bool]:
        return (self.chk_upper.value, self.chk_lower.value,
                self.chk_digits.value, self.chk_special.value)

    def _validate_options(self) -> bool:
        """检查是否至少选择了一种字符集。"""
        if not any(self._get_checked_options()):
            self.show_status("请至少选择一种字符集", success=False)
            return False
        return True

    def show_status(self, message, success=True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_generate(self, e):
        if not self._validate_options():
            return

        length = int(self.length_slider.value)
        use_upper, use_lower, use_digits, use_special = self._get_checked_options()
        exclude_ambiguous = self.chk_exclude.value

        try:
            count = max(1, min(20, int(self.count_field.value or '5')))
        except ValueError:
            count = 5

        passwords = []
        for _ in range(count):
            pwd = generate_password(length, use_upper, use_lower,
                                    use_digits, use_special, exclude_ambiguous)
            if pwd:
                passwords.append(pwd)

        if not passwords:
            self.show_status("无法生成密码，请检查字符集设置", success=False)
            return

        self.result_area.value = '\n'.join(passwords)
        self.history.extend(passwords)
        self._update_strength()
        self.show_status(f"已生成 {len(passwords)} 个密码", success=True)

    def on_copy_all(self, e):
        result = (self.result_area.value or '').strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        self.result_area.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    PasswordGeneratorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
