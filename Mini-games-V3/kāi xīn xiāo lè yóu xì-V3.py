# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
from collections import deque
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


class Match3Logic:
    """开心消乐（三消 Match-3）游戏逻辑部分（纯状态与算法，不涉及界面）

    8×8 棋盘，6 种颜色编号 1..6，EMPTY=0。两张并行网格：
      colors[r][c]   —— 颜色
      specials[r][c] —— 特效类型（NORMAL / LINE_H 清行 / LINE_V 清列 / BOMB 清 3×3）
    交换相邻两格后若形成横/竖 ≥3 同色即消除，上方下落、顶部补充，
    可连锁（combo）。4 连生成直线特效，5 连或 L/T 交点生成爆炸特效。
    """

    ROWS, COLS = 8, 8
    NUM_COLORS = 6
    EMPTY = 0
    NORMAL, LINE_H, LINE_V, BOMB = 0, 1, 2, 3

    def __init__(self):
        self.reset()

    # ---- 初始化 ----

    def _rand_color(self):
        return random.randint(1, self.NUM_COLORS)

    def reset(self):
        """生成初始盘：无既有三连、且至少有一步可用"""
        for _ in range(300):
            self.colors = [[0] * self.COLS for _ in range(self.ROWS)]
            self.specials = [[self.NORMAL] * self.COLS for _ in range(self.ROWS)]
            for r in range(self.ROWS):
                for c in range(self.COLS):
                    self.colors[r][c] = self._safe_color(r, c)
            if not self.find_matches()[0] and self.has_valid_move():
                break
        self.score = 0
        self.combo = 0
        self.game_over = False

    def _safe_color(self, r, c):
        """选一个不会与左侧两格或上侧两格立即构成三连的颜色"""
        forbid = set()
        if c >= 2 and self.colors[r][c - 1] == self.colors[r][c - 2] != 0:
            forbid.add(self.colors[r][c - 1])
        if r >= 2 and self.colors[r - 1][c] == self.colors[r - 2][c] != 0:
            forbid.add(self.colors[r - 1][c])
        choices = [v for v in range(1, self.NUM_COLORS + 1) if v not in forbid]
        return random.choice(choices)

    def in_board(self, r, c):
        return 0 <= r < self.ROWS and 0 <= c < self.COLS

    def color(self, r, c):
        return self.colors[r][c]

    def special(self, r, c):
        return self.specials[r][c]

    def remaining(self):
        """非空格数量"""
        return sum(1 for r in range(self.ROWS) for c in range(self.COLS)
                   if self.colors[r][c] != self.EMPTY)

    # ---- 匹配识别 ----

    def find_matches(self):
        """扫描全盘，返回 (matched_set, groups)

        matched_set: 所有处于 ≥3 同色连续段中的格子集合
        groups: 每个连续段的 {'cells': [有序格], 'orient': 'H'/'V', 'length': n}
        无匹配时 matched_set 为空集。
        """
        matched = set()
        groups = []
        # 横向连续段
        for r in range(self.ROWS):
            c = 0
            while c < self.COLS:
                col = self.colors[r][c]
                if col == self.EMPTY:
                    c += 1
                    continue
                run = 1
                while c + run < self.COLS and self.colors[r][c + run] == col:
                    run += 1
                if run >= 3:
                    cells = [(r, c + i) for i in range(run)]
                    matched.update(cells)
                    groups.append({'cells': cells, 'orient': 'H', 'length': run})
                c += run
        # 竖向连续段
        for c in range(self.COLS):
            r = 0
            while r < self.ROWS:
                col = self.colors[r][c]
                if col == self.EMPTY:
                    r += 1
                    continue
                run = 1
                while r + run < self.ROWS and self.colors[r + run][c] == col:
                    run += 1
                if run >= 3:
                    cells = [(r + i, c) for i in range(run)]
                    matched.update(cells)
                    groups.append({'cells': cells, 'orient': 'V', 'length': run})
                r += run
        return matched, groups

    # ---- 交换 ----

    def adjacent(self, a, b):
        return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1

    def swap(self, a, b):
        """交换两格的颜色与特效（原地）"""
        (r1, c1), (r2, c2) = a, b
        self.colors[r1][c1], self.colors[r2][c2] = self.colors[r2][c2], self.colors[r1][c1]
        self.specials[r1][c1], self.specials[r2][c2] = self.specials[r2][c2], self.specials[r1][c1]

    def begin_move(self):
        """一次有效交换开始，重置连锁计数"""
        self.combo = 0

    # ---- 消除与特效生成 ----

    def apply_clear_and_spawn(self, matched, groups, swap_pos=None):
        """消除一批匹配格，并按段形状生成特效方块，返回本轮清除格数

        swap_pos: 玩家交换的落点，优先生成特效的位置（连锁轮为 None）。
        特效判定：L/T 交点或长度 ≥5 → BOMB；长度 ==4 → 对应方向直线。
        """
        # 统计每格所属的段，交点（≥2 段）用于识别 L/T
        cell_group_count = {}
        for g in groups:
            for cell in g['cells']:
                cell_group_count[cell] = cell_group_count.get(cell, 0) + 1

        spawn = {}   # (r,c) -> special_type
        for g in groups:
            cells = g['cells']
            length = g['length']
            orient = g['orient']
            cross = [x for x in cells if cell_group_count.get(x, 0) >= 2]
            if cross:
                sp = self.BOMB
                pos = cross[0]
            elif length >= 5:
                sp = self.BOMB
                pos = cells[length // 2]
            elif length == 4:
                sp = self.LINE_H if orient == 'H' else self.LINE_V
                pos = cells[length // 2]
            else:
                continue
            if swap_pos is not None and swap_pos in cells:
                pos = swap_pos
            # BOMB 优先级高于直线：若同格已定 BOMB 不被直线覆盖
            if pos in spawn and spawn[pos] == self.BOMB and sp != self.BOMB:
                continue
            spawn[pos] = sp

        # 生成特效的格：保留颜色、改特效类型，不参与本轮清除
        for (r, c), sp in spawn.items():
            self.specials[r][c] = sp

        seed = set(matched) - set(spawn.keys())
        to_clear = self._expand_specials(seed)

        self.combo += 1
        count = 0
        for (r, c) in to_clear:
            if self.colors[r][c] != self.EMPTY:
                self.colors[r][c] = self.EMPTY
                self.specials[r][c] = self.NORMAL
                count += 1
        self.score += count * 10 * self.combo
        return count

    def _expand_specials(self, seed):
        """从待消集合出发，连锁触发其中的特效方块，返回最终被清除的格集合"""
        result = set()
        triggered = set()
        queue = deque(seed)
        while queue:
            cell = queue.popleft()
            if cell in result:
                continue
            result.add(cell)
            r, c = cell
            sp = self.specials[r][c]
            if sp == self.NORMAL or cell in triggered:
                continue
            triggered.add(cell)
            for a in self._special_affected(r, c, sp):
                if a not in result:
                    queue.append(a)
        return result

    def _special_affected(self, r, c, sp):
        """某特效方块触发后波及的格子"""
        affected = []
        if sp == self.LINE_H:
            affected = [(r, cc) for cc in range(self.COLS)]
        elif sp == self.LINE_V:
            affected = [(rr, c) for rr in range(self.ROWS)]
        elif sp == self.BOMB:
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    nr, nc = r + dr, c + dc
                    if self.in_board(nr, nc):
                        affected.append((nr, nc))
        return affected

    # ---- 下落与补充 ----

    def gravity(self):
        """每列非空方块下沉填补空洞（保持相对顺序，同时移动特效）"""
        for c in range(self.COLS):
            stack_col = [(self.colors[r][c], self.specials[r][c])
                         for r in range(self.ROWS) if self.colors[r][c] != self.EMPTY]
            pad = self.ROWS - len(stack_col)
            col = [(self.EMPTY, self.NORMAL)] * pad + stack_col
            for r in range(self.ROWS):
                self.colors[r][c], self.specials[r][c] = col[r]

    def refill(self):
        """顶部空格补充新的随机颜色普通方块"""
        for c in range(self.COLS):
            for r in range(self.ROWS):
                if self.colors[r][c] == self.EMPTY:
                    self.colors[r][c] = self._rand_color()
                    self.specials[r][c] = self.NORMAL

    # ---- 可用步与重排 ----

    def has_valid_move(self):
        """是否存在至少一步能立即形成匹配的相邻交换"""
        for r in range(self.ROWS):
            for c in range(self.COLS):
                for dr, dc in ((0, 1), (1, 0)):
                    nr, nc = r + dr, c + dc
                    if not self.in_board(nr, nc):
                        continue
                    self.swap((r, c), (nr, nc))
                    hit = bool(self.find_matches()[0])
                    self.swap((r, c), (nr, nc))
                    if hit:
                        return True
        return False

    def reshuffle(self):
        """打乱现有 (颜色, 特效) 位置，直到无即时三连且有可用步"""
        cells = [(r, c) for r in range(self.ROWS) for c in range(self.COLS)]
        items = [(self.colors[r][c], self.specials[r][c]) for (r, c) in cells]
        for _ in range(300):
            random.shuffle(items)
            for (r, c), (col, sp) in zip(cells, items):
                self.colors[r][c] = col
                self.specials[r][c] = sp
            if not self.find_matches()[0] and self.has_valid_move():
                return True
        return True


# 绘制参数
CELL = 56                         # 方块格尺寸
MARGIN = 20                       # 画布边距
CANVAS_W = MARGIN * 2 + Match3Logic.COLS * CELL   # 8 列 → 488
CANVAS_H = MARGIN * 2 + Match3Logic.ROWS * CELL   # 8 行 → 488
BLOCK_PAD = 3

# 6 种高区分度纯色
COLORS = [
    "#E74C3C",   # 红
    "#3498DB",   # 蓝
    "#2ECC71",   # 绿
    "#F1C40F",   # 黄
    "#9B59B6",   # 紫
    "#E67E22",   # 橙
]

# 模式参数
MOVES_LIMIT = 20                  # 限步模式步数
TARGET_SCORE = 1000               # 限步模式目标分
TIME_LIMIT = 90                   # 限时模式秒数

CLEAR_DELAY = 180                 # 消除高亮停留（毫秒）
FALL_DELAY = 130                  # 下落后停留（毫秒）


class Match3UI(PDFToolBase):
    """开心消乐游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = Match3Logic()
        self.mode = tk.StringVar(value="moves")
        self.selected = None
        self.busy = False
        self.moves_left = MOVES_LIMIT
        self.time_left = TIME_LIMIT
        self.elapsed = 0
        self.timer_running = False
        self.token = 0            # 动画世代标记，重开时使旧回调失效
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("开心消乐游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 模式选择区
        mode_frame = ttk.Frame(main_frame)
        mode_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(mode_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        for text, val in (("限步达标", "moves"), ("限时刷分", "time"), ("无尽模式", "endless")):
            ttk.Radiobutton(mode_frame, text=text, variable=self.mode, value=val,
                            command=self.new_game,
                            style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(4, 0))

        # 状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.score_var = tk.StringVar(value="得分: 0")
        self.goal_var = tk.StringVar(value="")
        self.combo_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.goal_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT, padx=(16, 0))
        ttk.Label(status_frame, textvariable=self.combo_var,
                  font=(font_family, 11, "bold"), foreground="#E74C3C").pack(side=tk.LEFT, padx=(16, 0))

        # 按钮区
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=(0, 6))
        ttk.Button(button_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)
        self.msg_var = tk.StringVar(value="点击两个相邻方块交换，三个及以上同色即可消除")
        ttk.Label(button_frame, textvariable=self.msg_var, font=(font_family, 9),
                  foreground="#888888").pack(side=tk.LEFT, padx=(16, 0))

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=CANVAS_W, height=CANVAS_H,
            bg="#2C3E50", highlightthickness=1, highlightbackground="#1A252F"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 坐标转换 ----

    def cell_rect(self, r, c):
        x0 = MARGIN + c * CELL + BLOCK_PAD
        y0 = MARGIN + r * CELL + BLOCK_PAD
        return x0, y0, x0 + CELL - BLOCK_PAD * 2, y0 + CELL - BLOCK_PAD * 2

    def cell_center(self, r, c):
        return MARGIN + c * CELL + CELL // 2, MARGIN + r * CELL + CELL // 2

    def px_to_cell(self, x, y):
        c = (x - MARGIN) // CELL
        r = (y - MARGIN) // CELL
        if 0 <= r < self.game.ROWS and 0 <= c < self.game.COLS:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式重新开始一局"""
        self.token += 1                 # 令进行中的动画回调失效
        self.game.reset()
        self.selected = None
        self.busy = False
        self.moves_left = MOVES_LIMIT
        self.time_left = TIME_LIMIT
        self.elapsed = 0
        self.set_message("点击两个相邻方块交换，三个及以上同色即可消除")
        self.start_timer()
        self.draw()
        self.update_status()

    def on_click(self, event):
        """处理点击：选中 / 交换"""
        if self.busy or self.game.game_over:
            return
        pos = self.px_to_cell(event.x, event.y)
        if pos is None or self.game.color(*pos) == Match3Logic.EMPTY:
            return
        if self.selected is None:
            self.selected = pos
            self.draw()
            return
        if self.selected == pos:
            self.selected = None
            self.draw()
            return
        a, b = self.selected, pos
        if not self.game.adjacent(a, b):
            self.selected = pos          # 非相邻：切换选中
            self.draw()
            return
        self.try_swap(a, b)

    def try_swap(self, a, b):
        """尝试交换：有效则进入连锁解算，无效则抖动回退"""
        self.game.swap(a, b)
        matched = self.game.find_matches()[0]
        if not matched:
            self.game.swap(a, b)         # 换回
            self.selected = None
            self.draw()
            self.set_message("这样交换无法消除，换个思路吧")
            self.shake(b)
            return
        # 有效交换
        self.game.begin_move()
        self.moves_left -= 1
        self.selected = None
        self.busy = True
        self.draw()
        self.update_status()
        token = self.token
        self.root.after(90, lambda: self.resolve_round(token, b))

    def resolve_round(self, token, swap_pos):
        """连锁解算的一轮：高亮本轮匹配 → 消除 → 下落补充 → 下一轮"""
        if token != self.token or self.game.game_over:
            return
        matched, groups = self.game.find_matches()
        if not matched:
            self.busy = False
            self.after_settle()
            return
        self.highlight(matched)
        self.root.after(CLEAR_DELAY, lambda: self.clear_round(token, matched, groups, swap_pos))

    def clear_round(self, token, matched, groups, swap_pos):
        if token != self.token or self.game.game_over:
            return
        self.game.apply_clear_and_spawn(matched, groups, swap_pos)
        self.game.gravity()
        self.game.refill()
        self.canvas.delete("hl")
        self.draw()
        self.update_status()
        if self.game.combo >= 2:
            self.combo_var.set(f"连锁 x{self.game.combo}!")
        self.root.after(FALL_DELAY, lambda: self.resolve_round(token, None))

    def after_settle(self):
        """连锁结束：清理提示、判定结束/死局"""
        self.combo_var.set("")
        if self.game.game_over:
            return
        m = self.mode.get()
        if m == "moves":
            if self.game.score >= TARGET_SCORE:
                self.end_game(f"恭喜过关！\n得分: {self.game.score}\n剩余步数: {self.moves_left}")
                return
            if self.moves_left <= 0:
                self.end_game(f"步数用尽，未达目标。\n得分: {self.game.score} / {TARGET_SCORE}")
                return
        if not self.game.has_valid_move():
            if m == "endless":
                self.end_game(f"无可消除的方块，游戏结束。\n得分: {self.game.score}")
                return
            self.game.reshuffle()
            self.set_message("无可消除方块，已自动重排")
            self.draw()

    def end_game(self, text):
        """结束对局并弹窗"""
        self.game.game_over = True
        self.busy = False
        self.stop_timer()
        self.set_message("游戏结束")
        messagebox.showinfo("游戏结束", text)

    # ---- 计时器 ----

    def start_timer(self):
        self.stop_timer()
        self.timer_running = True
        self._tick_timer()

    def stop_timer(self):
        self.timer_running = False

    def _tick_timer(self):
        if not self.timer_running or not self.root.winfo_exists():
            return
        if self.mode.get() == "time":
            self.time_left -= 1
            if self.time_left <= 0:
                self.time_left = 0
                self.update_status()
                if not self.game.game_over:
                    self.end_game(f"时间到！\n最终得分: {self.game.score}")
                return
        else:
            self.elapsed += 1
        self.update_status()
        self.root.after(1000, self._tick_timer)

    # ---- 状态刷新 ----

    def update_status(self):
        self.score_var.set(f"得分: {self.game.score}")
        m = self.mode.get()
        if m == "moves":
            self.goal_var.set(f"目标: {TARGET_SCORE}    剩余步数: {self.moves_left}")
        elif m == "time":
            self.goal_var.set(f"剩余时间: {self.time_left:02d}s")
        else:
            self.goal_var.set(f"用时: {self.elapsed // 60:02d}:{self.elapsed % 60:02d}")

    def set_message(self, text):
        self.msg_var.set(text)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：所有方块及其特效标记 + 选中高亮"""
        self.canvas.delete("all")
        for r in range(self.game.ROWS):
            for c in range(self.game.COLS):
                v = self.game.colors[r][c]
                if v == Match3Logic.EMPTY:
                    continue
                self.draw_block(r, c, COLORS[v - 1], self.game.specials[r][c])
        if self.selected:
            self.draw_select(self.selected)

    def draw_block(self, r, c, color, sp):
        x0, y0, x1, y1 = self.cell_rect(r, c)
        self.canvas.create_rectangle(x0, y0, x1, y1, fill=color,
                                     outline="#1A252F", width=1)
        cx, cy = self.cell_center(r, c)
        if sp == Match3Logic.LINE_H:
            self.canvas.create_line(x0 + 4, cy, x1 - 4, cy, fill="#FFFFFF",
                                    width=3, arrow=tk.BOTH)
        elif sp == Match3Logic.LINE_V:
            self.canvas.create_line(cx, y0 + 4, cx, y1 - 4, fill="#FFFFFF",
                                    width=3, arrow=tk.BOTH)
        elif sp == Match3Logic.BOMB:
            self.canvas.create_oval(cx - 9, cy - 9, cx + 9, cy + 9,
                                    outline="#FFFFFF", width=2)
            self.canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3,
                                    fill="#FFFFFF", outline="")

    def draw_select(self, pos):
        x0, y0, x1, y1 = self.cell_rect(*pos)
        self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2,
                                     outline="#FFD700", width=3, tags="sel")

    def highlight(self, cells):
        """本轮待消格白色闪烁框"""
        self.canvas.delete("hl")
        for (r, c) in cells:
            x0, y0, x1, y1 = self.cell_rect(r, c)
            self.canvas.create_rectangle(x0, y0, x1, y1, outline="#FFFFFF",
                                         width=3, tags="hl")

    def shake(self, pos):
        """无效交换的抖动反馈"""
        x0, y0, x1, y1 = self.cell_rect(*pos)
        color = COLORS[self.game.color(*pos) - 1]
        offsets = [4, -4, 3, -3, 0]
        token = self.token

        def step(i):
            if token != self.token:
                return
            if i >= len(offsets):
                self.canvas.delete("shake")
                return
            self.canvas.delete("shake")
            dx = offsets[i]
            self.canvas.create_rectangle(x0 + dx, y0, x1 + dx, y1 + dx,
                                         fill=color, outline="#1A252F",
                                         width=1, tags="shake")
            self.root.after(50, lambda: step(i + 1))

        step(0)


if __name__ == "__main__":
    root = tk.Tk()
    app = Match3UI(root)
    if root.winfo_exists():
        root.mainloop()
