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


# ── 难度配置 (列, 行, 牌对数) ──
DIFFICULTIES = {
    "入门(4×3)":  (4, 3, 6),
    "简单(4×4)":  (4, 4, 8),
    "中等(6×4)":  (6, 4, 12),
    "困难(6×6)":  (6, 6, 18),
}

# ── 符号和颜色 ──
SYMBOLS = [
    ("★", "#FFD600"), ("♥", "#E53935"), ("♦", "#FF7043"), ("♣", "#43A047"),
    ("♠", "#1E88E5"), ("●", "#8E24AA"), ("▲", "#00ACC1"), ("■", "#F4511E"),
    ("◆", "#3949AB"), ("♪", "#D81B60"), ("☺", "#FF8F00"), ("☀", "#FFB300"),
    ("✿", "#E91E63"), ("⚡", "#FDD835"), ("☁", "#90A4AE"), ("♞", "#5D4037"),
    ("⚓", "#1565C0"), ("☮", "#66BB6A"),
]

CARD_BACK_COLOR = "#1565C0"
CARD_FRONT_COLOR = "#FFF8E1"
MATCH_COLOR = "#66BB6A"
SELECTED_COLOR = "#FF7043"
FLIP_DELAY_MS = 600


class MemoryAdvLogic:
    """记忆翻牌进阶逻辑"""

    def __init__(self):
        self.difficulty = "简单(4×4)"
        self.reset()

    def reset(self, diff=None):
        if diff:
            self.difficulty = diff
        cols, rows, pairs = DIFFICULTIES[self.difficulty]
        self.cols = cols
        self.rows = rows
        self.total_pairs = pairs
        chosen = SYMBOLS[:pairs]
        deck = [(sym, clr) for sym, clr in chosen] * 2
        random.shuffle(deck)
        self.cards = [[sym, clr, False, False] for sym, clr in deck]
        self.selected = []
        self.moves = 0
        self.matched_pairs = 0
        self.start_time = None
        self.elapsed = 0.0
        self.game_over = False
        self.running = False
        self.locked = False
        self.combo = 0
        self.max_combo = 0
        self.score = 0

    def start(self):
        self.reset(self.difficulty)
        self.running = True
        self.start_time = time.time()

    def flip(self, idx):
        if self.locked or self.game_over:
            return False, False
        card = self.cards[idx]
        if card[2] or card[3]:   # face_up or matched
            return False, False
        card[2] = True
        self.selected.append(idx)
        if len(self.selected) == 2:
            self.moves += 1
            a, b = self.selected
            if self.cards[a][0] == self.cards[b][0]:
                self.cards[a][3] = True
                self.cards[b][3] = True
                self.matched_pairs += 1
                self.combo += 1
                self.max_combo = max(self.max_combo, self.combo)
                self.score += 100 + self.combo * 20
                self.selected = []
                won = self.matched_pairs >= self.total_pairs
                if won:
                    self.elapsed = time.time() - self.start_time if self.start_time else 0
                    self.game_over = True
                    self.running = False
                return True, won
            else:
                self.combo = 0
                self.locked = True
                return False, False
        return False, False

    def flip_back(self):
        for idx in self.selected:
            if not self.cards[idx][3]:
                self.cards[idx][2] = False
        self.selected = []
        self.locked = False

    def get_elapsed(self):
        if self.running and self.start_time:
            return time.time() - self.start_time
        return self.elapsed

    def get_stars(self):
        """星级评价"""
        optimal = self.total_pairs  # 最少步数
        ratio = self.moves / optimal if optimal > 0 else 99
        if ratio <= 1.3:
            return 3
        elif ratio <= 1.8:
            return 2
        return 1


