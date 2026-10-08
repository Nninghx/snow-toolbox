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


# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

DIFFICULTIES = {
    "简单": 5,
    "中等": 10,
    "困难": 15,
    "随机": None,  # 随机尺寸 5-12
}

# 唯一解生成最大尝试次数（按尺寸）
MAX_GENERATE_ATTEMPTS = {
    5: 50,
    10: 200,
    15: 500,
}

# 颜色方案
COLOR_BG = "#f5f0e1"          # 画布背景
COLOR_GRID = "#8b7355"        # 网格线
COLOR_THICK_GRID = "#5c4033"  # 5格分组粗线
COLOR_FILLED = "#4a6741"      # 已填充格子
COLOR_MARKED = "#d4c8a8"      # 已标记为空的格子
COLOR_MARK_X = "#a0906a"      # 标记 X 的颜色
COLOR_CLUE = "#3c2415"        # 提示数字颜色
COLOR_CORRECT = "#6b8e5e"     # 正确填充
COLOR_WRONG = "#c44e4e"       # 错误填充
COLOR_HIGHLIGHT = "#e8dcc0"   # 当前行/列高亮


class NonogramLogic:
    """数织游戏逻辑层：谜题生成、线索计算、答案校验、唯一解验证"""

    def __init__(self, size=10):
        self.size = size
        self.solution = []       # 二维列表，1=填充 0=空
        self.row_clues = []      # 每行线索，如 [[2,1],[3],...]
        self.col_clues = []      # 每列线索
        self.board = []          # 玩家棋盘，0=未决定 1=填充 -1=标记空

    # ------------------------------------------------------------------
    # 谜题生成（保证唯一解）
    # ------------------------------------------------------------------

    def generate_puzzle(self, fill_ratio=0.55, ensure_unique=True):
        """随机生成一个谜题，可选保证唯一解"""
        max_attempts = MAX_GENERATE_ATTEMPTS.get(self.size, 300)
        
        for _ in range(max_attempts):
            self._generate_random(fill_ratio)
            if not ensure_unique:
                break
            if self.has_unique_solution():
                break
        else:
            # 超过尝试次数，回退到非唯一解（罕见）
            self._generate_random(fill_ratio)
        
        self.board = [[0] * self.size for _ in range(self.size)]

    def _generate_random(self, fill_ratio):
        """内部方法：随机生成图案并计算线索"""
        self.solution = [
            [1 if random.random() < fill_ratio else 0 for _ in range(self.size)]
            for _ in range(self.size)
        ]
        # 保证每行每列至少有一个填充
        for r in range(self.size):
            if all(self.solution[r][c] == 0 for c in range(self.size)):
                self.solution[r][random.randint(0, self.size - 1)] = 1
        for c in range(self.size):
            if all(self.solution[r][c] == 0 for r in range(self.size)):
                self.solution[random.randint(0, self.size - 1)][c] = 1
        self.row_clues = self._compute_clues(self.solution, row=True)
        self.col_clues = self._compute_clues(self.solution, row=False)

    # ------------------------------------------------------------------
    # 唯一解验证（回溯求解器）
    # ------------------------------------------------------------------

    def has_unique_solution(self):
        """验证当前线索是否只有唯一解"""
        count = self._count_solutions(limit=2)
        return count == 1

    def _count_solutions(self, limit=2):
        """计数解的数量，达到 limit 后提前返回"""
        board = [[0] * self.size for _ in range(self.size)]
        return self._solve_count(board, 0, 0, limit)

    def _solve_count(self, board, row, col, limit):
        """回溯求解并计数"""
        if row == self.size:
            return 1

        next_r, next_c = (row, col + 1) if col < self.size - 1 else (row + 1, 0)

        # 尝试填充 (row, col)
        count = 0
        for val in (1, 0):
            board[row][col] = val
            if self._is_consistent(board, row, col):
                count += self._solve_count(board, next_r, next_c, limit - count)
                if count >= limit:
                    board[row][col] = 0
                    return count

        board[row][col] = 0
        return count

    def _is_consistent(self, board, row, col):
        """检查当前部分填充是否与线索一致"""
        # 检查行：只看 0..col 部分，后面的格子还未决定
        if col == self.size - 1:  # 行完成时检查
            line = board[row]
            if self._line_to_clue(line) != self.row_clues[row]:
                return False
        else:
            # 部分行检查：只看当前格子及之前的
            partial_row = board[row][:col + 1]
            if not self._partial_line_ok(partial_row, self.row_clues[row], self.size):
                return False

        # 检查列：只看 0..row 部分，下面的格子还未决定
        if row == self.size - 1:  # 列完成时检查
            line = [board[r][col] for r in range(self.size)]
            if self._line_to_clue(line) != self.col_clues[col]:
                return False
        else:
            # 部分列检查：只看当前格子及以上的
            partial_col = [board[r][col] for r in range(row + 1)]
            if not self._partial_line_ok(partial_col, self.col_clues[col], self.size):
                return False

        return True

    @staticmethod
    def _line_to_clue(line):
        """从完成的行/列计算线索"""
        groups = []
        count = 0
        for cell in line:
            if cell == 1:
                count += 1
            elif count > 0:
                groups.append(count)
                count = 0
        if count > 0:
            groups.append(count)
        return groups if groups else [0]

    @staticmethod
    def _partial_line_ok(partial, clue, total_len):
        """检查部分行/列是否仍有可能匹配线索
        
        Args:
            partial: 当前已填充的部分（可能短于 total_len）
            clue: 线索列表
            total_len: 行/列的总长度
        """
        # 提取已确定的组
        groups = []
        count = 0
        for cell in partial:
            if cell == 1:
                count += 1
            elif cell == 0 and count > 0:
                groups.append(count)
                count = 0

        # 如果末尾还在填充中，不算完成
        if count > 0:
            # 还有未完成的组
            if len(groups) >= len(clue):
                return False  # 组数已超出
            # 当前未完成组必须 <= 线索中对应组
            if count > clue[len(groups)]:
                return False
            # 已确定组 + 间隔 + 当前未完成组的最小长度
            used = sum(groups) + len(groups) + count
            # 剩余可用空间 = 总长度 - 已用
            # 还需要放剩余的组
            remaining_groups = clue[len(groups) + 1:]  # 当前组之后的组
            needed = sum(remaining_groups) + len(remaining_groups)  # 剩余组 + 间隔
            if used + needed > total_len:
                return False
        else:
            # 所有当前组已完成
            if len(groups) > len(clue):
                return False
            if groups != clue[:len(groups)]:
                return False
            # 已确定组 + 间隔
            used = sum(groups) + max(0, len(groups) - 1) if groups else 0
            if len(groups) < len(clue):
                # 还有更多组需要放
                remaining_groups = clue[len(groups):]
                needed = sum(remaining_groups) + len(remaining_groups)
                if used + needed > total_len:
                    return False

        return True

    @staticmethod
    def _compute_clues(grid, row=True):
        """从答案网格计算行或列的线索"""
        n = len(grid)
        clues = []
        for i in range(n):
            line = grid[i] if row else [grid[r][i] for r in range(n)]
            groups = []
            count = 0
            for cell in line:
                if cell == 1:
                    count += 1
                else:
                    if count > 0:
                        groups.append(count)
                    count = 0
            if count > 0:
                groups.append(count)
            clues.append(groups if groups else [0])
        return clues

    # ------------------------------------------------------------------
    # 玩家操作
    # ------------------------------------------------------------------

    def toggle_fill(self, r, c):
        """左键：循环切换 未决定 → 填充 → 标记空 → 未决定"""
        cycle = {0: 1, 1: -1, -1: 0}
        self.board[r][c] = cycle[self.board[r][c]]

    def set_fill(self, r, c, val):
        """直接设置格子状态：1=填充 -1=标记空 0=未决定"""
        self.board[r][c] = val

    def is_complete(self):
        """检查玩家是否完成了所有填充（不检查正确性）"""
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == 0:
                    return False
        return True

    def is_correct(self):
        """检查玩家答案是否与解答完全一致"""
        for r in range(self.size):
            for c in range(self.size):
                expected = 1 if self.solution[r][c] == 1 else -1
                if self.board[r][c] != expected:
                    return False
        return True

    def count_errors(self):
        """返回当前错误格子数"""
        errors = 0
        for r in range(self.size):
            for c in range(self.size):
                expected = 1 if self.solution[r][c] == 1 else -1
                if self.board[r][c] != expected and self.board[r][c] != 0:
                    errors += 1
        return errors

    def reset_board(self):
        """清空玩家棋盘"""
        self.board = [[0] * self.size for _ in range(self.size)]

    def get_row_clue_str(self, r):
        return " ".join(str(x) for x in self.row_clues[r])

    def get_col_clue_str(self, c):
        return " ".join(str(x) for x in self.col_clues[c])


