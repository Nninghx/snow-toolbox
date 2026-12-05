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


# ── 难度配置 (行, 列, 雷数) ──
DIFFICULTIES = {
    "初级":   (9, 9, 10),
    "中级":   (16, 16, 40),
    "高级":   (16, 30, 99),
    "自定义": (12, 20, 50),
}

# ── 数字颜色 ──
NUMBER_COLORS = {
    1: "#0000FF", 2: "#008000", 3: "#FF0000", 4: "#000080",
    5: "#800000", 6: "#008080", 7: "#000000", 8: "#808080",
}


class AdvancedMinesweeperLogic:
    """扫雷进阶版逻辑"""

    def __init__(self):
        self.rows = 9
        self.cols = 9
        self.mines = 10
        self.reset()

    def set_difficulty(self, name):
        self.rows, self.cols, self.mines = DIFFICULTIES[name]
        self.reset()

    def set_custom(self, rows, cols, mines):
        self.rows = max(5, min(30, rows))
        self.cols = max(5, min(40, cols))
        self.mines = max(1, min(mines, self.rows * self.cols - 9))
        self.reset()

    def reset(self):
        self.board = [[0]*self.cols for _ in range(self.rows)]
        self.revealed = [[False]*self.cols for _ in range(self.rows)]
        self.flagged = [[False]*self.cols for _ in range(self.rows)]
        self.mines_placed = False
        self.game_over = False
        self.won = False
        self.exploded_cell = None
        self.revealed_count = 0
        self.flag_count = 0
        self.start_time = None

    def neighbors(self, r, c):
        result = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if 0 <= nr < self.rows and 0 <= nc < self.cols:
                    result.append((nr, nc))
        return result

    def place_mines(self, safe_r, safe_c):
        forbidden = {(safe_r, safe_c)} | set(self.neighbors(safe_r, safe_c))
        candidates = [(r, c) for r in range(self.rows) for c in range(self.cols)
                      if (r, c) not in forbidden]
        for r, c in random.sample(candidates, min(self.mines, len(candidates))):
            self.board[r][c] = -1
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] == -1:
                    continue
                self.board[r][c] = sum(
                    1 for nr, nc in self.neighbors(r, c) if self.board[nr][nc] == -1
                )
        self.mines_placed = True

    def reveal(self, r, c):
        if self.game_over or self.revealed[r][c] or self.flagged[r][c]:
            return "invalid", []
        if not self.mines_placed:
            self.place_mines(r, c)
            self.start_time = time.time()
        if self.board[r][c] == -1:
            self.game_over = True
            self.won = False
            self.exploded_cell = (r, c)
            self.revealed[r][c] = True
            return "exploded", [(r, c)]
        changed = []
        stack = [(r, c)]
        while stack:
            cr, cc = stack.pop()
            if self.revealed[cr][cc] or self.flagged[cr][cc]:
                continue
            self.revealed[cr][cc] = True
            self.revealed_count += 1
            changed.append((cr, cc))
            if self.board[cr][cc] == 0:
                stack.extend(self.neighbors(cr, cc))
        if self.revealed_count == self.rows * self.cols - self.mines:
            self.game_over = True
            self.won = True
            return "won", changed
        return "ok", changed

    def chord(self, r, c):
        """双击/中键：如果周围旗子数等于数字，翻开未标记邻居"""
        if not self.revealed[r][c] or self.board[r][c] <= 0:
            return []
        flag_count = sum(1 for nr, nc in self.neighbors(r, c) if self.flagged[nr][nc])
        if flag_count != self.board[r][c]:
            return []
        all_changed = []
        for nr, nc in self.neighbors(r, c):
            if not self.revealed[nr][nc] and not self.flagged[nr][nc]:
                status, changed = self.reveal(nr, nc)
                all_changed.extend(changed)
                if status == "exploded":
                    break
        return all_changed

    def toggle_flag(self, r, c):
        if self.game_over or self.revealed[r][c]:
            return None
        self.flagged[r][c] = not self.flagged[r][c]
        self.flag_count += 1 if self.flagged[r][c] else -1
        return self.flagged[r][c]

    def remaining_mines(self):
        return self.mines - self.flag_count


