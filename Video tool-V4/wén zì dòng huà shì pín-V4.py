# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import os
import json
import threading
import subprocess
import importlib.util
from pathlib import Path
from dataclasses import dataclass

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


# OpenCV 使用前必须设置的 FFmpeg 抓取选项（在任何 cv2 导入之前）
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'threads;1'

# 允许导入同目录下的 text_video_engine 子模块包
sys.path.insert(0, str(Path(__file__).resolve().parent))


class TextVideoApp:
    """文字动画视频生成器 - Flet GUI 主类"""

    def __init__(self):
        self.page = None
        self.font_family = APP_FONT_FAMILY

    def build(self, page: ft.Page):
        self.page = page
        page.title = "文字动画视频生成器"
        page.window.width = 1400
        page.window.height = 900
        page.window.center()
        page.padding = 16
        page.theme_mode = ft.ThemeMode.LIGHT

        # 设置窗口图标
        icon_path = get_project_root() / 'Image' / 'icon.ico'
        if icon_path.exists():
            page.window.icon = str(icon_path)

        # 三栏布局占位
        left_panel = ft.Container(
            content=ft.Text("文字输入区", font_family=self.font_family),
            width=280,
            padding=10,
            bgcolor=ft.Colors.GREY_100,
            border_radius=8,
        )

        center_panel = ft.Container(
            content=ft.Text("预览区", font_family=self.font_family),
            expand=True,
            padding=10,
            bgcolor=ft.Colors.GREY_50,
            border_radius=8,
        )

        right_panel = ft.Container(
            content=ft.Text("风格设置区", font_family=self.font_family),
            width=300,
            padding=10,
            bgcolor=ft.Colors.GREY_100,
            border_radius=8,
        )

        page.add(
            ft.Row(
                [left_panel, center_panel, right_panel],
                expand=True,
                spacing=12,
            )
        )


if __name__ == '__main__':
    app = TextVideoApp()
    ft.app(target=app.build)
