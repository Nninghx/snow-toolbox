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
SUIT_COLORS = {'♠': '#000', '♣': '#000', '♥': '#D32F2F', '♦': '#D32F2F'}
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
CARD_W, CARD_H = 60, 85

class BlackjackGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("21点游戏")
        self.root.geometry("800x600")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 780, 540
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#1B5E20')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.chips = 1000
        self.game_state = 'menu'
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1B5E20')
        self.canvas.create_text(self.W//2, 140, text="21 点", font=(self.base.font_family, 48, 'bold'), fill='#FFD700')
        self.canvas.create_text(self.W//2, 210, text="Blackjack", font=(self.base.font_family, 18), fill='#C8E6C9')
        self.canvas.create_text(self.W//2, 260, text=f"筹码: {self.chips}", font=(self.base.font_family, 16), fill='#FFF')
        self.canvas.create_text(self.W//2, 300, text="庄家 16 点及以下必须补牌", font=(self.base.font_family, 12), fill='#A5D6A7')

        # 下注选择
        self.canvas.create_text(self.W//2, 350, text="选择下注金额:", font=(self.base.font_family, 14), fill='#FFF')
        for i, bet in enumerate([50, 100, 200]):
            x = 260 + i * 130
            self.canvas.create_rectangle(x-45, 375, x+45, 415, fill='#FF9800', outline='#E65100', width=2)
            self.canvas.create_text(x, 395, text=f"{bet}", font=(self.base.font_family, 14, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._bet_click)

    def _bet_click(self, event):
        for i, bet in enumerate([50, 100, 200]):
            x = 260 + i * 130
            if x-45 <= event.x <= x+45 and 375 <= event.y <= 415:
                if bet > self.chips:
                    return
                self.bet = bet
                self.start_round()
                return

    def create_deck(self):
        deck = []
        for s in SUITS:
            for r_idx, r in enumerate(RANKS):
                deck.append({'rank': r, 'rank_idx': r_idx, 'suit': s})
        random.shuffle(deck)
        return deck

    def card_value(self, card):
        if card['rank_idx'] >= 10:  # J, Q, K
            return 10
        if card['rank_idx'] == 0:  # A
            return 11
        return card['rank_idx'] + 1

    def hand_value(self, hand):
        total = sum(self.card_value(c) for c in hand)
        aces = sum(1 for c in hand if c['rank_idx'] == 0)
        while total > 21 and aces > 0:
            total -= 10
            aces -= 1
        return total

    def start_round(self):
        self.canvas.unbind('<Button-1>')
        self.game_state = 'playing'
        self.deck = self.create_deck()
        self.player_hand = [self.deck.pop(), self.deck.pop()]
        self.dealer_hand = [self.deck.pop(), self.deck.pop()]
        self.chips -= self.bet
        self.player_stood = False
        self.dealer_hidden = True
        self.message = ""
        self.draw_game()

    def draw_game(self):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1B5E20')

        # 庄家
        self.canvas.create_text(self.W//2, 25, text=f"庄 家", font=(self.base.font_family, 14, 'bold'), fill='#FFF')
        dealer_show = self.dealer_hand if not self.dealer_hidden else [self.dealer_hand[0]]
        dealer_val = self.hand_value(dealer_show) if not self.dealer_hidden else self.card_value(self.dealer_hand[0])
        val_text = f"({dealer_val})" if not self.dealer_hidden else f"({self.card_value(self.dealer_hand[0])}+?)"
        self.canvas.create_text(self.W//2, 45, text=val_text, font=(self.base.font_family, 11), fill='#C8E6C9')
        self._draw_cards(dealer_show, self.W//2, 65, hide_next=self.dealer_hidden)

        # 玩家
        py = 280
        p_val = self.hand_value(self.player_hand)
        self.canvas.create_text(self.W//2, py - 20, text=f"你 ({p_val})", font=(self.base.font_family, 14, 'bold'), fill='#FFF')
        self._draw_cards(self.player_hand, self.W//2, py)

        # 操作按钮
        if self.game_state == 'playing' and not self.player_stood:
            # 要牌
            self.canvas.create_rectangle(250, 440, 370, 480, fill='#4CAF50', outline='#2E7D32', width=2)
            self.canvas.create_text(310, 460, text="要牌 (Hit)", font=(self.base.font_family, 13, 'bold'), fill='white')
            # 停牌
            self.canvas.create_rectangle(410, 440, 530, 480, fill='#F44336', outline='#C62828', width=2)
            self.canvas.create_text(470, 460, text="停牌 (Stand)", font=(self.base.font_family, 13, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._action_click)

        # 筹码
        self.canvas.create_text(self.W - 10, self.H - 15, text=f"筹码: {self.chips}  下注: {self.bet}",
                                 font=(self.base.font_family, 12), fill='#FFF', anchor='e')

        # 消息
        if self.message:
            self.canvas.create_text(self.W//2, 400, text=self.message,
                                     font=(self.base.font_family, 20, 'bold'), fill='#FFD700')

        self.info_var.set("要牌或停牌  |  尽量接近21点但不超过")

    def _draw_cards(self, hand, cx, cy, hide_next=False):
        total_w = len(hand) * (CARD_W + 8) + (CARD_W + 8 if hide_next else 0)
        sx = cx - total_w // 2
        for i, card in enumerate(hand):
            x = sx + i * (CARD_W + 8)
            color = SUIT_COLORS[card['suit']]
            self.canvas.create_rectangle(x, cy, x + CARD_W, cy + CARD_H, fill='#FFFDE7', outline='#999', width=1)
            self.canvas.create_text(x + 12, cy + 14, text=card['rank'], font=(self.base.font_family, 11, 'bold'), fill=color)
            self.canvas.create_text(x + CARD_W//2, cy + CARD_H//2 + 5, text=card['suit'],
                                     font=(self.base.font_family, 22), fill=color)
        if hide_next:
            x = sx + len(hand) * (CARD_W + 8)
            self.canvas.create_rectangle(x, cy, x + CARD_W, cy + CARD_H, fill='#1565C0', outline='#0D47A1')
            self.canvas.create_text(x + CARD_W//2, cy + CARD_H//2, text="?", font=(self.base.font_family, 20, 'bold'), fill='#FFF')

    def _action_click(self, event):
        if self.game_state != 'playing':
            return
        if 250 <= event.x <= 370 and 440 <= event.y <= 480:
            self.hit()
        elif 410 <= event.x <= 530 and 440 <= event.y <= 480:
            self.stand()

    def hit(self):
        self.player_hand.append(self.deck.pop())
        val = self.hand_value(self.player_hand)
        if val > 21:
            self.message = "爆牌了！你输了"
            self.dealer_hidden = False
            self.draw_game()
            self.end_round('lose')
        elif val == 21:
            self.stand()
        else:
            self.draw_game()

    def stand(self):
        self.player_stood = True
        self.dealer_hidden = False
        # 庄家补牌
        while self.hand_value(self.dealer_hand) <= 16:
            self.dealer_hand.append(self.deck.pop())
        self.resolve()

    def resolve(self):
        pv = self.hand_value(self.player_hand)
        dv = self.hand_value(self.dealer_hand)
        if dv > 21:
            self.message = "庄家爆牌！你赢了！"
            self.end_round('win')
        elif pv > dv:
            self.message = "你赢了！"
            self.end_round('win')
        elif pv < dv:
            self.message = "庄家赢了"
            self.end_round('lose')
        else:
            self.message = "平局"
            self.end_round('push')
        self.draw_game()

    def end_round(self, result):
        self.game_state = 'result'
        if result == 'win':
            self.chips += self.bet * 2
        elif result == 'push':
            self.chips += self.bet

        self.root.after(1500, self._show_continue)

    def _show_continue(self):
        if self.chips <= 0:
            self.canvas.create_rectangle(200, 200, 580, 340, fill='#333', outline='#F44336', width=3)
            self.canvas.create_text(390, 240, text="筹码用完了！", font=(self.base.font_family, 22, 'bold'), fill='#F44336')
            self.canvas.create_rectangle(310, 280, 470, 320, fill='#4CAF50', outline='#2E7D32', width=2)
            self.canvas.create_text(390, 300, text="重新开始", font=(self.base.font_family, 14, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._restart_click)
        else:
            self.canvas.create_rectangle(310, 490, 470, 525, fill='#2196F3', outline='#1565C0', width=2)
            self.canvas.create_text(390, 507, text="继续下注", font=(self.base.font_family, 12, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._continue_click)

    def _continue_click(self, event):
        if 310 <= event.x <= 470 and 490 <= event.y <= 525:
            self.show_menu()

    def _restart_click(self, event):
        if 310 <= event.x <= 470 and 280 <= event.y <= 320:
            self.chips = 1000
            self.show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = BlackjackGame(root)
    root.mainloop()
