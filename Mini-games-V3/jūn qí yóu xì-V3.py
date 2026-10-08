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
# 经典军棋棋盘：7 列 × 6 行/方，共 12 行
# Col0/Col3/Col6 为纵向铁路通道，贯穿双方
# 山界只在 Col1-Col2、Col4-Col5 之间（Col0/3/6 为山口可自由跨越）
ROWS, COLS = 12, 7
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
# 大本营：每方底线 Col1、Col5
HEADQUARTERS = {(0, 1): RED, (0, 5): RED, (11, 1): BLUE, (11, 5): BLUE}
# 行营：每方 5 个（品字分布）
CAMPS = {
    (1, 2): RED, (1, 4): RED,       # 底营
    (3, 3): RED,                     # 中营
    (4, 2): RED, (4, 4): RED,       # 前营
    (10, 2): BLUE, (10, 4): BLUE,
    (8, 3): BLUE,
    (7, 2): BLUE, (7, 4): BLUE,
}
# 铁路线：纵向通道 Col0/3/6 + 横线 Row0/5/6/11
RAILROAD_COLS = {0, 3, 6}
RAILROAD_ROWS = {0, 5, 6, 11}
# 山口列：山界不阻断的列（可自由跨越）
MOUNTAIN_PASSES = {0, 3, 6}
# 山界行对：row 5 ↔ row 6
BOUNDARY_ROWS = {(5, 6), (6, 5)}


