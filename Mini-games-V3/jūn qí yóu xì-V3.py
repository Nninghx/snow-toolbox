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


# ---- 常量定义 ----
# 经典军棋棋盘：12 行 × 5 列（每方 6 行）
ROWS, COLS = 12, 5
RED, BLUE = 1, 2

# 棋子类型标识
COMMANDER, GENERAL, COLONEL, BRIGADE, REGIMENT, BATTALION = 'CDSLRB'
COMPANY, PLATOON, ENGINEER, BOMB, MINE, FLAG = 'KPEGMF'

PIECE_NAMES = {
    COMMANDER: '司令', GENERAL: '军长', COLONEL: '师长',
    BRIGADE: '旅长', REGIMENT: '团长', BATTALION: '营长',
    COMPANY: '连长', PLATOON: '排长', ENGINEER: '工兵',
    BOMB: '炸弹', MINE: '地雷', FLAG: '军旗',
}
# 单字显示（模仿网页风格）
PIECE_CHARS = {
    COMMANDER: '司', GENERAL: '军', COLONEL: '师',
    BRIGADE: '旅', REGIMENT: '团', BATTALION: '营',
    COMPANY: '连', PLATOON: '排', ENGINEER: '工',
    BOMB: '炸', MINE: '雷', FLAG: '旗',
}
PIECE_RANK = {
    COMMANDER: 9, GENERAL: 8, COLONEL: 7, BRIGADE: 6,
    REGIMENT: 5, BATTALION: 4, COMPANY: 3, PLATOON: 2,
    ENGINEER: 1, BOMB: 10, MINE: 0, FLAG: 0,
}
PIECE_VALUES = {
    COMMANDER: 9, GENERAL: 8, COLONEL: 7, BRIGADE: 6,
    REGIMENT: 5, BATTALION: 4, COMPANY: 3, PLATOON: 2,
    ENGINEER: 2, BOMB: 5, MINE: 3, FLAG: 100,
}
DIRS4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]

# ---- 棋盘地形 ----
# 大本营：每方底线 Col1、Col3
HEADQUARTERS = {(0, 1): RED, (0, 3): RED, (11, 1): BLUE, (11, 3): BLUE}
# 行营：每方 5 个（品字分布）
CAMPS = {
    (2, 1): RED, (2, 3): RED,       # 底营
    (3, 2): RED,                     # 中营
    (4, 1): RED, (4, 3): RED,       # 前营
    (7, 1): BLUE, (7, 3): BLUE,
    (8, 2): BLUE,
    (9, 1): BLUE, (9, 3): BLUE,
}
# 行营对角连接线（X 形）
CAMP_CONNECTIONS = [
    ((2, 1), (3, 2)), ((2, 3), (3, 2)),
    ((3, 2), (4, 1)), ((3, 2), (4, 3)),
    ((7, 1), (8, 2)), ((7, 3), (8, 2)),
    ((8, 2), (9, 1)), ((8, 2), (9, 3)),
]
# 铁路线：纵向 Col0/2/4 + 横线 Row0/5/6/11
RAILROAD_COLS = {0, 2, 4}
RAILROAD_ROWS = {0, 5, 6, 11}


