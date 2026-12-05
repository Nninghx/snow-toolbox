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

# 关卡数据: 0=空, 1=墙, 2=地板, 3=目标, 4=箱子, 5=玩家, 6=箱子在目标上, 7=玩家在目标上
LEVELS = [
    [
        [1,1,1,1,1,0,0,0],
        [1,0,0,0,1,0,0,0],
        [1,0,4,0,1,0,1,1],
        [1,0,4,5,1,0,1,3],
        [1,1,1,0,1,1,1,3],
        [0,1,1,0,0,0,0,3],
        [0,1,0,0,0,1,1,1],
        [0,1,0,0,0,0,0,0],
        [0,1,1,1,1,1,1,1],
    ],
    [
        [0,1,1,1,1,0,0],
        [0,1,3,3,1,0,0],
        [0,1,3,0,1,1,1],
        [1,1,1,0,0,4,1],
        [1,0,0,4,5,4,1],
        [1,0,0,0,0,0,1],
        [1,1,1,1,1,1,1],
    ],
    [
        [1,1,1,1,1,1,0],
        [1,0,0,0,0,1,0],
        [1,0,1,1,0,1,1],
        [1,0,1,3,0,0,1],
        [1,0,0,3,4,0,1],
        [1,1,1,4,1,0,1],
        [0,1,1,0,0,5,1],
        [0,1,0,0,0,0,1],
        [0,1,1,1,1,1,1],
    ],
    [
        [0,1,1,1,1,1,0,0],
        [0,1,0,0,0,1,1,1],
        [0,1,0,0,4,0,0,1],
        [1,1,1,0,4,0,0,1],
        [1,3,1,0,0,0,0,1],
        [1,3,0,0,5,0,0,1],
        [1,3,0,0,0,0,0,1],
        [1,1,1,1,1,1,1,1],
    ],
    [
        [0,0,1,1,1,1,1,0],
        [1,1,1,0,0,0,1,0],
        [1,0,0,4,0,0,1,0],
        [1,0,4,4,1,0,1,1],
        [1,3,3,3,1,0,0,1],
        [1,1,3,0,1,0,0,1],
        [0,1,0,0,0,5,0,1],
        [0,1,1,1,1,1,1,1],
    ],
]

TILE_SIZE = 48
COLORS = {
    'wall': '#5D4037',
    'floor': '#E0E0E0',
    'target': '#FF5252',
    'box': '#FF9800',
    'box_on_target': '#4CAF50',
    'player': '#2196F3',
    'empty': '#F5F5F5',
}

class SokobanGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("推箱子游戏")
        self.root.geometry("650x580")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.current_level = 0
        self.moves = 0
        self.history = []
        self.game_state = 'menu'
        self.setup_ui()

    def setup_ui(self):
        self.canvas = tk.Canvas(self.root, width=600, height=500, bg='#F5F5F5')
        self.canvas.pack(pady=10)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 12)).pack()
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_text(300, 150, text="推 箱 子", font=(self.base.font_family, 36, 'bold'), fill='#333')
        self.canvas.create_text(300, 220, text="将所有箱子推到红色目标位置", font=(self.base.font_family, 14), fill='#666')
        self.canvas.create_text(300, 260, text="方向键移动 | Z 撤销 | R 重新开始", font=(self.base.font_family, 12), fill='#999')

        btn_w, btn_h = 140, 45
        for i in range(min(5, len(LEVELS))):
            x = 120 + i * 100
            y = 340
            r = self.canvas.create_rectangle(x - btn_w//2, y - btn_h//2, x + btn_w//2, y + btn_h//2,
                                              fill='#2196F3', outline='#1976D2', width=2, tags=f'btn_{i}')
            self.canvas.create_text(x, y, text=f"第{i+1}关", font=(self.base.font_family, 14, 'bold'), fill='white')
            self.canvas.tag_bind(f'btn_{i}', '<Button-1>', lambda e, lv=i: self.start_level(lv))

        self.root.bind('<Key>', self.on_key)

    def start_level(self, level_idx):
        self.current_level = level_idx
        self.grid = [row[:] for row in LEVELS[level_idx]]
        self.rows = len(self.grid)
        self.cols = len(self.grid[0])
        self.moves = 0
        self.history = []
        self.game_state = 'playing'
        # 找到玩家位置
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] == 5 or self.grid[r][c] == 7:
                    self.player_r, self.player_c = r, c
        self.draw_game()

    def draw_game(self):
        self.canvas.delete('all')
        ox = (600 - self.cols * TILE_SIZE) // 2
        oy = (500 - self.rows * TILE_SIZE) // 2
        for r in range(self.rows):
            for c in range(self.cols):
                x, y = ox + c * TILE_SIZE, oy + r * TILE_SIZE
                v = self.grid[r][c]
                if v == 0:
                    continue
                elif v == 1:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['wall'], outline='#3E2723')
                elif v == 2:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                elif v == 3:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                    self.canvas.create_oval(x+12, y+12, x+TILE_SIZE-12, y+TILE_SIZE-12, fill=COLORS['target'], outline='#D32F2F')
                elif v == 4:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                    self.canvas.create_rectangle(x+6, y+6, x+TILE_SIZE-6, y+TILE_SIZE-6, fill=COLORS['box'], outline='#E65100', width=2)
                elif v == 5:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                    self.canvas.create_oval(x+8, y+8, x+TILE_SIZE-8, y+TILE_SIZE-8, fill=COLORS['player'], outline='#1565C0', width=2)
                elif v == 6:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                    self.canvas.create_rectangle(x+6, y+6, x+TILE_SIZE-6, y+TILE_SIZE-6, fill=COLORS['box_on_target'], outline='#2E7D32', width=2)
                elif v == 7:
                    self.canvas.create_rectangle(x, y, x+TILE_SIZE, y+TILE_SIZE, fill=COLORS['floor'], outline='#BDBDBD')
                    self.canvas.create_oval(x+12, y+12, x+TILE_SIZE-12, y+TILE_SIZE-12, fill=COLORS['target'], outline='#D32F2F')
                    self.canvas.create_oval(x+8, y+8, x+TILE_SIZE-8, y+TILE_SIZE-8, fill=COLORS['player'], outline='#1565C0', width=2)

        self.info_var.set(f"第{self.current_level+1}关  |  步数: {self.moves}  |  Z=撤销  R=重来  ESC=菜单")

    def on_key(self, event):
        if self.game_state == 'menu':
            return
        if self.game_state == 'win':
            if event.keysym == 'Return':
                if self.current_level + 1 < len(LEVELS):
                    self.start_level(self.current_level + 1)
                else:
                    self.show_menu()
            return
        key = event.keysym
        dr, dc = 0, 0
        if key == 'Up': dr, dc = -1, 0
        elif key == 'Down': dr, dc = 1, 0
        elif key == 'Left': dr, dc = 0, -1
        elif key == 'Right': dr, dc = 0, 1
        elif key.lower() == 'z':
            self.undo()
            return
        elif key.lower() == 'r':
            self.start_level(self.current_level)
            return
        elif key == 'Escape':
            self.show_menu()
            return
        else:
            return
        self.move_player(dr, dc)

    def move_player(self, dr, dc):
        nr, nc = self.player_r + dr, self.player_c + dc
        if nr < 0 or nr >= self.rows or nc < 0 or nc >= self.cols:
            return
        target = self.grid[nr][nc]
        if target == 1:
            return
        # 保存历史
        self.history.append([row[:] for row in self.grid])
        if target in (4, 6):
            # 推箱子
            br, bc = nr + dr, nc + dc
            if br < 0 or br >= self.rows or bc < 0 or bc >= self.cols:
                self.history.pop()
                return
            behind = self.grid[br][bc]
            if behind in (1, 4, 6):
                self.history.pop()
                return
            # 移动箱子
            self.grid[br][bc] = 6 if behind == 3 else 4
            # 移动玩家到箱子位置
            self.grid[nr][nc] = 7 if target == 6 else 5
        elif target in (2, 3):
            self.grid[nr][nc] = 7 if target == 3 else 5
        else:
            self.history.pop()
            return

        # 清除玩家旧位置
        old = self.grid[self.player_r][self.player_c]
        self.grid[self.player_r][self.player_c] = 3 if old == 7 else 2
        self.player_r, self.player_c = nr, nc
        self.moves += 1
        self.draw_game()
        self.check_win()

    def undo(self):
        if not self.history:
            return
        self.grid = self.history.pop()
        self.moves = max(0, self.moves - 1)
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] in (5, 7):
                    self.player_r, self.player_c = r, c
        self.draw_game()

    def check_win(self):
        for r in range(self.rows):
            for c in range(self.cols):
                if self.grid[r][c] == 4:
                    return
        self.game_state = 'win'
        self.canvas.create_rectangle(100, 180, 500, 320, fill='#333333', outline='#FFD700', width=3)
        self.canvas.create_text(300, 220, text="🎉 恭喜过关！", font=(self.base.font_family, 24, 'bold'), fill='#FFD700')
        self.canvas.create_text(300, 270, text=f"用了 {self.moves} 步", font=(self.base.font_family, 14), fill='white')
        if self.current_level + 1 < len(LEVELS):
            self.canvas.create_text(300, 300, text="按 Enter 进入下一关", font=(self.base.font_family, 12), fill='#AAA')
        else:
            self.canvas.create_text(300, 300, text="全部通关！按 Enter 返回菜单", font=(self.base.font_family, 12), fill='#AAA')


if __name__ == "__main__":
    root = tk.Tk()
    app = SokobanGame(root)
    root.mainloop()