# ---- 初始布局 ----
def _build_initial():
    """构建初始棋子布局（每方 25 子）

    约束：军旗→大本营；地雷→后两行；炸弹→不在前线行。
    """
    pieces = {}
    # ---- 红方（rows 0-5）----
    # row 0: 7 子（含大本营）
    pieces[(0, 0)] = (RED, MINE)
    pieces[(0, 1)] = (RED, FLAG)     # 军旗
    pieces[(0, 2)] = (RED, COLONEL)
    pieces[(0, 3)] = (RED, MINE)
    pieces[(0, 4)] = (RED, COLONEL)
    pieces[(0, 5)] = (RED, MINE)
    pieces[(0, 6)] = (RED, BOMB)
    # row 1: 5 子（行营 (1,2)(1,4) 不放子）
    pieces[(1, 0)] = (RED, REGIMENT)
    pieces[(1, 1)] = (RED, BOMB)
    pieces[(1, 3)] = (RED, REGIMENT)
    pieces[(1, 5)] = (RED, BOMB)
    pieces[(1, 6)] = (RED, GENERAL)
    # row 2: 7 子
    pieces[(2, 0)] = (RED, BRIGADE)
    pieces[(2, 1)] = (RED, BATTALION)
    pieces[(2, 2)] = (RED, COMPANY)
    pieces[(2, 3)] = (RED, COMPANY)
    pieces[(2, 4)] = (RED, BATTALION)
    pieces[(2, 5)] = (RED, COMPANY)
    pieces[(2, 6)] = (RED, BRIGADE)
    # row 3: 6 子（行营 (3,3) 不放子）
    pieces[(3, 0)] = (RED, GENERAL)
    pieces[(3, 1)] = (RED, PLATOON)
    pieces[(3, 2)] = (RED, PLATOON)
    pieces[(3, 4)] = (RED, PLATOON)
    pieces[(3, 5)] = (RED, ENGINEER)
    pieces[(3, 6)] = (RED, ENGINEER)
    # row 4: 5 子（行营 (4,2)(4,4) 不放子）
    pieces[(4, 0)] = (RED, ENGINEER)
    pieces[(4, 1)] = (RED, PLATOON)
    pieces[(4, 3)] = (RED, PLATOON)
    pieces[(4, 5)] = (RED, ENGINEER)
    pieces[(4, 6)] = (RED, BATTALION)
    # row 5: 5 子（铁路前线）
    pieces[(5, 0)] = (RED, COMPANY)
    pieces[(5, 2)] = (RED, PLATOON)
    pieces[(5, 3)] = (RED, PLATOON)
    pieces[(5, 4)] = (RED, PLATOON)
    pieces[(5, 6)] = (RED, COMPANY)
    # 红方: 7+5+7+6+5+5 = 35? 让我重数
    # row0=7, row1=5, row2=7, row3=6, row4=5, row5=5 → 35 太多了！
    # 需要重新分配，每方只有 25 子
    pieces.clear()

    # 重新分配红方 25 子：
    # row 0: 5 子（含大本营 2 子）
    pieces[(0, 0)] = (RED, MINE)
    pieces[(0, 1)] = (RED, FLAG)
    pieces[(0, 3)] = (RED, MINE)
    pieces[(0, 5)] = (RED, MINE)
    pieces[(0, 6)] = (RED, COLONEL)
    # row 1: 4 子（行营 (1,2)(1,4) 不放子）
    pieces[(1, 0)] = (RED, BOMB)
    pieces[(1, 1)] = (RED, COLONEL)
    pieces[(1, 3)] = (RED, REGIMENT)
    pieces[(1, 6)] = (RED, REGIMENT)
    # row 2: 5 子
    pieces[(2, 0)] = (RED, GENERAL)
    pieces[(2, 1)] = (RED, BATTALION)
    pieces[(2, 3)] = (RED, COMPANY)
    pieces[(2, 5)] = (RED, BATTALION)
    pieces[(2, 6)] = (RED, GENERAL)
    # row 3: 4 子（行营 (3,3) 不放子）
    pieces[(3, 0)] = (RED, BRIGADE)
    pieces[(3, 1)] = (RED, COMPANY)
    pieces[(3, 5)] = (RED, COMPANY)
    pieces[(3, 6)] = (RED, BRIGADE)
    # row 4: 4 子（行营 (4,2)(4,4) 不放子）
    pieces[(4, 0)] = (RED, ENGINEER)
    pieces[(4, 1)] = (RED, PLATOON)
    pieces[(4, 3)] = (RED, PLATOON)
    pieces[(4, 6)] = (RED, ENGINEER)
    # row 5: 3 子（铁路前线）
    pieces[(5, 0)] = (RED, PLATOON)
    pieces[(5, 3)] = (RED, ENGINEER)
    pieces[(5, 6)] = (RED, PLATOON)
    # 合计: 5+4+5+4+4+3 = 25 ✓

    # ---- 蓝方（rows 6-11，镜像红方）----
    # row 6: 3 子
    pieces[(6, 0)] = (BLUE, PLATOON)
    pieces[(6, 3)] = (BLUE, ENGINEER)
    pieces[(6, 6)] = (BLUE, PLATOON)
    # row 7: 4 子（行营 (7,2)(7,4) 不放子）
    pieces[(7, 0)] = (BLUE, ENGINEER)
    pieces[(7, 1)] = (BLUE, PLATOON)
    pieces[(7, 3)] = (BLUE, PLATOON)
    pieces[(7, 6)] = (BLUE, ENGINEER)
    # row 8: 4 子（行营 (8,3) 不放子）
    pieces[(8, 0)] = (BLUE, BRIGADE)
    pieces[(8, 1)] = (BLUE, COMPANY)
    pieces[(8, 5)] = (BLUE, COMPANY)
    pieces[(8, 6)] = (BLUE, BRIGADE)
    # row 9: 5 子
    pieces[(9, 0)] = (BLUE, GENERAL)
    pieces[(9, 1)] = (BLUE, BATTALION)
    pieces[(9, 3)] = (BLUE, COMPANY)
    pieces[(9, 5)] = (BLUE, BATTALION)
    pieces[(9, 6)] = (BLUE, GENERAL)
    # row 10: 4 子（行营 (10,2)(10,4) 不放子）
    pieces[(10, 0)] = (BLUE, BOMB)
    pieces[(10, 1)] = (BLUE, COLONEL)
    pieces[(10, 3)] = (BLUE, REGIMENT)
    pieces[(10, 6)] = (BLUE, REGIMENT)
    # row 11: 5 子（含大本营）
    pieces[(11, 0)] = (BLUE, COLONEL)
    pieces[(11, 1)] = (BLUE, MINE)
    pieces[(11, 3)] = (BLUE, MINE)
    pieces[(11, 5)] = (BLUE, FLAG)
    pieces[(11, 6)] = (BLUE, MINE)
    # 合计: 3+4+4+5+4+5 = 25 ✓
    return pieces


