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


class TicTacToeLogic:
    """井字棋游戏逻辑部分（纯状态与算法，不涉及界面）

    3×3 棋盘，X 先手，横/竖/斜任意方向 3 连即胜，满盘无胜者判平局。
    棋子落在格子内（区别于五子棋的交叉点）。
    board[r][c] = EMPTY/X/O；着法为 (r, c)。
    三档 AI 难度：easy（随机）/ normal（贪心规则）/ hard（Minimax 完美）。
    """

    SIZE = 3
    EMPTY, X, O = 0, 1, 2
    # 全部 8 条获胜连线（3 横 + 3 竖 + 2 斜）
    WIN_LINES = [
        [(0, 0), (0, 1), (0, 2)], [(1, 0), (1, 1), (1, 2)], [(2, 0), (2, 1), (2, 2)],
        [(0, 0), (1, 0), (2, 0)], [(0, 1), (1, 1), (2, 1)], [(0, 2), (1, 2), (2, 2)],
        [(0, 0), (1, 1), (2, 2)], [(0, 2), (1, 1), (2, 0)],
    ]
    CORNERS = [(0, 0), (0, 2), (2, 0), (2, 2)]
    EDGES = [(0, 1), (1, 0), (1, 2), (2, 1)]
    CENTER = (1, 1)

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为空盘，X 先手"""
        self.board = [[self.EMPTY] * self.SIZE for _ in range(self.SIZE)]
        self.current = self.X
        self.game_over = False
        self.winner = None      # X/O；平局时保持 None
        self.is_draw = False
        self.last_move = None
        self.win_line = None    # 获胜三连坐标列表，供界面高亮
        self.move_count = 0

    def opponent(self, player):
        return self.O if player == self.X else self.X

    def in_board(self, r, c):
        return 0 <= r < self.SIZE and 0 <= c < self.SIZE

    def check_win(self):
        """扫描全部 8 条连线，返回首个三连的坐标列表；无胜者返回 None"""
        for line in self.WIN_LINES:
            r0, c0 = line[0]
            player = self.board[r0][c0]
            if player != self.EMPTY and all(
                    self.board[r][c] == player for r, c in line):
                return line
        return None

    def make_move(self, r, c):
        """落子并推进对局。

        返回 (状态, 落子方)：
        - "ok": 正常落子，已切换回合
        - "invalid": 非法落点（越界/已占）或对局已结束
        - "over": 落子方形成三连，获胜
        - "draw": 落满全盘无胜者，平局
        """
        if self.game_over:
            return "invalid", None
        if not self.in_board(r, c) or self.board[r][c] != self.EMPTY:
            return "invalid", None
        player = self.current
        self.board[r][c] = player
        self.last_move = (r, c)
        self.move_count += 1
        line = self.check_win()
        if line:
            self.game_over = True
            self.winner = player
            self.win_line = line
            return "over", player
        if self.move_count == self.SIZE * self.SIZE:
            self.game_over = True
            self.is_draw = True
            return "draw", None
        self.current = self.opponent(player)
        return "ok", player

    def legal_moves(self):
        """返回所有空位列表"""
        return [(r, c) for r in range(self.SIZE)
                for c in range(self.SIZE) if self.board[r][c] == self.EMPTY]

    # ---- 三档 AI ----

    def _find_immediate_win(self, player):
        """若 player 一步能成三连，返回该落点；否则 None"""
        for move in self.legal_moves():
            r, c = move
            self.board[r][c] = player
            won = self.check_win() is not None
            self.board[r][c] = self.EMPTY
            if won:
                return move
        return None

    def _ai_move_easy(self):
        """简单：随机选一个空位"""
        empties = self.legal_moves()
        return random.choice(empties) if empties else None

    def _ai_move_normal(self):
        """普通：贪心规则（会犯错）——能赢先赢 → 能堵则堵 → 中心 → 角 → 边"""
        player = self.current
        opp = self.opponent(player)
        # 1. 自己一步成三连
        move = self._find_immediate_win(player)
        if move:
            return move
        # 2. 堵对方一步成三连
        move = self._find_immediate_win(opp)
        if move:
            return move
        # 3. 占中心
        if self.board[self.CENTER[0]][self.CENTER[1]] == self.EMPTY:
            return self.CENTER
        # 4. 占空角（随机）
        corners = [m for m in self.CORNERS
                   if self.board[m[0]][m[1]] == self.EMPTY]
        if corners:
            return random.choice(corners)
        # 5. 占空边（随机）
        edges = [m for m in self.EDGES if self.board[m[0]][m[1]] == self.EMPTY]
        return random.choice(edges) if edges else None

    def _minimax(self, player, ai_player, depth):
        """Minimax 全量搜索（3×3 状态空间极小，瞬间算完）。

        从 player 视角递归，返回 (最优分数, 最优落点)；
        ai_player 胜 +10-depth（越早胜越好），对方胜 -10+depth，平局 0。
        """
        line = self.check_win()
        if line:
            r0, c0 = line[0]
            winner = self.board[r0][c0]
            score = (10 - depth) if winner == ai_player else (depth - 10)
            return score, None
        if self.move_count == self.SIZE * self.SIZE:
            return 0, None
        best_move = None
        if player == ai_player:
            best_score = -100
            for r, c in self.legal_moves():
                self.board[r][c] = player
                self.move_count += 1
                score, _ = self._minimax(self.opponent(player), ai_player, depth + 1)
                self.board[r][c] = self.EMPTY
                self.move_count -= 1
                if score > best_score:
                    best_score = score
                    best_move = (r, c)
            return best_score, best_move
        else:
            best_score = 100
            for r, c in self.legal_moves():
                self.board[r][c] = player
                self.move_count += 1
                score, _ = self._minimax(self.opponent(player), ai_player, depth + 1)
                self.board[r][c] = self.EMPTY
                self.move_count -= 1
                if score < best_score:
                    best_score = score
                    best_move = (r, c)
            return best_score, best_move

    def _ai_move_hard(self):
        """完美：Minimax 最优落子，同分随机（不可战胜）"""
        empties = self.legal_moves()
        if not empties:
            return None
        ai_player = self.current
        best_score = -100
        best_moves = []
        for r, c in empties:
            self.board[r][c] = ai_player
            self.move_count += 1
            score, _ = self._minimax(self.opponent(ai_player), ai_player, 1)
            self.board[r][c] = self.EMPTY
            self.move_count -= 1
            if score > best_score:
                best_score = score
                best_moves = [(r, c)]
            elif score == best_score:
                best_moves.append((r, c))
        return random.choice(best_moves)

    def ai_move(self, difficulty="hard"):
        """按难度返回 AI 落子 (r, c)；无空位时返回 None"""
        if self.game_over:
            return None
        if difficulty == "easy":
            return self._ai_move_easy()
        if difficulty == "normal":
            return self._ai_move_normal()
        return self._ai_move_hard()


# 棋盘绘制参数
MARGIN = 20                       # 边距
CELL = 110                        # 格宽
BOARD_PX = MARGIN * 2 + CELL * 3  # 370
MARK_R = 34                       # X/O 标记半径


class TicTacToeUI(PDFToolBase):
    """井字棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = TicTacToeLogic()
        self.vs_ai = True
        self.difficulty = "hard"
        self.player_mark = TicTacToeLogic.X
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("井字棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、难度、执子、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.difficulty_var = tk.StringVar(value="hard")
        self.difficulty_box = ttk.Combobox(
            control_frame, textvariable=self.difficulty_var, width=6,
            values=["easy", "normal", "hard"], state="readonly", font=(font_family, 10)
        )
        self.difficulty_box.pack(side=tk.LEFT, padx=(4, 12))
        self.difficulty_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Label(control_frame, text="玩家执:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mark_var = tk.StringVar(value="X")
        self.mark_box = ttk.Combobox(
            control_frame, textvariable=self.mark_var, width=4,
            values=["X", "O"], state="readonly", font=(font_family, 10)
        )
        self.mark_box.pack(side=tk.LEFT, padx=(4, 12))
        self.mark_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏：回合、手数
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_PX, height=BOARD_PX,
            bg="#E3C088", highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 坐标转换 ----

    def to_px(self, r, c):
        """格子 (r,c) → 画布像素中心 (x,y)"""
        return MARGIN + c * CELL + CELL // 2, MARGIN + r * CELL + CELL // 2

    def px_to_board(self, x, y):
        """画布像素 → 所在格子；越界返回 None"""
        c = (x - MARGIN) // CELL
        r = (y - MARGIN) // CELL
        if 0 <= r < TicTacToeLogic.SIZE and 0 <= c < TicTacToeLogic.SIZE:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/难度/执子重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.difficulty = self.difficulty_var.get()
        self.player_mark = TicTacToeLogic.X if self.mark_var.get() == "X" else TicTacToeLogic.O
        # 双人模式下难度/执子选择无效，置灰
        self.difficulty_box.config(state="readonly" if self.vs_ai else "disabled")
        self.mark_box.config(state="readonly" if self.vs_ai else "disabled")
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """处理棋盘点击落子"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_mark:
            return  # AI 回合不接受点击
        cell = self.px_to_board(event.x, event.y)
        if cell is None:
            return
        self.do_move(*cell)

    def do_move(self, r, c):
        """执行一次落子并推进回合"""
        status, _ = self.game.make_move(r, c)
        if status == "invalid":
            return
        self.draw()
        self.update_status()
        if status in ("over", "draw"):
            self.show_result()
        else:
            self.maybe_ai_turn()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动落子"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.current == self.player_mark:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 落子"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_mark:
            return  # 局面已变化（重开/切换模式），放弃本次落子
        move = self.game.ai_move(self.difficulty)
        if move is None:
            return
        r, c = move
        status, _ = self.game.make_move(r, c)
        self.draw()
        self.update_status()
        if status in ("over", "draw"):
            self.show_result()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时落子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def mark_name(self, player):
        return "X" if player == TicTacToeLogic.X else "O"

    def update_status(self):
        """刷新状态栏：回合与手数"""
        g = self.game
        if g.game_over:
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_mark else "AI 思考中…"
        else:
            turn_text = f"{self.mark_name(g.current)} 方回合"
        self.status_var.set(f"{turn_text}    第 {g.move_count} 手")

    def show_result(self):
        """终局弹窗显示胜负与手数"""
        g = self.game
        if g.is_draw:
            result = "平局！"
        else:
            result = f"{self.mark_name(g.winner)} 方胜！"
            if self.vs_ai:
                result += " 你赢了！" if g.winner == self.player_mark else " AI 获胜！"
        messagebox.showinfo("游戏结束", f"{result}\n共 {g.move_count} 手")

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：网格、X/O 标记、获胜三连高亮"""
        self.canvas.delete("all")
        self.draw_board()
        self.draw_marks()
        self.draw_win_line()

    def draw_board(self):
        """绘制 3×3 井字网格线"""
        end = MARGIN + CELL * 3
        for i in range(1, 3):
            p = MARGIN + i * CELL
            self.canvas.create_line(MARGIN, p, end, p, fill="#6B4A20", width=3)  # 横线
            self.canvas.create_line(p, MARGIN, p, end, fill="#6B4A20", width=3)  # 竖线

    def draw_marks(self):
        """绘制 X（蓝）与 O（红）标记"""
        for r in range(TicTacToeLogic.SIZE):
            for c in range(TicTacToeLogic.SIZE):
                p = self.game.board[r][c]
                if p == TicTacToeLogic.EMPTY:
                    continue
                x, y = self.to_px(r, c)
                if p == TicTacToeLogic.X:
                    # 两条对角线组成 X
                    self.canvas.create_line(
                        x - MARK_R, y - MARK_R, x + MARK_R, y + MARK_R,
                        fill="#1F5FBF", width=6, capstyle=tk.ROUND)
                    self.canvas.create_line(
                        x - MARK_R, y + MARK_R, x + MARK_R, y - MARK_R,
                        fill="#1F5FBF", width=6, capstyle=tk.ROUND)
                else:
                    self.canvas.create_oval(
                        x - MARK_R, y - MARK_R, x + MARK_R, y + MARK_R,
                        outline="#C0392B", width=6
                    )

    def draw_win_line(self):
        """金色圈高亮获胜的三连格子"""
        if not self.game.win_line:
            return
        for (r, c) in self.game.win_line:
            x, y = self.to_px(r, c)
            self.canvas.create_oval(
                x - MARK_R - 6, y - MARK_R - 6,
                x + MARK_R + 6, y + MARK_R + 6,
                outline="#FFD700", width=3
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = TicTacToeUI(root)
    if root.winfo_exists():
        root.mainloop()
