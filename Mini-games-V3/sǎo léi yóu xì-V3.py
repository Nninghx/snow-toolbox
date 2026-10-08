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


class MinesweeperLogic:
    """扫雷游戏逻辑部分（纯状态与算法，不涉及界面）"""

    DIFFICULTIES = {
        "初级": (9, 9, 10),    # 行, 列, 雷数
        "中级": (16, 16, 40),
        "高级": (16, 30, 99),
    }

    def __init__(self):
        self.rows = 9
        self.cols = 9
        self.mines = 10
        self.reset()

    def set_difficulty(self, name):
        """设置难度（初级/中级/高级）"""
        self.rows, self.cols, self.mines = self.DIFFICULTIES[name]
        self.reset()

    def reset(self):
        """重置局面，等待首次点击后再生成雷区"""
        self.board = [[0] * self.cols for _ in range(self.rows)]      # 每格周围雷数，-1 表示雷
        self.revealed = [[False] * self.cols for _ in range(self.rows)]
        self.flagged = [[False] * self.cols for _ in range(self.rows)]
        self.mines_placed = False
        self.game_over = False
        self.won = False
        self.exploded_cell = None
        self.revealed_count = 0
        self.flag_count = 0

    def neighbors(self, r, c):
        """返回 (r, c) 的合法邻居坐标列表"""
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
        """生成雷区，保证首次点击的格子及其周围无雷"""
        forbidden = {(safe_r, safe_c)} | set(self.neighbors(safe_r, safe_c))
        candidates = [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if (r, c) not in forbidden
        ]
        for r, c in random.sample(candidates, self.mines):
            self.board[r][c] = -1
        # 计算每个非雷格周围的雷数
        for r in range(self.rows):
            for c in range(self.cols):
                if self.board[r][c] == -1:
                    continue
                self.board[r][c] = sum(
                    1 for nr, nc in self.neighbors(r, c)
                    if self.board[nr][nc] == -1
                )
        self.mines_placed = True

    def reveal(self, r, c):
        """翻开格子。

        返回 (状态, 翻开坐标列表)：
        - 状态 "exploded": 踩雷，游戏失败
        - 状态 "ok": 正常翻开（含洪水填充展开）
        - 状态 "won": 翻开后达成胜利
        - 状态 "invalid": 已翻开/已插旗/游戏已结束，无变化
        """
        if self.game_over or self.revealed[r][c] or self.flagged[r][c]:
            return "invalid", []
        if not self.mines_placed:
            self.place_mines(r, c)
        if self.board[r][c] == -1:
            self.game_over = True
            self.won = False
            self.exploded_cell = (r, c)
            self.revealed[r][c] = True
            return "exploded", [(r, c)]
        # 洪水填充：数字为 0 时自动展开相邻空白区域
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

    def toggle_flag(self, r, c):
        """插旗/取消插旗，返回变化后的旗子状态；已翻开或游戏结束时不响应"""
        if self.game_over or self.revealed[r][c]:
            return None
        self.flagged[r][c] = not self.flagged[r][c]
        self.flag_count += 1 if self.flagged[r][c] else -1
        return self.flagged[r][c]

    def remaining_mines(self):
        """剩余雷数 = 总雷数 - 已插旗数"""
        return self.mines - self.flag_count


# 经典扫雷数字配色（1-8）
NUMBER_COLORS = {
    1: "#0000FF", 2: "#008000", 3: "#FF0000", 4: "#000080",
    5: "#800000", 6: "#008080", 7: "#000000", 8: "#808080",
}


