# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import math
import tkinter as tk
from tkinter import ttk, messagebox
import random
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


class BubbleShooterLogic:
    """五彩小泡泡（泡泡龙）游戏逻辑部分（纯状态与算法，不涉及界面）

    棋盘采用六角偏移网格（odd-r 布局）：偶数行有 COLS 个格、奇数行右移半格有 COLS-1 个格，
    使上下相邻行的泡泡恰好错位咬合。grid[r][c]=0 表示空，1~NUM_COLORS 表示泡泡颜色。

    玩法：从底部发射台沿瞄准方向射出泡泡，泡泡直线飞行并在左右墙壁反弹，碰到已有泡泡或到达
    顶部后吸附到最近的空格；随后做「≥3 同色相连消除」与「失去顶部连接的悬空簇掉落」；
    泡泡堆积越过底部警戒行判负，全部清空判胜。
    """

    COLS = 10          # 偶数行的列数（奇数行为 COLS-1）
    ROWS = 12          # 可堆叠的行数
    CELL = 34          # 泡泡直径（像素）
    ROW_H = CELL * 0.866          # 六角网格行间距（≈CELL*√3/2）
    TOP_MARGIN = 6                # 顶部留白（像素）
    NUM_COLORS = 5                # 五彩：可用颜色数
    INIT_ROWS = 5                 # 开局预置的泡泡行数
    MATCH_MIN = 3                 # 消除所需的最小同色相连数

    # 画布尺寸
    BOARD_W = COLS * CELL                                   # 340
    BOARD_H = int(TOP_MARGIN + ROWS * ROW_H + CELL * 1.6)   # ≈415

    # 发射台位置（画布底部中央）
    LAUNCH_X = BOARD_W / 2
    LAUNCH_Y = BOARD_H - CELL * 0.8

    # 警戒行：堆到该行即失败
    DANGER_ROW = ROWS - 1

    # 飞行模拟参数
    _TRACE_STEP = CELL / 3.0        # 轨迹采样步长
    _COLLIDE_DIST = CELL * 0.92     # 与已有泡泡的碰撞判定距离

    def __init__(self):
        self.reset()

    def reset(self):
        """重置棋盘、预置初始泡泡、发出首个与次个待射泡泡"""
        self.grid = [[0] * self.cols_in_row(r) for r in range(self.ROWS)]
        self.score = 0
        self.game_over = False
        self.won = False
        self.shot = None            # 飞行中的泡泡 {'color','path','idx','land'}
        self._fill_initial()
        self.current_color = self._random_active_color()
        self.next_color = self._random_active_color()

    # ---- 网格几何 ----

    def cols_in_row(self, r):
        """第 r 行的有效列数：偶数行 COLS，奇数行 COLS-1"""
        return self.COLS if r % 2 == 0 else self.COLS - 1

    def valid_cell(self, r, c):
        """(r,c) 是否为合法网格坐标"""
        return 0 <= r < self.ROWS and 0 <= c < self.cols_in_row(r)

    def cell_center(self, r, c):
        """网格 (r,c) 的泡泡中心像素坐标"""
        x = c * self.CELL + self.CELL / 2 + (self.CELL / 2 if r % 2 else 0)
        y = self.TOP_MARGIN + r * self.ROW_H + self.CELL / 2
        return x, y

    def neighbors(self, r, c):
        """六角网格的 6 个相邻格（自动过滤越界）"""
        res = []
        for dc in (-1, 1):
            if self.valid_cell(r, c + dc):
                res.append((r, c + dc))
        if r % 2 == 0:
            dcs = (-1, 0)
        else:
            dcs = (0, 1)
        for dr in (-1, 1):
            for dc in dcs:
                if self.valid_cell(r + dr, c + dc):
                    res.append((r + dr, c + dc))
        return res

    # ---- 泡泡集合运算 ----

    def occupied_cells(self):
        """当前所有有泡泡的 (r,c) 列表"""
        return [(r, c) for r in range(self.ROWS)
                for c in range(self.cols_in_row(r)) if self.grid[r][c]]

    def remaining(self):
        """剩余泡泡数量"""
        return len(self.occupied_cells())

    def find_cluster(self, r, c):
        """从 (r,c) 出发洪水填充，返回同色相连的所有格（含自身）"""
        color = self.grid[r][c]
        if not color:
            return set()
        seen = {(r, c)}
        stack = [(r, c)]
        while stack:
            cr, cc = stack.pop()
            for nb in self.neighbors(cr, cc):
                if nb not in seen and self.grid[nb[0]][nb[1]] == color:
                    seen.add(nb)
                    stack.append(nb)
        return seen

    def find_floating(self):
        """返回所有失去顶部连接（悬空）的泡泡格集合

        以第 0 行的泡泡为锚点做连通扩散，凡无法连到第 0 行的泡泡即为悬空。
        """
        anchored = set()
        stack = [(0, c) for c in range(self.cols_in_row(0)) if self.grid[0][c]]
        anchored.update(stack)
        while stack:
            cr, cc = stack.pop()
            for nb in self.neighbors(cr, cc):
                if nb not in anchored and self.grid[nb[0]][nb[1]]:
                    anchored.add(nb)
                    stack.append(nb)
        return set(self.occupied_cells()) - anchored

    # ---- 初始化与颜色 ----

    def _fill_initial(self):
        """预置顶部若干行随机泡泡，并清除开局即成的 ≥3 连线"""
        for r in range(self.INIT_ROWS):
            for c in range(self.cols_in_row(r)):
                self.grid[r][c] = random.randint(1, self.NUM_COLORS)
        # 反复消除开局天然连线，避免开局即连锁
        guard = 0
        while guard < 200:
            guard += 1
            to_clear = set()
            for (r, c) in self.occupied_cells():
                if len(self.find_cluster(r, c)) >= self.MATCH_MIN:
                    to_clear |= self.find_cluster(r, c)
            if not to_clear:
                break
            for (r, c) in to_clear:
                self.grid[r][c] = random.randint(1, self.NUM_COLORS)

    def _random_active_color(self):
        """从当前棋盘仍存在的颜色中随机取一个（保证待射泡泡始终可消，避免死局）"""
        active = {self.grid[r][c] for (r, c) in self.occupied_cells()}
        if not active:
            return random.randint(1, self.NUM_COLORS)
        return random.choice(sorted(active))

    # ---- 发射轨迹 ----

    def compute_trajectory(self, dx, dy):
        """模拟泡泡飞行（含左右墙壁反弹），返回 (path, land_cell)

        path 为像素坐标采样点列表供界面动画；land_cell 为最终吸附的 (r,c)。
        方向会被规整为「向上」（dy<0），避免向下发射。
        """
        norm = math.hypot(dx, dy)
        if norm == 0:
            dx, dy = 0.0, -1.0
            norm = 1.0
        dx, dy = dx / norm, dy / norm
        if dy > -0.15:                     # 强制向上，最小竖直分量
            dy = -0.15
            dx = math.copysign(max(0.0, 1.0 - dy * dy) ** 0.5, dx)
            norm = math.hypot(dx, dy)
            dx, dy = dx / norm, dy / norm

        x, y = self.LAUNCH_X, self.LAUNCH_Y
        left = self.CELL / 2
        right = self.BOARD_W - self.CELL / 2
        top = self.TOP_MARGIN + self.CELL / 2
        occupied = [(self.cell_center(r, c)) for (r, c) in self.occupied_cells()]

        path = [(x, y)]
        land = None
        for _ in range(4000):
            x += dx * self._TRACE_STEP
            y += dy * self._TRACE_STEP
            # 左右墙壁反弹
            if x < left:
                x = left + (left - x)
                dx = -dx
            elif x > right:
                x = right - (x - right)
                dx = -dx
            # 到达顶部
            if y <= top:
                y = top
                path.append((x, y))
                land = self._nearest_empty_cell(x, y)
                break
            # 与已有泡泡碰撞
            hit = False
            for (cx, cy) in occupied:
                if math.hypot(x - cx, y - cy) < self._COLLIDE_DIST:
                    hit = True
                    break
            path.append((x, y))
            if hit:
                land = self._nearest_empty_cell(x, y)
                break
        if land is None:
            land = self._nearest_empty_cell(x, y)
        return path, land

    def _nearest_empty_cell(self, x, y):
        """返回距离像素点 (x,y) 最近的空格；无空格则返回 None"""
        best = None
        best_d = None
        for r in range(self.ROWS):
            for c in range(self.cols_in_row(r)):
                if self.grid[r][c]:
                    continue
                cx, cy = self.cell_center(r, c)
                d = math.hypot(cx - x, cy - y)
                if best_d is None or d < best_d:
                    best_d = d
                    best = (r, c)
        return best

    # ---- 发射流程 ----

    def start_shot(self, dx, dy):
        """开始一次发射：计算轨迹并进入飞行状态；已在飞行或结束则返回 False"""
        if self.game_over or self.shot is not None:
            return False
        path, land = self.compute_trajectory(dx, dy)
        if land is None:
            return False
        self.shot = {'color': self.current_color, 'path': path, 'idx': 0, 'land': land}
        return True

    def shot_position(self):
        """当前飞行泡泡的像素坐标（供界面绘制）；无飞行则 None"""
        if not self.shot:
            return None
        path = self.shot['path']
        i = min(self.shot['idx'], len(path) - 1)
        return path[i]

    def advance_shot(self, steps=2):
        """推进飞行动画；仍在飞行返回 True，已落地结算返回 False"""
        if not self.shot:
            return False
        self.shot['idx'] += steps
        if self.shot['idx'] >= len(self.shot['path']) - 1:
            self.settle_shot()
            return False
        return True

    def settle_shot(self):
        """把飞行泡泡吸附到落点，执行消除与掉落，切换待射泡泡并判定胜负

        返回 (popped, dropped) 数量。
        """
        if not self.shot:
            return (0, 0)
        r, c = self.shot['land']
        color = self.shot['color']
        self.shot = None
        if not self.valid_cell(r, c) or self.grid[r][c]:
            # 落点异常兜底：找最近空格
            alt = self._nearest_empty_cell(*self.cell_center(r, c))
            if alt is None:
                self._check_state()
                return (0, 0)
            r, c = alt
        self.grid[r][c] = color

        popped = 0
        cluster = self.find_cluster(r, c)
        if len(cluster) >= self.MATCH_MIN:
            popped = len(cluster)
            for (cr, cc) in cluster:
                self.grid[cr][cc] = 0
            self.score += popped * 10

        floating = self.find_floating()
        dropped = len(floating)
        if dropped:
            for (fr, fc) in floating:
                self.grid[fr][fc] = 0
            self.score += dropped * 20

        self.current_color = self.next_color
        self.next_color = self._random_active_color()
        self._check_state()
        return (popped, dropped)

    def _check_state(self):
        """判定胜负：清空即胜；堆到警戒行即负"""
        if self.remaining() == 0:
            self.game_over = True
            self.won = True
            return
        for c in range(self.cols_in_row(self.DANGER_ROW)):
            if self.grid[self.DANGER_ROW][c]:
                self.game_over = True
                self.won = False
                return