INITIAL_PIECES = _build_initial()


# ==================================================================
#  游戏逻辑
# ==================================================================

class JunqiLogic:
    """军棋游戏逻辑（经典棋盘）

    棋盘 7 列 × 6 行/方，共 12 行。
    Col0/Col3/Col6 为纵向铁路通道，贯穿双方全域。
    山界在 Col1-Col2、Col4-Col5 之间（Col0/3/6 为山口）。
    铁路线 U 形 + 纵向通道，工兵可拐弯。
    """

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
        """是否为铁路线（纵向通道 + 横线）"""
        return c in RAILROAD_COLS or r in RAILROAD_ROWS

    def is_protected(self, r, c):
        return self.is_camp(r, c)

    def _crosses_boundary(self, r1, r2):
        """是否跨越山界（row 5 ↔ row 6）"""
        return (r1, r2) in BOUNDARY_ROWS

    def _blocked_by_mountain(self, fr, fc, tr, tc):
        """山界阻挡判定：Col0/3/6 为山口不阻挡，其余列阻挡"""
        if not self._crosses_boundary(fr, tr):
            return False
        return fc not in MOUNTAIN_PASSES

    # ---- 走法生成 ----

    def _normal_moves(self, r, c, piece):
        """公路线单步移动"""
        side, ptype = piece
        moves = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            if not self.in_board(nr, nc):
                continue
            if self._blocked_by_mountain(r, c, nr, nc):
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
                if self._blocked_by_mountain(r, c, nr, nc):
                    break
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
        """工兵铁路 BFS（可拐弯，可穿山口）"""
        visited = {(r, c)}
        queue = deque()
        results = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            if not self.in_board(nr, nc) or not self.is_railroad(nr, nc):
                continue
            if self._blocked_by_mountain(r, c, nr, nc):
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
                if self._blocked_by_mountain(cr, cc, nr, nc):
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
#  UI 常量
# ==================================================================

CELL = 56
MARGIN = 32
BOARD_W = MARGIN + COLS * CELL + MARGIN
BOARD_H = MARGIN + ROWS * CELL + MARGIN + 24
PIECE_R = 22

CLR_BOARD = "#DEB887"
CLR_MOUNTAIN = "#6B8E6B"
CLR_CAMP = "#F5DEB3"
CLR_HQ = "#E8C87A"
CLR_GRID = "#5D4037"
CLR_RAILROAD = "#A0522D"

RED_FILL, RED_EDGE = "#C0392B", "#922B21"
BLUE_FILL, BLUE_EDGE = "#2471A3", "#154360"


# ==================================================================
#  游戏界面
# ==================================================================

