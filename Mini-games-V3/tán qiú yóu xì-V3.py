# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
from pathlib import Path
import os
import math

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

BRICK_ROWS = 5
BRICK_COLS = 10
BRICK_W = 68
BRICK_H = 20
BRICK_COLORS = ['#F44336', '#E91E63', '#9C27B0', '#2196F3', '#4CAF50']

class BreakoutGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("弹球游戏")
        self.root.geometry("750x600")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 720, 550
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#1A1A2E')
        self.canvas.pack(pady=10)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.canvas.bind('<Motion>', self.on_mouse_move)
        self.root.bind('<Key>', self.on_key)
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_text(self.W//2, 180, text="弹 球 游 戏", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 240, text="用挡板弹球消除所有砖块", font=(self.base.font_family, 14), fill='#AAA')
        self.canvas.create_text(self.W//2, 275, text="鼠标/方向键移动挡板", font=(self.base.font_family, 12), fill='#888')
        self.canvas.create_rectangle(280, 330, 440, 380, fill='#4CAF50', outline='#2E7D32', width=2, tags='start')
        self.canvas.create_text(360, 355, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._menu_click)

    def _menu_click(self, event):
        if self.game_state == 'menu' and 280 <= event.x <= 440 and 330 <= event.y <= 380:
            self.start_game()
        elif self.game_state == 'gameover':
            self.show_menu()

    def on_mouse_move(self, event):
        if self.game_state == 'playing':
            self.paddle_x = event.x - self.paddle_w // 2
            self.paddle_x = max(0, min(self.W - self.paddle_w, self.paddle_x))

    def on_key(self, event):
        if self.game_state != 'playing':
            return
        speed = 25
        if event.keysym == 'Left':
            self.paddle_x = max(0, self.paddle_x - speed)
        elif event.keysym == 'Right':
            self.paddle_x = min(self.W - self.paddle_w, self.paddle_x + speed)

    def start_game(self):
        self.game_state = 'playing'
        self.canvas.unbind('<Button-1>')
        self.score = 0
        self.lives = 3
        self.speed = 4
        self.paddle_w = 100
        self.paddle_h = 12
        self.paddle_x = (self.W - self.paddle_w) // 2
        self.ball_r = 8
        self.ball_x = self.W // 2
        self.ball_y = self.H - 60
        self.ball_dx = self.speed * (random.choice([-1, 1]))
        self.ball_dy = -self.speed
        self.bricks = []
        bx_start = (self.W - BRICK_COLS * BRICK_W) // 2
        for r in range(BRICK_ROWS):
            for c in range(BRICK_COLS):
                self.bricks.append({
                    'x': bx_start + c * BRICK_W,
                    'y': 40 + r * (BRICK_H + 4),
                    'w': BRICK_W - 4,
                    'h': BRICK_H,
                    'color': BRICK_COLORS[r],
                    'alive': True
                })
        self.update_game()

    def update_game(self):
        if self.game_state != 'playing':
            return
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1A1A2E')

        # 绘制砖块
        for b in self.bricks:
            if b['alive']:
                self.canvas.create_rectangle(b['x'], b['y'], b['x']+b['w'], b['y']+b['h'],
                                              fill=b['color'], outline='')

        # 绘制挡板
        self.canvas.create_rectangle(self.paddle_x, self.H - 30,
                                      self.paddle_x + self.paddle_w, self.H - 30 + self.paddle_h,
                                      fill='#00BCD4', outline='#0097A7')

        # 绘制球
        self.canvas.create_oval(self.ball_x - self.ball_r, self.ball_y - self.ball_r,
                                 self.ball_x + self.ball_r, self.ball_y + self.ball_r,
                                 fill='#FFEB3B', outline='')

        # HUD
        self.canvas.create_text(60, 15, text=f"分数: {self.score}", font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='w')
        self.canvas.create_text(self.W - 60, 15, text=f"生命: {'❤' * self.lives}", font=(self.base.font_family, 12), fill='#FFF', anchor='e')

        # 移动球
        self.ball_x += self.ball_dx
        self.ball_y += self.ball_dy

        # 墙壁碰撞
        if self.ball_x - self.ball_r <= 0 or self.ball_x + self.ball_r >= self.W:
            self.ball_dx = -self.ball_dx
        if self.ball_y - self.ball_r <= 0:
            self.ball_dy = -self.ball_dy

        # 挡板碰撞
        if (self.ball_y + self.ball_r >= self.H - 30 and
            self.ball_y + self.ball_r <= self.H - 30 + self.paddle_h + 5 and
            self.paddle_x <= self.ball_x <= self.paddle_x + self.paddle_w):
            self.ball_dy = -abs(self.ball_dy)
            # 根据击打位置调整水平速度
            hit_pos = (self.ball_x - self.paddle_x) / self.paddle_w - 0.5
            self.ball_dx = hit_pos * self.speed * 2.5

        # 砖块碰撞
        for b in self.bricks:
            if not b['alive']:
                continue
            if (self.ball_x + self.ball_r > b['x'] and self.ball_x - self.ball_r < b['x'] + b['w'] and
                self.ball_y + self.ball_r > b['y'] and self.ball_y - self.ball_r < b['y'] + b['h']):
                b['alive'] = False
                self.ball_dy = -self.ball_dy
                self.score += 10
                # 加速
                if self.score % 50 == 0:
                    self.speed = min(8, self.speed + 0.3)
                    ratio = self.speed / abs(max(self.ball_dx, self.ball_dy, 0.1))
                    self.ball_dx *= ratio
                    self.ball_dy *= ratio
                break

        # 掉球
        if self.ball_y > self.H + 20:
            self.lives -= 1
            if self.lives <= 0:
                self.game_over()
                return
            self.ball_x = self.W // 2
            self.ball_y = self.H - 60
            self.ball_dx = self.speed * random.choice([-1, 1])
            self.ball_dy = -self.speed

        # 检查胜利
        if all(not b['alive'] for b in self.bricks):
            self.game_win()
            return

        self.root.after(16, self.update_game)

    def game_over(self):
        self.game_state = 'gameover'
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1A1A2E')
        self.canvas.create_text(self.W//2, self.H//2 - 40, text="游戏结束", font=(self.base.font_family, 32, 'bold'), fill='#F44336')
        self.canvas.create_text(self.W//2, self.H//2 + 20, text=f"最终得分: {self.score}", font=(self.base.font_family, 18), fill='#FFF')
        self.canvas.create_text(self.W//2, self.H//2 + 70, text="点击任意位置返回菜单", font=(self.base.font_family, 12), fill='#AAA')
        self.canvas.bind('<Button-1>', self._menu_click)

    def game_win(self):
        self.game_state = 'win'
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1A1A2E')
        self.canvas.create_text(self.W//2, self.H//2 - 40, text="🎉 恭喜通关！", font=(self.base.font_family, 32, 'bold'), fill='#FFD700')
        self.canvas.create_text(self.W//2, self.H//2 + 20, text=f"最终得分: {self.score}", font=(self.base.font_family, 18), fill='#FFF')
        self.canvas.create_text(self.W//2, self.H//2 + 70, text="点击任意位置返回菜单", font=(self.base.font_family, 12), fill='#AAA')
        self.canvas.bind('<Button-1>', self._menu_click)


if __name__ == "__main__":
    root = tk.Tk()
    app = BreakoutGame(root)
    root.mainloop()
