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

CHOICES = ['石头', '剪刀', '布']
EMOJIS = {'石头': '✊', '剪刀': '✌', '布': '✋'}
# 石头>剪刀, 剪刀>布, 布>石头
WINS_AGAINST = {'石头': '剪刀', '剪刀': '布', '布': '石头'}

class RockPaperScissors:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("猜拳游戏")
        self.root.geometry("700x580")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 680, 520
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#F5F5F5')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.reset_stats()
        self.show_menu()

    def reset_stats(self):
        self.wins = 0
        self.losses = 0
        self.draws = 0
        self.total = 0
        self.best_of = 5
        self.anim_frame = 0

    def show_menu(self):
        self.canvas.delete('all')
        self.canvas.create_text(self.W//2, 120, text="猜 拳 游 戏", font=(self.base.font_family, 36, 'bold'), fill='#333')
        self.canvas.create_text(self.W//2, 180, text="石头 ✊  剪刀 ✌  布 ✋", font=(self.base.font_family, 18), fill='#666')
        self.canvas.create_text(self.W//2, 230, text="选择赛制", font=(self.base.font_family, 14), fill='#999')

        for i, n in enumerate([3, 5, 7]):
            x = 200 + i * 140
            self.canvas.create_rectangle(x-50, 270, x+50, 320, fill='#2196F3', outline='#1565C0', width=2, tags=f'bo_{n}')
            self.canvas.create_text(x, 295, text=f"{n}局{n//2+1}胜", font=(self.base.font_family, 14, 'bold'), fill='white')

        self.canvas.bind('<Button-1>', self._menu_click)

    def _menu_click(self, event):
        for n in [3, 5, 7]:
            x = 200 + [3, 5, 7].index(n) * 140
            if x-50 <= event.x <= x+50 and 270 <= event.y <= 320:
                self.best_of = n
                self.reset_stats()
                self.start_round()
                return

    def start_round(self):
        self.canvas.unbind('<Button-1>')
        self.draw_battle()

    def draw_battle(self):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#F5F5F5')
        # 标题
        wins_needed = self.best_of // 2 + 1
        self.canvas.create_text(self.W//2, 30, text=f"{self.best_of}局{wins_needed}胜  |  第{self.total+1}局",
                                 font=(self.base.font_family, 14, 'bold'), fill='#333')
        # 对手区域
        self.canvas.create_text(self.W//2, 80, text="对 手", font=(self.base.font_family, 14), fill='#999')
        self.canvas.create_text(self.W//2, 140, text="?", font=(self.base.font_family, 72), fill='#BDBDBD')

        # VS
        self.canvas.create_text(self.W//2, 230, text="VS", font=(self.base.font_family, 24, 'bold'), fill='#F44336')

        # 玩家选择区
        self.canvas.create_text(self.W//2, 290, text="请出拳:", font=(self.base.font_family, 16), fill='#333')
        for i, choice in enumerate(CHOICES):
            x = 170 + i * 170
            self.canvas.create_rectangle(x-60, 320, x+60, 400, fill='#FFF', outline='#2196F3', width=2)
            self.canvas.create_text(x, 345, text=EMOJIS[choice], font=(self.base.font_family, 32), fill='#333')
            self.canvas.create_text(x, 385, text=choice, font=(self.base.font_family, 12), fill='#666')

        # 统计
        self.canvas.create_text(self.W//2, 450, text=f"胜:{self.wins}  负:{self.losses}  平:{self.draws}",
                                 font=(self.base.font_family, 14), fill='#666')
        self.info_var.set("点击选择你的出拳")
        self.canvas.bind('<Button-1>', self._choice_click)

    def _choice_click(self, event):
        for i, choice in enumerate(CHOICES):
            x = 170 + i * 170
            if x-60 <= event.x <= x+60 and 320 <= event.y <= 400:
                self.play_round(choice)
                return

    def play_round(self, player_choice):
        self.canvas.unbind('<Button-1>')
        cpu_choice = random.choice(CHOICES)
        self.total += 1

        if player_choice == cpu_choice:
            result = 'draw'
            self.draws += 1
        elif WINS_AGAINST[player_choice] == cpu_choice:
            result = 'win'
            self.wins += 1
        else:
            result = 'lose'
            self.losses += 1

        self.show_result(player_choice, cpu_choice, result)

    def show_result(self, player, cpu, result):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#F5F5F5')

        # 对手出拳
        self.canvas.create_text(200, 80, text="对 手", font=(self.base.font_family, 14), fill='#999')
        self.canvas.create_text(200, 150, text=EMOJIS[cpu], font=(self.base.font_family, 56), fill='#333')
        self.canvas.create_text(200, 210, text=cpu, font=(self.base.font_family, 16), fill='#666')

        # 玩家出拳
        self.canvas.create_text(480, 80, text="你", font=(self.base.font_family, 14), fill='#999')
        self.canvas.create_text(480, 150, text=EMOJIS[player], font=(self.base.font_family, 56), fill='#333')
        self.canvas.create_text(480, 210, text=player, font=(self.base.font_family, 16), fill='#666')

        # 结果
        if result == 'win':
            color, text = '#4CAF50', '你赢了！'
        elif result == 'lose':
            color, text = '#F44336', '你输了！'
        else:
            color, text = '#FF9800', '平局！'
        self.canvas.create_text(self.W//2, 300, text=text, font=(self.base.font_family, 32, 'bold'), fill=color)

        # 统计
        self.canvas.create_text(self.W//2, 370, text=f"胜:{self.wins}  负:{self.losses}  平:{self.draws}  共:{self.total}局",
                                 font=(self.base.font_family, 14), fill='#666')

        # 检查比赛结束
        wins_needed = self.best_of // 2 + 1
        if self.wins >= wins_needed or self.losses >= wins_needed:
            winner = "你" if self.wins >= wins_needed else "对手"
            self.canvas.create_text(self.W//2, 430, text=f"🏆 {winner}获得最终胜利！",
                                     font=(self.base.font_family, 20, 'bold'), fill='#FFD700')
            self.canvas.create_rectangle(220, 460, 460, 505, fill='#4CAF50', outline='#2E7D32', width=2)
            self.canvas.create_text(340, 482, text="重新开始", font=(self.base.font_family, 14, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._restart_click)
        else:
            self.canvas.create_rectangle(250, 440, 430, 485, fill='#2196F3', outline='#1565C0', width=2)
            self.canvas.create_text(340, 462, text="下一局", font=(self.base.font_family, 14, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._next_click)

    def _next_click(self, event):
        if 250 <= event.x <= 430 and 440 <= event.y <= 485:
            self.start_round()

    def _restart_click(self, event):
        if 220 <= event.x <= 460 and 460 <= event.y <= 505:
            self.reset_stats()
            self.show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = RockPaperScissors(root)
    root.mainloop()
