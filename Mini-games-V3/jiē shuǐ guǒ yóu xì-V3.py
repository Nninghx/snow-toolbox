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

FRUITS = [
    {'emoji': '🍎', 'name': '苹果', 'points': 10, 'color': '#F44336'},
    {'emoji': '🍊', 'name': '橙子', 'points': 15, 'color': '#FF9800'},
    {'emoji': '🍇', 'name': '葡萄', 'points': 20, 'color': '#9C27B0'},
    {'emoji': '🍌', 'name': '香蕉', 'points': 10, 'color': '#FFEB3B'},
    {'emoji': '🍓', 'name': '草莓', 'points': 25, 'color': '#E91E63'},
    {'emoji': '🍉', 'name': '西瓜', 'points': 30, 'color': '#4CAF50'},
]
BOMB = {'emoji': '💣', 'name': '炸弹', 'points': -1, 'color': '#333'}

class FruitCatchGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("接水果游戏")
        self.root.geometry("700x600")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 680, 540
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#87CEEB')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.canvas.bind('<Motion>', self.on_mouse_move)
        self.root.bind('<Key>', self.on_key)
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#87CEEB')
        self.canvas.create_text(self.W//2, 140, text="接 水 果 游 戏", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 200, text="用篮子接住掉落的水果，避开炸弹！", font=(self.base.font_family, 14), fill='#FFF')
        self.canvas.create_text(self.W//2, 240, text="鼠标/方向键移动篮子  |  3条生命", font=(self.base.font_family, 12), fill='#E1F5FE')
        self.canvas.create_rectangle(260, 310, 420, 360, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 335, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'gameover') and 260 <= event.x <= 420 and 310 <= event.y <= 360:
            self.start_game()

    def on_mouse_move(self, event):
        if self.game_state == 'playing':
            self.basket_x = event.x

    def on_key(self, event):
        if self.game_state != 'playing':
            return
        speed = 30
        if event.keysym == 'Left':
            self.basket_x -= speed
        elif event.keysym == 'Right':
            self.basket_x += speed
        self.basket_x = max(40, min(self.W - 40, self.basket_x))

    def start_game(self):
        self.game_state = 'playing'
        self.canvas.unbind('<Button-1>')
        self.score = 0
        self.lives = 3
        self.level = 1
        self.items = []
        self.spawn_timer = 0
        self.spawn_interval = 45
        self.fall_speed = 2.0
        self.basket_x = self.W // 2
        self.basket_w = 80
        self.basket_h = 35
        self.game_loop()

    def spawn_item(self):
        if random.random() < 0.15:
            item_type = BOMB
        else:
            item_type = random.choice(FRUITS)
        x = random.randint(30, self.W - 30)
        self.items.append({
            'x': x, 'y': -30,
            'type': item_type,
            'speed': self.fall_speed + random.uniform(-0.5, 0.5),
            'alive': True
        })

    def game_loop(self):
        if self.game_state != 'playing':
            return
        self.canvas.delete('all')
        # 天空背景
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#87CEEB')
        # 草地
        self.canvas.create_rectangle(0, self.H - 30, self.W, self.H, fill='#66BB6A')

        # 生成物品
        self.spawn_timer += 1
        if self.spawn_timer >= self.spawn_interval:
            self.spawn_timer = 0
            self.spawn_item()

        # 更新物品
        basket_left = self.basket_x - self.basket_w // 2
        basket_right = self.basket_x + self.basket_w // 2
        basket_top = self.H - 60

        for item in self.items:
            if not item['alive']:
                continue
            item['y'] += item['speed']

            # 检查篮子碰撞
            if (item['y'] + 15 >= basket_top and item['y'] <= basket_top + self.basket_h and
                basket_left <= item['x'] <= basket_right):
                item['alive'] = False
                if item['type']['points'] < 0:
                    self.lives -= 1
                    # 爆炸效果
                    self.canvas.create_oval(item['x']-25, item['y']-25, item['x']+25, item['y']+25,
                                             fill='#FF5722', outline='#FF9800')
                else:
                    self.score += item['type']['points']
                continue

            # 掉出屏幕
            if item['y'] > self.H + 20:
                item['alive'] = False
                if item['type']['points'] > 0:
                    pass  # 水果掉落不扣生命
                continue

            # 绘制物品
            emoji = item['type']['emoji']
            self.canvas.create_text(item['x'], item['y'], text=emoji,
                                     font=(self.base.font_family, 24), fill=item['type']['color'])

        # 清除死亡物品
        self.items = [i for i in self.items if i['alive']]

        # 绘制篮子
        bl = self.basket_x - self.basket_w // 2
        bt = self.H - 60
        self.canvas.create_rectangle(bl, bt, bl + self.basket_w, bt + self.basket_h,
                                      fill='#8D6E63', outline='#5D4037', width=2)
        self.canvas.create_text(self.basket_x, bt + self.basket_h // 2, text="🧺",
                                 font=(self.base.font_family, 16))

        # HUD
        self.canvas.create_text(10, 15, text=f"分数: {self.score}  等级: {self.level}",
                                 font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='w')
        lives_text = "❤" * self.lives + "♡" * max(0, 3 - self.lives)
        self.canvas.create_text(self.W - 10, 15, text=f"生命: {lives_text}",
                                 font=(self.base.font_family, 12), fill='#FFF', anchor='e')

        # 升级
        if self.score > self.level * 150:
            self.level += 1
            self.fall_speed = min(6, 2.0 + self.level * 0.4)
            self.spawn_interval = max(15, 45 - self.level * 3)

        # 检查游戏结束
        if self.lives <= 0:
            self.game_over()
            return

        self.root.after(16, self.game_loop)

    def game_over(self):
        self.game_state = 'gameover'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#87CEEB')
        self.canvas.create_text(self.W//2, 140, text="游戏结束", font=(self.base.font_family, 32, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 210, text=f"最终得分: {self.score}", font=(self.base.font_family, 20), fill='#FFF')
        self.canvas.create_text(self.W//2, 260, text=f"最高等级: {self.level}", font=(self.base.font_family, 16), fill='#E1F5FE')
        self.canvas.create_rectangle(260, 310, 420, 360, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 335, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)


if __name__ == "__main__":
    root = tk.Tk()
    app = FruitCatchGame(root)
    root.mainloop()
