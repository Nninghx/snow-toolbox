# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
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


class MazeLogic:
    """迷宫游戏逻辑（纯状态与算法，不涉及界面）"""

    DIFFICULTIES = {
        "初级": (11, 11),
        "中级": (21, 21),
        "高级": (31, 31),
    }

    def __init__(self):
        self.rows = 11
        self.cols = 11
        self.reset()

    def set_difficulty(self, name):
        """设置难度"""
        self.rows, self.cols = self.DIFFICULTIES[name]
        self.reset()

    def reset(self):
        """生成新迷宫并重置状态"""
        self.grid = self._generate_maze(self.rows, self.cols)
        # 起点/终点用网格坐标（cell(r,c) 对应 grid(2r+1, 2c+1)）
        self.start = (1, 1)
        self.end = (2 * self.rows - 1, 2 * self.cols - 1)
        self.player = (1, 1)
        self.steps = 0
        self.won = False

    # ---- 迷宫生成：随机 Kruskal 算法（并查集） ----

    def _generate_maze(self, rows, cols):
        """生成完美迷宫（任意两点间恰好只有一条路径）。

        使用随机 Kruskal 算法：
        1. 先把所有「房间格」挖空，所有「墙格」保留；
        2. 收集所有可打通的内墙（相邻两个房间之间的墙）；
        3. 随机打乱墙列表，若某墙两侧房间尚不连通，则打通并合并集合；
        4. 最终得到一棵覆盖所有房间的最小生成树 → 完美迷宫。

        返回 (2*rows+1) × (2*cols+1) 的二维网格，1=墙 0=通道。
        """
        h, w = 2 * rows + 1, 2 * cols + 1
        grid = [[1] * w for _ in range(h)]

        # 挖空所有房间格（奇数行、奇数列）
        for r in range(rows):
            for c in range(cols):
                grid[2 * r + 1][2 * c + 1] = 0

        # 并查集：每个房间用 id = r * cols + c 标识
        parent = list(range(rows * cols))
        rank = [0] * (rows * cols)

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]  # 路径压缩
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra == rb:
                return False
            if rank[ra] < rank[rb]:
                ra, rb = rb, ra
            parent[rb] = ra
            if rank[ra] == rank[rb]:
                rank[ra] += 1
            return True

        # 收集所有内墙：(墙所在网格坐标 wr,wc, 房间 id1, 房间 id2)
        walls = []
        for r in range(rows):
            for c in range(cols):
                # 右侧墙
                if c + 1 < cols:
                    walls.append((
                        2 * r + 1, 2 * c + 2,
                        r * cols + c,
                        r * cols + c + 1,
                    ))
                # 下侧墙
                if r + 1 < rows:
                    walls.append((
                        2 * r + 2, 2 * c + 1,
                        r * cols + c,
                        (r + 1) * cols + c,
                    ))

        random.shuffle(walls)

        for wr, wc, id1, id2 in walls:
            if union(id1, id2):
                grid[wr][wc] = 0

        return grid

    # ---- 移动 ----

    def can_move(self, direction):
        """判断能否向指定方向移动"""
        if self.won:
            return False
        r, c = self.player
        dr, dc = direction
        nr, nc = r + dr, c + dc
        if 0 <= nr < len(self.grid) and 0 <= nc < len(self.grid[0]):
            return self.grid[nr][nc] == 0
        return False

    def move(self, direction):
        """移动玩家，返回是否成功"""
        if not self.can_move(direction):
            return False
        dr, dc = direction
        self.player = (self.player[0] + dr, self.player[1] + dc)
        self.steps += 1
        if self.player == self.end:
            self.won = True
        return True

    # ---- BFS 求解 ----

    def solve(self, start=None, end=None):
        """BFS 求最短路径，返回坐标列表（含起点和终点）"""
        if start is None:
            start = self.player
        if end is None:
            end = self.end
        grid = self.grid
        rows, cols = len(grid), len(grid[0])

        queue = deque([(start, [start])])
        visited = {start}

        while queue:
            (r, c), path = queue.popleft()
            if (r, c) == end:
                return path
            for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                nr, nc = r + dr, c + dc
                if (0 <= nr < rows and 0 <= nc < cols
                        and (nr, nc) not in visited and grid[nr][nc] == 0):
                    visited.add((nr, nc))
                    queue.append(((nr, nc), path + [(nr, nc)]))
        return []


