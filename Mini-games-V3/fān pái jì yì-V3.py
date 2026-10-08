# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
from pathlib import Path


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


# ════════════════════════════════════════════════════════════
# 难度配置
# ════════════════════════════════════════════════════════════
# (列数, 行数, 牌对数)
DIFFICULTIES = {
    "初级": (4, 3, 6),
    "中级": (4, 4, 8),
    "高级": (6, 4, 12),
}

# ── 牌面符号（每对一张，需要足够多） ──
SYMBOLS = ["★", "♥", "♦", "♣", "♠", "●", "▲", "■", "◆", "♪", "☺", "☀"]

# ── 符号对应颜色 ──
SYMBOL_COLORS = {
    "★": "#FFD600", "♥": "#E53935", "♦": "#FF7043", "♣": "#43A047",
    "♠": "#1E88E5", "●": "#8E24AA", "▲": "#00ACC1", "■": "#F4511E",
    "◆": "#3949AB", "♪": "#D81B60", "☺": "#FF8F00", "☀": "#FFB300",
}

# ── 绘制参数 ──
CARD_BACK_COLOR = "#1565C0"
CARD_BACK_PATTERN = "#1976D2"
CARD_FRONT_COLOR = "#FFF8E1"
CARD_BORDER = "#0D47A1"
MATCH_GLOW = "#66BB6A"
HINT_GLOW = "#FFD600"
SELECTED_GLOW = "#FF7043"

FLIP_DELAY_MS = 700          # 不匹配时牌面展示时长


class MemoryLogic:
    """翻牌记忆游戏逻辑部分（纯状态与算法，不涉及界面）

    棋盘上 N 张牌（偶数），两两配对。每次翻两张：
    - 相同 → 保持翻开，得分
    - 不同 → 短暂展示后翻回
    全部配对完成即通关，记录步数和时间。
    """

    def __init__(self):
        self.cols = 4
        self.rows = 4
        self.cards = []          # [(symbol, face_up, matched), ...]
        self.selected = []       # 当前翻开未配对的卡牌索引（最多 2 张）
        self.moves = 0
        self.matched_pairs = 0
        self.total_pairs = 0
        self.start_time = None
        self.elapsed = 0.0
        self.game_over = False
        self.running = False
        self.locked = False      # 翻牌动画期间锁定输入
        self.difficulty = "中级"

    def reset(self, difficulty=None):
        if difficulty:
            self.difficulty = difficulty
        cols, rows, pairs = DIFFICULTIES[self.difficulty]
        self.cols = cols
        self.rows = rows
        self.total_pairs = pairs
        # 随机选取符号并配对
        chosen = SYMBOLS[:pairs]
        deck = chosen * 2
        random.shuffle(deck)
        self.cards = [[sym, False, False] for sym in deck]
        self.selected = []
        self.moves = 0
        self.matched_pairs = 0
        self.start_time = None
        self.elapsed = 0.0
        self.game_over = False
        self.running = False
        self.locked = False

    def start(self):
        self.reset(self.difficulty)
        self.running = True
        self.start_time = time.time()

    def get_card(self, idx):
        return self.cards[idx]

    def card_count(self):
        return len(self.cards)

    def flip(self, idx):
        """翻开一张牌。返回 (matched_this_turn, game_just_won)。
        matched_this_turn: 本次翻牌是否完成了一对匹配。
        """
        if self.locked or self.game_over:
            return False, False
        card = self.cards[idx]
        if card[1] or card[2]:     # 已翻开或已配对
            return False, False

        card[1] = True             # 翻开
        self.selected.append(idx)

        if len(self.selected) == 2:
            self.moves += 1
            a, b = self.selected
            if self.cards[a][0] == self.cards[b][0]:
                # 配对成功
                self.cards[a][2] = True
                self.cards[b][2] = True
                self.matched_pairs += 1
                self.selected = []
                won = self.matched_pairs >= self.total_pairs
                if won:
                    self.elapsed = (time.time() - self.start_time) if self.start_time else 0.0
                    self.game_over = True
                    self.running = False
                return True, won
            else:
                # 不匹配 → 需要延迟翻回
                self.locked = True
                return False, False
        return False, False

    def flip_back(self):
        """将未配对的两张翻牌翻回（延迟后调用）"""
        for idx in self.selected:
            if not self.cards[idx][2]:
                self.cards[idx][1] = False
        self.selected = []
        self.locked = False

    def get_elapsed(self):
        if self.running and self.start_time:
            return time.time() - self.start_time
        return self.elapsed

    def get_hint(self):
        """提示：随机返回一张未配对且未翻开的卡牌索引，无则返回 -1"""
        candidates = [i for i, c in enumerate(self.cards)
                      if not c[1] and not c[2]]
        return random.choice(candidates) if candidates else -1


