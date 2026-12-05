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

class SpaceInvaders:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("太空入侵游戏")
        self.root.geometry("750x620")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 720, 580
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#0D0D2B')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.root.bind('<Key>', self.on_key)
        self.root.bind('<KeyRelease>', self.on_key_release)
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#0D0D2B')
        self.canvas.create_text(self.W//2, 150, text="太 空 入 侵", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 210, text="消灭所有外星入侵者！", font=(self.base.font_family, 14), fill='#AAA')
        self.canvas.create_text(self.W//2, 250, text="← → 移动  |  空格 射击", font=(self.base.font_family, 12), fill='#888')
        self.canvas.create_rectangle(280, 320, 440, 370, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(360, 345, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'gameover', 'win') and 280 <= event.x <= 440 and 320 <= event.y <= 370:
            self.start_game()

    def on_key(self, event):
        if self.game_state != 'playing':
            return
        if event.keysym == 'Left':
            self.keys_pressed['left'] = True
        elif event.keysym == 'Right':
            self.keys_pressed['right'] = True
        elif event.keysym == 'space':
            self.shoot()

    def on_key_release(self, event):
        if event.keysym == 'Left':
            self.keys_pressed['left'] = False
        elif event.keysym == 'Right':
            self.keys_pressed['right'] = False

    def start_game(self):
        self.canvas.unbind('<Button-1>')
        self.game_state = 'playing'
        self.score = 0
        self.lives = 3
        self.wave = 1
        self.keys_pressed = {'left': False, 'right': False}
        self.player_x = self.W // 2
        self.player_y = self.H - 50
        self.player_speed = 5
        self.bullets = []
        self.enemy_bullets = []
        self.enemies = []
        self.shoot_cooldown = 0
        self.enemy_move_timer = 0
        self.enemy_dir = 1
        self.enemy_speed = 0.8
        self.enemy_shoot_timer = 0
        self.spawn_enemies()
        self.game_loop()

    def spawn_enemies(self):
        self.enemies = []
        rows = min(3 + self.wave // 2, 5)
        cols = min(6 + self.wave, 10)
        ex = 40
        ey = 40
        for r in range(rows):
            for c in range(cols):
                self.enemies.append({
                    'x': ex + c * 62,
                    'y': ey + r * 42,
                    'w': 36, 'h': 28,
                    'alive': True,
                    'type': r % 3,
                })

    def shoot(self):
        if self.shoot_cooldown > 0:
            return
        self.bullets.append({'x': self.player_x, 'y': self.player_y - 15, 'speed': -8})
        self.shoot_cooldown = 15

    def game_loop(self):
        if self.game_state != 'playing':
            return
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#0D0D2B')

        # 星空背景
        for _ in range(3):
            sx = random.randint(0, self.W)
            sy = random.randint(0, self.H)
            self.canvas.create_oval(sx, sy, sx+1, sy+1, fill='#FFF')

        # 玩家移动
        if self.keys_pressed['left']:
            self.player_x = max(20, self.player_x - self.player_speed)
        if self.keys_pressed['right']:
            self.player_x = min(self.W - 20, self.player_x + self.player_speed)

        # 冷却
        if self.shoot_cooldown > 0:
            self.shoot_cooldown -= 1

        # 绘制玩家飞船
        px, py = self.player_x, self.player_y
        self.canvas.create_polygon(px-18, py+10, px, py-15, px+18, py+10, fill='#00BCD4', outline='#0097A7')
        self.canvas.create_rectangle(px-3, py-18, px+3, py-12, fill='#FF9800')

        # 更新子弹
        new_bullets = []
        for b in self.bullets:
            b['y'] += b['speed']
            if b['y'] < 0:
                continue
            self.canvas.create_rectangle(b['x']-2, b['y']-6, b['x']+2, b['y']+6, fill='#FFEB3B')
            new_bullets.append(b)
        self.bullets = new_bullets

        # 敌人移动
        self.enemy_move_timer += 1
        if self.enemy_move_timer >= 3:
            self.enemy_move_timer = 0
            move_down = False
            alive = [e for e in self.enemies if e['alive']]
            if alive:
                min_x = min(e['x'] for e in alive)
                max_x = max(e['x'] + e['w'] for e in alive)
                if (self.enemy_dir > 0 and max_x >= self.W - 10) or (self.enemy_dir < 0 and min_x <= 10):
                    self.enemy_dir *= -1
                    move_down = True
                for e in alive:
                    if move_down:
                        e['y'] += 15
                    else:
                        e['x'] += self.enemy_dir * self.enemy_speed * 8

        # 敌人射击
        self.enemy_shoot_timer += 1
        if self.enemy_shoot_timer >= 40:
            self.enemy_shoot_timer = 0
            alive = [e for e in self.enemies if e['alive']]
            if alive:
                shooter = random.choice(alive)
                self.enemy_bullets.append({
                    'x': shooter['x'] + shooter['w']//2,
                    'y': shooter['y'] + shooter['h'],
                    'speed': 4 + self.wave * 0.3
                })

        # 更新敌人子弹
        new_eb = []
        for b in self.enemy_bullets:
            b['y'] += b['speed']
            if b['y'] > self.H:
                continue
            self.canvas.create_rectangle(b['x']-2, b['y']-4, b['x']+2, b['y']+4, fill='#F44336')
            # 碰撞玩家
            if abs(b['x'] - self.player_x) < 18 and abs(b['y'] - self.player_y) < 15:
                self.lives -= 1
                continue
            new_eb.append(b)
        self.enemy_bullets = new_eb

        # 子弹命中敌人
        for b in self.bullets[:]:
            for e in self.enemies:
                if not e['alive']:
                    continue
                if (b['x'] > e['x'] and b['x'] < e['x'] + e['w'] and
                    b['y'] > e['y'] and b['y'] < e['y'] + e['h']):
                    e['alive'] = False
                    if b in self.bullets:
                        self.bullets.remove(b)
                    self.score += (3 - e['type']) * 10 + 10
                    break

        # 绘制敌人
        colors = ['#FF5252', '#FF9800', '#AB47BC']
        for e in self.enemies:
            if not e['alive']:
                continue
            color = colors[e['type']]
            # 简单外星人形状
            cx = e['x'] + e['w']//2
            cy = e['y'] + e['h']//2
            self.canvas.create_oval(cx-12, cy-10, cx+12, cy+10, fill=color, outline='')
            self.canvas.create_oval(cx-8, cy-6, cx-3, cy-1, fill='#FFF')
            self.canvas.create_oval(cx+3, cy-6, cx+8, cy-1, fill='#FFF')
            self.canvas.create_rectangle(cx-15, cy+8, cx-10, cy+14, fill=color)
            self.canvas.create_rectangle(cx+10, cy+8, cx+15, cy+14, fill=color)

        # 敌人到达底部
        alive = [e for e in self.enemies if e['alive']]
        if alive and max(e['y'] + e['h'] for e in alive) >= self.player_y - 20:
            self.game_over()
            return

        # HUD
        self.canvas.create_text(10, 12, text=f"分数: {self.score}  波次: {self.wave}",
                                 font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='w')
        lives_str = "❤" * self.lives
        self.canvas.create_text(self.W - 10, 12, text=f"生命: {lives_str}",
                                 font=(self.base.font_family, 12), fill='#FFF', anchor='e')

        # 检查死亡
        if self.lives <= 0:
            self.game_over()
            return

        # 检查波次清除
        if not alive:
            self.wave += 1
            if self.wave > 5:
                self.game_win()
                return
            self.enemy_speed = min(3, 0.8 + self.wave * 0.4)
            self.enemy_bullets = []
            self.spawn_enemies()

        self.root.after(16, self.game_loop)

    def game_over(self):
        self.game_state = 'gameover'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#0D0D2B')
        self.canvas.create_text(self.W//2, 180, text="游戏结束", font=(self.base.font_family, 36, 'bold'), fill='#F44336')
        self.canvas.create_text(self.W//2, 250, text=f"最终得分: {self.score}", font=(self.base.font_family, 20), fill='#FFF')
        self.canvas.create_text(self.W//2, 300, text=f"坚持到第 {self.wave} 波", font=(self.base.font_family, 14), fill='#AAA')
        self.canvas.create_rectangle(280, 380, 440, 430, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(360, 405, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def game_win(self):
        self.game_state = 'win'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#0D0D2B')
        self.canvas.create_text(self.W//2, 180, text="🎉 胜利！", font=(self.base.font_family, 36, 'bold'), fill='#FFD700')
        self.canvas.create_text(self.W//2, 250, text=f"最终得分: {self.score}", font=(self.base.font_family, 20), fill='#FFF')
        self.canvas.create_text(self.W//2, 300, text="你成功击退了所有入侵者！", font=(self.base.font_family, 14), fill='#4CAF50')
        self.canvas.create_rectangle(280, 380, 440, 430, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(360, 405, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)


if __name__ == "__main__":
    root = tk.Tk()
    app = SpaceInvaders(root)
    root.mainloop()
