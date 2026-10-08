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


# 棋子类型：K将/帅 A士/仕 B象/相 N马 R车 C炮 P兵/卒
# 棋子显示为 (颜色, 类型) 元组；颜色 'red'（红方，下方，先行）/ 'black'（黑方，上方）
PIECE_CHARS = {
    ('red', 'K'): '帅', ('red', 'A'): '仕', ('red', 'B'): '相', ('red', 'N'): '马',
    ('red', 'R'): '车', ('red', 'C'): '炮', ('red', 'P'): '兵',
    ('black', 'K'): '将', ('black', 'A'): '士', ('black', 'B'): '象', ('black', 'N'): '马',
    ('black', 'R'): '车', ('black', 'C'): '砲', ('black', 'P'): '卒',
}

# AI 吃子价值评估
PIECE_VALUES = {'K': 1000, 'R': 9, 'C': 4.5, 'N': 4, 'A': 2, 'B': 2, 'P': 1}


class ChineseChessLogic:
    """中国象棋游戏逻辑部分（纯状态与算法，不涉及界面）

    棋盘坐标：board[row][col]，row 0 为顶部黑方底线，row 9 为底部红方底线；
    col 0-8 从左到右。每格为 None 或 (color, type) 元组。
    着法用四元组 (fr, fc, tr, tc) 表示：从 (fr,fc) 走到 (tr,tc)。
    """

    ROWS, COLS = 10, 9

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为标准开局，红方先行"""
        b = [[None] * self.COLS for _ in range(self.ROWS)]
        back_rank = ['R', 'N', 'B', 'A', 'K', 'A', 'B', 'N', 'R']
        for c, t in enumerate(back_rank):
            b[0][c] = ('black', t)
            b[9][c] = ('red', t)
        b[2][1] = ('black', 'C')
        b[2][7] = ('black', 'C')
        b[7][1] = ('red', 'C')
        b[7][7] = ('red', 'C')
        for c in (0, 2, 4, 6, 8):
            b[3][c] = ('black', 'P')
            b[6][c] = ('red', 'P')
        self.board = b
        self.turn = 'red'
        self.game_over = False
        self.winner = None
        self.result_reason = None
        self.last_move = None
        self.check_flag = False

    # ---- 基础判定辅助 ----

    def in_board(self, r, c):
        return 0 <= r < self.ROWS and 0 <= c < self.COLS

    def in_palace(self, r, c, color):
        """是否位于 color 的九宫内（3-5 列；红 7-9 行，黑 0-2 行）"""
        if not (3 <= c <= 5):
            return False
        return (7 <= r <= 9) if color == 'red' else (0 <= r <= 2)

    def on_own_side(self, r, color):
        """行 r 是否位于 color 的己方半场（象不可过河）：红 5-9，黑 0-4"""
        return (r >= 5) if color == 'red' else (r <= 4)

    def crossed_river(self, r, color):
        """兵/卒是否已过河：红到 0-4 行，黑到 5-9 行"""
        return (r <= 4) if color == 'red' else (r >= 5)

    def is_own(self, board, r, c, color):
        return board[r][c] is not None and board[r][c][0] == color

    def is_enemy(self, board, r, c, color):
        return board[r][c] is not None and board[r][c][0] != color

    def copy_board(self, board):
        return [row[:] for row in board]

    def find_king(self, board, color):
        for r in range(self.ROWS):
            for c in range(self.COLS):
                if board[r][c] == (color, 'K'):
                    return (r, c)
        return None

    # ---- 走法生成 ----

    def slide_moves(self, board, r, c, color, dirs, capture=True):
        """沿 dirs 直线滑行；capture=False 时只走空格不吃子（炮的移动用）"""
        moves = []
        for dr, dc in dirs:
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc):
                if board[nr][nc] is None:
                    moves.append((nr, nc))
                else:
                    if capture and self.is_enemy(board, nr, nc, color):
                        moves.append((nr, nc))
                    break
                nr, nc = nr + dr, nc + dc
        return moves

    def piece_moves(self, board, r, c):
        """生成 (r,c) 棋子的伪合法落点（不含送将过滤）"""
        piece = board[r][c]
        if piece is None:
            return []
        color, ptype = piece
        moves = []
        ortho = ((1, 0), (-1, 0), (0, 1), (0, -1))

        if ptype == 'K':
            for dr, dc in ortho:
                nr, nc = r + dr, c + dc
                if self.in_palace(nr, nc, color) and not self.is_own(board, nr, nc, color):
                    moves.append((nr, nc))
        elif ptype == 'A':
            for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                nr, nc = r + dr, c + dc
                if self.in_palace(nr, nc, color) and not self.is_own(board, nr, nc, color):
                    moves.append((nr, nc))
        elif ptype == 'B':
            for dr, dc in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                nr, nc = r + dr, c + dc
                if not self.in_board(nr, nc):
                    continue
                if not self.on_own_side(nr, color):   # 象不可过河
                    continue
                if board[r + dr // 2][c + dc // 2] is not None:  # 塞象眼
                    continue
                if not self.is_own(board, nr, nc, color):
                    moves.append((nr, nc))
        elif ptype == 'N':
            for dr, dc, lr, lc in (
                (2, 1, 1, 0), (2, -1, 1, 0), (-2, 1, -1, 0), (-2, -1, -1, 0),
                (1, 2, 0, 1), (1, -2, 0, -1), (-1, 2, 0, 1), (-1, -2, 0, -1),
            ):
                nr, nc = r + dr, c + dc
                if not self.in_board(nr, nc):
                    continue
                if board[r + lr][c + lc] is not None:  # 蹩马腿
                    continue
                if not self.is_own(board, nr, nc, color):
                    moves.append((nr, nc))
        elif ptype == 'R':
            moves.extend(self.slide_moves(board, r, c, color, ortho))
        elif ptype == 'C':
            moves.extend(self.slide_moves(board, r, c, color, ortho, capture=False))
            for dr, dc in ortho:   # 隔一个炮台吃子
                nr, nc = r + dr, c + dc
                while self.in_board(nr, nc) and board[nr][nc] is None:
                    nr, nc = nr + dr, nc + dc
                if not self.in_board(nr, nc):
                    continue
                nr, nc = nr + dr, nc + dc   # 越过炮台继续找目标
                while self.in_board(nr, nc):
                    if board[nr][nc] is not None:
                        if self.is_enemy(board, nr, nc, color):
                            moves.append((nr, nc))
                        break
                    nr, nc = nr + dr, nc + dc
        elif ptype == 'P':
            forward = -1 if color == 'red' else 1
            nr = r + forward
            if self.in_board(nr, c) and not self.is_own(board, nr, c, color):
                moves.append((nr, c))
            if self.crossed_river(r, color):   # 过河后可横走
                for dc in (1, -1):
                    nc = c + dc
                    if self.in_board(r, nc) and not self.is_own(board, r, nc, color):
                        moves.append((r, nc))
        return moves

    # ---- 将军 / 照面 / 合法着法 ----

    def is_square_attacked(self, board, r, c, by_color):
        """(r,c) 是否被 by_color 的任一棋子攻击（不含将帅照面）"""
        for rr in range(self.ROWS):
            for cc in range(self.COLS):
                piece = board[rr][cc]
                if piece and piece[0] == by_color:
                    if (r, c) in self.piece_moves(board, rr, cc):
                        return True
        return False

    def kings_facing(self, board):
        """将帅照面：同一直列且中间无任何棋子"""
        rk = self.find_king(board, 'red')
        bk = self.find_king(board, 'black')
        if rk is None or bk is None or rk[1] != bk[1]:
            return False
        lo, hi = sorted((rk[0], bk[0]))
        for r in range(lo + 1, hi):
            if board[r][rk[1]] is not None:
                return False
        return True

    def in_check(self, board, color):
        """color 方是否被将军（含将帅照面）"""
        kpos = self.find_king(board, color)
        if kpos is None:
            return True
        opp = 'black' if color == 'red' else 'red'
        if self.is_square_attacked(board, kpos[0], kpos[1], opp):
            return True
        return self.kings_facing(board)

    def all_legal_moves(self, board, color):
        """color 方全部合法着法（过滤掉走后己方被将军/照面的着法）"""
        result = []
        for r in range(self.ROWS):
            for c in range(self.COLS):
                piece = board[r][c]
                if piece and piece[0] == color:
                    for (tr, tc) in self.piece_moves(board, r, c):
                        nb = self.copy_board(board)
                        nb[tr][tc] = nb[r][c]
                        nb[r][c] = None
                        if not self.in_check(nb, color):
                            result.append((r, c, tr, tc))
        return result

    def legal_moves_from(self, r, c):
        """指定棋子 (r,c) 的合法落点列表"""
        piece = self.board[r][c]
        if piece is None or piece[0] != self.turn:
            return []
        result = []
        for (tr, tc) in self.piece_moves(self.board, r, c):
            move = (r, c, tr, tc)
            if move in self.all_legal_moves(self.board, self.turn):
                result.append((tr, tc))
        return result

    def make_move(self, move):
        """执行着法并切换回合。

        返回 (状态, 被吃棋子)：
        - "ok": 正常走子
        - "check": 走子后将军对方
        - "over": 走子后对方无合法着法，本方获胜（将死/困毙）
        - "invalid": 非法着法或游戏已结束
        """
        if self.game_over:
            return 'invalid', None
        fr, fc, tr, tc = move
        if not self.in_board(fr, fc) or not self.in_board(tr, tc):
            return 'invalid', None
        if move not in self.all_legal_moves(self.board, self.turn):
            return 'invalid', None
        captured = self.board[tr][tc]
        self.board[tr][tc] = self.board[fr][fc]
        self.board[fr][fc] = None
        self.last_move = move
        self.turn = 'black' if self.turn == 'red' else 'red'

        opp_has_move = bool(self.all_legal_moves(self.board, self.turn))
        check = self.in_check(self.board, self.turn)
        self.check_flag = check
        if not opp_has_move:
            self.game_over = True
            self.winner = 'red' if self.turn == 'black' else 'black'
            self.result_reason = '将死' if check else '困毙'
            return 'over', captured
        return ('check' if check else 'ok'), captured

    def ai_move(self):
        """简单 AI：贪心选吃子价值最高的着法，同分随机；无着法返回 None"""
        moves = self.all_legal_moves(self.board, self.turn)
        if not moves:
            return None
        best_score = -1.0
        best_moves = []
        for move in moves:
            target = self.board[move[2]][move[3]]
            score = PIECE_VALUES[target[1]] if target else 0.0
            if score > best_score:
                best_score = score
                best_moves = [move]
            elif score == best_score:
                best_moves.append(move)
        return random.choice(best_moves)


# 棋盘绘制参数
CELL = 60
MARGIN = 30
BOARD_W = MARGIN * 2 + 8 * CELL   # 540
BOARD_H = MARGIN * 2 + 9 * CELL   # 600
PIECE_R = 24


class ChineseChessUI(PDFToolBase):
    """中国象棋游戏界面部分（红方固定在下方，黑方在上方）"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ChineseChessLogic()
        self.vs_ai = True
        self.player_color = 'red'
        self.selected = None
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("中国象棋")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执子颜色、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="玩家执:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.color_var = tk.StringVar(value="red")
        self.color_box = ttk.Combobox(
            control_frame, textvariable=self.color_var, width=4,
            values=["red", "black"], state="readonly", font=(font_family, 10)
        )
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(main_frame, textvariable=self.status_var,
                                      font=(font_family, 11, "bold"), foreground="#404040")
        self.status_label.pack(anchor=tk.W, pady=(0, 6))

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_W, height=BOARD_H,
            bg="#E8C88A", highlightthickness=1, highlightbackground="#6B4A1B"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 坐标转换 ----

    def to_px(self, r, c):
        return MARGIN + c * CELL, MARGIN + r * CELL

    def px_to_board(self, x, y):
        c = round((x - MARGIN) / CELL)
        r = round((y - MARGIN) / CELL)
        if not (0 <= r < ChineseChessLogic.ROWS and 0 <= c < ChineseChessLogic.COLS):
            return None
        px, py = self.to_px(r, c)
        if abs(x - px) <= CELL // 2 and abs(y - py) <= CELL // 2:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执子重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = self.color_var.get()
        self.selected = None
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """点击选子 / 落子"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.turn != self.player_color:
            return
        pos = self.px_to_board(event.x, event.y)
        if pos is None:
            return
        r, c = pos
        if self.selected:
            sr, sc = self.selected
            if (r, c) in self.game.legal_moves_from(sr, sc):
                status, _ = self.game.make_move((sr, sc, r, c))
                self.finish_move(status)
                return
        piece = self.game.board[r][c]
        if piece and piece[0] == self.game.turn:
            self.selected = (r, c)
        else:
            self.selected = None
        self.draw()

    def finish_move(self, status):
        """走子后的统一收尾：重绘、刷新状态、判终局或交棒 AI"""
        self.selected = None
        self.draw()
        self.update_status()
        if status == 'over':
            self.show_result()
        else:
            self.maybe_ai_turn()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动走棋"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.turn == self.player_color:
            return
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 走棋"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.turn == self.player_color:
            return
        move = self.game.ai_move()
        if move is None:
            return
        status, _ = self.game.make_move(move)
        self.finish_move(status)

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时走棋"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def side_name(self, color):
        return "红方" if color == 'red' else "黑方"

    def update_status(self):
        """刷新状态栏：回合 + 将军提示"""
        if self.game.game_over:
            turn_text = "对局结束"
        elif self.vs_ai:
            turn_text = "你的回合" if self.game.turn == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.side_name(self.game.turn)}回合"
        check_text = "  ⚠ 将军！" if self.game.check_flag and not self.game.game_over else ""
        self.status_var.set(f"{turn_text}{check_text}")
        self.status_label.config(foreground="#C00000" if check_text else "#404040")

    def show_result(self):
        """终局弹窗显示胜负与原因"""
        winner_text = f"{self.side_name(self.game.winner)}胜！"
        msg = f"{self.game.result_reason}，{winner_text}"
        if self.vs_ai:
            msg += " 你赢了！" if self.game.winner == self.player_color else " AI 获胜！"
        messagebox.showinfo("游戏结束", msg)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘"""
        cv = self.canvas
        cv.delete("all")
        self.draw_grid()
        self.draw_last_move()
        self.draw_pieces()
        if self.selected:
            self.draw_selection()
            self.draw_legal_hints()

    def draw_grid(self):
        """绘制棋盘网格、九宫斜线与楚河汉界"""
        cv = self.canvas
        font_family = self.current_font[0]
        x0, y0 = MARGIN, MARGIN
        x1, y1 = MARGIN + 8 * CELL, MARGIN + 9 * CELL
        # 横线（10 条）
        for r in range(10):
            y = MARGIN + r * CELL
            cv.create_line(x0, y, x1, y, fill="#4A3418")
        # 竖线（两侧贯通，中间断于河界）
        for c in range(9):
            x = MARGIN + c * CELL
            if c == 0 or c == 8:
                cv.create_line(x, y0, x, y1, fill="#4A3418")
            else:
                cv.create_line(x, y0, x, MARGIN + 4 * CELL, fill="#4A3418")
                cv.create_line(x, MARGIN + 5 * CELL, x, y1, fill="#4A3418")
        # 外边框加粗
        cv.create_rectangle(x0, y0, x1, y1, outline="#2A1A08", width=3)
        # 九宫斜线
        for (c_a, r_a, c_b, r_b) in ((3, 0, 5, 2), (5, 0, 3, 2), (3, 7, 5, 9), (5, 7, 3, 9)):
            ax, ay = self.to_px(r_a, c_a)
            bx, by = self.to_px(r_b, c_b)
            cv.create_line(ax, ay, bx, by, fill="#4A3418")
        # 楚河汉界
        river_y = MARGIN + 4 * CELL + CELL // 2
        cv.create_text(BOARD_W // 2 - 90, river_y, text="楚  河",
                       font=(font_family, 20, "bold"), fill="#5A4020")
        cv.create_text(BOARD_W // 2 + 90, river_y, text="汉  界",
                       font=(font_family, 20, "bold"), fill="#5A4020")

    def draw_pieces(self):
        """绘制所有棋子"""
        cv = self.canvas
        font_family = self.current_font[0]
        for r in range(10):
            for c in range(9):
                piece = self.game.board[r][c]
                if piece is None:
                    continue
                x, y = self.to_px(r, c)
                cv.create_oval(x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                               fill="#F3DCA8", outline="#6B4A1B", width=2)
                cv.create_oval(x - PIECE_R + 4, y - PIECE_R + 4,
                               x + PIECE_R - 4, y + PIECE_R - 4, outline="#8A6A2B", width=1)
                cv.create_text(x, y, text=PIECE_CHARS[piece],
                               font=(font_family, 22, "bold"),
                               fill="#C00000" if piece[0] == 'red' else "#101010")

    def draw_selection(self):
        """高亮当前选中的棋子"""
        sr, sc = self.selected
        x, y = self.to_px(sr, sc)
        self.canvas.create_oval(x - PIECE_R - 3, y - PIECE_R - 3,
                                x + PIECE_R + 3, y + PIECE_R + 3,
                                outline="#1565C0", width=3)

    def draw_legal_hints(self):
        """绘制选中棋子的全部合法落点"""
        sr, sc = self.selected
        for (tr, tc) in self.game.legal_moves_from(sr, sc):
            x, y = self.to_px(tr, tc)
            if self.game.board[tr][tc] is None:
                self.canvas.create_oval(x - 8, y - 8, x + 8, y + 8,
                                        fill="#2E9E4A", outline="")
            else:
                self.canvas.create_oval(x - PIECE_R - 2, y - PIECE_R - 2,
                                        x + PIECE_R + 2, y + PIECE_R + 2,
                                        outline="#2E9E4A", width=3)

    def draw_last_move(self):
        """标记上一步的起点与落点"""
        lm = self.game.last_move
        if not lm:
            return
        fr, fc, tr, tc = lm
        for (r, c) in ((fr, fc), (tr, tc)):
            x, y = self.to_px(r, c)
            d = PIECE_R + 2
            for sx, sy in ((-d, -d), (d, d)):
                self.canvas.create_line(x + sx, y + sy - (6 if sy < 0 else -6),
                                        x + sx, y + sy, fill="#C0392B", width=2)
                self.canvas.create_line(x + sx, y + sy,
                                        x + sx - (6 if sx < 0 else -6), y + sy,
                                        fill="#C0392B", width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = ChineseChessUI(root)
    if root.winfo_exists():
        root.mainloop()
