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

class TypingGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("打字练习游戏")
        self.root.geometry("700x580")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 680, 520
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#1A1A2E')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.root.bind('<Key>', self.on_key)
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_text(self.W//2, 160, text="打 字 练 习", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 220, text="字母从天而降，按对应键消除！", font=(self.base.font_family, 14), fill='#AAA')
        self.canvas.create_text(self.W//2, 260, text="连续命中获得连击加分", font=(self.base.font_family, 12), fill='#888')
        self.canvas.create_rectangle(260, 320, 420, 370, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 345, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'gameover') and 260 <= event.x <= 420 and 320 <= event.y <= 370:
            self.start_game()

    def start_game(self):
        self.game_state = 'playing'
        self.canvas.unbind('<Button-1>')
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.total_letters = 0
        self.correct_letters = 0
        self.level = 1
        self.letters = []
        self.spawn_timer = 0
        self.spawn_interval = 60  # 帧
        self.fall_speed = 1.5
        self.start_time = time.time()
        self.game_loop()

    def spawn_letter(self):
        ch = chr(random.randint(65, 90))  # A-Z
        x = random.randint(30, self.W - 30)
        color = random.choice(['#FF5252', '#FF9800', '#FFEB3B', '#4CAF50', '#2196F3', '#E040FB'])
        self.letters.append({'ch': ch, 'x': x, 'y': -20, 'color': color, 'alive': True})

    def on_key(self, event):
        if self.game_state != 'playing':
            return
        key = event.char.upper()
        if not key or not key.isalpha():
            return
        self.total_letters += 1
        # 找最下面的匹配字母
        matched = None
        for letter in reversed(self.letters):
            if letter['alive'] and letter['ch'] == key:
                matched = letter
                break
        if matched:
            matched['alive'] = False
            self.correct_letters += 1
            self.combo += 1
            self.max_combo = max(self.max_combo, self.combo)
            bonus = min(self.combo, 10)
            self.score += 10 * bonus
            # 升级
            if self.score > self.level * 200:
                self.level += 1
                self.fall_speed = min(5, 1.5 + self.level * 0.3)
                self.spawn_interval = max(20, 60 - self.level * 4)
        else:
            self.combo = 0

    def game_loop(self):
        if self.game_state != 'playing':
            return
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1A1A2E')

        # 生成字母
        self.spawn_timer += 1
        if self.spawn_timer >= self.spawn_interval:
            self.spawn_timer = 0
            self.spawn_letter()

        # 更新和绘制字母
        danger_y = self.H - 30
        for letter in self.letters:
            if not letter['alive']:
                continue
            letter['y'] += self.fall_speed
            if letter['y'] > danger_y:
                letter['alive'] = False
                self.combo = 0
                # 失去一条命
                self.score = max(0, self.score - 5)
            else:
                self.canvas.create_text(letter['x'], letter['y'], text=letter['ch'],
                                         font=('Consolas', 28, 'bold'), fill=letter['color'])

        # 清除死亡字母
        self.letters = [l for l in self.letters if l['alive'] or l['y'] <= self.H]

        # 底线
        self.canvas.create_line(0, danger_y, self.W, danger_y, fill='#F44336', dash=(8, 4))

        # HUD
        elapsed = max(1, time.time() - self.start_time)
        wpm = int(self.correct_letters / (elapsed / 60))
        accuracy = int(self.correct_letters / max(1, self.total_letters) * 100)
        self.canvas.create_text(10, 15, text=f"分数: {self.score}  等级: {self.level}",
                                 font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='w')
        self.canvas.create_text(self.W - 10, 15, text=f"WPM: {wpm}  准确率: {accuracy}%",
                                 font=(self.base.font_family, 12), fill='#FFF', anchor='e')
        if self.combo > 1:
            self.canvas.create_text(self.W//2, 50, text=f"连击 x{self.combo}!",
                                     font=(self.base.font_family, 18, 'bold'), fill='#FFD700')

        # 检查游戏结束(字母太多堆积)
        alive_near_bottom = sum(1 for l in self.letters if l['alive'] and l['y'] > danger_y - 60)
        if alive_near_bottom >= 8:
            self.game_over(wpm, accuracy)
            return

        self.root.after(16, self.game_loop)

    def game_over(self, wpm, accuracy):
        self.game_state = 'gameover'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#1A1A2E')
        self.canvas.create_text(self.W//2, 140, text="游戏结束", font=(self.base.font_family, 32, 'bold'), fill='#F44336')
        self.canvas.create_text(self.W//2, 210, text=f"最终得分: {self.score}", font=(self.base.font_family, 20), fill='#FFF')
        self.canvas.create_text(self.W//2, 260, text=f"最高等级: {self.level}", font=(self.base.font_family, 16), fill='#AAA')
        self.canvas.create_text(self.W//2, 300, text=f"速度: {wpm} WPM  准确率: {accuracy}%", font=(self.base.font_family, 14), fill='#AAA')
        self.canvas.create_text(self.W//2, 340, text=f"最大连击: {self.max_combo}", font=(self.base.font_family, 14), fill='#FFD700')
        self.canvas.create_rectangle(260, 400, 420, 450, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 425, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)


if __name__ == "__main__":
    root = tk.Tk()
    app = TypingGame(root)
    root.mainloop()
