# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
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


# ── 难度配置 ──
DIFFICULTIES = {
    "简单(3×3)": 3,
    "中等(4×4)": 4,
    "困难(5×5)": 5,
}

# ── 颜色方案（每块颜色不同）──
TILE_COLORS = [
    "#E53935", "#D81B60", "#8E24AA", "#5E35B1", "#3949AB",
    "#1E88E5", "#039BE5", "#00ACC1", "#00897B", "#43A047",
    "#7CB342", "#C0CA33", "#FDD835", "#FFB300", "#FB8C00",
    "#F4511E", "#6D4C41", "#757575", "#546E7A", "#263238",
    "#FF7043", "#AB47BC", "#42A5F5", "#26C6DA",
]


class PuzzleGame:
    """滑动拼图游戏逻辑"""

    def __init__(self, size=3):
        self.size = size
        self.board = []       # 一维列表，0 表示空位
        self.moves = 0
        self.solved = False
        self.start_time = None

    def new_game(self):
        """初始化并打乱拼图"""
        n = self.size * self.size
        self.board = list(range(1, n)) + [0]
        # 随机打乱（保证可解）
        while True:
            random.shuffle(self.board)
            if self._is_solvable():
                break
        self.moves = 0
        self.solved = False
        self.start_time = time.time()

    def _is_solvable(self):
        """检查逆序数奇偶性是否可解"""
        tiles = [x for x in self.board if x != 0]
        inv = 0
        for i in range(len(tiles)):
            for j in range(i+1, len(tiles)):
                if tiles[i] > tiles[j]:
                    inv += 1
        blank_row = self.board.index(0) // self.size
        if self.size % 2 == 1:
            return inv % 2 == 0
        else:
            return (inv + blank_row) % 2 == 0

    def get_tile(self, idx):
        return self.board[idx]

    def find_blank(self):
        return self.board.index(0)

    def is_adjacent(self, idx):
        """判断 idx 是否与空位相邻"""
        blank = self.find_blank()
        bi, bj = blank // self.size, blank % self.size
        ti, tj = idx // self.size, idx % self.size
        return abs(bi - ti) + abs(bj - tj) == 1

    def move(self, idx):
        """移动方块到空位，返回是否成功"""
        if self.solved:
            return False
        if not self.is_adjacent(idx):
            return False
        blank = self.find_blank()
        self.board[blank], self.board[idx] = self.board[idx], self.board[blank]
        self.moves += 1
        if self._check_win():
            self.solved = True
        return True

    def _check_win(self):
        n = self.size * self.size
        return self.board == list(range(1, n)) + [0]

    def get_elapsed(self):
        if self.start_time is None:
            return 0.0
        return time.time() - self.start_time


class PuzzleUI(PDFToolBase):
    """滑动拼图游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = PuzzleGame(3)
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("拼图游戏")
        self.root.geometry("600x660")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 顶部信息
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=6)
        self.moves_var = tk.StringVar(value="步数: 0")
        self.time_var = tk.StringVar(value="时间: 0.0s")
        self.diff_var = tk.StringVar(value="中等(4×4)")
        ttk.Label(self.info_frame, textvariable=self.moves_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.time_var,
                  font=(font_family, 12, "bold"), foreground="#1565C0").pack(side=tk.RIGHT)
        ttk.Combobox(self.info_frame, textvariable=self.diff_var,
                     values=list(DIFFICULTIES.keys()), width=10,
                     state="readonly", font=(font_family, 10)).pack(side=tk.LEFT, padx=20)

        # 按钮
        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(fill=tk.X, padx=10, pady=2)
        ttk.Button(btn_frame, text="新游戏", command=self._new_game,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=4)

        # 画布
        self.board_size = 420
        self.canvas = tk.Canvas(self.root, width=self.board_size, height=self.board_size,
                                bg="#263238", highlightthickness=0)
        self.canvas.pack(padx=(600 - self.board_size)//2, pady=10)
        self.canvas.bind("<Button-1>", self._on_click)

        # 菜单覆盖
        self.menu_frame = tk.Frame(self.root, bg="#000000CC")
        self._timer_id = None

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🧩 拼图游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#00ACC1").pack(pady=(180, 10))
        tk.Label(self.menu_frame, text="选择难度后点击开始\n点击数字方块将其移动到空位",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        for name in DIFFICULTIES:
            tk.Radiobutton(self.menu_frame, text=name, variable=self.diff_var,
                           value=name, font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                           selectcolor="#1A1A2E", activebackground="#1A1A2E",
                           activeforeground="#E0E0E0").pack()
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#00ACC1", fg="#1A1A2E", width=12,
                  command=self._new_game).pack(pady=16)

    def _new_game(self):
        size = DIFFICULTIES[self.diff_var.get()]
        self.game = PuzzleGame(size)
        self.game.new_game()
        self.menu_frame.place_forget()
        self._update_info()
        self._draw()
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
        self._tick_timer()

    def _tick_timer(self):
        if not self.game.solved:
            self._update_time()
            self._timer_id = self.root.after(100, self._tick_timer)

    def _update_info(self):
        self.moves_var.set(f"步数: {self.game.moves}")
        self._update_time()

    def _update_time(self):
        t = self.game.get_elapsed()
        self.time_var.set(f"时间: {t:.1f}s")

    def _on_click(self, event):
        if self.game.solved:
            return
        size = self.game.size
        tile_w = self.board_size // size
        col = event.x // tile_w
        row = event.y // tile_w
        if 0 <= row < size and 0 <= col < size:
            idx = row * size + col
            if self.game.move(idx):
                self._update_info()
                self._draw()
                if self.game.solved:
                    self._win()

    def _draw(self):
        c = self.canvas
        c.delete("all")
        size = self.game.size
        tile_w = self.board_size // size
        font_family = self.current_font[0]
        font_size = max(12, tile_w // 3)

        for i in range(size * size):
            v = self.game.get_tile(i)
            row, col = i // size, i % size
            x1 = col * tile_w
            y1 = row * tile_w
            x2 = x1 + tile_w
            y2 = y1 + tile_w
            if v == 0:
                c.create_rectangle(x1, y1, x2, y2, fill="#1A2332", outline="#37474F")
            else:
                color = TILE_COLORS[(v - 1) % len(TILE_COLORS)]
                c.create_rectangle(x1+2, y1+2, x2-2, y2-2, fill=color, outline="#FFFFFF40",
                                   width=1)
                cx = (x1 + x2) // 2
                cy = (y1 + y2) // 2
                c.create_text(cx, cy, text=str(v), fill="white",
                              font=(font_family, font_size, "bold"))

    def _win(self):
        t = self.game.get_elapsed()
        messagebox.showinfo("恭喜通关",
                            f"🎉 拼图完成！\n步数: {self.game.moves}\n用时: {t:.1f} 秒")


if __name__ == "__main__":
    root = tk.Tk()
    app = PuzzleUI(root)
    if root.winfo_exists():
        root.mainloop()