# ---- 初始布局 ----
def _build_initial():
    """构建初始棋子布局（每方 25 子）

    约束：军旗→大本营；地雷→后两行；炸弹→不在前线行。
    棋盘 12×5，每方 6 行 × 5 列 = 30 位，5 行营空位，25 子。
    """
    pieces = {}
    # ---- 红方（rows 0-5）----
    # row 0: 5 子（含大本营 2 子）
    pieces[(0, 0)] = (RED, MINE)
    pieces[(0, 1)] = (RED, FLAG)     # 军旗
    pieces[(0, 2)] = (RED, MINE)
    pieces[(0, 3)] = (RED, BOMB)
    pieces[(0, 4)] = (RED, COLONEL)
    # row 1: 5 子
    pieces[(1, 0)] = (RED, BOMB)
    pieces[(1, 1)] = (RED, COLONEL)
    pieces[(1, 2)] = (RED, COMMANDER)
    pieces[(1, 3)] = (RED, BRIGADE)
    pieces[(1, 4)] = (RED, BRIGADE)
    # row 2: 3 子（行营 (2,1)(2,3) 不放子）
    pieces[(2, 0)] = (RED, GENERAL)
    pieces[(2, 2)] = (RED, REGIMENT)
    pieces[(2, 4)] = (RED, GENERAL)
    # row 3: 4 子（行营 (3,2) 不放子）
    pieces[(3, 0)] = (RED, BATTALION)
    pieces[(3, 1)] = (RED, COMPANY)
    pieces[(3, 3)] = (RED, REGIMENT)
    pieces[(3, 4)] = (RED, BATTALION)
    # row 4: 3 子（行营 (4,1)(4,3) 不放子）
    pieces[(4, 0)] = (RED, ENGINEER)
    pieces[(4, 2)] = (RED, PLATOON)
    pieces[(4, 4)] = (RED, ENGINEER)
    # row 5: 5 子（铁路前线）
    pieces[(5, 0)] = (RED, PLATOON)
    pieces[(5, 1)] = (RED, COMPANY)
    pieces[(5, 2)] = (RED, ENGINEER)
    pieces[(5, 3)] = (RED, COMPANY)
    pieces[(5, 4)] = (RED, PLATOON)
    # 合计: 5+5+3+4+3+5 = 25 ✓

    # ---- 蓝方（rows 6-11，镜像红方）----
    pieces[(6, 0)] = (BLUE, PLATOON)
    pieces[(6, 1)] = (BLUE, COMPANY)
    pieces[(6, 2)] = (BLUE, ENGINEER)
    pieces[(6, 3)] = (BLUE, COMPANY)
    pieces[(6, 4)] = (BLUE, PLATOON)
    pieces[(7, 0)] = (BLUE, ENGINEER)
    pieces[(7, 2)] = (BLUE, PLATOON)
    pieces[(7, 4)] = (BLUE, ENGINEER)
    pieces[(8, 0)] = (BLUE, BATTALION)
    pieces[(8, 1)] = (BLUE, COMPANY)
    pieces[(8, 3)] = (BLUE, REGIMENT)
    pieces[(8, 4)] = (BLUE, BATTALION)
    pieces[(9, 0)] = (BLUE, GENERAL)
    pieces[(9, 2)] = (BLUE, REGIMENT)
    pieces[(9, 4)] = (BLUE, GENERAL)
    pieces[(10, 0)] = (BLUE, BOMB)
    pieces[(10, 1)] = (BLUE, COLONEL)
    pieces[(10, 2)] = (BLUE, COMMANDER)
    pieces[(10, 3)] = (BLUE, BRIGADE)
    pieces[(10, 4)] = (BLUE, BRIGADE)
    pieces[(11, 0)] = (BLUE, COLONEL)
    pieces[(11, 1)] = (BLUE, BOMB)
    pieces[(11, 2)] = (BLUE, MINE)
    pieces[(11, 3)] = (BLUE, FLAG)
    pieces[(11, 4)] = (BLUE, MINE)
    # 合计: 5+3+4+3+5+5 = 25 ✓
    return pieces


INITIAL_PIECES = _build_initial()


# ==================================================================
#  游戏逻辑
# ==================================================================

