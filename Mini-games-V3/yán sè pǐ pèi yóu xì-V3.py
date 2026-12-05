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

COLOR_MAP = {
    '红色': '#F44336',
    '蓝色': '#2196F3',
    '绿色': '#4CAF50',
    '黄色': '#FFEB3B',
    '紫色': '#9C27B0',
    '橙色': '#FF9800',
    '粉色': '#E91E63',
    '青色': '#00BCD4',
}
COLOR_NAMES = list(COLOR_MAP.keys())

class ColorMatchGame:
    def __init__(self, root):
        self.root = root
        self.base = PDFToolBase(root)
        self.root.title("颜色匹配游戏")
        self.root.geometry("700x580")
        self.root.resizable(False, False)
        if self.base.icon_path:
            self.root.iconbitmap(self.base.icon_path)

        self.W, self.H = 680, 520
        self.canvas = tk.Canvas(self.root, width=self.W, height=self.H, bg='#263238')
        self.canvas.pack(pady=5)
        self.info_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.info_var, font=(self.base.font_family, 11)).pack()
        self.game_state = 'menu'
        self.show_menu()

    def show_menu(self):
        self.game_state = 'menu'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#263238')
        self.canvas.create_text(self.W//2, 120, text="颜 色 匹 配", font=(self.base.font_family, 36, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 180, text="Stroop 效应测试", font=(self.base.font_family, 16), fill='#B0BEC5')
        self.canvas.create_text(self.W//2, 220, text="文字显示一个颜色名称，但字体颜色不同", font=(self.base.font_family, 12), fill='#78909C')
        self.canvas.create_text(self.W//2, 250, text="你需要选择文字的 墨水颜色（而非文字含义）", font=(self.base.font_family, 12), fill='#78909C')

        # 示例
        self.canvas.create_text(self.W//2, 310, text="蓝色", font=(self.base.font_family, 32, 'bold'), fill='#F44336')
        self.canvas.create_text(self.W//2, 355, text="↑ 文字说'蓝色'，但墨水是红色 → 应选红色", font=(self.base.font_family, 11), fill='#B0BEC5')

        self.canvas.create_rectangle(260, 400, 420, 450, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 425, text="开始游戏", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)

    def _click(self, event):
        if self.game_state in ('menu', 'gameover') and 260 <= event.x <= 420 and 400 <= event.y <= 450:
            self.start_game()
        elif self.game_state == 'playing':
            self._check_answer_click(event)

    def start_game(self):
        self.game_state = 'playing'
        self.canvas.unbind('<Button-1>')
        self.score = 0
        self.round_num = 0
        self.total_rounds = 20
        self.correct = 0
        self.wrong = 0
        self.time_limit = 8
        self.round_start = time.time()
        self.next_round()

    def next_round(self):
        self.round_num += 1
        if self.round_num > self.total_rounds:
            self.game_over()
            return
        self.round_start = time.time()
        self.draw_round()

    def draw_round(self):
        if self.game_state != 'playing':
            return
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#263238')

        elapsed = time.time() - self.round_start
        remaining = max(0, self.time_limit - elapsed)

        # HUD
        self.canvas.create_text(10, 15, text=f"第 {self.round_num}/{self.total_rounds} 题",
                                 font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='w')
        self.canvas.create_text(self.W - 10, 15, text=f"得分: {self.score}",
                                 font=(self.base.font_family, 12, 'bold'), fill='#FFF', anchor='e')

        # 时间条
        bar_w = 500
        ratio = remaining / self.time_limit
        color = '#4CAF50' if ratio > 0.3 else '#F44336'
        self.canvas.create_rectangle(90, 45, 90 + bar_w, 55, fill='#455A64', outline='')
        self.canvas.create_rectangle(90, 45, 90 + bar_w * ratio, 55, fill=color, outline='')

        # 提示
        self.canvas.create_text(self.W//2, 80, text="选择文字的墨水颜色：",
                                 font=(self.base.font_family, 13), fill='#B0BEC5')

        # 生成题目：文字名称和墨水颜色不同
        text_name = random.choice(COLOR_NAMES)
        ink_color_name = random.choice([c for c in COLOR_NAMES if c != text_name])
        ink_hex = COLOR_MAP[ink_color_name]
        self.correct_answer = ink_color_name

        # 大字显示
        self.canvas.create_text(self.W//2, 170, text=text_name,
                                 font=(self.base.font_family, 64, 'bold'), fill=ink_hex)

        # 选项按钮 (4个)
        options = [ink_color_name]
        while len(options) < 4:
            c = random.choice(COLOR_NAMES)
            if c not in options:
                options.append(c)
        random.shuffle(options)
        self.options = options

        btn_w, btn_h = 130, 55
        start_x = (self.W - (4 * btn_w + 3 * 20)) // 2
        for i, opt in enumerate(options):
            x = start_x + i * (btn_w + 20)
            y = 310
            hex_c = COLOR_MAP[opt]
            self.canvas.create_rectangle(x, y, x + btn_w, y + btn_h, fill=hex_c, outline='#FFF', width=2)
            self.canvas.create_text(x + btn_w//2, y + btn_h//2, text=opt,
                                     font=(self.base.font_family, 14, 'bold'),
                                     fill='#FFF' if hex_c not in ('#FFEB3B',) else '#333')

        # 底部反馈
        self.canvas.bind('<Button-1>', self._click)

        if remaining <= 0:
            self.wrong += 1
            self.show_feedback(False, "时间到！")
            return

        self.root.after(100, self.draw_round)

    def _check_answer_click(self, event):
        btn_w, btn_h = 130, 55
        start_x = (self.W - (4 * btn_w + 3 * 20)) // 2
        for i, opt in enumerate(self.options):
            x = start_x + i * (btn_w + 20)
            y = 310
            if x <= event.x <= x + btn_w and y <= event.y <= y + btn_h:
                if opt == self.correct_answer:
                    self.correct += 1
                    self.score += 10
                    self.show_feedback(True, "正确！")
                else:
                    self.wrong += 1
                    self.score = max(0, self.score - 5)
                    self.show_feedback(False, f"错误！正确答案是 {self.correct_answer}")
                return

    def show_feedback(self, is_correct, msg):
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#263238')
        color = '#4CAF50' if is_correct else '#F44336'
        self.canvas.create_text(self.W//2, 160, text=msg, font=(self.base.font_family, 28, 'bold'), fill=color)
        self.canvas.create_text(self.W//2, 230, text=f"正确: {self.correct}  错误: {self.wrong}  得分: {self.score}",
                                 font=(self.base.font_family, 14), fill='#FFF')
        self.canvas.create_rectangle(260, 320, 420, 370, fill='#2196F3', outline='#1565C0', width=2)
        self.canvas.create_text(340, 345, text="下一题", font=(self.base.font_family, 14, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._next_click)

    def _next_click(self, event):
        if 260 <= event.x <= 420 and 320 <= event.y <= 370:
            self.canvas.unbind('<Button-1>')
            self.next_round()

    def game_over(self):
        self.game_state = 'gameover'
        self.canvas.delete('all')
        self.canvas.create_rectangle(0, 0, self.W, self.H, fill='#263238')
        self.canvas.create_text(self.W//2, 100, text="游戏结束", font=(self.base.font_family, 32, 'bold'), fill='#FFF')
        self.canvas.create_text(self.W//2, 170, text=f"最终得分: {self.score}", font=(self.base.font_family, 22), fill='#FFD700')

        accuracy = int(self.correct / max(1, self.correct + self.wrong) * 100)
        self.canvas.create_text(self.W//2, 230, text=f"正确: {self.correct}  错误: {self.wrong}  准确率: {accuracy}%",
                                 font=(self.base.font_family, 14), fill='#B0BEC5')

        # 评语
        if accuracy >= 90:
            comment = "太厉害了！你的专注力超强！"
        elif accuracy >= 70:
            comment = "不错！Stroop 效应没有难倒你"
        elif accuracy >= 50:
            comment = "还需加油，多练习哦"
        else:
            comment = "Stroop 效应确实很有挑战性！"
        self.canvas.create_text(self.W//2, 290, text=comment, font=(self.base.font_family, 14), fill='#78909C')

        self.canvas.create_rectangle(260, 400, 420, 450, fill='#4CAF50', outline='#2E7D32', width=2)
        self.canvas.create_text(340, 425, text="再来一局", font=(self.base.font_family, 16, 'bold'), fill='white')
        self.canvas.bind('<Button-1>', self._click)


if __name__ == "__main__":
    root = tk.Tk()
    app = ColorMatchGame(root)
    root.mainloop()
