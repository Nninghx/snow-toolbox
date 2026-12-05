# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
import copy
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


# ── 难度：移除格子数 ──
DIFFICULTIES = {
    "简单": 35,
    "中等": 45,
    "困难": 55,
}

CELL_SIZE = 52


class SudokuLogic:
    """数独生成与求解逻辑"""

    def __init__(self):
        self.solution = [[0]*9 for _ in range(9)]
        self.puzzle = [[0]*9 for _ in range(9)]
        self.player = [[0]*9 for _ in range(9)]
        self.fixed = [[False]*9 for _ in range(9)]    # 初始给定的数字不可改
        self.notes = [[set() for _ in range(9)] for _ in range(9)]

    def generate(self, remove_count=45):
        """生成数独"""
        self._fill_board(self.solution)
        self.puzzle = copy.deepcopy(self.solution)
        # 移除格子
        cells = [(r, c) for r in range(9) for c in range(9)]
        random.shuffle(cells)
        removed = 0
        for r, c in cells:
            if removed >= remove_count:
                break
            self.puzzle[r][c] = 0
            removed += 1
        self.player = copy.deepcopy(self.puzzle)
        self.fixed = [[self.puzzle[r][c] != 0 for c in range(9)] for r in range(9)]
        self.notes = [[set() for _ in range(9)] for _ in range(9)]

    def _fill_board(self, board):
        """回溯法填满棋盘"""
        for r in range(9):
            for c in range(9):
                if board[r][c] == 0:
                    nums = list(range(1, 10))
                    random.shuffle(nums)
                    for n in nums:
                        if self._is_valid(board, r, c, n):
                            board[r][c] = n
                            if self._fill_board(board):
                                return True
                            board[r][c] = 0
                    return False
        return True

    def _is_valid(self, board, row, col, num):
        """检查在 (row, col) 放 num 是否合法"""
        for i in range(9):
            if board[row][i] == num or board[i][col] == num:
                return False
        br, bc = (row // 3) * 3, (col // 3) * 3
        for r in range(br, br + 3):
            for c in range(bc, bc + 3):
                if board[r][c] == num:
                    return False
        return True

    def set_cell(self, r, c, val):
        if self.fixed[r][c]:
            return False
        self.player[r][c] = val
        return True

    def toggle_note(self, r, c, num):
        if self.fixed[r][c] or self.player[r][c] != 0:
            return
        notes = self.notes[r][c]
        if num in notes:
            notes.discard(num)
        else:
            notes.add(num)

    def check(self):
        """检查当前局面是否正确"""
        for r in range(9):
            for c in range(9):
                if self.player[r][c] == 0:
                    return False
                if self.player[r][c] != self.solution[r][c]:
                    return False
        return True

    def get_errors(self):
        """获取所有填写错误的格子"""
        errors = []
        for r in range(9):
            for c in range(9):
                if self.player[r][c] != 0 and self.player[r][c] != self.solution[r][c]:
                    errors.append((r, c))
        return errors

    def hint(self):
        """给一个提示（填一个空格）"""
        empty = [(r, c) for r in range(9) for c in range(9)
                 if self.player[r][c] == 0]
        if not empty:
            return None
        r, c = random.choice(empty)
        self.player[r][c] = self.solution[r][c]
        self.fixed[r][c] = True
        return (r, c)


class SudokuUI(PDFToolBase):
    """数独游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = SudokuLogic()
        self.selected = None    # (row, col)
        self.note_mode = False
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("数独游戏")
        self.root.geometry("620x680")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.diff_var = tk.StringVar(value="中等")
        ttk.Label(self.info_frame, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        ttk.Combobox(self.info_frame, textvariable=self.diff_var,
                     values=list(DIFFICULTIES.keys()), width=6,
                     state="readonly", font=(font_family, 10)).pack(side=tk.LEFT, padx=4)
        self.time_var = tk.StringVar(value="00:00")
        ttk.Label(self.info_frame, textvariable=self.time_var,
                  font=(font_family, 12, "bold"), foreground="#1565C0").pack(side=tk.RIGHT)

        # 按钮栏
        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(fill=tk.X, padx=10, pady=2)
        ttk.Button(btn_frame, text="新游戏", command=self._new_game).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="检查", command=self._check).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="提示", command=self._hint).pack(side=tk.LEFT, padx=2)
        self.note_btn = ttk.Button(btn_frame, text="笔记模式:关", command=self._toggle_note)
        self.note_btn.pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="擦除", command=self._erase).pack(side=tk.LEFT, padx=2)

        # 画布
        board_size = CELL_SIZE * 9 + 4
        self.canvas = tk.Canvas(self.root, width=board_size, height=board_size,
                                bg="white", highlightthickness=2, highlightbackground="#333333")
        self.canvas.pack(padx=(620 - board_size) // 2, pady=6)
        self.canvas.bind("<Button-1>", self._on_click)

        # 数字键盘
        num_frame = ttk.Frame(self.root)
        num_frame.pack(fill=tk.X, padx=10, pady=4)
        for i in range(1, 10):
            btn = ttk.Button(num_frame, text=str(i), width=4,
                             command=lambda n=i: self._input_number(n))
            btn.pack(side=tk.LEFT, padx=3)

        # 键盘绑定
        self.root.bind("<Key>", self._on_key)

        self.menu_frame = tk.Frame(self.root, bg="#000000CC")
        self._timer_id = None
        self._start_time = None

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🔢 数独游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#1E88E5").pack(pady=(180, 10))
        tk.Label(self.menu_frame, text="选择难度，填入1-9的数字\n每行、每列、每宫不能有重复数字",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        for name in DIFFICULTIES:
            tk.Radiobutton(self.menu_frame, text=name, variable=self.diff_var,
                           value=name, font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                           selectcolor="#1A1A2E", activebackground="#1A1A2E",
                           activeforeground="#E0E0E0").pack()
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#1E88E5", fg="white", width=12,
                  command=self._new_game).pack(pady=16)

    def _new_game(self):
        self.menu_frame.place_forget()
        remove = DIFFICULTIES[self.diff_var.get()]
        self.game.generate(remove)
        self.selected = None
        self._start_time = time.time()
        self._draw()
        self._tick_timer()

    def _tick_timer(self):
        if self._start_time:
            elapsed = int(time.time() - self._start_time)
            m, s = divmod(elapsed, 60)
            self.time_var.set(f"{m:02d}:{s:02d}")
            self._timer_id = self.root.after(1000, self._tick_timer)

    def _on_click(self, event):
        board_offset = 2
        col = (event.x - board_offset) // CELL_SIZE
        row = (event.y - board_offset) // CELL_SIZE
        if 0 <= row < 9 and 0 <= col < 9:
            self.selected = (row, col)
            self._draw()

    def _on_key(self, event):
        if self.selected is None:
            return
        r, c = self.selected
        if event.char in '123456789':
            n = int(event.char)
            if self.note_mode:
                self.game.toggle_note(r, c, n)
            else:
                self.game.set_cell(r, c, n)
            self._draw()
        elif event.keysym == 'BackSpace' or event.keysym == 'Delete':
            self._erase()

    def _input_number(self, n):
        if self.selected is None:
            return
        r, c = self.selected
        if self.note_mode:
            self.game.toggle_note(r, c, n)
        else:
            self.game.set_cell(r, c, n)
        self._draw()

    def _erase(self):
        if self.selected is None:
            return
        r, c = self.selected
        self.game.set_cell(r, c, 0)
        self.game.notes[r][c].clear()
        self._draw()

    def _toggle_note(self):
        self.note_mode = not self.note_mode
        self.note_btn.config(text=f"笔记模式:{'开' if self.note_mode else '关'}")

    def _check(self):
        errors = self.game.get_errors()
        if not errors and self.game.check():
            messagebox.showinfo("恭喜", "🎉 完全正确！")
            self._start_time = None
        elif errors:
            messagebox.showwarning("检查", f"有 {len(errors)} 个格子填错了")
        else:
            messagebox.showinfo("检查", "目前没有错误，继续加油！")
        self._draw()

    def _hint(self):
        result = self.game.hint()
        if result:
            self.selected = result
            self._draw()
        else:
            messagebox.showinfo("提示", "所有格子已填完！")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        font_family = self.current_font[0]
        errors = set(self.game.get_errors())
        S = CELL_SIZE
        offset = 2

        for r in range(9):
            for col in range(9):
                x = offset + col * S
                y = offset + r * S
                # 背景
                bg = "#FFFFFF"
                if self.selected == (r, col):
                    bg = "#BBDEFB"
                elif self.game.fixed[r][col]:
                    bg = "#E8EAF6"
                c.create_rectangle(x, y, x + S, y + S, fill=bg, outline="#BDBDBD")
                # 数字
                val = self.game.player[r][col]
                cx = x + S // 2
                cy = y + S // 2
                if val != 0:
                    color = "#000000"
                    if self.game.fixed[r][col]:
                        color = "#1A237E"
                    elif (r, col) in errors:
                        color = "#E53935"
                    c.create_text(cx, cy, text=str(val), fill=color,
                                  font=(font_family, 18, "bold"))
                else:
                    # 笔记
                    notes = self.game.notes[r][col]
                    if notes:
                        for n in notes:
                            nr = (n - 1) // 3
                            nc = (n - 1) % 3
                            nx = x + 8 + nc * 16
                            ny = y + 8 + nr * 16
                            c.create_text(nx + 6, ny + 6, text=str(n), fill="#888888",
                                          font=(font_family, 8))
        # 粗线（3x3宫格）
        for i in range(0, 10, 3):
            px = offset + i * S
            c.create_line(px, offset, px, offset + 9 * S, fill="#333333", width=2)
            c.create_line(offset, px, offset + 9 * S, px, fill="#333333", width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = SudokuUI(root)
    if root.winfo_exists():
        root.mainloop()