class JunqiLogic:
    """军棋游戏逻辑（经典 12×5 棋盘，无山地）"""

    def __init__(self):
        self._snapshots = deque(maxlen=400)
        self.reset()

    def reset(self):
        self.board = [[None] * COLS for _ in range(ROWS)]
        for (r, c), piece in INITIAL_PIECES.items():
            self.board[r][c] = piece
        self.current = RED
        self.game_over = False
        self.winner = None
        self.last_move = None
        self.move_count = 0
        self.captured = {RED: 0, BLUE: 0}
        self._snapshots.clear()
        self.dark_mode = False
        self.revealed = [[False] * COLS for _ in range(ROWS)]
        for r in range(ROWS):
            for c in range(COLS):
                if self.board[r][c] is not None:
                    self.revealed[r][c] = True

    def set_dark_mode(self, on):
        self.reset()
        self.dark_mode = on
        if on:
            self.revealed = [[False] * COLS for _ in range(ROWS)]

    # ---- 基础判定 ----

    def in_board(self, r, c):
        return 0 <= r < ROWS and 0 <= c < COLS

    def is_camp(self, r, c):
        return (r, c) in CAMPS

    def is_hq(self, r, c):
        return (r, c) in HEADQUARTERS

    def is_railroad(self, r, c):
        return c in RAILROAD_COLS or r in RAILROAD_ROWS

    def is_protected(self, r, c):
        return self.is_camp(r, c)

    # ---- 走法生成 ----

    def _normal_moves(self, r, c, piece):
        """公路线单步移动（无山地阻挡）"""
        side, ptype = piece
        moves = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            if not self.in_board(nr, nc):
                continue
            if self._can_enter(side, nr, nc):
                moves.append((nr, nc))
        return moves

    def _railroad_moves(self, r, c, piece):
        """铁路线多步移动"""
        side, ptype = piece
        if not self.is_railroad(r, c):
            return []
        if ptype == ENGINEER:
            return self._engineer_railroad(r, c, side)
        return self._straight_railroad(r, c, side)

    def _straight_railroad(self, r, c, side):
        """非工兵铁路直行"""
        moves = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc) and self.is_railroad(nr, nc):
                target = self.board[nr][nc]
                if target is None:
                    moves.append((nr, nc))
                elif target[0] != side and not self.is_protected(nr, nc):
                    moves.append((nr, nc))
                    break
                else:
                    break
                nr += dr
                nc += dc
        return moves

    def _engineer_railroad(self, r, c, side):
        """工兵铁路 BFS（可拐弯）"""
        visited = {(r, c)}
        queue = deque()
        results = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            if not self.in_board(nr, nc) or not self.is_railroad(nr, nc):
                continue
            target = self.board[nr][nc]
            if target is None:
                visited.add((nr, nc))
                results.append((nr, nc))
                queue.append((nr, nc))
            elif target[0] != side and not self.is_protected(nr, nc):
                results.append((nr, nc))
        while queue:
            cr, cc = queue.popleft()
            for dr, dc in DIRS4:
                nr, nc = cr + dr, cc + dc
                if not self.in_board(nr, nc) or (nr, nc) in visited:
                    continue
                if not self.is_railroad(nr, nc):
                    continue
                target = self.board[nr][nc]
                if target is None:
                    visited.add((nr, nc))
                    results.append((nr, nc))
                    queue.append((nr, nc))
                elif target[0] != side and not self.is_protected(nr, nc):
                    results.append((nr, nc))
        return results

    def _can_enter(self, side, nr, nc):
        if not self.in_board(nr, nc):
            return False
        target = self.board[nr][nc]
        if target is None:
            return True
        if target[0] == side:
            return False
        if self.is_protected(nr, nc):
            return False
        return True

    def legal_moves_from(self, r, c):
        piece = self.board[r][c]
        if piece is None:
            return []
        side, ptype = piece
        if ptype == FLAG:
            return []
        if self.is_hq(r, c):
            return []
        moves = self._normal_moves(r, c, piece)
        moves.extend(self._railroad_moves(r, c, piece))
        return list(dict.fromkeys(moves))

    def all_legal_moves(self, side):
        result = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board[r][c]
                if piece is not None and piece[0] == side:
                    for dest in self.legal_moves_from(r, c):
                        result.append(((r, c), dest))
        return result

    def count_pieces(self, side):
        return sum(1 for r in range(ROWS) for c in range(COLS)
                   if self.board[r][c] is not None and self.board[r][c][0] == side)

    # ---- 落子与战斗 ----

    def _snapshot(self):
        return (
            [row[:] for row in self.board],
            self.current, self.game_over, self.winner,
            self.last_move, self.move_count, dict(self.captured),
            [row[:] for row in self.revealed],
        )

    def _restore(self, snap):
        (board, self.current, self.game_over, self.winner,
         self.last_move, self.move_count, self.captured, rev) = snap
        self.board = board
        self.revealed = rev

    def make_move(self, fr, fc, tr, tc):
        if self.game_over:
            return ('invalid', None)
        piece = self.board[fr][fc]
        if piece is None or piece[0] != self.current:
            return ('invalid', None)
        dests = self.legal_moves_from(fr, fc)
        if (tr, tc) not in dests:
            return ('invalid', None)
        self._snapshots.append(self._snapshot())
        side, ptype = piece
        target = self.board[tr][tc]
        if self.dark_mode:
            self.revealed[fr][fc] = True
        if target is not None:
            result = self._resolve_combat(fr, fc, tr, tc)
        else:
            self.board[tr][tc] = piece
            self.board[fr][fc] = None
            if self.dark_mode:
                self.revealed[tr][tc] = True
                self.revealed[fr][fc] = False
            result = 'ok'
        self.last_move = ((fr, fc), (tr, tc))
        self.move_count += 1
        if result == 'over':
            self.game_over = True
            self.winner = side
            return ('over', side)
        opp = BLUE if side == RED else RED
        if not self.all_legal_moves(opp):
            self.game_over = True
            self.winner = side
            return ('over', side)
        self.current = opp
        return ('ok', side)

    def _resolve_combat(self, fr, fc, tr, tc):
        attacker = self.board[fr][fc]
        defender = self.board[tr][tc]
        a_side, a_type = attacker
        d_side, d_type = defender
        if self.dark_mode:
            self.revealed[tr][tc] = True
        a_rank = PIECE_RANK[a_type]
        d_rank = PIECE_RANK[d_type]
        self.board[fr][fc] = None
        if self.dark_mode:
            self.revealed[fr][fc] = False
        if d_type == FLAG:
            self.board[tr][tc] = attacker
            if self.dark_mode:
                self.revealed[tr][tc] = True
            self.captured[a_side] += 1
            return 'over'
        if a_type == BOMB:
            self.board[tr][tc] = None
            if self.dark_mode:
                self.revealed[tr][tc] = False
            self.captured[a_side] += 1
            self.captured[d_side] += 1
            return 'ok'
        if d_type == MINE:
            if a_type == ENGINEER:
                self.board[tr][tc] = attacker
                if self.dark_mode:
                    self.revealed[tr][tc] = True
                self.captured[a_side] += 1
            else:
                if a_type == COMMANDER:
                    self.board[tr][tc] = None
                    if self.dark_mode:
                        self.revealed[tr][tc] = False
                    self.captured[a_side] += 1
                    self.captured[d_side] += 1
                else:
                    self.board[tr][tc] = defender
                    self.captured[a_side] += 1
            return 'ok'
        if a_rank > d_rank:
            self.board[tr][tc] = attacker
            if self.dark_mode:
                self.revealed[tr][tc] = True
            self.captured[a_side] += 1
        elif a_rank == d_rank:
            self.board[tr][tc] = None
            if self.dark_mode:
                self.revealed[tr][tc] = False
            self.captured[a_side] += 1
            self.captured[d_side] += 1
        else:
            self.captured[a_side] += 1
        return 'ok'

    # ---- 悔棋 ----

    def undo(self):
        if not self._snapshots:
            return
        self._restore(self._snapshots.pop())
        self.move_count = max(0, self.move_count - 1)

    def undo_two(self):
        for _ in range(2):
            if self._snapshots:
                self._restore(self._snapshots.pop())
                self.move_count = max(0, self.move_count - 1)


