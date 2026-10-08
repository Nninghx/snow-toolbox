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


# ============================================================
# 棋盘几何：六角星 = 两个大三角叠加，共 17 行 121 个孔位
# 每行孔数如下；坐标用 (row, u)，u 为“双倍 x 坐标”以处理行间半格错位
# 每行第 i 个孔：u = -(n-1) + 2*i（天然满足“偶行 u 偶、奇行 u 奇”的对齐规则）
# 邻接方向：(0,±2) 同行左右；(±1,±1) 上下斜向
# ============================================================
ROW_WIDTHS = (1, 2, 3, 4, 13, 12, 11, 10, 9, 10, 11, 12, 13, 4, 3, 2, 1)


def _build_cells():
    """按 ROW_WIDTHS 生成全部 121 个孔位坐标集合"""
    cells = set()
    for r, n in enumerate(ROW_WIDTHS):
        for i in range(n):
            cells.add((r, -(n - 1) + 2 * i))
    return cells


ALL_CELLS = _build_cells()
# 上三角（rows 0-3）与下三角（rows 13-16）各 10 孔，为双方起点/终点
N_TRIANGLE = frozenset(c for c in ALL_CELLS if c[0] <= 3)
S_TRIANGLE = frozenset(c for c in ALL_CELLS if c[0] >= 13)
DIRECTIONS = ((0, 2), (0, -2), (1, 1), (1, -1), (-1, 1), (-1, -1))


class ChineseCheckersLogic:
    """中国跳棋游戏逻辑部分（纯状态与算法，不涉及界面）

    棋盘以 dict {(row, u): player} 存储已占孔位；未占孔位不在 dict 中。
    玩家 A=1 起始于上三角、目标为下三角；玩家 B=2 起始于下三角、目标为上三角；A 先手。
    一次移动 = “走到相邻空位” 或 “连续跳跃链”（跳过任意相邻棋子落到正对面空位，可连锁），二者不混用。
    着法表示为 (from_cell, to_cell)，cell 为 (row, u) 元组。
    """

    A, B = 1, 2
    CELLS = ALL_CELLS

    def __init__(self):
        self.reset()

    def reset(self):
        """重置棋盘：双方各 10 子占对角三角，A 先手"""
        self.board = {}
        for c in N_TRIANGLE:
            self.board[c] = self.A
        for c in S_TRIANGLE:
            self.board[c] = self.B
        self.current = self.A
        self.game_over = False
        self.winner = None
        self.last_move = None

    def opponent(self, player):
        return self.B if player == self.A else self.A

    def target_of(self, player):
        """返回 player 的目标三角（要占满的区域）"""
        return S_TRIANGLE if player == self.A else N_TRIANGLE

    def neighbors(self, r, u):
        """返回 (r,u) 的相邻合法孔位列表（最多 6 个）"""
        result = []
        for dr, du in DIRECTIONS:
            nr, nu = r + dr, u + du
            if (nr, nu) in ALL_CELLS:
                result.append((nr, nu))
        return result

    def reachable_from(self, r, u):
        """返回从 (r,u) 一次移动可达的所有落点集合（不含起点）。

        - 单步：相邻的空位
        - 跳跃链：跳过任意一个相邻棋子，落到正对面的空位，可连续跳（BFS，防环）
        若 (r,u) 无棋子则返回空集。
        """
        if self.board.get((r, u)) is None:
            return set()
        result = set()
        # 单步移动：走到相邻空位
        for nr, nu in self.neighbors(r, u):
            if self.board.get((nr, nu)) is None:
                result.add((nr, nu))
        # 跳跃链：BFS 枚举所有可连跳到达的落点
        visited = {(r, u)}
        queue = [(r, u)]
        while queue:
            cr, cu = queue.pop(0)
            for dr, du in DIRECTIONS:
                mr, mu = cr + dr, cu + du          # 被跳过的中间子
                lr, lu = cr + 2 * dr, cu + 2 * du  # 跳跃落点
                if (lr, lu) not in ALL_CELLS:
                    continue
                if (self.board.get((mr, mu)) is not None
                        and self.board.get((lr, lu)) is None
                        and (lr, lu) not in visited):
                    visited.add((lr, lu))
                    result.add((lr, lu))
                    queue.append((lr, lu))
        return result

    def legal_moves_for(self, player=None):
        """返回 {起点: 可达落点集合}，用于判断某方是否还有着法"""
        if player is None:
            player = self.current
        moves = {}
        for (r, u), owner in self.board.items():
            if owner != player:
                continue
            dest = self.reachable_from(r, u)
            if dest:
                moves[(r, u)] = dest
        return moves

    def make_move(self, frm, to):
        """移动棋子并切换回合。

        参数 frm=(r,u) 起点，to=(r,u) 落点。
        返回 (状态, 棋子)：
        - "ok": 正常移动，已切换回合
        - "invalid": 非法移动或游戏已结束
        - "over": 移动后该玩家已占满目标三角，获胜
        """
        if self.game_over:
            return "invalid", None
        piece = self.board.get(frm)
        if piece is None or piece != self.current:
            return "invalid", None
        if to not in self.reachable_from(*frm):
            return "invalid", None
        del self.board[frm]
        self.board[to] = piece
        self.last_move = (frm, to)
        if self.check_win(piece):
            self.game_over = True
            self.winner = piece
            return "over", piece
        self.current = self.opponent(self.current)
        return "ok", piece

    def check_win(self, player):
        """判断 player 是否已用全部棋子占满目标三角"""
        target = self.target_of(player)
        return all(self.board.get(c) == player for c in target)

    def progress(self, player):
        """统计 player 已进入目标三角的棋子数（0-10）"""
        target = self.target_of(player)
        return sum(1 for c in target if self.board.get(c) == player)

    def _build_distance_field(self, target_cells):
        """从目标三角多源 BFS，返回 {孔位: 到目标区域的最小步数}（忽略阻挡的启发式距离）"""
        dist = {c: 0 for c in target_cells}
        queue = list(target_cells)
        while queue:
            cr, cu = queue.pop(0)
            for nr, nu in self.neighbors(cr, cu):
                if (nr, nu) not in dist:
                    dist[(nr, nu)] = dist[(cr, cu)] + 1
                    queue.append((nr, nu))
        return dist

    def ai_move(self):
        """贪心 AI：选择使己方某子到目标距离减少最多的一步（连锁跳跃整体算一步）。

        返回 (from_cell, to_cell)；无着法时返回 None。
        同分时随机，既避免震荡又保留多样性；即使无改进着法也选“最不远离目标”的一步以防卡死。
        """
        player = self.current
        dist = self._build_distance_field(self.target_of(player))
        best_delta = None
        best_moves = []
        for (r, u), owner in list(self.board.items()):
            if owner != player:
                continue
            old_d = dist.get((r, u), 9999)
            for to in self.reachable_from(r, u):
                delta = dist.get(to, 9999) - old_d
                if best_delta is None or delta < best_delta:
                    best_delta = delta
                    best_moves = [((r, u), to)]
                elif delta == best_delta:
                    best_moves.append(((r, u), to))
        if not best_moves:
            return None
        return random.choice(best_moves)


