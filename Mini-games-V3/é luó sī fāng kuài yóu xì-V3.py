# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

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


class TetrisLogic:
    """俄罗斯方块游戏逻辑部分（纯状态与算法，不涉及界面）

    10×20 标准棋盘；grid[r][c]=0 表示空，1~7 表示对应方块类型（供上色）。
    7 种方块 I/O/T/S/Z/J/L 用 0/1 矩阵表示，旋转为矩阵顺时针转 90°。
    发牌采用 7-bag（每 7 块一组随机排列），保证出块均匀。
    """

    COLS = 10
    ROWS = 20

    # 7 种方块矩阵，类型号 1~7
    SHAPES = {
        1: [[1, 1, 1, 1]],          # I
        2: [[1, 1], [1, 1]],        # O
        3: [[0, 1, 0], [1, 1, 1]],  # T
        4: [[0, 1, 1], [1, 1, 0]],  # S
        5: [[1, 1, 0], [0, 1, 1]],  # Z
        6: [[1, 0, 0], [1, 1, 1]],  # J
        7: [[0, 0, 1], [1, 1, 1]],  # L
    }

    # 一次消除 1/2/3/4 行的基础分（再乘以当前等级）
    LINE_SCORES = {1: 100, 2: 300, 3: 500, 4: 800}

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为空盘、初始等级，发出首个与次个方块"""
        self.grid = [[0] * self.COLS for _ in range(self.ROWS)]
        self.score = 0
        self.lines = 0
        self.level = 1
        self.game_over = False
        self.bag = []
        self.current = None      # {'type','shape','row','col'}
        self.next_type = self._draw_from_bag()
        self.spawn_piece()

    # ---- 发牌（7-bag） ----

    def _refill_bag(self):
        self.bag = list(range(1, 8))
        random.shuffle(self.bag)

    def _draw_from_bag(self):
        if not self.bag:
            self._refill_bag()
        return self.bag.pop()

    def spawn_piece(self):
        """在顶部生成 next 方块并补充 next；出生即碰撞则游戏结束"""
        t = self.next_type
        self.next_type = self._draw_from_bag()
        shape = [row[:] for row in self.SHAPES[t]]
        col = (self.COLS - len(shape[0])) // 2
        self.current = {'type': t, 'shape': shape, 'row': 0, 'col': col}
        if not self.can_place(shape, 0, col):
            self.game_over = True

    # ---- 形状与碰撞 ----

    @staticmethod
    def rotate_shape(shape):
        """矩阵顺时针旋转 90°"""
        return [list(row) for row in zip(*shape[::-1])]

    def can_place(self, shape, row, col):
        """方块置于 (row,col) 是否合法（不越左右/下界、不与已锁定块重叠）"""
        for dr, line in enumerate(shape):
            for dc, v in enumerate(line):
                if not v:
                    continue
                r, c = row + dr, col + dc
                if c < 0 or c >= self.COLS or r >= self.ROWS:
                    return False
                if r >= 0 and self.grid[r][c]:
                    return False
        return True

    # ---- 操作 ----

    def move(self, drow, dcol):
        """相对移动；合法则生效并返回 True，否则 False"""
        if self.game_over or not self.current:
            return False
        nr, nc = self.current['row'] + drow, self.current['col'] + dcol
        if self.can_place(self.current['shape'], nr, nc):
            self.current['row'], self.current['col'] = nr, nc
            return True
        return False

    def move_left(self):
        return self.move(0, -1)

    def move_right(self):
        return self.move(0, 1)

    def rotate(self):
        """简单旋转：顺时针转，撞墙则依次尝试左右微调 ±1/±2（简单踢墙）"""
        if self.game_over or not self.current:
            return False
        new_shape = self.rotate_shape(self.current['shape'])
        row, col = self.current['row'], self.current['col']
        for offset in (0, -1, 1, -2, 2):
            if self.can_place(new_shape, row, col + offset):
                self.current['shape'] = new_shape
                self.current['col'] = col + offset
                return True
        return False

    def soft_drop(self):
        """软降一格：成功 +1 分返回 True；触底则锁定返回 False"""
        if self.game_over:
            return False
        if self.move(1, 0):
            self.score += 1
            return True
        self.lock_piece()
        return False

    def hard_drop(self):
        """硬降到底：每格 +2 分，随后锁定；返回下落格数"""
        if self.game_over:
            return 0
        dist = 0
        while self.move(1, 0):
            dist += 1
        self.score += dist * 2
        self.lock_piece()
        return dist

    def gravity_step(self):
        """自然下落一格；触底则锁定（主循环每帧调用）"""
        if self.game_over:
            return
        if not self.move(1, 0):
            self.lock_piece()

    def ghost_row(self):
        """当前方块硬降将到达的顶行 row"""
        if not self.current:
            return 0
        row = self.current['row']
        while self.can_place(self.current['shape'], row + 1, self.current['col']):
            row += 1
        return row

    # ---- 坐标集合（供界面绘制） ----

    def _cells_of(self, shape, row, col):
        out = []
        for dr, line in enumerate(shape):
            for dc, v in enumerate(line):
                if v:
                    out.append((row + dr, col + dc))
        return out

    def current_cells(self):
        """当前方块占据的 (r,c) 列表"""
        if not self.current:
            return []
        return self._cells_of(self.current['shape'],
                              self.current['row'], self.current['col'])

    def ghost_cells(self):
        """落点虚影占据的 (r,c) 列表"""
        if not self.current:
            return []
        return self._cells_of(self.current['shape'],
                              self.ghost_row(), self.current['col'])

    # ---- 锁定与消行 ----

    def lock_piece(self):
        """把当前方块写入 grid，消行计分，再生成下一块"""
        if not self.current:
            return
        t = self.current['type']
        for (r, c) in self.current_cells():
            if 0 <= r < self.ROWS and 0 <= c < self.COLS:
                self.grid[r][c] = t
        cleared = self.clear_lines()
        if cleared:
            self.score += self.LINE_SCORES.get(cleared, 0) * self.level
            self.lines += cleared
            self.level = self.lines // 10 + 1
        self.spawn_piece()

    def clear_lines(self):
        """消除所有满行、上方整体下移，返回消除行数"""
        kept = [row for row in self.grid if any(cell == 0 for cell in row)]
        cleared = self.ROWS - len(kept)
        if cleared:
            for _ in range(cleared):
                kept.insert(0, [0] * self.COLS)
            self.grid = kept
        return cleared

    def get_speed(self):
        """当前等级的自然下落间隔（毫秒），等级越高越快"""
        return max(80, 800 - (self.level - 1) * 70)


# 棋盘绘制参数
CELL = 28
BOARD_W = TetrisLogic.COLS * CELL   # 280
BOARD_H = TetrisLogic.ROWS * CELL   # 560

# 7 种方块颜色（类型号 -> (填充, 边框)）
COLORS = {
    1: ("#40C4E0", "#2090A8"),  # I 青
    2: ("#F0D000", "#B8A000"),  # O 黄
    3: ("#A040C0", "#782890"),  # T 紫
    4: ("#50C050", "#388838"),  # S 绿
    5: ("#E04040", "#A82828"),  # Z 红
    6: ("#4060E0", "#2840A8"),  # J 蓝
    7: ("#E08020", "#A85818"),  # L 橙
}


class TetrisUI(PDFToolBase):
    """俄罗斯方块游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = TetrisLogic()
        self.paused = False
        self.loop_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局：左棋盘 + 右信息面板"""
        self.root.title("俄罗斯方块")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        body = ttk.Frame(main_frame)
        body.pack()

        # 左侧主棋盘
        self.canvas = tk.Canvas(
            body, width=BOARD_W, height=BOARD_H,
            bg="#1A1A2E", highlightthickness=1, highlightbackground="#909090"
        )
        self.canvas.pack(side=tk.LEFT)

        # 右侧面板
        panel = ttk.Frame(body, padding=(12, 0, 0, 0))
        panel.pack(side=tk.LEFT, fill=tk.Y)

        ttk.Label(panel, text="下一个:", font=(font_family, 10)).pack(anchor=tk.W)
        self.next_canvas = tk.Canvas(
            panel, width=4 * CELL, height=4 * CELL,
            bg="#1A1A2E", highlightthickness=1, highlightbackground="#606060"
        )
        self.next_canvas.pack(pady=(2, 10))

        ttk.Label(panel, text="得分:", font=(font_family, 10)).pack(anchor=tk.W)
        self.score_var = tk.StringVar(value="0")
        ttk.Label(panel, textvariable=self.score_var, font=(font_family, 14, "bold"),
                  foreground="#0060C0").pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(panel, text="等级:", font=(font_family, 10)).pack(anchor=tk.W)
        self.level_var = tk.StringVar(value="1")
        ttk.Label(panel, textvariable=self.level_var, font=(font_family, 14, "bold"),
                  foreground="#C06000").pack(anchor=tk.W, pady=(0, 8))

        ttk.Label(panel, text="行数:", font=(font_family, 10)).pack(anchor=tk.W)
        self.lines_var = tk.StringVar(value="0")
        ttk.Label(panel, textvariable=self.lines_var, font=(font_family, 14, "bold"),
                  foreground="#2E7D32").pack(anchor=tk.W, pady=(0, 12))

        ttk.Button(panel, text="暂停/继续", command=self.toggle_pause,
                   style='Custom.TButton').pack(fill=tk.X, pady=(0, 6))
        ttk.Button(panel, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(fill=tk.X)

        ttk.Label(panel, text="←→ 移动  ↓ 软降\n↑/X 旋转  空格 硬降\nP 暂停",
                  font=(font_family, 9), foreground="#606060",
                  justify=tk.LEFT).pack(anchor=tk.W, pady=(12, 0))

        # 键盘绑定（方向键 + WASD + X/空格/P）
        bindings = {
            "<Left>": "left", "<a>": "left", "<A>": "left",
            "<Right>": "right", "<d>": "right", "<D>": "right",
            "<Down>": "down", "<s>": "down", "<S>": "down",
            "<Up>": "rotate", "<w>": "rotate", "<W>": "rotate",
            "<x>": "rotate", "<X>": "rotate",
            "<space>": "hard",
            "<p>": "pause", "<P>": "pause",
        }
        for key, action in bindings.items():
            self.root.bind(key, lambda e, a=action: self.on_key(a))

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
        self.canvas.delete("overlay")
        self.draw()
        self.update_info()
        self.tick()

    def tick(self):
        """主循环：自然下落一格 -> 重绘 -> 按当前速度安排下一帧"""
        if self.game.game_over:
            self.loop_id = None
            return
        if not self.paused:
            self.game.gravity_step()
            self.draw()
            self.update_info()
            if self.game.game_over:
                self.on_game_over()
                return
        self.loop_id = self.root.after(self.game.get_speed(), self.tick)

    def on_key(self, action):
        """键盘输入处理"""
        if self.game.game_over:
            return
        if action == "pause":
            self.toggle_pause()
            return
        if self.paused:
            return
        if action == "left":
            self.game.move_left()
        elif action == "right":
            self.game.move_right()
        elif action == "down":
            self.game.soft_drop()
        elif action == "rotate":
            self.game.rotate()
        elif action == "hard":
            self.game.hard_drop()
        self.draw()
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
                BOARD_W // 2, BOARD_H // 2, text="已暂停",
                font=(self.current_font[0], 22, "bold"),
                fill="#FFFFFF", tags="overlay"
            )
        else:
            self.canvas.delete("overlay")

    def on_game_over(self):
        """游戏结束：停循环 + 叠加提示 + 弹窗"""
        self.loop_id = None
        self.canvas.create_rectangle(
            0, BOARD_H // 2 - 30, BOARD_W, BOARD_H // 2 + 30,
            fill="#000000", stipple="gray50", outline="", tags="overlay"
        )
        self.canvas.create_text(
            BOARD_W // 2, BOARD_H // 2, text="游戏结束",
            font=(self.current_font[0], 20, "bold"), fill="#FFFFFF", tags="overlay"
        )
        g = self.game
        messagebox.showerror(
            "游戏结束",
            f"最终得分 {g.score}\n消除 {g.lines} 行，等级 {g.level}"
        )

    def update_info(self):
        """刷新得分/等级/行数显示"""
        self.score_var.set(str(self.game.score))
        self.level_var.set(str(self.game.level))
        self.lines_var.set(str(self.game.lines))

    # ---- 绘制 ----

    def draw(self):
        """重绘主棋盘：网格 + 落点虚影 + 已锁块 + 当前块，并刷新预览"""
        self.canvas.delete("all")
        for c in range(self.game.COLS + 1):
            x = c * CELL
            self.canvas.create_line(x, 0, x, BOARD_H, fill="#2A2A3E")
        for r in range(self.game.ROWS + 1):
            y = r * CELL
            self.canvas.create_line(0, y, BOARD_W, y, fill="#2A2A3E")
        # 落点虚影
        if self.game.current:
            t = self.game.current['type']
            for (r, c) in self.game.ghost_cells():
                if r >= 0:
                    self.draw_cell(r, c, t, outline_only=True)
        # 已锁定方块
        for r in range(self.game.ROWS):
            for c in range(self.game.COLS):
                if self.game.grid[r][c]:
                    self.draw_cell(r, c, self.game.grid[r][c])
        # 当前方块
        if self.game.current:
            t = self.game.current['type']
            for (r, c) in self.game.current_cells():
                if r >= 0:
                    self.draw_cell(r, c, t)
        self.draw_next()

    def draw_cell(self, r, c, type_, outline_only=False):
        """在主棋盘画一个方块单元格"""
        x0, y0 = c * CELL, r * CELL
        fill, outline = COLORS[type_]
        if outline_only:
            self.canvas.create_rectangle(
                x0 + 3, y0 + 3, x0 + CELL - 3, y0 + CELL - 3,
                outline=outline, fill="", width=2, dash=(3, 2)
            )
        else:
            self.canvas.create_rectangle(
                x0 + 1, y0 + 1, x0 + CELL - 1, y0 + CELL - 1,
                fill=fill, outline=outline
            )

    def draw_next(self):
        """在侧边预览区居中绘制下一个方块"""
        self.next_canvas.delete("all")
        t = self.game.next_type
        if not t:
            return
        shape = self.game.SHAPES[t]
        fill, outline = COLORS[t]
        h, w = len(shape), len(shape[0])
        ox = (4 - w) * CELL // 2
        oy = (4 - h) * CELL // 2
        for dr, line in enumerate(shape):
            for dc, v in enumerate(line):
                if v:
                    x0, y0 = ox + dc * CELL, oy + dr * CELL
                    self.next_canvas.create_rectangle(
                        x0 + 2, y0 + 2, x0 + CELL - 2, y0 + CELL - 2,
                        fill=fill, outline=outline
                    )


if __name__ == "__main__":
    root = tk.Tk()
    app = TetrisUI(root)
    if root.winfo_exists():
        root.mainloop()
