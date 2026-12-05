# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import io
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


# 尝试导入 qrcode 和 PIL
try:
    import qrcode
    import qrcode.constants
    from PIL import Image as PILImage
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


# 纠错级别映射
ERROR_CORRECTION_LEVELS = {
    "L (约7%恢复)": "ERROR_CORRECT_L",
    "M (约15%恢复)": "ERROR_CORRECT_M",
    "Q (约25%恢复)": "ERROR_CORRECT_Q",
    "H (约30%恢复)": "ERROR_CORRECT_H",
}


class QRCodeGeneratorApp:
    """二维码生成器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self._qr_image_data: bytes | None = None

        page.title = "二维码生成器"
        page.window.width = 700
        page.window.height = 780
        page.window.min_width = 560
        page.window.min_height = 620
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 文本输入
        self.text_field = ft.TextField(
            label="输入文本或 URL",
            multiline=True,
            min_lines=2,
            max_lines=4,
            text_size=13,
            content_padding=10,
            border_radius=8,
            hint_text="请输入要生成二维码的内容...",
        )

        # 尺寸选择
        self.size_combo = ft.Dropdown(
            label="图片尺寸",
            value="300",
            options=[
                ft.dropdown.Option("150"),
                ft.dropdown.Option("200"),
                ft.dropdown.Option("300"),
                ft.dropdown.Option("400"),
                ft.dropdown.Option("500"),
                ft.dropdown.Option("800"),
            ],
            text_size=13,
            border_radius=8,
            width=150,
        )

        # 纠错级别
        self.ec_combo = ft.Dropdown(
            label="纠错级别",
            value="M (约15%恢复)",
            options=[ft.dropdown.Option(k) for k in ERROR_CORRECTION_LEVELS.keys()],
            text_size=13,
            border_radius=8,
            width=200,
        )

        # 边框大小
        self.border_field = ft.TextField(
            label="边框宽度",
            value="4",
            text_size=13,
            content_padding=10,
            border_radius=8,
            width=100,
        )

        # 二维码显示
        self.qr_image = ft.Image(
            width=300,
            height=300,
            fit=ft.ImageFit.CONTAIN,
        )

        self.qr_container = ft.Container(
            content=self.qr_image,
            alignment=ft.alignment.center,
            padding=20,
            bgcolor=ft.Colors.WHITE,
            border_radius=12,
            border=ft.border.all(2, ft.Colors.GREY_300),
        )

        self.info_text = ft.Text("", size=12, color=ft.Colors.BLUE_GREY_600,
                                  font_family=self.font_family)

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
        if not HAS_QRCODE:
            # 缺少依赖提示
            warning = ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=48, color=ft.Colors.ORANGE),
                    ft.Text("缺少依赖库", size=18, weight=ft.FontWeight.BOLD,
                            font_family=self.font_family),
                    ft.Text(
                        "本工具需要 qrcode 和 Pillow 库。\n"
                        "请运行以下命令安装：\n\n"
                        "pip install qrcode[pil]",
                        size=14,
                        font_family="Consolas",
                        text_align=ft.TextAlign.CENTER,
                    ),
                ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
                padding=30,
                alignment=ft.alignment.center,
            )
            self.page.add(warning)
            return

        # 输入卡片
        input_card = self._make_card("输入内容", self.text_field)

        # 设置卡片
        settings_row = ft.Row([
            self.size_combo,
            self.ec_combo,
            self.border_field,
        ], spacing=12, wrap=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        settings_card = self._make_card("生成设置", settings_row)

        # 按钮行
        btn_generate = ft.ElevatedButton(
            "生成二维码", icon=ft.Icons.QR_CODE_2,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_generate,
        )
        btn_save = ft.OutlinedButton("保存图片", icon=ft.Icons.SAVE,
                                      on_click=self.on_save)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_generate, btn_save, btn_clear], spacing=8, wrap=True)

        # 预览卡片
        preview_card = self._make_card("二维码预览", self.qr_container)

        # 信息卡片
        info_card = self._make_card("信息", self.info_text)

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
                    settings_card,
                    button_row,
                    preview_card,
                    info_card,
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
        """生成二维码"""
        text = (self.text_field.value or "").strip()
        if not text:
            self.show_status("请输入要编码的内容", success=False)
            return

        try:
            size = int(self.size_combo.value or 300)
            ec_key = self.ec_combo.value or "M (约15%恢复)"
            ec_attr = ERROR_CORRECTION_LEVELS.get(ec_key, "ERROR_CORRECT_M")
            ec_level = getattr(qrcode.constants, ec_attr)

            try:
                border = int(self.border_field.value or 4)
            except ValueError:
                border = 4

            # 计算 box_size 使图片接近目标尺寸
            qr = qrcode.QRCode(
                version=None,  # 自动
                error_correction=ec_level,
                box_size=10,
                border=border,
            )
            qr.add_data(text)
            qr.make(fit=True)

            img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
            # 调整到目标尺寸
            img = img.resize((size, size), PILImage.NEAREST)

            # 转为字节
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            self._qr_image_data = buf.getvalue()

            # 显示
            self.qr_image.src_base64 = __import__('base64').b64encode(self._qr_image_data).decode()
            self.qr_image.width = min(size, 400)
            self.qr_image.height = min(size, 400)

            # 信息
            matrix_size = len(qr.modules)
            data_len = len(text.encode('utf-8'))
            self.info_text.value = (
                f"矩阵尺寸：{matrix_size}×{matrix_size}  |  "
                f"数据量：{data_len} 字节  |  "
                f"纠错级别：{ec_key.split('(')[0].strip()}  |  "
                f"图片尺寸：{size}×{size} px"
            )

            self.show_status("二维码生成成功", success=True)
        except Exception as ex:
            self.show_status(f"生成失败：{ex}", success=False)

    def on_save(self, e):
        """保存二维码图片"""
        if not self._qr_image_data:
            self.show_status("请先生成二维码", success=False)
            return

        def save_result(result: ft.FilePickerResultEvent):
            if result.path:
                try:
                    with open(result.path, "wb") as f:
                        f.write(self._qr_image_data)
                    self.show_status(f"已保存到：{result.path}", success=True)
                except Exception as ex:
                    self.show_status(f"保存失败：{ex}", success=False)

        dialog = ft.FilePicker(on_result=save_result)
        self.page.overlay.append(dialog)
        dialog.save_file(file_name="qrcode.png")
        self.page.update()

    def on_clear(self, e):
        self.text_field.value = ""
        self.qr_image.src_base64 = ""
        self._qr_image_data = None
        self.info_text.value = ""
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    QRCodeGeneratorApp(page)


if __name__ == "__main__":
    ft.app(target=main)
