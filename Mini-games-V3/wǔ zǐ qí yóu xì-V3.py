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


class GomokuLogic:
    """五子棋游戏逻辑部分（纯状态与算法，不涉及界面）

    15×15 标准棋盘，黑先手，无禁手自由规则：横/竖/斜任意方向 >=5 连即胜
    （长连也算胜），满盘无胜者判平局。棋子落在网格交叉点上。
    board[r][c] = EMPTY/BLACK/WHITE；着法为 (r, c)。
    """

    SIZE = 15
    EMPTY, BLACK, WHITE = 0, 1, 2
    # 横、竖、主对角、副对角四个方向（每个方向双向延伸）
    DIRECTIONS = [(0, 1), (1, 0), (1, 1), (1, -1)]

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为空盘，黑先手"""
        self.board = [[self.EMPTY] * self.SIZE for _ in range(self.SIZE)]
        self.current = self.BLACK
        self.game_over = False
        self.winner = None      # BLACK/WHITE；平局时保持 None
        self.is_draw = False
        self.last_move = None
        self.win_line = None    # 获胜连线坐标列表（>=5 个），供界面高亮
        self.move_count = 0

    def opponent(self, player):
        return self.WHITE if player == self.BLACK else self.BLACK

    def in_board(self, r, c):
        return 0 <= r < self.SIZE and 0 <= c < self.SIZE

    def check_win(self, r, c):
        """以 (r,c) 为中心检查是否形成 >=5 连，返回获胜连线坐标列表；否则 None"""
        player = self.board[r][c]
        if player == self.EMPTY:
            return None
        for dr, dc in self.DIRECTIONS:
            line = [(r, c)]
            nr, nc = r + dr, c + dc          # 正方向延伸
            while self.in_board(nr, nc) and self.board[nr][nc] == player:
                line.append((nr, nc))
                nr += dr
                nc += dc
            nr, nc = r - dr, c - dc          # 反方向延伸
            while self.in_board(nr, nc) and self.board[nr][nc] == player:
                line.insert(0, (nr, nc))
                nr -= dr
                nc -= dc
            if len(line) >= 5:
                return line
        return None

    def make_move(self, r, c):
        """落子并推进对局。

        返回 (状态, 落子方)：
        - "ok": 正常落子，已切换回合
        - "invalid": 非法落点（越界/已占）或对局已结束
        - "over": 落子方形成 >=5 连，获胜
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
        line = self.check_win(r, c)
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

    # ---- 评分法 AI ----

    @staticmethod
    def _shape_score(count, open_ends):
        """按连子数与开放端数给棋型打分（无禁手，成五即胜）"""
        if count >= 5:
            return 1000000          # 成五（含长连）
        if open_ends == 0:
            return 0                # 两端皆被堵死，无发展价值
        if count == 4:
            return 100000 if open_ends == 2 else 10000   # 活四 / 冲四
        if count == 3:
            return 5000 if open_ends == 2 else 500       # 活三 / 眠三
        if count == 2:
            return 200 if open_ends == 2 else 50         # 活二 / 眠二
        return 10 if open_ends == 2 else 1               # 活一 / 眠一

    def _evaluate_point(self, r, c, player):
        """虚拟评估：若 player 在空位 (r,c) 落子，四个方向形成的棋型总分"""
        total = 0
        for dr, dc in self.DIRECTIONS:
            count = 1               # 含 (r,c) 自身
            open_ends = 0
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc) and self.board[nr][nc] == player:
                count += 1
                nr += dr
                nc += dc
            if self.in_board(nr, nc) and self.board[nr][nc] == self.EMPTY:
                open_ends += 1
            nr, nc = r - dr, c - dc
            while self.in_board(nr, nc) and self.board[nr][nc] == player:
                count += 1
                nr -= dr
                nc -= dc
            if self.in_board(nr, nc) and self.board[nr][nc] == self.EMPTY:
                open_ends += 1
            total += self._shape_score(count, open_ends)
        return total

    def _has_neighbor(self, r, c, dist=2):
        """(r,c) 的 dist 邻域内是否已有棋子（用于缩小 AI 搜索范围）"""
        for dr in range(-dist, dist + 1):
            for dc in range(-dist, dist + 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if self.in_board(nr, nc) and self.board[nr][nc] != self.EMPTY:
                    return True
        return False

    def ai_move(self):
        """评分法贪心 AI：综合“己方进攻分 + 对方威胁分×0.9”，选最高分空位。

        返回 (r, c)；无空位时返回 None。
        仅在已有棋子附近搜索以提效；开局无参照时优先占天元。同分随机。
        """
        player = self.current
        opp = self.opponent(player)
        best_score = -1
        best_moves = []
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                if self.board[r][c] != self.EMPTY or not self._has_neighbor(r, c):
                    continue
                attack = self._evaluate_point(r, c, player)
                defend = self._evaluate_point(r, c, opp)
                score = attack + defend * 0.9
                if score > best_score:
                    best_score = score
                    best_moves = [(r, c)]
                elif score == best_score:
                    best_moves.append((r, c))
        if not best_moves:
            # 开局或孤立局面：优先天元，否则退回任意空位
            center = self.SIZE // 2
            if self.board[center][center] == self.EMPTY:
                return (center, center)
            empties = self.legal_moves()
            return random.choice(empties) if empties else None
        return random.choice(best_moves)


# 棋盘绘制参数
SIZE = GomokuLogic.SIZE          # 15
MARGIN = 30                       # 边距
CELL = 36                         # 格距
BOARD_PX = MARGIN * 2 + CELL * (SIZE - 1)  # 564
PIECE_R = 15                      # 棋子半径
STAR_POINTS = [(3, 3), (3, 11), (11, 3), (11, 11), (7, 7)]  # 四星位 + 天元


class GomokuUI(PDFToolBase):
    """五子棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = GomokuLogic()
        self.vs_ai = True
        self.player_color = GomokuLogic.BLACK
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("五子棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执色、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="玩家执:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.color_var = tk.StringVar(value="black")
        self.color_box = ttk.Combobox(
            control_frame, textvariable=self.color_var, width=5,
            values=["black", "white"], state="readonly", font=(font_family, 10)
        )
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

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
        """交叉点 (r,c) → 画布像素中心 (x,y)"""
        return MARGIN + c * CELL, MARGIN + r * CELL

    def px_to_board(self, x, y):
        """画布像素 → 最近交叉点；超出容差返回 None"""
        c = round((x - MARGIN) / CELL)
        r = round((y - MARGIN) / CELL)
        if not (0 <= r < SIZE and 0 <= c < SIZE):
            return None
        cx, cy = self.to_px(r, c)
        if abs(x - cx) <= CELL * 0.45 and abs(y - cy) <= CELL * 0.45:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执色重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = GomokuLogic.BLACK if self.color_var.get() == "black" else GomokuLogic.WHITE
        # 双人模式下执色选择无效，置灰
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """处理棋盘点击落子"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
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
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 落子"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_color:
            return  # 局面已变化（重开/切换模式），放弃本次落子
        move = self.game.ai_move()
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

    def color_name(self, player):
        return "黑棋" if player == GomokuLogic.BLACK else "白棋"

    def update_status(self):
        """刷新状态栏：回合与手数"""
        g = self.game
        if g.game_over:
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.color_name(g.current)}回合"
        self.status_var.set(f"{turn_text}    第 {g.move_count} 手")

    def show_result(self):
        """终局弹窗显示胜负与手数"""
        g = self.game
        if g.is_draw:
            result = "平局！"
        else:
            result = f"{self.color_name(g.winner)}胜！"
            if self.vs_ai:
                result += " 你赢了！" if g.winner == self.player_color else " AI 获胜！"
        messagebox.showinfo("游戏结束", f"{result}\n共 {g.move_count} 手")

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：网格、星位、棋子、最后一手、获胜连线"""
        self.canvas.delete("all")
        self.draw_board()
        self.draw_pieces()
        self.draw_last_move()
        self.draw_win_line()

    def draw_board(self):
        """绘制 15×15 网格线与星位/天元"""
        end = MARGIN + CELL * (SIZE - 1)
        for i in range(SIZE):
            p = MARGIN + i * CELL
            self.canvas.create_line(MARGIN, p, end, p, fill="#6B4A20")   # 横线
            self.canvas.create_line(p, MARGIN, p, end, fill="#6B4A20")   # 竖线
        for (r, c) in STAR_POINTS:
            x, y = self.to_px(r, c)
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3,
                                    fill="#3A2A10", outline="")

    def draw_pieces(self):
        """绘制黑白棋子"""
        for r in range(SIZE):
            for c in range(SIZE):
                p = self.game.board[r][c]
                if p == GomokuLogic.EMPTY:
                    continue
                x, y = self.to_px(r, c)
                if p == GomokuLogic.BLACK:
                    fill, outline = "#1A1A1A", "#000000"
                else:
                    fill, outline = "#F8F8F8", "#A0A0A0"
                self.canvas.create_oval(
                    x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                    fill=fill, outline=outline, width=1
                )

    def draw_last_move(self):
        """最后一手中心红点标记（获胜时让位给获胜高亮）"""
        if not self.game.last_move or self.game.win_line:
            return
        r, c = self.game.last_move
        x, y = self.to_px(r, c)
        self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                                fill="#FF4040", outline="")

    def draw_win_line(self):
        """金色圈高亮获胜的 >=5 连棋子"""
        if not self.game.win_line:
            return
        for (r, c) in self.game.win_line:
            x, y = self.to_px(r, c)
            self.canvas.create_oval(
                x - PIECE_R - 2, y - PIECE_R - 2,
                x + PIECE_R + 2, y + PIECE_R + 2,
                outline="#FFD700", width=3
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = GomokuUI(root)
    if root.winfo_exists():
        root.mainloop()
