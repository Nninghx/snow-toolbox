# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
from pathlib import Path
import os
import time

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

GRID_SIZE = 4
TILE_SIZE = 100
TILE_GAP = 4
BOARD_SIZE = GRID_SIZE * TILE_SIZE + (GRID_SIZE + 1) * TILE_GAP

class NumberSlidePuzzle:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("数字华容道游戏")
        self.root.geometry("600x600")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 560, 500
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#ECEFF1')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')
        self.canvas.create_text(self.W//2, 140, text="数 字 华 容 道", font=(self.base.font_family, 36, 'bold'), fill='#333')
        self.canvas.create_text(self.W//2, 200, text="将数字 1-15 按顺序排列", font=(self.base.font_family, 14), fill='#666')
        self.canvas.create_text(self.W//2, 240, text="点击空白格相邻的数字方块来移动", font=(self.base.font_family, 12), fill='#999')
        self.canvas.create_rectangle(200, 320, 360, 370, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(280, 345, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'win') and 200 <= event.x <= 360 and 320 <= event.y <= 370:
            self.start_game()
        elif self.game_state == 'playing':
            self._tile_click(event)

    def start_game(self):
        self.game_state = 'playing'
        self.canvas.unbind('<Button-1>')
        self.moves = 0
        self.start_time = time.time()
        self.grid_data = list(range(1, 16)) + [0]  # 0 = 空格
        self.shuffle_puzzle()
        self.draw_game()
        self.canvas.bind('<Button-1>', self._click)

    def shuffle_puzzle(self):
        """通过随机合法移动来打乱，确保一定有解"""
        empty_idx = self.grid_data.index(0)
        for _ in range(200):
            er, ec = divmod(empty_idx, GRID_SIZE)
            neighbors = []
            for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
                nr, nc = er + dr, ec + dc
                if 0 <= nr < GRID_SIZE and 0 <= nc < GRID_SIZE:
                    neighbors.append(nr * GRID_SIZE + nc)
            swap_idx = random.choice(neighbors)
            self.grid_data[empty_idx], self.grid_data[swap_idx] = self.grid_data[swap_idx], self.grid_data[empty_idx]
            empty_idx = swap_idx

    def _tile_click(self, event):
        # 计算点击的格子
        ox = (self.W - BOARD_SIZE) // 2
        oy = 60
        col = (event.x - ox) // (TILE_SIZE + TILE_GAP)
        row = (event.y - oy) // (TILE_SIZE + TILE_GAP)
        if row < 0 or row >= GRID_SIZE or col < 0 or col >= GRID_SIZE:
            return
        # 检查是否在格子范围内
        tx = ox + col * (TILE_SIZE + TILE_GAP) + TILE_GAP
        ty = oy + row * (TILE_SIZE + TILE_GAP) + TILE_GAP
        if not (tx <= event.x <= tx + TILE_SIZE and ty <= event.y <= ty + TILE_SIZE):
            return

        idx = row * GRID_SIZE + col
        empty_idx = self.grid_data.index(0)
        er, ec = divmod(empty_idx, GRID_SIZE)

        # 检查是否相邻
        if (abs(row - er) + abs(col - ec)) == 1:
            self.grid_data[empty_idx], self.grid_data[idx] = self.grid_data[idx], self.grid_data[empty_idx]
            self.moves += 1
            self.draw_game()
            self.check_win()

    def draw_game(self):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')

        elapsed = time.time() - self.start_time
        mins = int(elapsed // 60)
        secs = int(elapsed % 60)

        self.canvas.create_text(self.W//2, 30, text=f"步数: {self.moves}   时间: {mins:02d}:{secs:02d}",
                                 font=(self.base.font_family, 14, 'bold'), fill='#333')

        ox = (self.W - BOARD_SIZE) // 2
        oy = 60

        # 绘制背景
        self.canvas.create_rectangle(ox, oy, ox + BOARD_SIZE, oy + BOARD_SIZE, fill='#90A4AE', outline='#607D8B')

        for i in range(GRID_SIZE * GRID_SIZE):
            val = self.grid_data[i]
            row, col = divmod(i, GRID_SIZE)
            tx = ox + col * (TILE_SIZE + TILE_GAP) + TILE_GAP
            ty = oy + row * (TILE_SIZE + TILE_GAP) + TILE_GAP
            if val == 0:
                continue
            # 检查是否在正确位置
            correct_color = '#4CAF50' if val == i + 1 else '#FFF'
            bg = '#E8F5E9' if val == i + 1 else '#FFFFFF'
            self.canvas.create_rectangle(tx, ty, tx + TILE_SIZE, ty + TILE_SIZE, fill=bg, outline='#B0BEC5', width=2)
            text_color = '#4CAF50' if val == i + 1 else '#333'
            self.canvas.create_text(tx + TILE_SIZE//2, ty + TILE_SIZE//2, text=str(val),
                                     font=(self.base.font_family, 28, 'bold'), fill=text_color)

        self.info_var.set("点击空白格旁的方块来移动  |  目标: 1-15 按序排列")

    def check_win(self):
        target = list(range(1, 16)) + [0]
        if self.grid_data == target:
            self.game_state = 'win'
            elapsed = time.time() - self.start_time
            mins = int(elapsed // 60)
            secs = int(elapsed % 60)

            self.canvas.create_rectangle(80, 180, self.W-80, 350, fill='#333', outline='#FFD700', width=3)
            self.canvas.create_text(self.W//2, 220, text="🎉 恭喜完成！", font=(self.base.font_family, 28, 'bold'), fill='#FFD700')
            self.canvas.create_text(self.W//2, 275, text=f"步数: {self.moves}   用时: {mins:02d}:{secs:02d}",
                                     font=(self.base.font_family, 16), fill='#FFF')
            self.canvas.create_text(self.W//2, 320, text="点击重新开始", font=(self.base.font_family, 12), fill='#AAA')


if __name__ == "__main__":
    root = tk.Tk()
    app = NumberSlidePuzzle(root)
    root.mainloop()