# ==================================================================
#  AI
# ==================================================================

class JunqiAI:
    """军棋 AI 对手"""

    def __init__(self, game, side):
        self.game = game
        self.side = side

    def select_move(self):
        moves = self.game.all_legal_moves(self.side)
        if not moves:
            return None
        if self.game.dark_mode:
            return self._dark_move(moves)
        return self._normal_move(moves)

    def _normal_move(self, moves):
        best_score = -float('inf')
        best_moves = []
        for move in moves:
            score = self._eval_move(move)
            if score > best_score:
                best_score = score
                best_moves = [move]
            elif score == best_score:
                best_moves.append(move)
        return random.choice(best_moves) if best_moves else None

    def _eval_move(self, move):
        (fr, fc), (tr, tc) = move
        piece = self.game.board[fr][fc]
        target = self.game.board[tr][tc]
        _, ptype = piece
        a_rank = PIECE_RANK[ptype]
        score = random.uniform(-0.5, 0.5)
        if target is None:
            opp_back = 11 if self.side == RED else 0
            score += abs(fr - opp_back) - abs(tr - opp_back)
            if self.game.is_camp(tr, tc):
                score += 2
            return score
        d_side, d_type = target
        d_rank = PIECE_RANK[d_type]
        if d_type == FLAG:
            return 10000
        if ptype == BOMB:
            return PIECE_VALUES.get(d_type, 0) - 3
        if ptype == ENGINEER and d_type == MINE:
            return 15
        if d_type == MINE:
            if ptype == COMMANDER:
                return -8
            return -PIECE_VALUES.get(ptype, 0)
        if a_rank > d_rank:
            score += PIECE_VALUES.get(d_type, 0) + 2
        elif a_rank == d_rank:
            score -= PIECE_VALUES.get(ptype, 0) * 0.3
        else:
            score -= PIECE_VALUES.get(ptype, 0) * 2
        return score

    def _dark_move(self, moves):
        safe, attacks = [], []
        for move in moves:
            (fr, fc), (tr, tc) = move
            target = self.game.board[tr][tc]
            if target is not None and not self.game.revealed[tr][tc]:
                piece = self.game.board[fr][fc]
                if piece[1] == ENGINEER:
                    safe.append(move)
                else:
                    attacks.append(move)
            else:
                safe.append(move)
        pool = safe if safe else attacks or moves
        best_score = -float('inf')
        best_moves = []
        for move in pool:
            score = self._eval_move(move)
            if score > best_score:
                best_score = score
                best_moves = [move]
            elif score == best_score:
                best_moves.append(move)
        return random.choice(best_moves) if best_moves else None