class JunqiUI(PDFToolBase):
    """军棋游戏界面"""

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
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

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
        self.dark_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row1, text="暗棋模式", variable=self.dark_var,
                        command=self.new_game, style='Custom.TCheckbutton').pack(side=tk.LEFT, padx=(0, 12))
        ttk.Button(row1, text="悔棋", command=self.on_undo, style='Custom.TButton').pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row1, text="重新开始", command=self.new_game, style='Custom.TButton').pack(side=tk.LEFT)

        sf = ttk.Frame(main_frame)
        sf.pack(fill=tk.X, pady=(0, 4))
        self.status_var = tk.StringVar(value="")
        ttk.Label(sf, textvariable=self.status_var, font=(ff, 10), foreground="#404040").pack(side=tk.LEFT)

        self.canvas = tk.Canvas(main_frame, width=BOARD_W, height=BOARD_H,
                                bg=CLR_BOARD, highlightthickness=1, highlightbackground="#8B7355")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)
        style = ttk.Style()
        style.configure('Custom.TButton', font=(ff, 10))
        style.configure('Custom.TRadiobutton', font=(ff, 10))
        style.configure('Custom.TCheckbutton', font=(ff, 10))

    def cell_center(self, r, c):
        x = MARGIN + c * CELL + CELL // 2
        gap = 24
        if r <= 5:
            y = MARGIN + r * CELL + CELL // 2
        else:
            y = MARGIN + 6 * CELL + gap + (r - 6) * CELL + CELL // 2
        return x, y

    def px_to_cell(self, x, y):
        c = (x - MARGIN) // CELL
        if c < 0 or c >= COLS:
            return None
        gap = 24
        y0 = y - MARGIN
        if y0 < 0:
            return None
        if y0 < 6 * CELL:
            r = y0 // CELL
        elif y0 < 6 * CELL + gap:
            return None
        elif y0 < 6 * CELL + gap + 6 * CELL:
            r = 6 + (y0 - 6 * CELL - gap) // CELL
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
        self.draw_terrain()
        self.draw_grid()
        self.draw_railroad()
        self.draw_pieces()
        self.draw_selection()
        self.draw_last_move()

    def _rect(self, r, c, **kw):
        x0 = MARGIN + c * CELL
        y0 = MARGIN + r * CELL if r <= 5 else MARGIN + 6 * CELL + 24 + (r - 6) * CELL
        return self.canvas.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, **kw)

    def draw_terrain(self):
        for (r, c) in CAMPS:
            self._rect(r, c, fill=CLR_CAMP, outline="")
        for (r, c) in HEADQUARTERS:
            self._rect(r, c, fill=CLR_HQ, outline="")
        # 山界间隔带（只在 Col1-2、Col4-5 区域画山地）
        gap = 24
        my = MARGIN + 6 * CELL
        # 左侧山地 Col1-2
        self.canvas.create_rectangle(MARGIN + 1 * CELL, my,
                                     MARGIN + 3 * CELL, my + gap,
                                     fill=CLR_MOUNTAIN, outline="")
        # 右侧山地 Col4-5
        self.canvas.create_rectangle(MARGIN + 4 * CELL, my,
                                     MARGIN + 6 * CELL, my + gap,
                                     fill=CLR_MOUNTAIN, outline="")
        # 山口标记 Col0, Col3, Col6
        for pc in sorted(MOUNTAIN_PASSES):
            cx = MARGIN + pc * CELL + CELL // 2
            self.canvas.create_text(cx, my + gap // 2, text="▲",
                                    fill="#FFFFFF", font=(self.current_font[0], 10, "bold"))
        # 山地文字
        for col_start, col_end, label in [(1, 3, "山"), (4, 6, "地")]:
            cx = MARGIN + (col_start + col_end) * CELL // 2
            self.canvas.create_text(cx, my + gap // 2, text=label,
                                    fill="#FFFFFF", font=(self.current_font[0], 11, "bold"))
        # 行营/大本营标记
        for (r, c) in CAMPS:
            if self.game.board[r][c] is None:
                x, y = self.cell_center(r, c)
                self.canvas.create_text(x, y, text="营", fill="#B8860B",
                                        font=(self.current_font[0], 11))
        for (r, c) in HEADQUARTERS:
            if self.game.board[r][c] is None:
                x, y = self.cell_center(r, c)
                self.canvas.create_text(x, y, text="本", fill="#8B6914",
                                        font=(self.current_font[0], 11, "bold"))

    def draw_grid(self):
        for r in range(ROWS + 1):
            if r == 6:
                continue
            y = MARGIN + r * CELL if r <= 5 else MARGIN + 6 * CELL + 24 + (r - 6) * CELL
            self.canvas.create_line(MARGIN, y, MARGIN + COLS * CELL, y, fill=CLR_GRID)
        my_top = MARGIN + 6 * CELL
        my_bot = my_top + 24
        self.canvas.create_line(MARGIN, my_top, MARGIN + COLS * CELL, my_top, fill=CLR_GRID, width=2)
        self.canvas.create_line(MARGIN, my_bot, MARGIN + COLS * CELL, my_bot, fill=CLR_GRID, width=2)
        for c in range(COLS + 1):
            x = MARGIN + c * CELL
            self.canvas.create_line(x, MARGIN, x, MARGIN + 6 * CELL, fill=CLR_GRID)
            self.canvas.create_line(x, MARGIN + 6 * CELL + 24,
                                    x, MARGIN + 6 * CELL + 24 + 6 * CELL, fill=CLR_GRID)

    def draw_railroad(self):
        lw = 3
        # 横向铁路线
        for r in RAILROAD_ROWS:
            y = MARGIN + r * CELL if r <= 5 else MARGIN + 6 * CELL + 24 + (r - 6) * CELL
            self.canvas.create_line(MARGIN, y, MARGIN + COLS * CELL, y, fill=CLR_RAILROAD, width=lw)
            self.canvas.create_line(MARGIN, y + CELL, MARGIN + COLS * CELL, y + CELL, fill=CLR_RAILROAD, width=lw)
        # 纵向铁路通道
        for c in RAILROAD_COLS:
            x = MARGIN + c * CELL
            self.canvas.create_line(x, MARGIN, x, MARGIN + 6 * CELL, fill=CLR_RAILROAD, width=lw)
            self.canvas.create_line(x, MARGIN + 6 * CELL + 24,
                                    x, MARGIN + 6 * CELL + 24 + 6 * CELL, fill=CLR_RAILROAD, width=lw)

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
                    self._draw_back(x, y, side)

    def _should_show(self, r, c, side, ptype):
        if not self.game.dark_mode:
            return True
        if self.game.revealed[r][c]:
            return True
        if self.vs_ai:
            return side == self.player_color
        return side == self.game.current

    def _draw_face(self, x, y, side, ptype):
        fill, edge = (RED_FILL, RED_EDGE) if side == RED else (BLUE_FILL, BLUE_EDGE)
        self.canvas.create_oval(x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                                fill=fill, outline=edge, width=2)
        self.canvas.create_text(x, y, text=PIECE_NAMES.get(ptype, '?'),
                                fill="#FFFFFF", font=(self.current_font[0], 12, "bold"))

    def _draw_back(self, x, y, side):
        fill, edge = (RED_FILL, RED_EDGE) if side == RED else (BLUE_FILL, BLUE_EDGE)
        self.canvas.create_oval(x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                                fill=fill, outline=edge, width=2)
        self.canvas.create_text(x, y, text="?", fill="#FFFFFF",
                                font=(self.current_font[0], 14, "bold"))

    def draw_selection(self):
        if self.selected:
            r, c = self.selected
            x, y = self.cell_center(r, c)
            self.canvas.create_oval(x - PIECE_R - 3, y - PIECE_R - 3,
                                    x + PIECE_R + 3, y + PIECE_R + 3,
                                    outline="#F1C40F", width=3)
        for (r, c) in self.hint_moves:
            x, y = self.cell_center(r, c)
            if self.game.board[r][c] is not None:
                self.canvas.create_oval(x - PIECE_R - 2, y - PIECE_R - 2,
                                        x + PIECE_R + 2, y + PIECE_R + 2,
                                        outline="#E74C3C", width=3)
            else:
                self.canvas.create_oval(x - 6, y - 6, x + 6, y + 6, fill="#27AE60", outline="")

    def draw_last_move(self):
        if not self.game.last_move:
            return
        for (r, c) in self.game.last_move:
            x0 = MARGIN + c * CELL
            y0 = MARGIN + r * CELL if r <= 5 else MARGIN + 6 * CELL + 24 + (r - 6) * CELL
            self.canvas.create_rectangle(x0 + 2, y0 + 2, x0 + CELL - 2, y0 + CELL - 2,
                                         outline="#E67E22", width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = JunqiUI(root)
    if root.winfo_exists():
        root.mainloop()