# ════════════════════════════════════════════════════════════
# 界面
# ════════════════════════════════════════════════════════════

class MemoryUI(PDFToolBase):
    """翻牌记忆游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = MemoryLogic()
        self._animating = False
        self._setup_ui()
        self.game.reset()
        self._draw()

    def _setup_ui(self):
        self.root.title("翻牌记忆")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main = ttk.Frame(self.root, padding="8")
        main.pack(fill=tk.BOTH, expand=True)

        # ── 标题 ──
        ttk.Label(main, text="翻 牌 记 忆",
                  font=(font_family, 18, "bold"),
                  foreground="#1565C0").pack(pady=(0, 4))

        # ── 信息栏 ──
        info = ttk.Frame(main)
        info.pack(fill=tk.X, pady=(0, 4))
        self.moves_var = tk.StringVar(value="步数: 0")
        self.pairs_var = tk.StringVar(value="配对: 0/8")
        self.time_var = tk.StringVar(value="时间: 0.0s")
        ttk.Label(info, textvariable=self.moves_var,
                  font=(font_family, 12, "bold"), foreground="#5D4037").pack(side=tk.LEFT)
        ttk.Label(info, textvariable=self.pairs_var,
                  font=(font_family, 11), foreground="#2E7D32").pack(side=tk.LEFT, padx=(20, 0))
        ttk.Label(info, textvariable=self.time_var,
                  font=(font_family, 11), foreground="#1565C0").pack(side=tk.RIGHT)

        # ── 控制栏 ──
        ctrl = ttk.Frame(main)
        ctrl.pack(fill=tk.X, pady=(0, 4))
        self.diff_var = tk.StringVar(value="中级")
        for n in ("初级", "中级", "高级"):
            ttk.Radiobutton(ctrl, text=n, variable=self.diff_var,
                            value=n, command=self._on_diff).pack(side=tk.LEFT)
        ttk.Button(ctrl, text="新游戏", command=self._new_game,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(14, 0))
        ttk.Button(ctrl, text="提示", command=self._hint,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(6, 0))

        # ── 提示文字 ──
        self.msg_var = tk.StringVar(value="翻开两张牌，找到所有配对！")
        ttk.Label(main, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(pady=(0, 2))

        # ── 画布 ──
        # 画布尺寸根据难度动态调整
        self.canvas = tk.Canvas(main, bg="#E8EAF6", highlightthickness=2,
                                highlightbackground="#9FA8DA")
        self.canvas.pack(pady=(0, 4))
        self.canvas.bind("<Button-1>", self._on_click)

        self._hint_idx = -1
        self._hint_timer = None
        self._timer_id = None

    def _calc_layout(self):
        """根据当前难度计算牌面尺寸和画布大小"""
        cols = self.game.cols
        rows = self.game.rows
        # 牌面尺寸：保证画布不超过 560×500
        max_w, max_h = 560, 500
        gap = 8
        card_w = min(100, (max_w - gap * (cols + 1)) // cols)
        card_h = min(110, (max_h - gap * (rows + 1)) // rows)
        canvas_w = card_w * cols + gap * (cols + 1)
        canvas_h = card_h * rows + gap * (rows + 1)
        return card_w, card_h, gap, canvas_w, canvas_h

    def _card_rect(self, idx):
        """返回第 idx 张牌的画布矩形 (x1, y1, x2, y2)"""
        cols = self.game.cols
        card_w, card_h, gap, _, _ = self._calc_layout()
        row = idx // cols
        col = idx % cols
        x1 = gap + col * (card_w + gap)
        y1 = gap + row * (card_h + gap)
        return x1, y1, x1 + card_w, y1 + card_h

    # ── 游戏控制 ──

    def _on_diff(self):
        if self.game.running:
            return
        self.game.difficulty = self.diff_var.get()
        self.game.reset(self.diff_var.get())
        self._resize_canvas()
        self._update_info()
        self._draw()

    def _new_game(self):
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
            self._timer_id = None
        if self._hint_timer:
            self.root.after_cancel(self._hint_timer)
            self._hint_timer = None
        self._hint_idx = -1
        self.game.start()
        self._resize_canvas()
        self._update_info()
        self._draw()
        self.msg_var.set("翻开两张牌，找到所有配对！")
        self._tick_timer()

    def _resize_canvas(self):
        _, _, _, cw, ch = self._calc_layout()
        self.canvas.config(width=cw, height=ch)

    def _hint(self):
        if not self.game.running or self.game.locked:
            return
        idx = self.game.get_hint()
        if idx >= 0:
            self._hint_idx = idx
            self._draw()
            if self._hint_timer:
                self.root.after_cancel(self._hint_timer)
            self._hint_timer = self.root.after(1200, self._clear_hint)

    def _clear_hint(self):
        self._hint_idx = -1
        self._hint_timer = None
        self._draw()

    def _tick_timer(self):
        if self.game.running:
            self._update_time()
            self._timer_id = self.root.after(100, self._tick_timer)
        else:
            self._update_time()

    # ── 点击处理 ──

    def _on_click(self, event):
        if not self.game.running or self.game.locked or self.game.game_over:
            return
        # 找到点击的牌
        for idx in range(self.game.card_count()):
            x1, y1, x2, y2 = self._card_rect(idx)
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                self._try_flip(idx)
                return

    def _try_flip(self, idx):
        matched, won = self.game.flip(idx)
        self._hint_idx = -1
        self._update_info()
        self._draw()

        if won:
            self._win()
            return

        if self.game.locked:
            # 两张不匹配，延迟翻回
            self.root.after(FLIP_DELAY_MS, self._flip_back_and_draw)

    def _flip_back_and_draw(self):
        self.game.flip_back()
        self._update_info()
        self._draw()

    def _win(self):
        self._update_info()
        self._draw()
        m = self.game.moves
        t = self.game.get_elapsed()
        self.msg_var.set(f"恭喜通关！{m} 步，用时 {t:.1f} 秒")
        messagebox.showinfo("通关",
                            f"恭喜全部配对成功！\n"
                            f"步数: {m}\n"
                            f"用时: {t:.1f} 秒\n"
                            f"难度: {self.game.difficulty}")

    # ── 信息更新 ──

    def _update_info(self):
        self.moves_var.set(f"步数: {self.game.moves}")
        self.pairs_var.set(f"配对: {self.game.matched_pairs}/{self.game.total_pairs}")

    def _update_time(self):
        t = self.game.get_elapsed()
        self.time_var.set(f"时间: {t:.1f}s")

    # ── 绘制 ──

    def _draw(self):
        c = self.canvas
        c.delete("all")
        font_family = self.current_font[0]
        card_w, card_h, gap, _, _ = self._calc_layout()

        for idx in range(self.game.card_count()):
            x1, y1, x2, y2 = self._card_rect(idx)
            card = self.game.get_card(idx)
            sym, face_up, matched = card

            if matched:
                # 已配对：绿色边框
                self._draw_card_front(c, x1, y1, x2, y2, sym,
                                      font_family, card_w, card_h,
                                      border=MATCH_GLOW, bw=3)
            elif face_up:
                # 翻开中
                is_sel = idx in self.game.selected
                border = SELECTED_GLOW if is_sel else CARD_BACK_PATTERN
                self._draw_card_front(c, x1, y1, x2, y2, sym,
                                      font_family, card_w, card_h,
                                      border=border, bw=3)
            elif idx == self._hint_idx:
                # 提示高亮
                self._draw_card_back(c, x1, y1, x2, y2,
                                     card_w, card_h,
                                     border=HINT_GLOW, bw=3)
            else:
                # 牌背
                self._draw_card_back(c, x1, y1, x2, y2, card_w, card_h)

    def _draw_card_back(self, c, x1, y1, x2, y2, cw, ch,
                        border=CARD_BORDER, bw=2):
        """绘制牌背"""
        # 主体
        c.create_rectangle(x1, y1, x2, y2, fill=CARD_BACK_COLOR,
                           outline=border, width=bw)
        # 内部装饰菱形
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        inset = 12
        c.create_polygon(cx, y1 + inset, x2 - inset, cy,
                         cx, y2 - inset, x1 + inset, cy,
                         fill="", outline=CARD_BACK_PATTERN, width=2)
        # 中心小菱形
        s = 8
        c.create_polygon(cx, cy - s, cx + s, cy,
                         cx, cy + s, cx - s, cy,
                         fill=CARD_BACK_PATTERN, outline="")

    def _draw_card_front(self, c, x1, y1, x2, y2, sym,
                         font_family, cw, ch,
                         border=CARD_BORDER, bw=2):
        """绘制牌面"""
        # 主体
        c.create_rectangle(x1, y1, x2, y2, fill=CARD_FRONT_COLOR,
                           outline=border, width=bw)
        # 符号
        color = SYMBOL_COLORS.get(sym, "#333333")
        font_size = min(cw, ch) // 2
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        c.create_text(cx, cy, text=sym, fill=color,
                      font=(font_family, font_size, "bold"))


if __name__ == "__main__":
    root = tk.Tk()
    app = MemoryUI(root)
    if root.winfo_exists():
        root.mainloop()