# 棋盘绘制参数
UNIT = 38          # 同行相邻孔的水平间距（u 差 2 对应 UNIT 像素）
HALF_U = UNIT / 2  # u 每 +1 对应的像素
ROW_H = 32         # 行间距
MARGIN_X = 32
MARGIN_Y = 28
BOARD_W = int(MARGIN_X * 2 + 24 * HALF_U)  # u ∈ [-12,12] → 520
BOARD_H = int(MARGIN_Y * 2 + 16 * ROW_H)   # row ∈ [0,16] → 568
HOLE_R = 6
PIECE_R = 13


class ChineseCheckersUI(PDFToolBase):
    """中国跳棋游戏界面部分"""

    A = ChineseCheckersLogic.A
    B = ChineseCheckersLogic.B

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ChineseCheckersLogic()
        self.vs_ai = True
        self.player_side = self.A
        self.selected = None      # 当前选中的棋子坐标 (r,u)
        self.reachable = set()    # 选中棋子的可达落点集合
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("跳棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、占位、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="玩家占:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.side_var = tk.StringVar(value="top")
        self.side_box = ttk.Combobox(
            control_frame, textvariable=self.side_var, width=7,
            values=["top", "bottom"], state="readonly", font=(font_family, 10)
        )
        self.side_box.pack(side=tk.LEFT, padx=(4, 12))
        self.side_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏：回合、双方进度
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_W, height=BOARD_H,
            bg="#F5EBD6", highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 坐标转换 ----

    def to_px(self, r, u):
        """棋盘坐标 (r,u) → 画布像素中心 (x,y)"""
        x = MARGIN_X + (u + 12) * HALF_U
        y = MARGIN_Y + r * ROW_H
        return x, y

    def px_to_board(self, x, y):
        """画布像素 → 最近孔位；超出容差返回 None"""
        best, best_d = None, float('inf')
        for (r, u) in ALL_CELLS:
            cx, cy = self.to_px(r, u)
            d = (cx - x) ** 2 + (cy - y) ** 2
            if d < best_d:
                best_d, best = d, (r, u)
        if best is not None and best_d <= (UNIT * 0.55) ** 2:
            return best
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/占位重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.selected = None
        self.reachable = set()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_side = self.A if self.side_var.get() == "top" else self.B
        # 双人模式下占位选择无效，置灰
        self.side_box.config(state="readonly" if self.vs_ai else "disabled")
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """处理棋盘点击：选子 / 落子 / 改选 / 取消"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_side:
            return  # AI 回合不接受点击
        cell = self.px_to_board(event.x, event.y)
        if cell is None:
            return
        owner = self.game.board.get(cell)
        if self.selected is None:
            if owner == self.game.current:
                self._select(cell)
        elif cell == self.selected:
            self._clear_selection()
        elif cell in self.reachable:
            self.do_move(self.selected, cell)
        elif owner == self.game.current:
            self._select(cell)
        else:
            self._clear_selection()

    def _select(self, cell):
        self.selected = cell
        self.reachable = self.game.reachable_from(*cell)
        self.draw()

    def _clear_selection(self):
        self.selected = None
        self.reachable = set()
        self.draw()

    def do_move(self, frm, to):
        """执行一次移动并推进回合"""
        status, _ = self.game.make_move(frm, to)
        self.selected = None
        self.reachable = set()
        self.draw()
        if status == "invalid":
            return
        self.update_status()
        if status == "over":
            self.show_result()
        else:
            self.maybe_ai_turn()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动落子"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.current == self.player_side:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 落子"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_side:
            return  # 局面已变化（重开/切换模式），放弃本次落子
        move = self.game.ai_move()
        if move is None:
            return
        frm, to = move
        status, _ = self.game.make_move(frm, to)
        self.draw()
        self.update_status()
        if status == "over":
            self.show_result()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时落子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def side_name(self, player):
        return "红方(上)" if player == self.A else "蓝方(下)"

    def update_status(self):
        """刷新状态栏：回合与双方入营进度"""
        g = self.game
        prog_a = g.progress(self.A)
        prog_b = g.progress(self.B)
        if g.game_over:
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_side else "AI 思考中…"
        else:
            turn_text = f"{self.side_name(g.current)}回合"
        self.status_var.set(
            f"{turn_text}    🔴 入营 {prog_a}/10 · 🔵 入营 {prog_b}/10"
        )

    def show_result(self):
        """终局弹窗显示胜者与进度"""
        g = self.game
        name = self.side_name(g.winner)
        msg = f"{name}获胜！"
        if self.vs_ai:
            msg += " 你赢了！" if g.winner == self.player_side else " AI 获胜！"
        messagebox.showinfo(
            "游戏结束",
            f"{msg}\n🔴 入营 {g.progress(self.A)}/10 · 🔵 入营 {g.progress(self.B)}/10"
        )

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：孔位、目标区、最后一手、可达提示、棋子"""
        self.canvas.delete("all")
        self.draw_board()
        self.draw_last_move()
        self.draw_hints()
        self.draw_pieces()

    def draw_board(self):
        """绘制 121 个孔位；上三角淡红、下三角淡蓝标示双方营地/目标"""
        for (r, u) in ALL_CELLS:
            x, y = self.to_px(r, u)
            if r <= 3:
                hole_fill = "#F3C9C5"   # 淡红：红方营地
            elif r >= 13:
                hole_fill = "#C5D8F3"   # 淡蓝：蓝方营地
            else:
                hole_fill = "#E8DCC0"   # 浅棕：公共区域
            self.canvas.create_oval(
                x - HOLE_R, y - HOLE_R, x + HOLE_R, y + HOLE_R,
                fill=hole_fill, outline="#B8A880", width=1
            )

    def draw_last_move(self):
        """橙色圈标记上一手的起点与落点"""
        if not self.game.last_move:
            return
        for cell in self.game.last_move:
            x, y = self.to_px(*cell)
            self.canvas.create_oval(
                x - PIECE_R - 2, y - PIECE_R - 2,
                x + PIECE_R + 2, y + PIECE_R + 2,
                outline="#FF9F1C", width=2
            )

    def draw_hints(self):
        """选中棋子后，用绿圈提示所有可达落点"""
        if self.selected is None:
            return
        for (r, u) in self.reachable:
            x, y = self.to_px(r, u)
            self.canvas.create_oval(
                x - 8, y - 8, x + 8, y + 8,
                fill="", outline="#2ECC40", width=2
            )

    def draw_pieces(self):
        """绘制棋子（红/蓝），并为选中棋子加金色高亮圈"""
        for (r, u), owner in self.game.board.items():
            x, y = self.to_px(r, u)
            if owner == self.A:
                fill, outline = "#D0342C", "#8B1A14"
            else:
                fill, outline = "#2C6ED0", "#1A4A8B"
            self.canvas.create_oval(
                x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                fill=fill, outline=outline, width=2
            )
        if self.selected is not None:
            x, y = self.to_px(*self.selected)
            self.canvas.create_oval(
                x - PIECE_R - 4, y - PIECE_R - 4,
                x + PIECE_R + 4, y + PIECE_R + 4,
                outline="#FFD700", width=3
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = ChineseCheckersUI(root)
    if root.winfo_exists():
        root.mainloop()