class NonogramUI(PDFToolBase):
    """数织游戏界面层"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.logic = NonogramLogic(10)
        self.cell_size = 32
        self.clue_margin = 80   # 线索区域宽度
        self.hover_cell = None  # (r, c) 当前悬停格子
        self._build_ui()
        self.new_game("中等")

    # ------------------------------------------------------------------
    # UI 构建
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.root.title("数织游戏")
        self.root.configure(bg=COLOR_BG)

        # 顶部控制栏
        ctrl = ttk.Frame(self.root, padding=8)
        ctrl.pack(fill=tk.X)

        ttk.Label(ctrl, text="难度：", font=(self.current_font[0], 11)).pack(side=tk.LEFT)
        self.diff_var = tk.StringVar(value="中等")
        for name in DIFFICULTIES:
            ttk.Radiobutton(
                ctrl, text=name, variable=self.diff_var, value=name,
                command=lambda n=name: self.new_game(n),
                style='Custom.TRadiobutton'
            ).pack(side=tk.LEFT, padx=4)

        ttk.Button(ctrl, text="新游戏", command=lambda: self.new_game(self.diff_var.get()),
                   style='Custom.TButton').pack(side=tk.LEFT, padx=8)
        ttk.Button(ctrl, text="重置", command=self.reset_game, style='Custom.TButton').pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="检查", command=self.check_solution, style='Custom.TButton').pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="提示", command=self.show_hint, style='Custom.TButton').pack(side=tk.LEFT, padx=4)

        # 提示标签
        self.info_var = tk.StringVar(value="左键填充 / 右键标记空 / 中键取消")
        ttk.Label(ctrl, textvariable=self.info_var, font=(self.current_font[0], 10)).pack(side=tk.RIGHT, padx=8)

        # 画布
        self.canvas = tk.Canvas(self.root, bg=COLOR_BG, highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 绑定事件
        self.canvas.bind("<Button-1>", self._on_left_click)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Button-2>", self._on_middle_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)

        # 样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(self.current_font[0], 10))
        style.configure('Custom.TRadiobutton', font=(self.current_font[0], 10))

    # ------------------------------------------------------------------
    # 游戏控制
    # ------------------------------------------------------------------

    def new_game(self, difficulty):
        # 随机模式：随机选择 5-12 的尺寸
        if difficulty == "随机":
            size = random.randint(5, 12)
        else:
            size = DIFFICULTIES[difficulty]
        
        self.logic = NonogramLogic(size)
        self.logic.generate_puzzle(fill_ratio=0.55, ensure_unique=True)
        
        # 根据尺寸调整格子大小
        max_w = self.root.winfo_screenwidth() - 200
        max_h = self.root.winfo_screenheight() - 200
        self.cell_size = min(36, max(20, min(max_w, max_h) // (size + 8)))
        self.clue_margin = max(60, self.cell_size * 3)
        self._resize_canvas()
        self.draw()
        
        unique_mark = "✓ 唯一解" if self.logic.has_unique_solution() else ""
        self.info_var.set(f"新游戏开始！({size}×{size}) {unique_mark}  左键填充 / 右键标记空 / 中键取消")

    def reset_game(self):
        self.logic.reset_board()
        self.draw()
        self.info_var.set("已重置，重新开始吧！")

    def check_solution(self):
        if not self.logic.is_complete():
            self.info_var.set("还有未决定的格子，继续加油！")
            return
        if self.logic.is_correct():
            messagebox.showinfo("恭喜", "完全正确！你完成了这个数织谜题！")
            self.info_var.set("恭喜完成！")
        else:
            errors = self.logic.count_errors()
            self.info_var.set(f"有 {errors} 个格子不正确，请检查。")
            messagebox.showerror("检查", f"有 {errors} 个格子不正确，请检查。")

    def show_hint(self):
        """随机揭示一个正确的未填充格子"""
        import random as _r
        candidates = [
            (r, c)
            for r in range(self.logic.size)
            for c in range(self.logic.size)
            if self.logic.board[r][c] == 0
        ]
        if not candidates:
            self.info_var.set("所有格子已决定，试试检查答案吧！")
            return
        r, c = _r.choice(candidates)
        val = 1 if self.logic.solution[r][c] == 1 else -1
        self.logic.set_fill(r, c, val)
        self.draw()
        self.info_var.set(f"提示：第 {r+1} 行第 {c+1} 列是{'填充' if val == 1 else '空'}")

    # ------------------------------------------------------------------
    # 画布尺寸与绘制
    # ------------------------------------------------------------------

    def _resize_canvas(self):
        n = self.logic.size
        cs = self.cell_size
        margin = self.clue_margin
        w = margin + n * cs + 20
        h = margin + n * cs + 20
        self.canvas.config(width=w, height=h)

    def draw(self):
        self.canvas.delete("all")
        n = self.logic.size
        cs = self.cell_size
        margin = self.clue_margin
        board = self.logic.board

        # 高亮当前悬停行列
        if self.hover_cell is not None:
            hr, hc = self.hover_cell
            # 行高亮
            self.canvas.create_rectangle(
                margin, margin + hr * cs,
                margin + n * cs, margin + (hr + 1) * cs,
                fill=COLOR_HIGHLIGHT, outline=""
            )
            # 列高亮
            self.canvas.create_rectangle(
                margin + hc * cs, margin,
                margin + (hc + 1) * cs, margin + n * cs,
                fill=COLOR_HIGHLIGHT, outline=""
            )

        # 绘制格子
        for r in range(n):
            for c in range(n):
                x0 = margin + c * cs
                y0 = margin + r * cs
                x1 = x0 + cs
                y1 = y0 + cs
                state = board[r][c]
                if state == 1:
                    self.canvas.create_rectangle(x0, y0, x1, y1,
                                                 fill=COLOR_FILLED, outline="")
                elif state == -1:
                    self.canvas.create_rectangle(x0, y0, x1, y1,
                                                 fill=COLOR_MARKED, outline="")
                    # 画 X
                    pad = cs // 5
                    self.canvas.create_line(x0 + pad, y0 + pad, x1 - pad, y1 - pad,
                                            fill=COLOR_MARK_X, width=1)
                    self.canvas.create_line(x1 - pad, y0 + pad, x0 + pad, y1 - pad,
                                            fill=COLOR_MARK_X, width=1)

        # 网格线
        for i in range(n + 1):
            width = 2 if i % 5 == 0 else 1
            color = COLOR_THICK_GRID if i % 5 == 0 else COLOR_GRID
            # 横线
            self.canvas.create_line(
                margin, margin + i * cs,
                margin + n * cs, margin + i * cs,
                fill=color, width=width
            )
            # 竖线
            self.canvas.create_line(
                margin + i * cs, margin,
                margin + i * cs, margin + n * cs,
                fill=color, width=width
            )

        # 绘制行线索
        font_size = max(9, cs // 3)
        clue_font = (self.current_font[0], font_size)
        for r in range(n):
            clue = self.logic.row_clues[r]
            # 从右向左排列线索数字
            total_w = len(clue) * (font_size + 2)
            start_x = margin - total_w - 4
            for idx, num in enumerate(clue):
                tx = start_x + idx * (font_size + 4)
                ty = margin + r * cs + cs // 2
                color = COLOR_CLUE
                # 如果该行已完成，线索变绿
                if self._row_complete(r):
                    color = COLOR_CORRECT
                self.canvas.create_text(tx, ty, text=str(num), fill=color,
                                        font=clue_font, anchor="center")

        # 绘制列线索
        for c in range(n):
            clue = self.logic.col_clues[c]
            total_h = len(clue) * (font_size + 2)
            start_y = margin - total_h - 4
            for idx, num in enumerate(clue):
                tx = margin + c * cs + cs // 2
                ty = start_y + idx * (font_size + 4)
                color = COLOR_CLUE
                if self._col_complete(c):
                    color = COLOR_CORRECT
                self.canvas.create_text(tx, ty, text=str(num), fill=color,
                                        font=clue_font, anchor="center")

    def _row_complete(self, r):
        """某行的所有格子都已决定且正确"""
        n = self.logic.size
        for c in range(n):
            expected = 1 if self.logic.solution[r][c] == 1 else -1
            if self.logic.board[r][c] != expected:
                return False
        return True

    def _col_complete(self, c):
        n = self.logic.size
        for r in range(n):
            expected = 1 if self.logic.solution[r][c] == 1 else -1
            if self.logic.board[r][c] != expected:
                return False
        return True

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------

    def _pixel_to_cell(self, x, y):
        margin = self.clue_margin
        cs = self.cell_size
        n = self.logic.size
        c = int((x - margin) // cs)
        r = int((y - margin) // cs)
        if 0 <= r < n and 0 <= c < n:
            return r, c
        return None

    def _on_left_click(self, event):
        cell = self._pixel_to_cell(event.x, event.y)
        if cell:
            r, c = cell
            self.logic.toggle_fill(r, c)
            self.draw()
            self._check_auto_complete()

    def _on_right_click(self, event):
        """右键：直接标记为空"""
        cell = self._pixel_to_cell(event.x, event.y)
        if cell:
            r, c = cell
            cur = self.logic.board[r][c]
            self.logic.set_fill(r, c, -1 if cur != -1 else 0)
            self.draw()
            self._check_auto_complete()

    def _on_middle_click(self, event):
        """中键：取消标记"""
        cell = self._pixel_to_cell(event.x, event.y)
        if cell:
            r, c = cell
            self.logic.set_fill(r, c, 0)
            self.draw()

    def _on_motion(self, event):
        cell = self._pixel_to_cell(event.x, event.y)
        if cell != self.hover_cell:
            self.hover_cell = cell
            self.draw()

    def _on_leave(self, event):
        self.hover_cell = None
        self.draw()

    def _check_auto_complete(self):
        if self.logic.is_complete() and self.logic.is_correct():
            self.draw()
            messagebox.showinfo("恭喜", "太棒了！你完成了数织谜题！")
            self.info_var.set("恭喜完成！点击「新游戏」开始下一局。")


if __name__ == "__main__":
    root = tk.Tk()
    app = NonogramUI(root)
    if root.winfo_exists():
        root.mainloop()
