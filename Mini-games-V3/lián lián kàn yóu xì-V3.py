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


class LinkGameLogic:
    """连连看游戏逻辑部分（纯状态与算法，不涉及界面）

    8×8 方块区，内部用 (ROWS+2)×(COLS+2)=10×10 网格，外圈恒为空格，
    作为「绕外连通」通道。6 种颜色编号 1..6，EMPTY=0 表示空格。
    消除规则：两个同色方块之间存在一条只经过空格、转折不超过 2 次
    的折线路径即可消除（标准连连看规则）。
    """

    ROWS, COLS = 8, 8             # 方块区尺寸
    GRID_R = ROWS + 2             # 含外圈空格的网格尺寸（10×10）
    GRID_C = COLS + 2
    NUM_COLORS = 6                # 颜色种类数
    EMPTY = 0
    MAX_TURNS = 2                 # 连通路径允许的最大转折次数
    DIRECTIONS = [(-1, 0), (1, 0), (0, -1), (0, 1)]

    def __init__(self):
        self.reset()

    def reset(self):
        """重新洗牌布置一盘新局"""
        self.board = [[self.EMPTY] * self.GRID_C for _ in range(self.GRID_R)]
        cells = [(r, c) for r in range(1, self.ROWS + 1)
                 for c in range(1, self.COLS + 1)]
        total = self.ROWS * self.COLS
        base, extra = divmod(total // 2, self.NUM_COLORS)   # 每色基础对数 + 剩余对数
        pool = []
        for color in range(1, self.NUM_COLORS + 1):
            pairs = base + (1 if color <= extra else 0)
            pool.extend([color] * (pairs * 2))
        random.shuffle(pool)
        for (r, c), v in zip(cells, pool):
            self.board[r][c] = v
        self.score = 0
        self.game_over = False
        self.won = False

    def in_grid(self, r, c):
        return 0 <= r < self.GRID_R and 0 <= c < self.GRID_C

    def get(self, r, c):
        """取网格值；越界视为墙（非空格，不可通行）"""
        if not self.in_grid(r, c):
            return -1
        return self.board[r][c]

    def remaining(self):
        """剩余方块数"""
        return sum(1 for r in range(1, self.ROWS + 1)
                   for c in range(1, self.COLS + 1)
                   if self.board[r][c] != self.EMPTY)

    def _search_path(self, a, b):
        """BFS 搜索 a→b 的转折 ≤2 路径，返回拐点坐标列表；不存在返回 None

        状态为 (位置, 来向)，记录到达该状态的最少转折数；路径只允许
        经过空格，终点 b 除外。
        """
        start = (a, None)
        best = {start: 0}
        parent = {start: None}
        queue = deque([start])
        found = None
        while queue:
            pos, d = queue.popleft()
            turns = best[(pos, d)]
            r, c = pos
            for nd in self.DIRECTIONS:
                nt = turns + (0 if d is None or d == nd else 1)
                if nt > self.MAX_TURNS:
                    continue
                nr, nc = r + nd[0], c + nd[1]
                if not self.in_grid(nr, nc):
                    continue
                npos = (nr, nc)
                if npos != b and self.board[nr][nc] != self.EMPTY:
                    continue
                state = (npos, nd)
                if state in best and best[state] <= nt:
                    continue
                best[state] = nt
                parent[state] = (pos, d)
                if npos == b:
                    found = state
                    queue.clear()
                    break
                queue.append(state)
        if found is None:
            return None
        # 回溯得到完整格点序列，再压缩为拐点（含两端）
        seq = []
        state = found
        while state is not None:
            seq.append(state[0])
            state = parent[state]
        seq.reverse()
        path = [seq[0]]
        for i in range(1, len(seq) - 1):
            prev, cur, nxt = seq[i - 1], seq[i], seq[i + 1]
            if (cur[0] - prev[0], cur[1] - prev[1]) != (nxt[0] - cur[0], nxt[1] - cur[1]):
                path.append(cur)
        path.append(seq[-1])
        return path

    def find_path(self, a, b):
        """判断 a、b 两格方块是否可消除，可则返回拐点路径

        要求：两点都在方块区内、非同格、同色非空、存在转折 ≤2 的空格路径。
        """
        for (r, c) in (a, b):
            if not (1 <= r <= self.ROWS and 1 <= c <= self.COLS):
                return None
        if a == b:
            return None
        v = self.board[a[0]][a[1]]
        if v == self.EMPTY or v != self.board[b[0]][b[1]]:
            return None
        return self._search_path(a, b)

    def remove_pair(self, a, b):
        """消除一对方块并计分（每对 +10）；全部消完判胜"""
        self.board[a[0]][a[1]] = self.EMPTY
        self.board[b[0]][b[1]] = self.EMPTY
        self.score += 10
        if self.remaining() == 0:
            self.game_over = True
            self.won = True

    def find_hint(self):
        """找到一对当前可消除的同色方块，返回 (a, b, path)；无解返回 None"""
        groups = {}
        for r in range(1, self.ROWS + 1):
            for c in range(1, self.COLS + 1):
                v = self.board[r][c]
                if v != self.EMPTY:
                    groups.setdefault(v, []).append((r, c))
        for cells in groups.values():
            for i in range(len(cells)):
                for j in range(i + 1, len(cells)):
                    path = self.find_path(cells[i], cells[j])
                    if path:
                        return cells[i], cells[j], path
        return None

    def has_moves(self):
        """当前是否还存在可消除的对"""
        return self.find_hint() is not None

    def reshuffle(self):
        """将剩余方块随机重排（位置不变集合、颜色重新洗牌）

        反复重排直到出现可解局面（剩余数为偶数时必然可解）。
        返回 True；盘面无方块时返回 False。
        """
        cells, vals = [], []
        for r in range(1, self.ROWS + 1):
            for c in range(1, self.COLS + 1):
                if self.board[r][c] != self.EMPTY:
                    cells.append((r, c))
                    vals.append(self.board[r][c])
        if not cells:
            return False
        for _ in range(200):
            random.shuffle(vals)
            for (r, c), v in zip(cells, vals):
                self.board[r][c] = v
            if self.has_moves():
                return True
        return True


# 绘制参数
CELL = 52                         # 方块格尺寸
RING = CELL // 2                  # 外圈通道留白（画绕外连线用）
BLOCK_PAD = 3                     # 方块与格边的间隙
CANVAS_W = RING * 2 + LinkGameLogic.GRID_C * CELL   # 10 列 → 572
CANVAS_H = RING * 2 + LinkGameLogic.GRID_R * CELL   # 10 行 → 572

# 6 种高区分度纯色
COLORS = [
    "#E74C3C",   # 红
    "#3498DB",   # 蓝
    "#2ECC71",   # 绿
    "#F1C40F",   # 黄
    "#9B59B6",   # 紫
    "#E67E22",   # 橙
]

PATH_DELAY = 300                  # 消除连线展示时长（毫秒）
HINT_DELAY = 800                  # 提示高亮时长（毫秒）
MAX_HINTS = 3                     # 提示次数上限
MAX_SHUFFLES = 3                  # 手动重排次数上限


class LinkGameUI(PDFToolBase):
    """连连看游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = LinkGameLogic()
        self.selected = None      # 当前选中方块 (r, c)
        self.hints_left = MAX_HINTS
        self.shuffles_left = MAX_SHUFFLES
        self.busy = False         # 连线展示期间锁定点击
        self.elapsed = 0          # 已用秒数
        self.timer_running = False
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("连连看游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部状态栏：得分、剩余、计时
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.score_var = tk.StringVar(value="得分: 0")
        self.remain_var = tk.StringVar(value="剩余: 64")
        self.time_var = tk.StringVar(value="时间: 00:00")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.remain_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT, padx=(16, 0))
        ttk.Label(status_frame, textvariable=self.time_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT, padx=(16, 0))

        # 按钮区：提示、重排、重新开始
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=(0, 6))
        self.hint_btn = ttk.Button(button_frame, text="提示(3)", command=self.use_hint,
                                   style='Custom.TButton')
        self.hint_btn.pack(side=tk.LEFT)
        self.shuffle_btn = ttk.Button(button_frame, text="重排(3)", command=self.use_reshuffle,
                                      style='Custom.TButton')
        self.shuffle_btn.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(button_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))
        self.msg_var = tk.StringVar(value="点击两个相同颜色的方块，转折不超过两次即可消除")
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

    # ---- 坐标转换 ----

    def cell_center(self, r, c):
        """网格坐标 (r, c)（含外圈）→ 画布像素中心"""
        return RING + c * CELL + CELL // 2, RING + r * CELL + CELL // 2

    def px_to_cell(self, x, y):
        """画布像素 → 方块区网格坐标；点在空中或外圈返回 None"""
        c = (x - RING) // CELL
        r = (y - RING) // CELL
        if 1 <= r <= self.game.ROWS and 1 <= c <= self.game.COLS:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """重新开始一局"""
        self.game.reset()
        self.selected = None
        self.busy = False
        self.hints_left = MAX_HINTS
        self.shuffles_left = MAX_SHUFFLES
        self.hint_btn.config(text=f"提示({self.hints_left})", state="normal")
        self.shuffle_btn.config(text=f"重排({self.shuffles_left})", state="normal")
        self.set_message("点击两个相同颜色的方块，转折不超过两次即可消除")
        self.start_timer()
        self.draw()
        self.update_status()

    def on_click(self, event):
        """处理棋盘点击：选中 / 消除 / 切换"""
        if self.busy or self.game.game_over:
            return
        pos = self.px_to_cell(event.x, event.y)
        if pos is None or self.game.get(*pos) == LinkGameLogic.EMPTY:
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
        path = self.game.find_path(a, b)
        if path:
            self.busy = True
            self.draw_path(path)
            self.root.after(PATH_DELAY, lambda: self.finish_remove(a, b))
        elif self.game.get(*a) == self.game.get(*b):
            # 同色但连不通：抖动提示
            self.shake(b)
        else:
            # 异色：切换选中
            self.selected = pos
            self.draw()

    def finish_remove(self, a, b):
        """连线展示结束：真正消除方块并检查死局/胜利"""
        self.busy = False
        self.canvas.delete("path")
        self.game.remove_pair(a, b)
        self.selected = None
        self.draw()
        self.update_status()
        if self.game.game_over:
            self.stop_timer()
            self.show_result()
            return
        if not self.game.has_moves():
            self.game.reshuffle()
            self.set_message("无可消方块，已自动重排")
            self.draw()

    def use_hint(self):
        """提示道具：高亮一对可消方块（限 MAX_HINTS 次）"""
        if self.busy or self.game.game_over or self.hints_left <= 0:
            return
        hint = self.game.find_hint()
        if hint is None:
            self.game.reshuffle()
            self.set_message("无可消方块，已自动重排")
            self.draw()
            return
        a, b, _ = hint
        self.hints_left -= 1
        self.hint_btn.config(text=f"提示({self.hints_left})")
        if self.hints_left == 0:
            self.hint_btn.config(state="disabled")
        self.set_message("提示：已高亮一对可消方块")
        self.flash_cells([a, b], "#00FFFF", HINT_DELAY)

    def use_reshuffle(self):
        """重排道具：手动洗牌剩余方块（限 MAX_SHUFFLES 次）"""
        if self.busy or self.game.game_over or self.shuffles_left <= 0:
            return
        self.shuffles_left -= 1
        self.shuffle_btn.config(text=f"重排({self.shuffles_left})")
        if self.shuffles_left == 0:
            self.shuffle_btn.config(state="disabled")
        self.selected = None
        self.game.reshuffle()
        self.set_message("已重排剩余方块")
        self.draw()

    def start_timer(self):
        """重置并启动计时器"""
        self.stop_timer()
        self.elapsed = 0
        self.timer_running = True
        self.update_time_display()
        self._tick_timer()

    def stop_timer(self):
        self.timer_running = False

    def _tick_timer(self):
        """每秒刷新计时显示"""
        if not self.timer_running or not self.root.winfo_exists():
            return
        self.elapsed += 1
        self.update_time_display()
        self.root.after(1000, self._tick_timer)

    def update_time_display(self):
        self.time_var.set(f"时间: {self.elapsed // 60:02d}:{self.elapsed % 60:02d}")

    def update_status(self):
        """刷新得分与剩余数"""
        self.score_var.set(f"得分: {self.game.score}")
        self.remain_var.set(f"剩余: {self.game.remaining()}")

    def set_message(self, text):
        self.msg_var.set(text)

    def show_result(self):
        """胜利弹窗：得分与用时"""
        self.set_message("恭喜通关！")
        messagebox.showinfo(
            "游戏结束",
            f"恭喜通关！\n得分: {self.game.score}\n"
            f"用时: {self.elapsed // 60:02d}:{self.elapsed % 60:02d}"
        )

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：所有方块 + 选中高亮"""
        self.canvas.delete("all")
        for r in range(1, self.game.ROWS + 1):
            for c in range(1, self.game.COLS + 1):
                v = self.game.board[r][c]
                if v == LinkGameLogic.EMPTY:
                    continue
                self.draw_block(r, c, COLORS[v - 1])
        if self.selected:
            self.draw_select(self.selected)

    def block_rect(self, r, c):
        """方块外框像素坐标"""
        x0 = RING + c * CELL + BLOCK_PAD
        y0 = RING + r * CELL + BLOCK_PAD
        return x0, y0, x0 + CELL - BLOCK_PAD * 2, y0 + CELL - BLOCK_PAD * 2

    def draw_block(self, r, c, color):
        x0, y0, x1, y1 = self.block_rect(r, c)
        self.canvas.create_rectangle(x0, y0, x1, y1, fill=color,
                                     outline="#1A252F", width=1)

    def draw_select(self, pos):
        """金色描边标记选中方块"""
        x0, y0, x1, y1 = self.block_rect(*pos)
        self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2,
                                     outline="#FFD700", width=3, tags="sel")

    def draw_path(self, path):
        """白色折线短暂展示消除路径"""
        coords = []
        for (r, c) in path:
            x, y = self.cell_center(r, c)
            coords.extend((x, y))
        if len(coords) >= 4:
            self.canvas.create_line(*coords, fill="#FFFFFF", width=4,
                                    tags="path", capstyle=tk.ROUND, joinstyle=tk.ROUND)

    def flash_cells(self, cells, color, delay):
        """高亮若干方块一段时间（提示用）"""
        for (r, c) in cells:
            x0, y0, x1, y1 = self.block_rect(r, c)
            self.canvas.create_rectangle(x0 - 2, y0 - 2, x1 + 2, y1 + 2,
                                         outline=color, width=3, tags="hint")
        self.root.after(delay, lambda: self.canvas.delete("hint"))

    def shake(self, pos):
        """连不通时抖动动画：方块左右晃动后取消选中"""
        self.busy = True
        x0, y0, x1, y1 = self.block_rect(*pos)
        color = COLORS[self.game.get(*pos) - 1]
        offsets = [4, -4, 3, -3, 0]

        def step(i):
            if i >= len(offsets):
                self.busy = False
                self.selected = None
                self.draw()
                self.set_message("连不通：路径被挡住或转折超过两次")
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
    app = LinkGameUI(root)
    if root.winfo_exists():
        root.mainloop()
