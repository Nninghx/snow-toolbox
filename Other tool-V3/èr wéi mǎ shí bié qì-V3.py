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


# 尝试导入解码库
HAS_PYZBAR = False
HAS_CV2 = False
HAS_PIL = False

try:
    from PIL import Image as PILImage
    HAS_PIL = True
except ImportError:
    pass

try:
    from pyzbar import pyzbar
    HAS_PYZBAR = True
except ImportError:
    pass

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    pass


def decode_qr_pyzbar(image_path: str) -> list[str]:
    """使用 pyzbar 解码二维码"""
    img = PILImage.open(image_path)
    decoded = pyzbar.decode(img)
    return [obj.data.decode('utf-8', errors='replace') for obj in decoded]


def decode_qr_cv2(image_path: str) -> list[str]:
    """使用 OpenCV 解码二维码"""
    detector = cv2.QRCodeDetector()
    img = cv2.imread(image_path)
    if img is None:
        return []

    # 尝试检测多个二维码
    retval, decoded_info, points, straight_qrcode = detector.detectAndDecodeMulti(img)
    if retval and decoded_info:
        return [info for info in decoded_info if info]

    # 回退到单个检测
    data, points, straight = detector.detectAndDecode(img)
    return [data] if data else []


class QRCodeReaderApp:
    """二维码识别器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self._current_image_path: str | None = None

        page.title = "二维码识别器"
        page.window.width = 700
        page.window.height = 720
        page.window.min_width = 560
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        # 图片预览
        self.preview_image = ft.Image(
            width=300,
            height=300,
            fit=ft.ImageFit.CONTAIN,
        )

        self.preview_container = ft.Container(
            content=self.preview_image,
            alignment=ft.alignment.center,
            padding=20,
            bgcolor=ft.Colors.WHITE,
            border_radius=12,
            border=ft.border.all(2, ft.Colors.GREY_300),
        )

        # 文件路径显示
        self.file_path_text = ft.Text("未选择文件", size=12, color=ft.Colors.BLUE_GREY_600,
                                       font_family=self.font_family)

        # 结果区域
        self.result_area = ft.TextField(
            label="识别结果",
            multiline=True,
            min_lines=4,
            max_lines=10,
            read_only=True,
            text_size=13,
            content_padding=10,
            border_radius=8,
            bgcolor=ft.Colors.GREY_50,
        )

        self.result_count_text = ft.Text("识别数量：0", size=13,
                                          weight=ft.FontWeight.BOLD,
                                          font_family=self.font_family)

        self.status_text = ft.Text("就绪", size=12, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)

        # 依赖信息
        deps = []
        if HAS_PYZBAR:
            deps.append("pyzbar ✓")
        else:
            deps.append("pyzbar ✗")
        if HAS_CV2:
            deps.append("OpenCV ✓")
        else:
            deps.append("OpenCV ✗")
        if HAS_PIL:
            deps.append("Pillow ✓")
        else:
            deps.append("Pillow ✗")

        self.dep_text = ft.Text(" | ".join(deps), size=11,
                                 color=ft.Colors.BLUE_GREY_500,
                                 font_family="Consolas")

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
        # 检查依赖
        if not HAS_PYZBAR and not HAS_CV2:
            warning = ft.Container(
                content=ft.Column([
                    ft.Icon(ft.Icons.WARNING_AMBER_ROUNDED, size=48, color=ft.Colors.ORANGE),
                    ft.Text("缺少依赖库", size=18, weight=ft.FontWeight.BOLD,
                            font_family=self.font_family),
                    ft.Text(
                        "本工具需要以下库之一：\n\n"
                        "方案1：pip install pyzbar Pillow\n"
                        "方案2：pip install opencv-python\n\n"
                        "安装后重启应用即可使用。",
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

        # 文件选择卡片
        btn_pick = ft.ElevatedButton(
            "选择图片", icon=ft.Icons.IMAGE,
            bgcolor=ft.Colors.BLUE_600, color=ft.Colors.WHITE,
            on_click=self.on_pick_file,
        )
        pick_row = ft.Row([
            btn_pick,
            self.file_path_text,
        ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        pick_card = self._make_card("选择图片", pick_row)

        # 预览卡片
        preview_card = self._make_card("图片预览", self.preview_container)

        # 按钮行
        btn_decode = ft.ElevatedButton(
            "识别二维码", icon=ft.Icons.QR_CODE_SCANNER,
            bgcolor=ft.Colors.GREEN_600, color=ft.Colors.WHITE,
            on_click=self.on_decode,
        )
        btn_copy = ft.OutlinedButton("复制结果", icon=ft.Icons.COPY_ALL,
                                      on_click=self.on_copy)
        btn_clear = ft.OutlinedButton("清空", icon=ft.Icons.CLEAR,
                                       on_click=self.on_clear)

        button_row = ft.Row([btn_decode, btn_copy, btn_clear], spacing=8, wrap=True)

        # 结果卡片
        result_header = ft.Row([
            ft.Text("识别结果", size=13, weight=ft.FontWeight.BOLD,
                    color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
            self.result_count_text,
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)

        result_container = ft.Container(
            content=ft.Column([result_header, self.result_area], spacing=8),
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

        # 状态栏
        status_bar = ft.Container(
            content=ft.Row([self.status_text, self.dep_text],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            padding=ft.Padding(12, 6, 12, 6),
            bgcolor=ft.Colors.WHITE,
            border=ft.Border(top=ft.BorderSide(1, ft.Colors.GREY_200)),
        )

        self.page.add(
            ft.Container(
                content=ft.Column([
                    pick_card,
                    preview_card,
                    button_row,
                    result_container,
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

    def on_pick_file(self, e):
        """选择图片文件"""
        def pick_result(result: ft.FilePickerResultEvent):
            if result.files:
                file_path = result.files[0].path
                self._current_image_path = file_path
                self.file_path_text.value = result.files[0].name

                # 加载预览
                try:
                    if HAS_PIL:
                        img = PILImage.open(file_path)
                        img.thumbnail((400, 400))
                        import io, base64
                        buf = io.BytesIO()
                        img.save(buf, format="PNG")
                        self.preview_image.src_base64 = base64.b64encode(buf.getvalue()).decode()
                    else:
                        self.preview_image.src = file_path
                except Exception:
                    self.preview_image.src = file_path

                self.show_status(f"已加载：{result.files[0].name}", success=True)

        picker = ft.FilePicker(on_result=pick_result)
        self.page.overlay.append(picker)
        picker.pick_files(
            allow_multiple=False,
            allowed_extensions=["png", "jpg", "jpeg", "bmp", "gif", "webp", "tiff"],
        )
        self.page.update()

    def on_decode(self, e):
        """识别二维码"""
        if not self._current_image_path:
            self.show_status("请先选择图片文件", success=False)
            return

        results = []
        errors = []

        # 尝试 pyzbar
        if HAS_PYZBAR:
            try:
                results = decode_qr_pyzbar(self._current_image_path)
                if results:
                    self._show_results(results, "pyzbar")
                    return
            except Exception as ex:
                errors.append(f"pyzbar 错误：{ex}")

        # 尝试 OpenCV
        if HAS_CV2:
            try:
                results = decode_qr_cv2(self._current_image_path)
                if results:
                    self._show_results(results, "OpenCV")
                    return
            except Exception as ex:
                errors.append(f"OpenCV 错误：{ex}")

        # 都没识别到
        if errors:
            self.result_area.value = "未能识别二维码\n\n" + "\n".join(errors)
        else:
            self.result_area.value = "未在图片中检测到二维码\n\n提示：请确保图片清晰且包含二维码"

        self.result_count_text.value = "识别数量：0"
        self.show_status("未检测到二维码", success=False)

    def _show_results(self, results: list[str], engine: str):
        """显示识别结果"""
        self.result_count_text.value = f"识别数量：{len(results)}（{engine}）"
        lines = []
        for i, text in enumerate(results, 1):
            lines.append(f"[{i}] {text}")
        self.result_area.value = "\n".join(lines)
        self.show_status(f"成功识别 {len(results)} 个二维码", success=True)

    def on_copy(self, e):
        result = (self.result_area.value or "").strip()
        if not result:
            self.show_status("没有可复制的结果", success=False)
            return
        self.page.set_clipboard(result)
        self.show_status("结果已复制到剪贴板", success=True)

    def on_clear(self, e):
        self._current_image_path = None
        self.file_path_text.value = "未选择文件"
        self.preview_image.src_base64 = ""
        self.preview_image.src = ""
        self.result_area.value = ""
        self.result_count_text.value = "识别数量：0"
        self.show_status("已清空", success=True)


def main(page: ft.Page):
    QRCodeReaderApp(page)


if __name__ == "__main__":
    ft.app(target=main)