# 泡泡颜色（颜色号 -> (填充, 边框)）
COLORS = {
    1: ("#E74C3C", "#A93226"),  # 红
    2: ("#3498DB", "#21618C"),  # 蓝
    3: ("#2ECC71", "#1E8449"),  # 绿
    4: ("#F1C40F", "#B7950B"),  # 黄
    5: ("#9B59B6", "#6C3483"),  # 紫
    6: ("#E67E22", "#A04000"),  # 橙
}


class BubbleShooterUI(PDFToolBase):
    """五彩小泡泡（泡泡龙）游戏界面部分"""

    TICK_MS = 15          # 飞行动画帧间隔

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = BubbleShooterLogic()
        self.paused = False
        self.flying = False
        self.aim = (0.0, -1.0)
        self.loop_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局：左棋盘 + 右信息面板"""
        self.root.title("五彩小泡泡")
        self.root.resizable(False, False)

        font_family = self.current_font[0]
        g = self.game

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        body = ttk.Frame(main_frame)
        body.pack()

        # 左侧主棋盘
        self.canvas = tk.Canvas(
            body, width=g.BOARD_W, height=g.BOARD_H,
            bg="#1A1A2E", highlightthickness=1, highlightbackground="#909090"
        )
        self.canvas.pack(side=tk.LEFT)
        self.canvas.bind("<Motion>", self.on_move)
        self.canvas.bind("<Button-1>", self.on_click)

        # 右侧面板
        panel = ttk.Frame(body, padding=(12, 0, 0, 0))
        panel.pack(side=tk.LEFT, fill=tk.Y)

        ttk.Label(panel, text="下一个:", font=(font_family, 10)).pack(anchor=tk.W)
        self.next_canvas = tk.Canvas(
            panel, width=2 * g.CELL, height=2 * g.CELL,
            bg="#1A1A2E", highlightthickness=1, highlightbackground="#606060"
        )
        self.next_canvas.pack(pady=(2, 10))

        ttk.Label(panel, text="得分:", font=(font_family, 10)).pack(anchor=tk.W)
        self.score_var = tk.StringVar(value="0")
        ttk.Label(panel, textvariable=self.score_var, font=(font_family, 14, "bold"),
                  foreground="#0060C0").pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(panel, text="剩余泡泡:", font=(font_family, 10)).pack(anchor=tk.W)
        self.left_var = tk.StringVar(value="0")
        ttk.Label(panel, textvariable=self.left_var, font=(font_family, 14, "bold"),
                  foreground="#C06000").pack(anchor=tk.W, pady=(0, 12))

        ttk.Button(panel, text="暂停/继续", command=self.toggle_pause,
                   style='Custom.TButton').pack(fill=tk.X, pady=(0, 6))
        ttk.Button(panel, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(fill=tk.X)

        ttk.Label(panel, text="移动鼠标瞄准\n点击发射泡泡\n3 个同色相连即消除\nP 暂停",
                  font=(font_family, 9), foreground="#606060",
                  justify=tk.LEFT).pack(anchor=tk.W, pady=(12, 0))

        self.root.bind("<p>", lambda e: self.toggle_pause())
        self.root.bind("<P>", lambda e: self.toggle_pause())

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    # ---- 游戏流程 ----

    def new_game(self):
        """重新开始一局"""
        if self.loop_id is not None:
            self.root.after_cancel(self.loop_id)
            self.loop_id = None
        self.game.reset()
        self.paused = False
        self.flying = False
        self.canvas.delete("overlay")
        self.draw()
        self.update_info()

    def on_move(self, event):
        """鼠标移动更新瞄准方向"""
        g = self.game
        dx = event.x - g.LAUNCH_X
        dy = event.y - g.LAUNCH_Y
        if dy > -5:            # 不允许水平/向下瞄准
            dy = -5
        norm = math.hypot(dx, dy) or 1.0
        self.aim = (dx / norm, dy / norm)
        if not self.flying:
            self.draw()

    def on_click(self, event):
        """点击发射泡泡"""
        if self.game.game_over or self.paused or self.flying:
            return
        self.on_move(event)
        dx, dy = self.aim
        if self.game.start_shot(dx, dy):
            self.flying = True
            self.animate_shot()

    def animate_shot(self):
        """驱动飞行泡泡沿轨迹前进，落地后结算并重绘"""
        if not self.flying:
            return
        still = self.game.advance_shot()
        self.draw()
        if still:
            self.loop_id = self.root.after(self.TICK_MS, self.animate_shot)
        else:
            self.flying = False
            self.loop_id = None
            self.update_info()
            if self.game.game_over:
                self.on_game_over()

    def toggle_pause(self):
        """暂停/继续"""
        if self.game.game_over:
            return
        self.paused = not self.paused
        if self.paused:
            self.canvas.create_text(
                self.game.BOARD_W // 2, self.game.BOARD_H // 2, text="已暂停",
                font=(self.current_font[0], 22, "bold"),
                fill="#FFFFFF", tags="overlay"
            )
        else:
            self.canvas.delete("overlay")

    def on_game_over(self):
        """游戏结束：叠加提示 + 弹窗"""
        g = self.game
        title = "恭喜通关！" if g.won else "游戏结束"
        self.canvas.create_rectangle(
            0, g.BOARD_H // 2 - 30, g.BOARD_W, g.BOARD_H // 2 + 30,
            fill="#000000", stipple="gray50", outline="", tags="overlay"
        )
        self.canvas.create_text(
            g.BOARD_W // 2, g.BOARD_H // 2, text=title,
            font=(self.current_font[0], 20, "bold"), fill="#FFFFFF", tags="overlay"
        )
        messagebox.showinfo(title, f"{title}\n最终得分 {g.score}")

    def update_info(self):
        """刷新得分/剩余数量显示与预览"""
        self.score_var.set(str(self.game.score))
        self.left_var.set(str(self.game.remaining()))
        self.draw_next()

    # ---- 绘制 ----

    def draw(self):
        """重绘主棋盘：警戒线 + 已置泡泡 + 瞄准线 + 发射台 + 飞行泡泡"""
        g = self.game
        self.canvas.delete("all")

        # 警戒线
        danger_y = g.TOP_MARGIN + (g.DANGER_ROW - 0.5) * g.ROW_H
        self.canvas.create_line(
            0, danger_y, g.BOARD_W, danger_y, fill="#C0392B", dash=(5, 4)
        )

        # 已置泡泡
        for (r, c) in g.occupied_cells():
            x, y = g.cell_center(r, c)
            self.draw_bubble(self.canvas, x, y, g.grid[r][c])

        # 瞄准辅助线（未飞行且未结束时）
        if not self.flying and not g.game_over and not self.paused:
            self.draw_aim_line()

        # 发射台当前泡泡
        self.draw_bubble(self.canvas, g.LAUNCH_X, g.LAUNCH_Y, g.current_color,
                         outline="#FFFFFF")

        # 飞行中的泡泡
        pos = g.shot_position()
        if pos:
            self.draw_bubble(self.canvas, pos[0], pos[1], g.shot['color'])

    def draw_aim_line(self):
        """沿瞄准方向绘制虚线（含一次墙壁反弹的近似示意）"""
        g = self.game
        dx, dy = self.aim
        x, y = g.LAUNCH_X, g.LAUNCH_Y
        left = g.CELL / 2
        right = g.BOARD_W - g.CELL / 2
        pts = []
        for _ in range(120):
            x += dx * (g.CELL / 2)
            y += dy * (g.CELL / 2)
            if x < left:
                x = left + (left - x)
                dx = -dx
            elif x > right:
                x = right - (x - right)
                dx = -dx
            pts.append((x, y))
            if y <= g.TOP_MARGIN + g.CELL / 2:
                break
        if len(pts) >= 2:
            self.canvas.create_line(
                g.LAUNCH_X, g.LAUNCH_Y, *[v for p in pts for v in p],
                fill="#FFFFFF", dash=(3, 4), width=1
            )

    def draw_bubble(self, cv, x, y, color, outline=None):
        """在指定画布上以 (x,y) 为中心绘制一个泡泡"""
        if not color:
            return
        fill, edge = COLORS.get(color, ("#CCCCCC", "#888888"))
        r = self.game.CELL / 2 - 1
        cv.create_oval(x - r, y - r, x + r, y + r,
                       fill=fill, outline=outline or edge, width=2 if outline else 1)
        # 高光点
        cv.create_oval(x - r * 0.45, y - r * 0.55, x - r * 0.1, y - r * 0.2,
                       fill="#FFFFFF", outline="")

    def draw_next(self):
        """在侧边预览区居中绘制下一个泡泡"""
        self.next_canvas.delete("all")
        g = self.game
        cx = g.CELL
        cy = g.CELL
        self.draw_bubble(self.next_canvas, cx, cy, g.next_color)


if __name__ == "__main__":
    root = tk.Tk()
    app = BubbleShooterUI(root)
    if root.winfo_exists():
        root.mainloop()