class AdvancedMinesweeperUI(PDFToolBase):
    """扫雷进阶版界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = AdvancedMinesweeperLogic()
        self.cell_buttons = {}
        self.timer_running = False
        self._setup_ui()
        self.new_game()

    def _setup_ui(self):
        self.root.title("扫雷进阶版")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="8")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 控制栏
        ctrl = ttk.Frame(main_frame)
        ctrl.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(ctrl, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.diff_var = tk.StringVar(value="初级")
        diff_box = ttk.Combobox(ctrl, textvariable=self.diff_var, width=6,
                                values=list(DIFFICULTIES.keys()),
                                state="readonly", font=(font_family, 10))
        diff_box.pack(side=tk.LEFT, padx=(4, 8))
        diff_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        # 自定义参数
        self.custom_frame = ttk.Frame(ctrl)
        ttk.Label(self.custom_frame, text="行:", font=(font_family, 9)).pack(side=tk.LEFT)
        self.custom_rows = tk.StringVar(value="12")
        ttk.Spinbox(self.custom_frame, from_=5, to=30, textvariable=self.custom_rows,
                    width=3, font=(font_family, 9)).pack(side=tk.LEFT, padx=2)
        ttk.Label(self.custom_frame, text="列:", font=(font_family, 9)).pack(side=tk.LEFT)
        self.custom_cols = tk.StringVar(value="20")
        ttk.Spinbox(self.custom_frame, from_=5, to=40, textvariable=self.custom_cols,
                    width=3, font=(font_family, 9)).pack(side=tk.LEFT, padx=2)
        ttk.Label(self.custom_frame, text="雷:", font=(font_family, 9)).pack(side=tk.LEFT)
        self.custom_mines = tk.StringVar(value="50")
        ttk.Spinbox(self.custom_frame, from_=1, to=500, textvariable=self.custom_mines,
                    width=4, font=(font_family, 9)).pack(side=tk.LEFT, padx=2)
        self.custom_frame.pack(side=tk.LEFT, padx=4)

        # 笑脸按钮
        self.smiley_btn = tk.Button(ctrl, text="😊", font=("Segoe UI Emoji", 16),
                                    command=self.new_game, relief=tk.RAISED, width=2)
        self.smiley_btn.pack(side=tk.LEFT, padx=8)

        # 雷数
        ttk.Label(ctrl, text="💣", font=("Segoe UI Emoji", 12)).pack(side=tk.LEFT)
        self.mine_var = tk.StringVar(value="0")
        ttk.Label(ctrl, textvariable=self.mine_var, width=4,
                  font=(font_family, 12, "bold"), foreground="#C00000").pack(side=tk.LEFT, padx=2)

        # 计时
        ttk.Label(ctrl, text="⏱", font=("Segoe UI Emoji", 12)).pack(side=tk.LEFT, padx=(10, 0))
        self.time_var = tk.StringVar(value="0")
        ttk.Label(ctrl, textvariable=self.time_var, width=5,
                  font=(font_family, 12, "bold"), foreground="#0060C0").pack(side=tk.LEFT, padx=2)

        ttk.Label(main_frame, text="左键翻开 | 右键插旗 | 中键/双击快速翻开",
                  font=(font_family, 9), foreground="#606060").pack(anchor=tk.W, pady=(0, 4))

        self.grid_frame = ttk.Frame(main_frame)
        self.grid_frame.pack()

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    def new_game(self):
        self._stop_timer()
        diff = self.diff_var.get()
        if diff == "自定义":
            self.game.set_custom(int(self.custom_rows.get()),
                                 int(self.custom_cols.get()),
                                 int(self.custom_mines.get()))
        else:
            self.game.set_difficulty(diff)
        self.smiley_btn.config(text="😊")
        self._rebuild_grid()
        self._update_status()

    def _rebuild_grid(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.cell_buttons = {}
        font_family = self.current_font[0]
        cell_size = 28 if self.game.cols <= 16 else 22
        font_sz = 9 if self.game.cols <= 16 else 8
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                btn = tk.Button(self.grid_frame, width=2, height=1,
                                font=(font_family, font_sz, "bold"),
                                relief=tk.RAISED, bg="#C0C0C0",
                                activebackground="#D0D0D0")
                btn.grid(row=r, column=c, padx=0, pady=0)
                btn.bind("<Button-1>", lambda e, r=r, c=c: self._on_reveal(r, c))
                btn.bind("<Button-3>", lambda e, r=r, c=c: self._on_flag(r, c))
                btn.bind("<Button-2>", lambda e, r=r, c=c: self._on_chord(r, c))
                btn.bind("<Double-Button-1>", lambda e, r=r, c=c: self._on_chord(r, c))
                self.cell_buttons[(r, c)] = btn

    def _on_reveal(self, r, c):
        status, changed = self.game.reveal(r, c)
        if status == "invalid":
            return
        if changed and not self.timer_running and self.game.start_time:
            self._start_timer()
        for cr, cc in changed:
            self._render_cell(cr, cc)
        self._update_status()
        if status == "exploded":
            self._stop_timer()
            self._render_mines()
            self.cell_buttons[(r, c)].config(bg="#FF4040")
            self.smiley_btn.config(text="😵")
            messagebox.showerror("游戏结束", f"💥 踩到地雷了！")
        elif status == "won":
            self._stop_timer()
            self.smiley_btn.config(text="😎")
            messagebox.showinfo("恭喜", f"🎉 你赢了！用时 {self._elapsed()} 秒")

    def _on_flag(self, r, c):
        flagged = self.game.toggle_flag(r, c)
        if flagged is None:
            return
        self.cell_buttons[(r, c)].config(
            text="🚩" if flagged else "",
            fg="#C00000" if flagged else "#000000"
        )
        self._update_status()

    def _on_chord(self, r, c):
        changed = self.game.chord(r, c)
        for cr, cc in changed:
            self._render_cell(cr, cc)
        self._update_status()
        if self.game.game_over and not self.game.won:
            self._stop_timer()
            self._render_mines()
            self.smiley_btn.config(text="😵")
            messagebox.showerror("游戏结束", "💥 踩到地雷了！")
        elif self.game.won:
            self._stop_timer()
            self.smiley_btn.config(text="😎")
            messagebox.showinfo("恭喜", f"🎉 你赢了！用时 {self._elapsed()} 秒")

    def _render_cell(self, r, c):
        btn = self.cell_buttons[(r, c)]
        v = self.game.board[r][c]
        btn.config(relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED,
                   disabledforeground=NUMBER_COLORS.get(v, "#000000"),
                   text=str(v) if v > 0 else "")

    def _render_mines(self):
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                is_mine = self.game.board[r][c] == -1
                if is_mine and not self.game.flagged[r][c]:
                    self.cell_buttons[(r, c)].config(
                        text="💣", relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED)
                elif not is_mine and self.game.flagged[r][c]:
                    self.cell_buttons[(r, c)].config(
                        text="❌", relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED)

    def _update_status(self):
        self.mine_var.set(str(self.game.remaining_mines()))

    def _start_timer(self):
        self.timer_running = True
        self._tick()

    def _tick(self):
        if not self.timer_running:
            return
        self.time_var.set(str(self._elapsed()))
        self.root.after(500, self._tick)

    def _stop_timer(self):
        self.timer_running = False
        self.time_var.set(str(self._elapsed()))

    def _elapsed(self):
        if self.game.start_time is None:
            return 0
        return int(time.time() - self.game.start_time)


if __name__ == "__main__":
    root = tk.Tk()
    app = AdvancedMinesweeperUI(root)
    if root.winfo_exists():
        root.mainloop()