# ==================================================================
#  UI 常量（模仿 junqi.xunzhiyi.com 风格）
# ==================================================================

CELL_W = 90   # 单元格宽度
CELL_H = 52   # 单元格高度（扁平化）
MARGIN = 32
GAP = 20      # 前线间隔
BOARD_W = MARGIN + COLS * CELL_W + MARGIN
BOARD_H = MARGIN + 6 * CELL_H + GAP + 6 * CELL_H + MARGIN + 28

# 棋子尺寸（长方形）
PIECE_W = 78
PIECE_H = 44
PIECE_CORNER = 8  # 圆角半径（已停用，保留兼容）

# 配色方案（模仿网页）
CLR_BOARD = "#DEB887"          # 暖米色棋盘背景
CLR_RAILROAD = "#6b5b4f"       # 深棕铁路线
CLR_GRID = "#8b7355"           # 棕褐公路线
CLR_CAMP_FILL = "#D4B896"      # 行营填充
CLR_CAMP_EDGE = "#8b7355"      # 行营描边
CLR_HQ_FILL = "#DEB887"        # 大本营填充
CLR_HQ_EDGE = "#8b7355"        # 大本营描边
CLR_FRONTLINE = "#a08060"      # 前线文字

RED_FILL, RED_EDGE = "#c0392b", "#922B21"
BLUE_FILL, BLUE_EDGE = "#2c3e50", "#1a252f"
CLR_UNFLIPPED = "#5c4033"      # 未翻开棋子
CLR_UNFLIPPED_EDGE = "#4a3328"
CLR_UNFLIPPED_TEXT = "#E6B422" # 未翻开文字（金黄）
CLR_SELECTED = "#4a90e2"       # 选中边框（亮蓝）
CLR_HINT_MOVE = "#8FBC8F"      # 可走提示（绿）
CLR_HINT_ATTACK = "#C0392B"    # 可吃提示（红）
CLR_LAST_MOVE = "#E67E22"      # 最后走子标记


# ==================================================================
#  游戏界面
# ==================================================================