class MemoryAdvUI(PDFToolBase):
    """记忆翻牌进阶界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = MemoryAdvLogic()
        self.best_scores = {}    # {difficulty: (score, time, stars)}
        self._setup_ui()
        self.game.reset()
        self._resize_canvas()
        self._draw()
        self._update_best()

    def _setup_ui(self):
        self.root.title("记忆翻牌进阶")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main = ttk.Frame(self.root, padding="6")
        main.pack(fill=tk.BOTH, expand=True)

        # 标题
        ttk.Label(main, text="🃏 记忆翻牌进阶", font=(font_family, 16, "bold"),
                  foreground="#1565C0").pack(pady=(0, 4))

        # 信息栏
        info = ttk.Frame(main)
        info.pack(fill=tk.X, pady=(0, 4))
        self.moves_var = tk.StringVar(value="步数: 0")
        self.pairs_var = tk.StringVar(value="配对: 0/8")
        self.time_var = tk.StringVar(value="时间: 0.0s")
        self.combo_var = tk.StringVar(value="连击: 0")
        self.score_var = tk.StringVar(value="分数: 0")
        ttk.Label(info, textvariable=self.moves_var,
                  font=(font_family, 11, "bold"), foreground="#5D4037").pack(side=tk.LEFT)
        ttk.Label(info, textvariable=self.combo_var,
                  font=(font_family, 11, "bold"), foreground="#FF6F00").pack(side=tk.LEFT, padx=14)
        ttk.Label(info, textvariable=self.score_var,
                  font=(font_family, 11, "bold"), foreground="#E53935").pack(side=tk.LEFT, padx=14)
        ttk.Label(info, textvariable=self.pairs_var,
                  font=(font_family, 10), foreground="#2E7D32").pack(side=tk.RIGHT, padx=(10, 0))
        ttk.Label(info, textvariable=self.time_var,
                  font=(font_family, 10), foreground="#1565C0").pack(side=tk.RIGHT)

        # 控制栏
        ctrl = ttk.Frame(main)
        ctrl.pack(fill=tk.X, pady=(0, 4))
        self.diff_var = tk.StringVar(value="简单(4×4)")
        for name in DIFFICULTIES:
            ttk.Radiobutton(ctrl, text=name, variable=self.diff_var,
                            value=name, command=self._on_diff).pack(side=tk.LEFT, padx=2)
        ttk.Button(ctrl, text="新游戏", command=self._new_game).pack(side=tk.LEFT, padx=(10, 0))

        # 最佳记录
        self.best_var = tk.StringVar(value="最佳: --")
        ttk.Label(main, textvariable=self.best_var,
                  font=(font_family, 9), foreground="#9E9E9E").pack(anchor=tk.W)

        # 画布
        self.canvas = tk.Canvas(main, bg="#E8EAF6", highlightthickness=2,
                                highlightbackground="#9FA8DA")
        self.canvas.pack(pady=(0, 4))
        self.canvas.bind("<Button-1>", self._on_click)

        self._timer_id = None

    def _calc_layout(self):
        cols, rows = self.game.cols, self.game.rows
        max_w, max_h = 580, 480
        gap = 6
        cw = min(90, (max_w - gap * (cols + 1)) // cols)
        ch = min(100, (max_h - gap * (rows + 1)) // rows)
        canvas_w = cw * cols + gap * (cols + 1)
        canvas_h = ch * rows + gap * (rows + 1)
        return cw, ch, gap, canvas_w, canvas_h

    def _card_rect(self, idx):
        cols = self.game.cols
        cw, ch, gap, _, _ = self._calc_layout()
        r = idx // cols
        col = idx % cols
        x1 = gap + col * (cw + gap)
        y1 = gap + r * (ch + gap)
        return x1, y1, x1 + cw, y1 + ch

    def _on_diff(self):
        if self.game.running:
            return
        self.game.difficulty = self.diff_var.get()
        self.game.reset(self.diff_var.get())
        self._resize_canvas()
        self._update_info()
        self._draw()
        self._update_best()

    def _new_game(self):
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
            self._timer_id = None
        self.game.start()
        self._resize_canvas()
        self._update_info()
        self._draw()
        self._update_best()
        self._tick_timer()

    def _resize_canvas(self):
        _, _, _, cw, ch = self._calc_layout()
        self.canvas.config(width=cw, height=ch)

    def _tick_timer(self):
        if self.game.running:
            t = self.game.get_elapsed()
            self.time_var.set(f"时间: {t:.1f}s")
            self._timer_id = self.root.after(100, self._tick_timer)
        else:
            self._update_time()

    def _on_click(self, event):
        if not self.game.running or self.game.locked or self.game.game_over:
            return
        for idx in range(len(self.game.cards)):
            x1, y1, x2, y2 = self._card_rect(idx)
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self._try_flip(idx)
                return

    def _try_flip(self, idx):
        matched, won = self.game.flip(idx)
        self._update_info()
        self._draw()
        if won:
            self._win()
            return
        if self.game.locked:
            self.root.after(FLIP_DELAY_MS, self._flip_back_draw)

    def _flip_back_draw(self):
        self.game.flip_back()
        self._update_info()
        self._draw()

    def _win(self):
        t = self.game.get_elapsed()
        stars = self.game.get_stars()
        star_str = "⭐" * stars
        # 更新最佳
        diff = self.game.difficulty
        prev = self.best_scores.get(diff)
        if prev is None or self.game.score > prev[0]:
            self.best_scores[diff] = (self.game.score, t, stars)
        self._update_best()
        self._update_info()
        self._draw()
        messagebox.showinfo("通关",
                            f"🎉 全部配对完成！\n"
                            f"步数: {self.game.moves}\n"
                            f"用时: {t:.1f} 秒\n"
                            f"分数: {self.game.score}\n"
                            f"最大连击: {self.game.max_combo}\n"
                            f"评级: {star_str}")

    def _update_info(self):
        self.moves_var.set(f"步数: {self.game.moves}")
        self.pairs_var.set(f"配对: {self.game.matched_pairs}/{self.game.total_pairs}")
        self.combo_var.set(f"连击: {self.game.combo}")
        self.score_var.set(f"分数: {self.game.score}")

    def _update_time(self):
        t = self.game.get_elapsed()
        self.time_var.set(f"时间: {t:.1f}s")

    def _update_best(self):
        diff = self.game.difficulty
        prev = self.best_scores.get(diff)
        if prev:
            self.best_var.set(f"最佳: {prev[0]}分 / {prev[1]:.1f}s / {'⭐' * prev[2]}")
        else:
            self.best_var.set("最佳: --")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        font_family = self.current_font[0]
        cw, ch, gap, _, _ = self._calc_layout()

        for idx in range(len(self.game.cards)):
            x1, y1, x2, y2 = self._card_rect(idx)
            card = self.game.cards[idx]
            sym, clr, face_up, matched = card

            if matched:
                self._draw_front(c, x1, y1, x2, y2, sym, clr, font_family, cw, ch,
                                 border=MATCH_COLOR, bw=3)
            elif face_up:
                border = SELECTED_COLOR if idx in self.game.selected else CARD_BACK_COLOR
                self._draw_front(c, x1, y1, x2, y2, sym, clr, font_family, cw, ch,
                                 border=border, bw=3)
            else:
                self._draw_back(c, x1, y1, x2, y2, cw, ch)

    def _draw_back(self, c, x1, y1, x2, y2, cw, ch):
        c.create_rectangle(x1, y1, x2, y2, fill=CARD_BACK_COLOR, outline="#0D47A1", width=2)
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        inset = 10
        c.create_polygon(cx, y1 + inset, x2 - inset, cy,
                         cx, y2 - inset, x1 + inset, cy,
                         fill="", outline="#1976D2", width=2)
        s = 7
        c.create_polygon(cx, cy - s, cx + s, cy, cx, cy + s, cx - s, cy,
                         fill="#1976D2", outline="")

    def _draw_front(self, c, x1, y1, x2, y2, sym, clr, font_family, cw, ch,
                    border="#0D47A1", bw=2):
        c.create_rectangle(x1, y1, x2, y2, fill=CARD_FRONT_COLOR, outline=border, width=bw)
        font_size = min(cw, ch) // 2
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        c.create_text(cx, cy, text=sym, fill=clr, font=(font_family, font_size, "bold"))


if __name__ == "__main__":
    root = tk.Tk()
    app = MemoryAdvUI(root)
    if root.winfo_exists():
        root.mainloop()