class MinesweeperUI(PDFToolBase):
    """扫雷游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = MinesweeperLogic()
        self.cell_buttons = {}
        self.timer_running = False
        self.start_time = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("扫雷游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：难度选择、剩余雷数、计时、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(control_frame, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.difficulty_var = tk.StringVar(value="初级")
        difficulty_box = ttk.Combobox(
            control_frame, textvariable=self.difficulty_var, width=5,
            values=list(MinesweeperLogic.DIFFICULTIES.keys()),
            state="readonly", font=(font_family, 10)
        )
        difficulty_box.pack(side=tk.LEFT, padx=(4, 12))
        difficulty_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Label(control_frame, text="剩余雷数:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mine_count_var = tk.StringVar(value="0")
        ttk.Label(control_frame, textvariable=self.mine_count_var, width=4,
                  font=(font_family, 11, "bold"), foreground="#C00000").pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(control_frame, text="时间:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.time_var = tk.StringVar(value="0")
        ttk.Label(control_frame, textvariable=self.time_var, width=5,
                  font=(font_family, 11, "bold"), foreground="#0060C0").pack(side=tk.LEFT, padx=(2, 12))

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        ttk.Label(main_frame, text="左键翻开格子，右键插旗/取消",
                  font=(font_family, 9), foreground="#606060").pack(anchor=tk.W, pady=(0, 6))

        # 雷区网格容器
        self.grid_frame = ttk.Frame(main_frame)
        self.grid_frame.pack()

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    def new_game(self):
        """按当前难度开始新游戏"""
        self.stop_timer()
        self.game.set_difficulty(self.difficulty_var.get())
        self.rebuild_grid()
        self.update_status()

    def rebuild_grid(self):
        """重建按钮网格"""
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.cell_buttons = {}
        font_family = self.current_font[0]
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                btn = tk.Button(
                    self.grid_frame, width=2, height=1,
                    font=(font_family, 10, "bold"),
                    relief=tk.RAISED, bg="#C0C0C0",
                    activebackground="#D0D0D0"
                )
                btn.grid(row=r, column=c, padx=0, pady=0, ipadx=0, ipady=0)
                btn.bind("<Button-1>", lambda e, r=r, c=c: self.on_reveal(r, c))
                btn.bind("<Button-3>", lambda e, r=r, c=c: self.on_flag(r, c))
                self.cell_buttons[(r, c)] = btn

    def on_reveal(self, r, c):
        """处理左键翻开"""
        status, changed = self.game.reveal(r, c)
        if status == "invalid":
            return
        if changed and self.start_time is None:
            self.start_timer()
        for cr, cc in changed:
            self.render_cell(cr, cc)
        self.update_status()
        if status == "exploded":
            self.stop_timer()
            self.render_mines()
            self.cell_buttons[(r, c)].config(bg="#FF4040")
            messagebox.showerror("游戏结束", f"踩到地雷了！用时 {self.elapsed_seconds()} 秒")
        elif status == "won":
            self.stop_timer()
            messagebox.showinfo("游戏结束", f"恭喜你赢了！用时 {self.elapsed_seconds()} 秒")

    def on_flag(self, r, c):
        """处理右键插旗/取消"""
        flagged = self.game.toggle_flag(r, c)
        if flagged is None:
            return
        self.cell_buttons[(r, c)].config(text="🚩" if flagged else "",
                                           fg="#C00000" if flagged else "#000000")
        self.update_status()

    def render_cell(self, r, c):
        """渲染单个已翻开的格子"""
        btn = self.cell_buttons[(r, c)]
        value = self.game.board[r][c]
        btn.config(relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED,
                   disabledforeground=NUMBER_COLORS.get(value, "#000000"),
                   text=str(value) if value > 0 else "")

    def render_mines(self):
        """游戏失败后展示所有地雷（错插旗的打叉）"""
        for r in range(self.game.rows):
            for c in range(self.game.cols):
                is_mine = self.game.board[r][c] == -1
                if is_mine and not self.game.flagged[r][c]:
                    self.cell_buttons[(r, c)].config(
                        text="💣", relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED)
                elif not is_mine and self.game.flagged[r][c]:
                    self.cell_buttons[(r, c)].config(
                        text="❌", relief=tk.SUNKEN, bg="#E0E0E0", state=tk.DISABLED)

    def update_status(self):
        """刷新剩余雷数显示"""
        self.mine_count_var.set(str(self.game.remaining_mines()))

    # ---- 计时器 ----

    def start_timer(self):
        """首次翻开格子后启动计时"""
        self.start_time = time.time()
        self.timer_running = True
        self._tick_timer()

    def _tick_timer(self):
        if not self.timer_running:
            return
        self.time_var.set(str(self.elapsed_seconds()))
        self.root.after(500, self._tick_timer)

    def stop_timer(self):
        self.timer_running = False
        self.start_time = None
        self.time_var.set("0")

    def elapsed_seconds(self):
        if self.start_time is None:
            return 0
        return int(time.time() - self.start_time)


if __name__ == "__main__":
    root = tk.Tk()
    app = MinesweeperUI(root)
    if root.winfo_exists():
        root.mainloop()
