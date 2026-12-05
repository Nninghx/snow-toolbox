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

CATEGORIES = ["餐饮", "交通", "购物", "娱乐", "住房", "其他"]
CATEGORY_COLORS = {
    "餐饮": ft.Colors.ORANGE_600, "交通": ft.Colors.BLUE_600,
    "购物": ft.Colors.PINK_600, "娱乐": ft.Colors.PURPLE_600,
    "住房": ft.Colors.GREEN_600, "其他": ft.Colors.GREY_600,
}
DATA_FILE = "ledger_data.json"


class LedgerApp:
    """记账本工具 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY
        self.records: list[dict] = []

        page.title = "记账本"
        page.window.width = 680
        page.window.height = 720
        page.window.min_width = 540
        page.window.min_height = 580
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.type_dd = ft.Dropdown(label="类型", width=100, value="支出",
                                    options=[ft.dropdown.Option("支出"), ft.dropdown.Option("收入")])
        self.amount_field = ft.TextField(label="金额", width=120, keyboard_type=ft.KeyboardType.NUMBER,
                                          text_size=13, content_padding=8, border_radius=8)
        self.category_dd = ft.Dropdown(label="分类", width=100, value="餐饮",
                                        options=[ft.dropdown.Option(c) for c in CATEGORIES])
        self.note_field = ft.TextField(label="备注", width=160, text_size=13,
                                        content_padding=8, border_radius=8)

        self.record_list = ft.Column(spacing=2, scroll=ft.ScrollMode.AUTO)
        self.summary_text = ft.Text("", size=13, font_family=self.font_family)
        self.chart_area = ft.Column(spacing=4)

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
            self.type_dd, self.amount_field, self.category_dd, self.note_field,
            ft.ElevatedButton("添加", icon=ft.Icons.ADD, bgcolor=ft.Colors.BLUE_600,
                              color=ft.Colors.WHITE, on_click=self.on_add),
        ], spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER, wrap=True)
        input_card = self._make_card("添加记录", add_row)

        summary_card = self._make_card("月度汇总", self.summary_text)
        chart_card = self._make_card("分类统计", self.chart_area)
        records_card = self._make_card("记录列表", ft.Container(self.record_list, height=240))

        self.page.add(
            ft.Container(
                content=ft.Column([input_card, summary_card, chart_card, records_card],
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
                    self.records = json.load(f)
            except (json.JSONDecodeError, IOError):
                self.records = []

    def _save_data(self):
        path = self._get_data_path()
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def show_status(self, message, success=True):
        self.page.snack_bar = ft.SnackBar(
            ft.Text(message, font_family=self.font_family),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
            open=True,
        )
        self.page.update()

    def on_add(self, e):
        try:
            amount = float(self.amount_field.value)
            if amount <= 0:
                raise ValueError
        except (ValueError, TypeError):
            self.show_status("请输入有效金额", success=False)
            return

        record = {
            "type": self.type_dd.value,
            "amount": amount,
            "category": self.category_dd.value,
            "note": (self.note_field.value or "").strip(),
            "date": datetime.now().strftime("%Y-%m-%d"),
        }
        self.records.append(record)
        self._save_data()
        self.amount_field.value = ""
        self.note_field.value = ""
        self._refresh_display()
        self.show_status("记录已添加", success=True)

    def _delete_record(self, index):
        if 0 <= index < len(self.records):
            self.records.pop(index)
            self._save_data()
            self._refresh_display()
            self.page.update()

    def _refresh_display(self):
        now = datetime.now()
        month_records = [r for r in self.records
                          if r.get("date", "").startswith(now.strftime("%Y-%m"))]

        income = sum(r["amount"] for r in month_records if r["type"] == "收入")
        expense = sum(r["amount"] for r in month_records if r["type"] == "支出")
        self.summary_text.value = (
            f"本月收入：¥{income:,.2f}  |  支出：¥{expense:,.2f}  |  "
            f"结余：¥{income - expense:,.2f}  |  共 {len(month_records)} 笔"
        )

        # 分类统计（简单柱状图）
        self.chart_area.controls.clear()
        cat_totals = {}
        for r in month_records:
            if r["type"] == "支出":
                cat_totals[r["category"]] = cat_totals.get(r["category"], 0) + r["amount"]

        max_val = max(cat_totals.values()) if cat_totals else 1
        for cat in CATEGORIES:
            val = cat_totals.get(cat, 0)
            ratio = val / max_val if max_val > 0 else 0
            color = CATEGORY_COLORS.get(cat, ft.Colors.GREY)
            self.chart_area.controls.append(ft.Row([
                ft.Text(cat, size=12, font_family=self.font_family, width=50),
                ft.Container(
                    ft.Container(width=max(ratio * 200, 2), height=16, bgcolor=color, border_radius=4),
                    width=210,
                ),
                ft.Text(f"¥{val:,.0f}", size=12, font_family=self.font_family),
            ], spacing=6))

        # 记录列表
        self.record_list.controls.clear()
        for i, r in enumerate(reversed(self.records[-50:])):
            real_idx = len(self.records) - 1 - i
            icon = ft.Icons.ARROW_UPWARD if r["type"] == "收入" else ft.Icons.ARROW_DOWNWARD
            color = ft.Colors.GREEN if r["type"] == "收入" else ft.Colors.RED
            self.record_list.controls.append(ft.Container(
                content=ft.Row([
                    ft.Icon(icon, size=16, color=color),
                    ft.Text(f"¥{r['amount']:,.2f}", size=12, weight=ft.FontWeight.BOLD,
                            font_family=self.font_family, color=color, width=80),
                    ft.Text(r["category"], size=11, font_family=self.font_family, width=50),
                    ft.Text(r.get("note", ""), size=11, font_family=self.font_family, width=120),
                    ft.Text(r["date"], size=11, font_family=self.font_family, width=80),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, icon_size=16, icon_color=ft.Colors.RED,
                                  on_click=lambda e, idx=real_idx: self._delete_record(idx)),
                ], spacing=4),
                padding=ft.Padding(4, 2, 4, 2),
                border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.GREY_200)),
            ))
        self.page.update()


def main(page: ft.Page):
    LedgerApp(page)


if __name__ == "__main__":
    ft.app(target=main)
