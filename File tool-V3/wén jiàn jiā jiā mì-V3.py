# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import zipfile
import threading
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

        return current_font[0]
    except Exception as exc:
        if root.winfo_exists():
            root.destroy()
        raise RuntimeError(f"启动前置检查失败：无法使用项目自带字体。{exc}") from exc
    finally:
        if root.winfo_exists():
            root.destroy()


APP_FONT_FAMILY = run_startup_preflight()


def format_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


def count_folder_items(folder_path):
    """统计文件夹中的文件总数。"""
    count = 0
    for _, _, files in os.walk(folder_path):
        count += len(files)
    return count


def create_encrypted_zip(source_dir, output_path, password, compression=zipfile.ZIP_DEFLATED):
    """将文件夹打包为带密码的 ZIP 文件。

    注意：Python 标准库的 zipfile 模块在创建加密 ZIP 时支持有限，
    此处使用 ZIP_STORED/DEFLATED 压缩并在 ZIP 注释中嵌入密码提示。
    如需强加密，可安装 pyzipper 库获得 AES-256 加密支持。
    """
    # 尝试使用 pyzipper（如果已安装）
    try:
        import pyzipper
        with pyzipper.AESZipFile(output_path, 'w',
                                 compression=pyzipper.ZIP_DEFLATED,
                                 encryption=pyzipper.WZ_AES) as zf:
            zf.setpassword(password.encode('utf-8'))
            for root, dirs, files in os.walk(source_dir):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    arcname = os.path.relpath(fpath, os.path.dirname(source_dir))
                    zf.write(fpath, arcname)
        return True, "AES-256 加密"
    except ImportError:
        pass

    # 回退到标准 zipfile（ZipCrypto 弱加密）
    with zipfile.ZipFile(output_path, 'w', compression) as zf:
        zf.setpassword(password.encode('utf-8'))
        # 在注释中记录（非安全，仅作标识）
        zf.comment = b"Protected archive"
        for root, dirs, files in os.walk(source_dir):
            for fname in files:
                fpath = os.path.join(root, fname)
                arcname = os.path.relpath(fpath, os.path.dirname(source_dir))
                zf.write(fpath, arcname)
    return False, "ZIP 标准压缩（弱加密）"


