# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import importlib.util
import json
from datetime import datetime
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

PRIORITIES = {"高": ft.Colors.RED, "中": ft.Colors.ORANGE, "低": ft.Colors.GREEN}
DATA_FILE = "todo_data.json"


class TodoApp:
    """待办清单工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.tasks: list[dict] = []

        page.title = "待办清单"
        page.window.width = 680
        page.window.height = 720
        page.window.min_width = 540
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.task_field = ft.TextField(label="任务内容", width=260, text_size=13,
                                        content_padding=8, border_radius=8)
        self.priority_dd = ft.Dropdown(label="优先级", width=90, value="中",
                                        options=[ft.dropdown.Option(p) for p in PRIORITIES])
        self.due_field = ft.TextField(label="截止日期(YYYY-MM-DD)", width=150, text_size=13,
                                       content_padding=8, border_radius=8,
                                       value=datetime.now().strftime("%Y-%m-%d"))

        self.filter_dd = ft.Dropdown(label="筛选", width=100, value="全部",
                                      options=[ft.dropdown.Option("全部"), ft.dropdown.Option("未完成"),
                                                ft.dropdown.Option("已完成"), ft.dropdown.Option("高优先"),
                                                ft.dropdown.Option("中优先"), ft.dropdown.Option("低优先")],
                                      on_change=lambda e: self._refresh_display())

        self.task_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        self.stats_text = ft.Text("", size=12, font_family=self.font_family,
                                   color=ft.Colors.BLUE_GREY_600)

        self._load_data()
        self._build_ui()
        self._refresh_display()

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
        add_row = ft.Row([
            self.task_field, self.priority_dd, self.due_field,
            ft.ElevatedButton("添加", icon=ft.Icons.ADD, bgcolor=ft.Colors.BLUE_600,
                              color=ft.Colors.WHITE, on_click=self.on_add),
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
        input_card = self._make_card("添加任务", add_row)

        filter_row = ft.Row([
            self.filter_dd,
            ft.OutlinedButton("清除已完成", icon=ft.Icons.CLEANING_SERVICES,
                              on_click=self.on_clear_done),
        ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        filter_card = self._make_card("筛选", filter_row)

        stats_card = self._make_card("统计", self.stats_text)
        list_card = self._make_card("任务列表", ft.Container(self.task_list, height=300))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, filter_card, stats_card, list_card],
                                   spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    def _get_data_path(self):
        return get_project_root() / "Life Assistance-V3" / DATA_FILE

    def _load_data(self):
        path = self._get_data_path()
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    self.tasks = json.load(f)
            except (json.JSONDecodeError, IOError):
                self.tasks = []

    def _save_data(self):
        path = self._get_data_path()
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.tasks, f, ensure_ascii=False, indent=2)

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_add(self, e):
        text = (self.task_field.value or "").strip()
        if not text:
            self.show_status("请输入任务内容", success=False)
            return
        task = {
            "text": text,
            "priority": self.priority_dd.value,
            "due": (self.due_field.value or "").strip(),
            "done": False,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        self.tasks.append(task)
        self._save_data()
        self.task_field.value = ""
        self._refresh_display()
        self.show_status("任务已添加", success=True)

    def _toggle_task(self, index):
        if 0 <= index < len(self.tasks):
            self.tasks[index]["done"] = not self.tasks[index]["done"]
            self._save_data()
            self._refresh_display()
            self.page.update()

    def _delete_task(self, index):
        if 0 <= index < len(self.tasks):
            self.tasks.pop(index)
            self._save_data()
            self._refresh_display()
            self.page.update()

    def _move_task(self, index, direction):
        new_idx = index + direction
        if 0 <= new_idx < len(self.tasks):
            self.tasks[index], self.tasks[new_idx] = self.tasks[new_idx], self.tasks[index]
            self._save_data()
            self._refresh_display()
            self.page.update()

    def _refresh_display(self):
        filter_val = self.filter_dd.value if hasattr(self, 'filter_dd') else "全部"
        filtered = self.tasks
        if filter_val == "未完成":
            filtered = [t for t in self.tasks if not t["done"]]
        elif filter_val == "已完成":
            filtered = [t for t in self.tasks if t["done"]]
        elif filter_val in ("高优先", "中优先", "低优先"):
            p = filter_val.replace("优先", "")
            filtered = [t for t in self.tasks if t["priority"] == p]

        done = sum(1 for t in self.tasks if t["done"])
        self.stats_text.value = f"总计 {len(self.tasks)} 个任务，已完成 {done}，未完成 {len(self.tasks) - done}"

        self.task_list.controls.clear()
        for i, t in enumerate(filtered):
            real_idx = self.tasks.index(t)
            color = PRIORITIES.get(t["priority"], ft.Colors.GREY)
            text_deco = ft.TextDecoration.LINE_THROUGH if t["done"] else None
            text_color = ft.Colors.GREY_500 if t["done"] else ft.Colors.BLUE_GREY_800

            self.task_list.controls.append(ft.Container(
                content=ft.Row([
                    ft.Checkbox(value=t["done"], on_change=lambda e, idx=real_idx: self._toggle_task(idx)),
                    ft.Container(width=6, height=24, bgcolor=color, border_radius=3),
                    ft.Text(t["text"], size=13, font_family=self.font_family,
                            decoration=text_deco, color=text_color, width=200),
                    ft.Text(f"[{t['priority']}]", size=11, font_family=self.font_family, color=color, width=40),
                    ft.Text(t.get("due", ""), size=11, font_family=self.font_family, width=80),
                    ft.IconButton(ft.Icons.ARROW_UPWARD, icon_size=16,
                                  on_click=lambda e, idx=real_idx: self._move_task(idx, -1)),
                    ft.IconButton(ft.Icons.ARROW_DOWNWARD, icon_size=16,
                                  on_click=lambda e, idx=real_idx: self._move_task(idx, 1)),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=16, icon_color=ft.Colors.RED,
                                  on_click=lambda e, idx=real_idx: self._delete_task(idx)),
                ], spacing=4),
                padding=ft.Padding(4, 2, 4, 2),
                border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.GREY_200)),
            ))
        self.page.update()

    def on_clear_done(self, e):
        self.tasks = [t for t in self.tasks if not t["done"]]
        self._save_data()
        self._refresh_display()
        self.show_status("已清除所有已完成任务", success=True)


def main(page: ft.Page):
    TodoApp(page)


if __name__ == "__main__":
    ft.app(target=main)
