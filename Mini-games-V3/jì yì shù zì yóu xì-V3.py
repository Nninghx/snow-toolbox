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

class MemoryNumberGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("记忆数字游戏")
        self.root.geometry("650x550")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 620, 480
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#ECEFF1')
        self.canvas.pack(pady=10)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_text(self.W//2, 140, text="记 忆 数 字", font=(self.base.font_family, 36, 'bold'), fill='#333')
        self.canvas.create_text(self.W//2, 200, text="记住闪现的数字，然后输入它们！", font=(self.base.font_family, 14), fill='#666')
        self.canvas.create_text(self.W//2, 240, text="每轮数字位数递增，考验你的记忆力", font=(self.base.font_family, 12), fill='#999')
        self.canvas.create_rectangle(220, 310, 400, 360, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(310, 335, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'gameover') and 220 <= event.x <= 400 and 310 <= event.y <= 360:
            self.start_game()

    def start_game(self):
        self.game_state = 'showing'
        self.canvas.unbind('<Button-1>')
        self.score = 0
        self.round_num = 1
        self.digits = 3
        self.streak = 0
        self.next_round()

    def next_round(self):
        self.game_state = 'showing'
        # 生成数字序列
        self.sequence = ''.join([str(random.randint(0, 9)) for _ in range(self.digits)])
        self.show_time = max(1.5, 0.8 + self.digits * 0.5)
        self.show_start = time.time()
        self.display_showing()

    def display_showing(self):
        if self.game_state != 'showing':
            return
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')
        elapsed = time.time() - self.show_start
        remaining = max(0, self.show_time - elapsed)

        self.canvas.create_text(self.W//2, 60, text=f"第 {self.round_num} 轮  |  {self.digits} 位数字",
                                 font=(self.base.font_family, 16, 'bold'), fill='#333')

        # 倒计时条
        bar_w = 400
        ratio = remaining / self.show_time
        self.canvas.create_rectangle(110, 100, 110 + bar_w, 115, fill='#E0E0E0', outline='#BDBDBD')
        self.canvas.create_rectangle(110, 100, 110 + bar_w * ratio, 115, fill='#4CAF50', outline='#2E7D32')

        # 显示数字
        font_size = max(24, 60 - self.digits * 3)
        self.canvas.create_text(self.W//2, self.H//2, text=self.sequence,
                                 font=('Consolas', font_size, 'bold'), fill='#1A237E')

        self.canvas.create_text(self.W//2, self.H - 60, text=f"剩余 {remaining:.1f} 秒",
                                 font=(self.base.font_family, 12), fill='#999')

        if remaining <= 0:
            self.prompt_input()
        else:
            self.root.after(50, self.display_showing)

    def prompt_input(self):
        self.game_state = 'input'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')
        self.canvas.create_text(self.W//2, 80, text=f"请输入你记住的 {self.digits} 位数字",
                                 font=(self.base.font_family, 16, 'bold'), fill='#333')

        # 输入框用 tk.Entry (ttk 不支持直接 canvas 嵌入)
        self.entry_frame = tk.Frame(self.root)
        self.entry = tk.Entry(self.entry_frame, font=('Consolas', 24, 'bold'), justify='center', width=max(8, self.digits + 2))
        self.entry.pack()
        self.canvas.create_window(self.W//2, self.H//2, window=self.entry_frame)
        self.entry.focus_set()

        self.btn_frame = tk.Frame(self.root)
        self.submit_btn = tk.Button(self.btn_frame, text="确认", font=(self.base.font_family, 14),
                                     bg='#4CAF50', fg='white', command=self.check_answer, width=10)
        self.submit_btn.pack()
        self.canvas.create_window(self.W//2, self.H//2 + 70, window=self.btn_frame)
        self.entry.bind('<Return>', lambda e: self.check_answer())

        self.canvas.create_text(self.W//2, self.H - 60, text=f"得分: {self.score}  |  连续正确: {self.streak}",
                                 font=(self.base.font_family, 12), fill='#666')

    def check_answer(self):
        if self.game_state != 'input':
            return
        answer = self.entry.get().strip()
        self.game_state = 'result'
        self.entry_frame.destroy()
        self.btn_frame.destroy()

        correct = (answer == self.sequence)
        if correct:
            self.score += self.digits * 10
            self.streak += 1
            self.digits += 1
            self.round_num += 1
        else:
            self.streak = 0

        self.show_result(correct, answer)

    def show_result(self, correct, answer):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')
        if correct:
            self.canvas.create_text(self.W//2, 120, text="✓ 正确！", font=(self.base.font_family, 28, 'bold'), fill='#4CAF50')
        else:
            self.canvas.create_text(self.W//2, 120, text="✗ 错误！", font=(self.base.font_family, 28, 'bold'), fill='#F44336')

        self.canvas.create_text(self.W//2, 190, text=f"正确答案: {self.sequence}", font=('Consolas', 20), fill='#333')
        if not correct:
            self.canvas.create_text(self.W//2, 230, text=f"你的回答: {answer}", font=('Consolas', 20), fill='#F44336')

        self.canvas.create_text(self.W//2, 290, text=f"得分: {self.score}  |  最高位数: {self.digits - 1 if correct else self.digits}",
                                 font=(self.base.font_family, 14), fill='#666')

        if correct:
            self.canvas.create_rectangle(220, 340, 400, 390, fill='#4CAF50', outline='#2E7D32', width=2)
            self.canvas.create_text(310, 365, text="下一轮", font=(self.base.font_family, 16, 'bold'), fill='white')
            self.canvas.bind('<Button-1>', self._next_click)
        else:
            if self.streak == 0 and self.round_num > 1:
                self.game_over()
            else:
                self.canvas.create_rectangle(220, 340, 400, 390, fill='#4CAF50', outline='#2E7D32', width=2)
                self.canvas.create_text(310, 365, text="继续", font=(self.base.font_family, 16, 'bold'), fill='white')
                self.canvas.bind('<Button-1>', self._next_click)

    def _next_click(self, event):
        if 220 <= event.x <= 400 and 340 <= event.y <= 390:
            self.canvas.unbind('<Button-1>')
            self.next_round()

    def game_over(self):
        self.game_state = 'gameover'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#ECEFF1')
        self.canvas.create_text(self.W//2, 120, text="游戏结束", font=(self.base.font_family, 32, 'bold'), fill='#F44336')
        self.canvas.create_text(self.W//2, 190, text=f"最终得分: {self.score}", font=(self.base.font_family, 20), fill='#333')
        self.canvas.create_text(self.W//2, 240, text=f"挑战到 {self.digits} 位数字", font=(self.base.font_family, 16), fill='#666')
        self.canvas.create_text(self.W//2, 280, text=f"共完成 {self.round_num - 1} 轮", font=(self.base.font_family, 14), fill='#999')
        self.canvas.create_rectangle(220, 340, 400, 390, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(310, 365, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)


if __name__ == "__main__":
    root = tk.Tk()
    app = MemoryNumberGame(root)
    root.mainloop()
