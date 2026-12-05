# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
from pathlib import Path
import os

def _resolve_base_class_path():
    """解析公共基类文件路径，打包后自动使用 .pyc 字节码"""
    base_py = Path(__file__).resolve().parent.parent / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        import importlib.util
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py

# 导入公共基类
import importlib.util
_base_spec = importlib.util.spec_from_file_location(
    "public_base_class",
    _resolve_base_class_path()
)
_base_module = importlib.util.module_from_spec(_base_spec)
_base_spec.loader.exec_module(_base_module)
PDFToolBase = _base_module.PDFToolBase
del _base_spec, _base_module

SUITS = ['♠', '♥', '♦', '♣']
SUIT_COLORS = {'♠': '#000', '♥': '#D32F2F', '♦': '#D32F2F', '♣': '#000'}
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']

CARD_W, CARD_H = 55, 75
CARD_OFFSET_HIDDEN = 18
CARD_OFFSET_VISIBLE = 22

class SpiderSolitaire:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("蜘蛛纸牌游戏")
        self.root.geometry("800x600")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.game_state = 'menu'
        self.setup_ui()

    def setup_ui(self):
        self.canvas = tk.Canvas(self.root, width=800, height=560, bg='#1B5E20')
        self.canvas.pack()
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack(pady=2)
        self.canvas.bind('<Button-1>', self.on_click)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_release)
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_text(400, 180, text="蜘 蛛 纸 牌", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(400, 240, text="简化版 · 单花色", font=(self.base.font_family, 14), fill='#C8E6C9')
        self.canvas.create_text(400, 280, text="将所有牌按 K→A 顺序排列即可消除", font=(self.base.font_family, 12), fill='#A5D6A7')
        btn = self.canvas.create_rectangle(320, 340, 480, 390, fill='#4CAF50', outline='#2E7D32', width=2, tags='start_btn')
        self.canvas.create_text(400, 365, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')

    def on_click(self, event):
        if self.game_state == 'menu':
            if 320 <= event.x <= 480 and 340 <= event.y <= 390:
                self.start_game()
            return
        if self.game_state == 'win':
            self.show_menu()
            return
        if self.game_state != 'playing':
            return
        # 检查发牌按钮
        if 700 <= event.x <= 790 and 530 <= event.y <= 555:
            self.deal_cards()
            return
        # 选择牌
        self.selected = None
        for col_idx in range(10):
            col = self.tableau[col_idx]
            cx = 10 + col_idx * 78
            for card_idx, card in enumerate(col):
                if not card['face_up']:
                    continue
                cy = 10 + self._card_y_offset(col, card_idx)
                if cx <= event.x <= cx + CARD_W and cy <= event.y <= cy + CARD_H:
                    self.selected = (col_idx, card_idx)
                    self.drag_start = (event.x, event.y)
                    self.drag_cards = col[card_idx:]
                    return

    def on_drag(self, event):
        pass  # 简化：不使用拖拽绘制

    def on_release(self, event):
        if self.game_state != 'playing' or self.selected is None:
            return
        src_col, src_idx = self.selected
        # 找目标列
        target_col = None
        for col_idx in range(10):
            cx = 10 + col_idx * 78
            if cx <= event.x <= cx + CARD_W:
                target_col = col_idx
                break
        if target_col is not None and target_col != src_col:
            self.try_move(src_col, src_idx, target_col)
        self.selected = None
        self.draw_game()

    def _card_y_offset(self, col, idx):
        offset = 0
        for i in range(idx):
            offset += CARD_OFFSET_VISIBLE if col[i]['face_up'] else CARD_OFFSET_HIDDEN
        return offset

    def start_game(self):
        self.game_state = 'playing'
        # 创建2副牌(单花色简化)
        deck = []
        for _ in range(2):
            for r in range(13):
                deck.append({'rank': r, 'suit': '♠', 'face_up': False})
        random.shuffle(deck)

        self.tableau = [[] for _ in range(10)]
        self.stock = []
        self.completed = 0

        # 发初始牌
        idx = 0
        for col in range(10):
            count = 6 if col < 4 else 5
            for i in range(count):
                card = deck[idx]
                card['face_up'] = (i == count - 1)
                self.tableau[col].append(card)
                idx += 1
        self.stock = deck[idx:]
        self.draw_game()

    def draw_game(self):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, 800, 560, fill='#1B5E20')
        for col_idx in range(10):
            col = self.tableau[col_idx]
            cx = 10 + col_idx * 78
            if not col:
                self.canvas.create_rectangle(cx, 10, cx+CARD_W, 10+CARD_H, outline='#4CAF50', dash=(4,4))
                continue
            for card_idx, card in enumerate(col):
                cy = 10 + self._card_y_offset(col, card_idx)
                if not card['face_up']:
                    self.canvas.create_rectangle(cx, cy, cx+CARD_W, cy+CARD_H, fill='#1565C0', outline='#0D47A1')
                    self.canvas.create_text(cx+CARD_W//2, cy+CARD_H//2, text="?", font=(self.base.font_family, 16), fill='#FFF')
                else:
                    color = SUIT_COLORS[card['suit']]
                    self.canvas.create_rectangle(cx, cy, cx+CARD_W, cy+CARD_H, fill='#FFFDE7', outline='#999')
                    rank_str = RANKS[card['rank']]
                    self.canvas.create_text(cx+12, cy+12, text=rank_str, font=(self.base.font_family, 10, 'bold'), fill=color)
                    self.canvas.create_text(cx+CARD_W//2, cy+CARD_H//2, text=card['suit'], font=(self.base.font_family, 18), fill=color)
                    # 高亮选中的牌
                    if self.selected and self.selected[0] == col_idx and card_idx >= self.selected[1]:
                        self.canvas.create_rectangle(cx, cy, cx+CARD_W, cy+CARD_H, outline='#FFD700', width=2)

        # 剩余牌堆
        stock_count = len(self.stock)
        if stock_count > 0:
            self.canvas.create_rectangle(700, 530, 790, 555, fill='#1565C0', outline='#0D47A1')
            self.canvas.create_text(745, 542, text=f"发牌({stock_count//10})", font=(self.base.font_family, 9), fill='#FFF')
        # 已完成
        self.canvas.create_text(50, 545, text=f"已完成: {self.completed}/8", font=(self.base.font_family, 11), fill='#FFF')
        self.info_var.set("点击选择牌，放到目标列上  |  按 K→A 顺序排列消除")

    def try_move(self, src_col, src_idx, dst_col):
        src = self.tableau[src_col]
        dst = self.tableau[dst_col]
        moving = src[src_idx:]
        # 检查移动的牌是否连续降序
        for i in range(len(moving) - 1):
            if moving[i]['rank'] != moving[i+1]['rank'] + 1:
                return
        # 检查目标列
        if not dst:
            pass  # 空列可放任意牌
        else:
            top = dst[-1]
            if not top['face_up'] or top['rank'] != moving[0]['rank'] + 1:
                return
        # 执行移动
        self.tableau[dst_col].extend(moving)
        self.tableau[src_col] = src[:src_idx]
        # 翻开源列顶牌
        if self.tableau[src_col] and not self.tableau[src_col][-1]['face_up']:
            self.tableau[src_col][-1]['face_up'] = True
        self.check_complete(dst_col)

    def check_complete(self, col_idx):
        col = self.tableau[col_idx]
        if len(col) < 13:
            return
        # 检查最后13张是否K→A
        bottom = col[-13:]
        if not all(c['face_up'] for c in bottom):
            return
        for i in range(13):
            if bottom[i]['rank'] != 12 - i:
                return
        # 消除
        self.tableau[col_idx] = col[:-13]
        self.completed += 1
        if self.tableau[col_idx] and not self.tableau[col_idx][-1]['face_up']:
            self.tableau[col_idx][-1]['face_up'] = True
        if self.completed == 8:
            self.game_state = 'win'
            self.canvas.create_rectangle(150, 200, 650, 360, fill='#333', outline='#FFD700', width=3)
            self.canvas.create_text(400, 250, text="🎉 恭喜通关！", font=(self.base.font_family, 28, 'bold'), fill='#FFD700')
            self.canvas.create_text(400, 310, text="点击任意位置返回菜单", font=(self.base.font_family, 14), fill='#FFF')

    def deal_cards(self):
        if len(self.stock) < 10:
            return
        # 所有列必须有牌才能发牌
        for col in self.tableau:
            if not col:
                return
        for i in range(10):
            card = self.stock.pop(0)
            card['face_up'] = True
            self.tableau[i].append(card)
        self.draw_game()


if __name__ == "__main__":
    root = tk.Tk()
    app = SpiderSolitaire(root)
    root.mainloop()