class MazeUI(PDFToolBase):
    """迷宫游戏界面"""

    CELL_SIZES = {"初级": 24, "中级": 16, "高级": 11}

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = MazeLogic()
        self.timer_running = False
        self.start_time = None
        self.hint_after_id = None
        self.solve_after_id = None
        self.solve_id = 0
        self.canvas = None
        self._setup_ui()
        self._bind_keys()
        self._draw()
        self._start_timer()

    # ---- 界面搭建 ----

    def _setup_ui(self):
        self.root.title("迷宫游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]
        cell_px = self.CELL_SIZES["初级"]
        cw = (2 * self.game.cols + 1) * cell_px
        ch = (2 * self.game.rows + 1) * cell_px

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 控制栏
        ctrl = ttk.Frame(main_frame)
        ctrl.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(ctrl, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.diff_var = tk.StringVar(value="初级")
        diff_box = ttk.Combobox(
            ctrl, textvariable=self.diff_var, width=5,
            values=list(MazeLogic.DIFFICULTIES.keys()),
            state="readonly", font=(font_family, 10)
        )
        diff_box.pack(side=tk.LEFT, padx=(4, 12))
        diff_box.bind("<<ComboboxSelected>>", lambda e: self._new_game())

        ttk.Label(ctrl, text="步数:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.step_var = tk.StringVar(value="0")
        ttk.Label(ctrl, textvariable=self.step_var, width=4,
                  font=(font_family, 11, "bold"),
                  foreground="#0066CC").pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(ctrl, text="时间:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.time_var = tk.StringVar(value="0")
        ttk.Label(ctrl, textvariable=self.time_var, width=4,
                  font=(font_family, 11, "bold"),
                  foreground="#C00000").pack(side=tk.LEFT, padx=(2, 12))

        ttk.Button(ctrl, text="重新开始", width=8,
                   command=self._new_game).pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="提示", width=5,
                   command=self._show_hint).pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="自动求解", width=8,
                   command=self._auto_solve).pack(side=tk.LEFT, padx=4)

        # 画布
        self.canvas = tk.Canvas(main_frame, width=cw, height=ch,
                                bg="white", highlightthickness=1,
                                highlightbackground="#999999")
        self.canvas.pack()

    def _bind_keys(self):
        self.root.bind('<KeyPress>', self._on_key)

    def _on_key(self, event):
        # 自动求解中忽略手动输入
        if self.solve_after_id is not None:
            return
        key = event.keysym
        direction = None
        if key in ('Up', 'w', 'W'):
            direction = (-1, 0)
        elif key in ('Down', 's', 'S'):
            direction = (1, 0)
        elif key in ('Left', 'a', 'A'):
            direction = (0, -1)
        elif key in ('Right', 'd', 'D'):
            direction = (0, 1)
        if direction and self.game.move(direction):
            self.step_var.set(str(self.game.steps))
            self._draw()
            if self.game.won:
                self._on_win()

    # ---- 计时器 ----

    def _start_timer(self):
        self.start_time = time.time()
        self.timer_running = True
        self._tick_timer()

    def _tick_timer(self):
        if not self.timer_running:
            return
        self.time_var.set(str(int(time.time() - self.start_time)))
        self.root.after(500, self._tick_timer)

    def _stop_timer(self):
        self.timer_running = False

    # ---- 绘制 ----

    def _draw(self):
        if self.canvas is None or not self.canvas.winfo_exists():
            return
        self.canvas.delete("all")
        grid = self.game.grid
        rows, cols = len(grid), len(grid[0])
        diff = self.diff_var.get()
        cell = self.CELL_SIZES[diff]

        # 画布白色背景
        self.canvas.create_rectangle(
            0, 0, cols * cell, rows * cell,
            fill="white", outline="")

        # 墙壁线条：遍历每个墙格，在邻接通道/边界的边画线
        for r in range(rows):
            for c in range(cols):
                if grid[r][c] != 1:
                    continue
                # 下边
                if r + 1 >= rows or grid[r + 1][c] == 0:
                    self.canvas.create_line(
                        c * cell, (r + 1) * cell,
                        (c + 1) * cell, (r + 1) * cell,
                        fill="#333333", width=2)
                # 右边
                if c + 1 >= cols or grid[r][c + 1] == 0:
                    self.canvas.create_line(
                        (c + 1) * cell, r * cell,
                        (c + 1) * cell, (r + 1) * cell,
                        fill="#333333", width=2)
                # 上边
                if r == 0 or grid[r - 1][c] == 0:
                    self.canvas.create_line(
                        c * cell, r * cell,
                        (c + 1) * cell, r * cell,
                        fill="#333333", width=2)
                # 左边
                if c == 0 or grid[r][c - 1] == 0:
                    self.canvas.create_line(
                        c * cell, r * cell,
                        c * cell, (r + 1) * cell,
                        fill="#333333", width=2)

        # 起点 / 终点
        sr, sc = self.game.start
        self.canvas.create_rectangle(
            sc * cell + 1, sr * cell + 1,
            (sc + 1) * cell - 1, (sr + 1) * cell - 1,
            fill="#4CAF50", outline="")
        er, ec = self.game.end
        self.canvas.create_rectangle(
            ec * cell + 1, er * cell + 1,
            (ec + 1) * cell - 1, (er + 1) * cell - 1,
            fill="#F44336", outline="")

        # 玩家
        pr, pc = self.game.player
        pad = max(cell // 5, 2)
        self.canvas.create_oval(
            pc * cell + pad, pr * cell + pad,
            (pc + 1) * cell - pad, (pr + 1) * cell - pad,
            fill="#2196F3", outline="#1565C0")

    # ---- 游戏流程 ----

    def _new_game(self):
        self._stop_timer()
        if self.hint_after_id is not None:
            self.canvas.after_cancel(self.hint_after_id)
            self.hint_after_id = None
        self.solve_id += 1
        self.solve_after_id = None

        diff = self.diff_var.get()
        self.game.set_difficulty(diff)

        cell = self.CELL_SIZES[diff]
        self.canvas.config(
            width=(2 * self.game.cols + 1) * cell,
            height=(2 * self.game.rows + 1) * cell)

        self.step_var.set("0")
        self._draw()
        self._start_timer()

    def _on_win(self):
        self._stop_timer()
        elapsed = int(time.time() - self.start_time)
        cell = self.CELL_SIZES[self.diff_var.get()]
        gw = (2 * self.game.cols + 1) * cell
        gh = (2 * self.game.rows + 1) * cell
        cx = gw / 2
        cy = gh / 2

        self.canvas.create_rectangle(
            0, 0, gw, gh,
            fill="black", stipple="gray50", tags="overlay")
        self.canvas.create_text(
            cx, cy - 30, text="恭喜通关！",
            font=(self.current_font[0], 22, "bold"),
            fill="#FFD700", tags="overlay")
        self.canvas.create_text(
            cx, cy + 10, text=f"用时 {elapsed} 秒  步数 {self.game.steps}",
            font=(self.current_font[0], 13), fill="white", tags="overlay")
        self.canvas.create_text(
            cx, cy + 45, text="点击「重新开始」再来一局",
            font=(self.current_font[0], 11), fill="#CCCCCC", tags="overlay")

    # ---- 提示 ----

    def _show_hint(self):
        if self.game.won:
            return
        if self.hint_after_id is not None:
            self.canvas.after_cancel(self.hint_after_id)
            self.hint_after_id = None

        path = self.game.solve()
        if not path:
            return

        cell = self.CELL_SIZES[self.diff_var.get()]
        pad = max(cell // 3, 3)
        for r, c in path:
            self.canvas.create_rectangle(
                c * cell + pad, r * cell + pad,
                (c + 1) * cell - pad, (r + 1) * cell - pad,
                fill="", outline="#FFD700", width=2, tags="hint")

        self.hint_after_id = self.canvas.after(
            2000, self._clear_hint)

    def _clear_hint(self):
        if self.canvas and self.canvas.winfo_exists():
            self.canvas.delete("hint")
        self.hint_after_id = None

    # ---- 自动求解 ----

    def _auto_solve(self):
        if self.game.won:
            return
        # 取消上一次自动求解
        self.solve_id += 1
        if self.solve_after_id is not None:
            self.canvas.after_cancel(self.solve_after_id)
            self.solve_after_id = None

        path = self.game.solve(start=self.game.start, end=self.game.end)
        if not path:
            return

        # 重置玩家到起点
        self.game.player = self.game.start
        self.game.steps = 0
        self.game.won = False
        self.step_var.set("0")
        self._stop_timer()
        self._draw()

        cur_sid = self.solve_id
        self._animate_solve(path, 1, cur_sid)

    def _animate_solve(self, path, idx, sid):
        if sid != self.solve_id:
            return
        if idx >= len(path):
            self.solve_after_id = None
            return

        self.game.player = path[idx]
        self.game.steps = idx
        self.step_var.set(str(self.game.steps))
        self._draw()

        if self.game.player == self.game.end:
            self.game.won = True
            self.solve_after_id = None
            self._on_win()
            return

        self.solve_after_id = self.root.after(
            80, lambda: self._animate_solve(path, idx + 1, sid))


if __name__ == "__main__":
    root = tk.Tk()
    app = MazeUI(root)
    if root.winfo_exists():
        root.mainloop()