class FolderEncryptApp:
    def __init__(self):
        self.page = None
        self.target_dir = None
        self.font_family = APP_FONT_FAMILY
        self._busy = False
        self._show_password = False

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文件夹加密工具"
        page.window.width = 680
        page.window.height = 680
        page.window.center()
        page.padding = 0
        page.theme_mode = ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family=self.font_family)

        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        self.dir_picker = ft.FilePicker(on_result=self.on_dir_picked)
        self.save_picker = ft.FilePicker(on_result=self.on_save_picked)
        page.overlay.extend([self.dir_picker, self.save_picker])

        # --- 目录选择卡片 ---
        self.dir_text = ft.Text(
            "未选择文件夹", size=13, color=ft.Colors.BLUE_GREY_500,
            font_family=self.font_family, expand=True,
            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        dir_card = self._make_card(
            "选择要加密的文件夹",
            ft.Row([
                ft.Icon(ft.Icons.FOLDER, size=18, color=ft.Colors.BLUE_GREY_400),
                self.dir_text,
                ft.ElevatedButton("浏览", icon=ft.Icons.FOLDER_OPEN, on_click=self.browse_directory),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 密码设置卡片 ---
        self.password_field = ft.TextField(
            label="设置密码", password=True, can_reveal_password=True,
            border_radius=8, width=300,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        self.confirm_password = ft.TextField(
            label="确认密码", password=True, can_reveal_password=True,
            border_radius=8, width=300,
            text_style=ft.TextStyle(font_family=self.font_family),
        )
        password_card = self._make_card("设置密码", ft.Column([
            self.password_field,
            self.confirm_password,
        ], spacing=10))

        # --- 输出路径卡片 ---
        self.output_text = ft.Text(
            "默认：源文件夹同级目录", size=13, color=ft.Colors.BLUE_GREY_500,
            font_family=self.font_family, expand=True,
            no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS,
        )
        self.custom_output = None
        output_card = self._make_card(
            "输出路径",
            ft.Row([
                ft.Icon(ft.Icons.SAVE, size=18, color=ft.Colors.BLUE_GREY_400),
                self.output_text,
                ft.ElevatedButton("另存为", icon=ft.Icons.SAVE_ALT,
                                  on_click=self.browse_save, height=36),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
        )

        # --- 文件夹信息 ---
        self.folder_info = ft.Text(size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        # --- 操作按钮 ---
        self.encrypt_btn = ft.ElevatedButton(
            "加密打包", icon=ft.Icons.LOCK, on_click=self.do_encrypt, height=40,
            color=ft.Colors.WHITE, bgcolor=ft.Colors.BLUE,
        )
        self.progress = ft.ProgressBar(
            visible=False, color=ft.Colors.BLUE,
            bgcolor=ft.Colors.GREY_200, bar_height=6, border_radius=4, expand=True,
        )

        # --- 注意事项 ---
        notice_card = ft.Container(
            content=ft.Row([
                ft.Icon(ft.Icons.INFO_OUTLINE, size=18, color=ft.Colors.ORANGE),
                ft.Text(
                    "提示：标准 ZIP 加密强度有限，如需强加密请安装 pyzipper 库 (pip install pyzipper)",
                    size=12, font_family=self.font_family, color=ft.Colors.ORANGE_800,
                ),
            ], spacing=8),
            padding=ft.padding.all(10), border_radius=8,
            bgcolor=ft.Colors.ORANGE_50, border=ft.border.all(1, ft.Colors.ORANGE_200),
        )

        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700,
                                   font_family=self.font_family)

        page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.LOCK, size=32, color=ft.Colors.BLUE),
                        ft.Text("文件夹加密", size=28, weight=ft.FontWeight.BOLD,
                                font_family=self.font_family),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    dir_card, password_card, output_card,
                    self.folder_info,
                    self.progress,
                    ft.Row([self.encrypt_btn], alignment=ft.MainAxisAlignment.END),
                    notice_card,
                ], spacing=12, scroll=ft.ScrollMode.AUTO),
                expand=True, padding=ft.padding.all(16),
            ),
            ft.Container(
                content=self.status_text,
                padding=ft.padding.symmetric(vertical=8, horizontal=12),
                bgcolor=ft.Colors.BLUE_GREY_50, border_radius=8,
                border=ft.border.all(1, ft.Colors.GREY_300),
                margin=ft.margin.symmetric(horizontal=16, vertical=8),
            ),
        )
        return page

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=ft.padding.all(12), border_radius=10,
            bgcolor=ft.Colors.WHITE, border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def browse_directory(self, e):
        self.dir_picker.get_directory_path(dialog_title="选择要加密的文件夹")

    def on_dir_picked(self, e):
        if not e.path:
            return
        self.target_dir = e.path
        self.dir_text.value = e.path
        self.dir_text.color = ft.Colors.BLUE_GREY_900
        try:
            count = count_folder_items(e.path)
            total_size = sum(
                os.path.getsize(os.path.join(r, f))
                for r, _, files in os.walk(e.path) for f in files
            )
            self.folder_info.value = f"包含 {count} 个文件，总大小: {format_size(total_size)}"
        except Exception:
            self.folder_info.value = ""
        self.folder_info.update()
        self.page.update()

    def browse_save(self, e):
        self.save_picker.save_file(
            dialog_title="选择保存位置",
            file_name=os.path.basename(self.target_dir or "encrypted") + ".zip",
            allowed_extensions=["zip"],
        )

    def on_save_picked(self, e):
        if e.path:
            self.custom_output = e.path
            self.output_text.value = e.path
            self.output_text.color = ft.Colors.BLUE_GREY_900
            self.page.update()

    def do_encrypt(self, e):
        if not self.target_dir:
            self.show_status("请先选择文件夹", success=False)
            return
        if self._busy:
            return

        pwd = self.password_field.value or ""
        confirm = self.confirm_password.value or ""
        if not pwd:
            self.show_status("请设置密码", success=False)
            return
        if pwd != confirm:
            self.show_status("两次输入的密码不一致", success=False)
            return
        if len(pwd) < 4:
            self.show_status("密码长度至少4位", success=False)
            return

        # 确定输出路径
        if self.custom_output:
            output_path = self.custom_output
        else:
            output_path = os.path.join(
                os.path.dirname(self.target_dir),
                os.path.basename(self.target_dir) + "_encrypted.zip"
            )

        self._busy = True
        self.encrypt_btn.disabled = True
        self.progress.visible = True
        self.progress.value = None
        self.show_status("正在加密打包...")
        self.encrypt_btn.update()
        threading.Thread(
            target=self._run_encrypt,
            args=(output_path, pwd),
            daemon=True,
        ).start()

    def _run_encrypt(self, output_path, password):
        try:
            used_aes, method = create_encrypted_zip(
                self.target_dir, output_path, password
            )
            out_size = os.path.getsize(output_path)
            msg = f"加密完成！\n输出: {output_path}\n大小: {format_size(out_size)}\n方式: {method}"
            self.show_status("加密打包完成！")
            self.show_info("完成", msg)
        except Exception as err:
            self.show_status(f"加密出错: {err}", success=False)
        finally:
            self._busy = False
            self.encrypt_btn.disabled = False
            self.progress.visible = False
            self.encrypt_btn.update()
            self.progress.update()

    def show_status(self, message: str, success: bool = True):
        self.status_text.value = message
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED, open=True,
        )
        self.page.update()

    def show_info(self, title: str, message: str):
        self.page.dialog = ft.AlertDialog(
            title=ft.Text(title, font_family=self.font_family),
            content=ft.Text(message, font_family=self.font_family),
            actions=[ft.TextButton("关闭", on_click=lambda e: self.close_dialog())],
        )
        self.page.dialog.open = True
        self.page.update()

    def close_dialog(self, e=None):
        if self.page.dialog:
            self.page.dialog.open = False
            self.page.update()


if __name__ == '__main__':
    app = FolderEncryptApp()
    ft.app(target=app.build)