class JunqiUI(PDFToolBase):
    """军棋游戏界面（模仿 junqi.xunzhiyi.com 风格）"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = JunqiLogic()
        self.vs_ai = True
        self.player_color = RED
        self.ai_pending_id = None
        self.selected = None
        self.hint_moves = []
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        self.root.title("军棋游戏")
        self.root.resizable(False, False)
        ff = self.current_font[0]
        main_frame = ttk.Frame(self.root, padding="8")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 控制栏
        row1 = ttk.Frame(main_frame)
        row1.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(row1, text="模式:", font=(ff, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(row1, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(row1, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))
        ttk.Label(row1, text="玩家执:", font=(ff, 10)).pack(side=tk.LEFT)
        self.color_var = tk.StringVar(value="red")
        self.color_box = ttk.Combobox(row1, textvariable=self.color_var, width=5,
                                      values=["red", "blue"], state="readonly", font=(ff, 10))
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())
        self.dark_var = tk.BooleanVar(value=True)  # 默认暗棋
        ttk.Checkbutton(row1, text="暗棋模式", variable=self.dark_var,
                        command=self.new_game, style='Custom.TCheckbutton').pack(side=tk.LEFT, padx=(0, 12))
        ttk.Button(row1, text="悔棋", command=self.on_undo, style='Custom.TButton').pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row1, text="重新开始", command=self.new_game, style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏
        sf = ttk.Frame(main_frame)
        sf.pack(fill=tk.X, pady=(0, 4))
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(sf, textvariable=self.status_var, font=(ff, 10), foreground="#404040")
        self.status_label.pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(main_frame, width=BOARD_W, height=BOARD_H,
                                bg=CLR_BOARD, highlightthickness=1, highlightbackground="#8B7355")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(ff, 10))
        style.configure('Custom.TRadiobutton', font=(ff, 10))
        style.configure('Custom.TCheckbutton', font=(ff, 10))

    def cell_center(self, r, c):
        x = MARGIN + c * CELL_W + CELL_W // 2
        if r <= 5:
            y = MARGIN + r * CELL_H + CELL_H // 2
        else:
            y = MARGIN + 6 * CELL_H + GAP + (r - 6) * CELL_H + CELL_H // 2
        return x, y

    def cell_top_left(self, r, c):
        """返回格子左上角坐标"""
        x = MARGIN + c * CELL_W
        if r <= 5:
            y = MARGIN + r * CELL_H
        else:
            y = MARGIN + 6 * CELL_H + GAP + (r - 6) * CELL_H
        return x, y

    def px_to_cell(self, x, y):
        c = (x - MARGIN) // CELL_W
        if c < 0 or c >= COLS:
            return None
        y0 = y - MARGIN
        if y0 < 0:
            return None
        if y0 < 6 * CELL_H:
            r = y0 // CELL_H
        elif y0 < 6 * CELL_H + GAP:
            return None
        elif y0 < 6 * CELL_H + GAP + 6 * CELL_H:
            r = 6 + (y0 - 6 * CELL_H - GAP) // CELL_H
        else:
            return None
        if 0 <= r < ROWS and 0 <= c < COLS:
            return (r, c)
        return None

    def new_game(self):
        self.cancel_ai_pending()
        self.vs_ai = self.mode_var.get() == "ai"
        self.game.set_dark_mode(self.dark_var.get())
        self.player_color = RED if self.color_var.get() == "red" else BLUE
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.selected = None
        self.hint_moves = []
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return
        cell = self.px_to_cell(event.x, event.y)
        if cell is None:
            return
        r, c = cell
        if self.selected and (r, c) in self.hint_moves:
            fr, fc = self.selected
            self.selected = None
            self.hint_moves = []
            self.do_move(fr, fc, r, c)
            return
        piece = self.game.board[r][c]
        if piece is not None and piece[0] == self.game.current:
            self.selected = (r, c)
            self.hint_moves = self.game.legal_moves_from(r, c)
            self.draw()
            return
        self.selected = None
        self.hint_moves = []
        self.draw()

    def do_move(self, fr, fc, tr, tc):
        status, _ = self.game.make_move(fr, fc, tr, tc)
        if status == "invalid":
            return
        self.draw()
        self.update_status()
        if status == "over":
            self.show_result()
        else:
            self.maybe_ai_turn()

    def on_undo(self):
        if self.game.move_count == 0:
            return
        self.cancel_ai_pending()
        if self.vs_ai:
            self.game.undo_two()
        else:
            self.game.undo()
        self.selected = None
        self.hint_moves = []
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def maybe_ai_turn(self):
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai:
            return
        if self.game.current == self.player_color:
            return
        ai = JunqiAI(self.game, self.game.current)
        move = ai.select_move()
        if move is None:
            return
        (fr, fc), (tr, tc) = move
        status, _ = self.game.make_move(fr, fc, tr, tc)
        self.draw()
        self.update_status()
        if status == "over":
            self.show_result()

    def cancel_ai_pending(self):
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def color_name(self, side):
        return "红方" if side == RED else "蓝方"

    def update_status(self):
        g = self.game
        if g.game_over:
            t = "已结束"
        elif self.vs_ai:
            t = "你的回合" if g.current == self.player_color else "AI 思考中…"
        else:
            t = f"{self.color_name(g.current)}回合"
        m = "暗棋" if g.dark_mode else "明棋"
        self.status_var.set(f"{t}    第 {g.move_count} 手    "
                            f"红吃 {g.captured[RED]} / 蓝吃 {g.captured[BLUE]}    [{m}]")

    def show_result(self):
        g = self.game
        r = f"{self.color_name(g.winner)}胜！"
        if self.vs_ai:
            r += " 你赢了！" if g.winner == self.player_color else " AI 获胜！"
        messagebox.showinfo("游戏结束", f"{r}\n共 {g.move_count} 手")

    # ---- 绘制 ----

    def draw(self):
        self.canvas.delete("all")
        self.draw_railroad()
        self.draw_grid()
        self.draw_camp_connections()
        self.draw_terrain()
        self.draw_frontline()
        self.draw_pieces()
        self.draw_selection()
        self.draw_last_move()

    def _round_rect(self, x0, y0, x1, y1, r, **kw):
        """绘制圆角矩形（八边形近似 + smooth）"""
        pts = [
            x0 + r, y0,     x1 - r, y0,
            x1,     y0 + r, x1,     y1 - r,
            x1 - r, y1,     x0 + r, y1,
            x0,     y1 - r, x0,     y0 + r,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def draw_railroad(self):
        """绘制铁路线（粗线）"""
        lw = 5
        # 横向铁路
        for r in RAILROAD_ROWS:
            x0 = MARGIN
            x1 = MARGIN + COLS * CELL_W
            if r <= 5:
                y = MARGIN + r * CELL_H + CELL_H // 2
            else:
                y = MARGIN + 6 * CELL_H + GAP + (r - 6) * CELL_H + CELL_H // 2
            self.canvas.create_line(x0, y, x1, y, fill=CLR_RAILROAD, width=lw, capstyle=tk.ROUND)
        # 纵向铁路通道
        for c in RAILROAD_COLS:
            x = MARGIN + c * CELL_W + CELL_W // 2
            # 上半区
            self.canvas.create_line(x, MARGIN, x, MARGIN + 6 * CELL_H,
                                    fill=CLR_RAILROAD, width=lw, capstyle=tk.ROUND)
            # 下半区
            self.canvas.create_line(x, MARGIN + 6 * CELL_H + GAP,
                                    x, MARGIN + 6 * CELL_H + GAP + 6 * CELL_H,
                                    fill=CLR_RAILROAD, width=lw, capstyle=tk.ROUND)
            # 中线列（Col2）跨越前线
            if c == 2:
                self.canvas.create_line(x, MARGIN + 6 * CELL_H,
                                        x, MARGIN + 6 * CELL_H + GAP,
                                        fill=CLR_RAILROAD, width=lw, capstyle=tk.ROUND)

    def draw_grid(self):
        """绘制公路线（细线）"""
        lw = 1.5
        # 横线
        for r in range(ROWS + 1):
            if r == 6:
                continue
            if r <= 5:
                y = MARGIN + r * CELL_H
            else:
                y = MARGIN + 6 * CELL_H + GAP + (r - 6) * CELL_H
            self.canvas.create_line(MARGIN, y, MARGIN + COLS * CELL_W, y, fill=CLR_GRID, width=lw)
        # 前线边界
        my_top = MARGIN + 6 * CELL_H
        my_bot = my_top + GAP
        self.canvas.create_line(MARGIN, my_top, MARGIN + COLS * CELL_W, my_top, fill=CLR_GRID, width=2)
        self.canvas.create_line(MARGIN, my_bot, MARGIN + COLS * CELL_W, my_bot, fill=CLR_GRID, width=2)
        # 竖线
        for c in range(COLS + 1):
            x = MARGIN + c * CELL_W
            self.canvas.create_line(x, MARGIN, x, MARGIN + 6 * CELL_H, fill=CLR_GRID, width=lw)
            self.canvas.create_line(x, MARGIN + 6 * CELL_H + GAP,
                                    x, MARGIN + 6 * CELL_H + GAP + 6 * CELL_H, fill=CLR_GRID, width=lw)

    def draw_camp_connections(self):
        """绘制行营对角连接线（X 形）"""
        lw = 1.5
        for (r1, c1), (r2, c2) in CAMP_CONNECTIONS:
            x1, y1 = self.cell_center(r1, c1)
            x2, y2 = self.cell_center(r2, c2)
            self.canvas.create_line(x1, y1, x2, y2, fill=CLR_GRID, width=lw)

    def draw_terrain(self):
        """绘制行营和大本营标记"""
        # 行营：圆形标记
        camp_r = 14
        for (r, c) in CAMPS:
            x, y = self.cell_center(r, c)
            self.canvas.create_oval(x - camp_r, y - camp_r, x + camp_r, y + camp_r,
                                    fill=CLR_CAMP_FILL, outline=CLR_CAMP_EDGE, width=1.5)
        # 大本营：小矩形标记
        hq_w, hq_h = 28, 18
        for (r, c) in HEADQUARTERS:
            x, y = self.cell_center(r, c)
            self.canvas.create_rectangle(x - hq_w // 2, y - hq_h // 2,
                                         x + hq_w // 2, y + hq_h // 2,
                                         fill=CLR_HQ_FILL, outline=CLR_HQ_EDGE, width=1.5)
        # 空行营/大本营文字标记
        for (r, c) in CAMPS:
            if self.game.board[r][c] is None:
                x, y = self.cell_center(r, c)
                self.canvas.create_text(x, y, text="营", fill="#B8860B",
                                        font=(self.current_font[0], 9))
        for (r, c) in HEADQUARTERS:
            if self.game.board[r][c] is None:
                x, y = self.cell_center(r, c)
                self.canvas.create_text(x, y, text="本", fill="#8B6914",
                                        font=(self.current_font[0], 9, "bold"))

    def draw_frontline(self):
        """绘制前线文字"""
        cx = MARGIN + COLS * CELL_W // 2
        cy = MARGIN + 6 * CELL_H + GAP // 2
        self.canvas.create_text(cx, cy, text="前  线", fill=CLR_FRONTLINE,
                                font=(self.current_font[0], 13, "bold"))

    def draw_pieces(self):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.game.board[r][c]
                if piece is None:
                    continue
                side, ptype = piece
                x, y = self.cell_center(r, c)
                if self._should_show(r, c, side, ptype):
                    self._draw_face(x, y, side, ptype)
                else:
                    self._draw_back(x, y)

    def _should_show(self, r, c, side, ptype):
        if not self.game.dark_mode:
            return True
        if self.game.revealed[r][c]:
            return True
        if self.vs_ai:
            return side == self.player_color
        return side == self.game.current

    def _draw_face(self, x, y, side, ptype):
        """绘制已翻开棋子（长方形 + 单字楷体）"""
        fill, edge = (RED_FILL, RED_EDGE) if side == RED else (BLUE_FILL, BLUE_EDGE)
        x0, y0 = x - PIECE_W // 2, y - PIECE_H // 2
        x1, y1 = x + PIECE_W // 2, y + PIECE_H // 2
        # 阴影
        self.canvas.create_rectangle(x0 + 2, y0 + 2, x1 + 2, y1 + 2,
                                     fill="gray30", outline="", stipple="gray25")
        # 棋子本体
        self.canvas.create_rectangle(x0, y0, x1, y1, fill=fill, outline=edge, width=2)
        # 文字
        char = PIECE_CHARS.get(ptype, '?')
        self.canvas.create_text(x, y + 1, text=char, fill="#FFFFFF",
                                font=("KaiTi", 16, "bold"))

    def _draw_back(self, x, y):
        """绘制未翻开棋子（深棕色 + 金色问号）"""
        x0, y0 = x - PIECE_W // 2, y - PIECE_H // 2
        x1, y1 = x + PIECE_W // 2, y + PIECE_H // 2
        # 阴影
        self.canvas.create_rectangle(x0 + 2, y0 + 2, x1 + 2, y1 + 2,
                                     fill="gray30", outline="", stipple="gray25")
        # 棋子本体
        self.canvas.create_rectangle(x0, y0, x1, y1,
                                     fill=CLR_UNFLIPPED, outline=CLR_UNFLIPPED_EDGE, width=2)
        # 问号
        self.canvas.create_text(x, y + 1, text="?", fill=CLR_UNFLIPPED_TEXT,
                                font=("KaiTi", 18, "bold"))

    def draw_selection(self):
        """绘制选中高亮和走法提示"""
        if self.selected:
            r, c = self.selected
            x, y = self.cell_center(r, c)
            x0, y0 = x - PIECE_W // 2 - 3, y - PIECE_H // 2 - 3
            x1, y1 = x + PIECE_W // 2 + 3, y + PIECE_H // 2 + 3
            self.canvas.create_rectangle(x0, y0, x1, y1,
                                         outline=CLR_SELECTED, width=3)
        # 走法提示点
        for (r, c) in self.hint_moves:
            x, y = self.cell_center(r, c)
            if self.game.board[r][c] is not None:
                # 可吃：红色圆点
                self.canvas.create_oval(x - 7, y - 7, x + 7, y + 7,
                                        fill=CLR_HINT_ATTACK, outline="", stipple="gray50")
            else:
                # 可走：绿色圆点
                self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6,
                                        fill=CLR_HINT_MOVE, outline="")

    def draw_last_move(self):
        if not self.game.last_move:
            return
        for (r, c) in self.game.last_move:
            x0, y0 = self.cell_top_left(r, c)
            self.canvas.create_rectangle(x0 + 2, y0 + 2, x0 + CELL_W - 2, y0 + CELL_H - 2,
                                         outline=CLR_LAST_MOVE, width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = JunqiUI(root)
    if root.winfo_exists():
        root.mainloop()
