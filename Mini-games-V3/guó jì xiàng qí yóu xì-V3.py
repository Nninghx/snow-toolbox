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


# 棋子材质价值（厘兵），用于 AI 评估与走法排序
MAT = {'P': 100, 'N': 320, 'B': 330, 'R': 500, 'Q': 900, 'K': 20000}
MATE = 1000000          # 将死分值（远大于任何物质分）
INF = 10 ** 9           # Alpha-Beta 初始边界
# AI 难度配置：depth=最大搜索深度，margin=同分随机容差(>0 走全宽评分随机路径)，
# budget=节点预算(软中止阈值，None 为不限)。budget 保证中局复杂时 AI 思考时间可控。
DIFFICULTY = {
    'easy': {'depth': 2, 'margin': 100, 'budget': None},
    'medium': {'depth': 3, 'margin': 0, 'budget': 2500},
    'hard': {'depth': 4, 'margin': 0, 'budget': 4000},
}

# 棋子位置价值表（简化评估函数），行 0=第 8 横线（黑方底线），行 7=第 1 横线（白方底线）；
# 白方直接用 [r][c]，黑方镜像用 [7-r][c]。
PST = {
    'P': [
        [0, 0, 0, 0, 0, 0, 0, 0],
        [50, 50, 50, 50, 50, 50, 50, 50],
        [10, 10, 20, 30, 30, 20, 10, 10],
        [5, 5, 10, 25, 25, 10, 5, 5],
        [0, 0, 0, 20, 20, 0, 0, 0],
        [5, -5, -10, 0, 0, -10, -5, 5],
        [5, 10, 10, -20, -20, 10, 10, 5],
        [0, 0, 0, 0, 0, 0, 0, 0],
    ],
    'N': [
        [-50, -40, -30, -30, -30, -30, -40, -50],
        [-40, -20, 0, 0, 0, 0, -20, -40],
        [-30, 0, 10, 15, 15, 10, 0, -30],
        [-30, 5, 15, 20, 20, 15, 5, -30],
        [-30, 0, 15, 20, 20, 15, 0, -30],
        [-30, 5, 10, 15, 15, 10, 5, -30],
        [-40, -20, 0, 5, 5, 0, -20, -40],
        [-50, -40, -30, -30, -30, -30, -40, -50],
    ],
    'B': [
        [-20, -10, -10, -10, -10, -10, -10, -20],
        [-10, 0, 0, 0, 0, 0, 0, -10],
        [-10, 0, 5, 10, 10, 5, 0, -10],
        [-10, 5, 5, 10, 10, 5, 5, -10],
        [-10, 0, 10, 10, 10, 10, 0, -10],
        [-10, 10, 10, 10, 10, 10, 10, -10],
        [-10, 5, 0, 0, 0, 0, 5, -10],
        [-20, -10, -10, -10, -10, -10, -10, -20],
    ],
    'R': [
        [0, 0, 0, 0, 0, 0, 0, 0],
        [5, 10, 10, 10, 10, 10, 10, 5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [0, 0, 0, 5, 5, 0, 0, 0],
    ],
    'Q': [
        [-20, -10, -10, -5, -5, -10, -10, -20],
        [-10, 0, 0, 0, 0, 0, 0, -10],
        [-10, 0, 5, 5, 5, 5, 0, -10],
        [-5, 0, 5, 5, 5, 5, 0, -5],
        [0, 0, 5, 5, 5, 5, 0, -5],
        [-10, 5, 5, 5, 5, 5, 0, -10],
        [-10, 0, 5, 0, 0, 0, 0, -10],
        [-20, -10, -10, -5, -5, -10, -10, -20],
    ],
    'K': [
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-20, -30, -30, -40, -40, -30, -30, -20],
        [-10, -20, -20, -20, -20, -20, -20, -10],
        [20, 20, 0, 0, 0, 0, 20, 20],
        [20, 30, 10, 0, 0, 10, 30, 20],
    ],
}


class ChessLogic:
    """国际象棋游戏逻辑（纯状态与算法，不涉及界面）

    棋盘坐标：board[row][col]，row 0 为顶部黑方底线（第 8 横线），row 7 为底部白方
    底线（第 1 横线）；col 0-7 从左到右对应 a-h 列。白方在下方、先行。
    每格为 None 或 (color, type) 元组：color∈{'white','black'}，
    type∈{'K'王,'Q'后,'R'车,'B'象,'N'马,'P'兵}。
    着法用五元组 (fr, fc, tr, tc, promo) 表示，promo∈{None,'Q','R','B','N'}。
    """

    SIZE = 8
    WHITE, BLACK = 'white', 'black'

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为标准开局，白方先行"""
        b = [[None] * 8 for _ in range(8)]
        back = ['R', 'N', 'B', 'Q', 'K', 'B', 'N', 'R']
        for c, t in enumerate(back):
            b[0][c] = ('black', t)
            b[7][c] = ('white', t)
        for c in range(8):
            b[1][c] = ('black', 'P')
            b[6][c] = ('white', 'P')
        self.board = b
        self.turn = 'white'
        self.castling_rights = {'WK', 'WQ', 'BK', 'BQ'}
        self.ep_target = None       # 吃过路兵目标格 (r,c)
        self.halfmove = 0           # 距上次吃子/动兵的半步数（50 回合规则）
        self.fullmove = 1           # 完整回合数（黑走完 +1）
        self.history = []           # make/unmake 撤销栈
        self.last_move = None
        self.game_over = False
        self.winner = None
        self.result_reason = None
        self.check_flag = False
        # AI 搜索运行时状态（节点计数与预算软中止标志）
        self._nodes = 0
        self._budget = None
        self._abort = False

    # ---- 基础判定辅助 ----

    def in_board(self, r, c):
        return 0 <= r < 8 and 0 <= c < 8

    def is_own(self, board, r, c, color):
        return board[r][c] is not None and board[r][c][0] == color

    def is_enemy(self, board, r, c, color):
        return board[r][c] is not None and board[r][c][0] != color

    def opponent(self, color):
        return 'black' if color == 'white' else 'white'

    def find_king(self, board, color):
        for r in range(8):
            for c in range(8):
                if board[r][c] == (color, 'K'):
                    return (r, c)
        return None

    def copy_board(self, board):
        return [row[:] for row in board]

    # ---- 攻击检测 ----

    def is_square_attacked(self, board, r, c, by_color):
        """(r,c) 是否被 by_color 的任一棋子攻击"""
        # 兵：白兵从 (r+1,c±1) 向上攻击，黑兵从 (r-1,c±1) 向下攻击
        pr = r + (1 if by_color == 'white' else -1)
        for dc in (-1, 1):
            pc = c + dc
            if self.in_board(pr, pc) and board[pr][pc] == (by_color, 'P'):
                return True
        # 马
        for dr, dc in ((2, 1), (2, -1), (-2, 1), (-2, -1),
                       (1, 2), (1, -2), (-1, 2), (-1, -2)):
            nr, nc = r + dr, c + dc
            if self.in_board(nr, nc) and board[nr][nc] == (by_color, 'N'):
                return True
        # 王
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = r + dr, c + dc
                if self.in_board(nr, nc) and board[nr][nc] == (by_color, 'K'):
                    return True
        # 车 / 后（直线）
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc):
                p = board[nr][nc]
                if p is not None:
                    if p[0] == by_color and p[1] in ('R', 'Q'):
                        return True
                    break
                nr, nc = nr + dr, nc + dc
        # 象 / 后（斜线）
        for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc):
                p = board[nr][nc]
                if p is not None:
                    if p[0] == by_color and p[1] in ('B', 'Q'):
                        return True
                    break
                nr, nc = nr + dr, nc + dc
        return False

    def in_check(self, color=None):
        """color 方是否被将军"""
        color = color or self.turn
        kpos = self.find_king(self.board, color)
        if kpos is None:
            return True
        return self.is_square_attacked(self.board, kpos[0], kpos[1], self.opponent(color))

    # ---- 走法生成 ----

    def _slide(self, board, r, c, color, dirs):
        moves = []
        for dr, dc in dirs:
            nr, nc = r + dr, c + dc
            while self.in_board(nr, nc):
                if board[nr][nc] is None:
                    moves.append((nr, nc))
                else:
                    if board[nr][nc][0] != color:
                        moves.append((nr, nc))
                    break
                nr, nc = nr + dr, nc + dc
        return moves

    def _castling_moves(self, r, c, color):
        """生成王车易位着法：校验权限、路径空格、王不处于/不穿过/不进入被攻击格"""
        board = self.board
        opp = self.opponent(color)
        home = 7 if color == 'white' else 0
        kright = 'WK' if color == 'white' else 'BK'
        qright = 'WQ' if color == 'white' else 'BQ'
        rook = (color, 'R')
        moves = []
        if r != home or c != 4:
            return moves
        if self.is_square_attacked(board, home, 4, opp):
            return moves    # 被将军时不能易位
        # 短易位 O-O
        if kright in self.castling_rights and board[home][7] == rook \
                and board[home][5] is None and board[home][6] is None \
                and not self.is_square_attacked(board, home, 5, opp) \
                and not self.is_square_attacked(board, home, 6, opp):
            moves.append((home, 4, home, 6, None))
        # 长易位 O-O-O
        if qright in self.castling_rights and board[home][0] == rook \
                and board[home][1] is None and board[home][2] is None and board[home][3] is None \
                and not self.is_square_attacked(board, home, 3, opp) \
                and not self.is_square_attacked(board, home, 2, opp):
            moves.append((home, 4, home, 2, None))
        return moves

    def _pseudo_moves(self, r, c):
        """(r,c) 棋子的伪合法着法（含王车易位/吃过路兵/兵升变），基于当前 self 状态"""
        board = self.board
        piece = board[r][c]
        if piece is None:
            return []
        color, ptype = piece
        moves = []
        ortho = ((1, 0), (-1, 0), (0, 1), (0, -1))
        diag = ((1, 1), (1, -1), (-1, 1), (-1, -1))

        if ptype == 'P':
            fwd = -1 if color == 'white' else 1
            start_row = 6 if color == 'white' else 1
            promo_row = 0 if color == 'white' else 7
            nr = r + fwd
            if self.in_board(nr, c) and board[nr][c] is None:
                if nr == promo_row:
                    for p in ('Q', 'R', 'B', 'N'):
                        moves.append((r, c, nr, c, p))
                else:
                    moves.append((r, c, nr, c, None))
                    nr2 = r + 2 * fwd
                    if r == start_row and board[nr2][c] is None:
                        moves.append((r, c, nr2, c, None))
            for dc in (-1, 1):
                nc = c + dc
                nr = r + fwd
                if not self.in_board(nr, nc):
                    continue
                target = board[nr][nc]
                if target is not None and target[0] != color:
                    if nr == promo_row:
                        for p in ('Q', 'R', 'B', 'N'):
                            moves.append((r, c, nr, nc, p))
                    else:
                        moves.append((r, c, nr, nc, None))
                elif target is None and (nr, nc) == self.ep_target:
                    moves.append((r, c, nr, nc, None))   # 吃过路兵
        elif ptype == 'N':
            for dr, dc in ((2, 1), (2, -1), (-2, 1), (-2, -1),
                           (1, 2), (1, -2), (-1, 2), (-1, -2)):
                nr, nc = r + dr, c + dc
                if self.in_board(nr, nc) and not self.is_own(board, nr, nc, color):
                    moves.append((r, c, nr, nc, None))
        elif ptype == 'B':
            moves.extend((r, c, nr, nc, None) for (nr, nc) in self._slide(board, r, c, color, diag))
        elif ptype == 'R':
            moves.extend((r, c, nr, nc, None) for (nr, nc) in self._slide(board, r, c, color, ortho))
        elif ptype == 'Q':
            moves.extend((r, c, nr, nc, None) for (nr, nc) in self._slide(board, r, c, color, ortho + diag))
        elif ptype == 'K':
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    nr, nc = r + dr, c + dc
                    if self.in_board(nr, nc) and not self.is_own(board, nr, nc, color):
                        moves.append((r, c, nr, nc, None))
            moves.extend(self._castling_moves(r, c, color))
        return moves

    # ---- 落子 / 撤销（内部） ----

    def _apply(self, m):
        """应用着法（不校验合法性、不触碰 history/last_move），返回撤销记录"""
        fr, fc, tr, tc, promo = m
        board = self.board
        piece = board[fr][fc]
        color, ptype = piece
        captured = board[tr][tc]
        captured_at = (tr, tc)
        undo = {
            'move': m, 'piece': piece, 'captured': captured,
            'captured_at': captured_at, 'castling': set(self.castling_rights),
            'ep': self.ep_target, 'halfmove': self.halfmove,
            'fullmove': self.fullmove, 'castle_rook': None,
        }
        # 吃过路兵：兵斜走到空格（目标即 ep_target），移除同排被吃的兵
        if ptype == 'P' and fc != tc and captured is None:
            captured = board[fr][tc]
            captured_at = (fr, tc)
            undo['captured'] = captured
            undo['captured_at'] = captured_at
            board[fr][tc] = None
        # 移动棋子 + 升变
        board[tr][tc] = (color, promo) if promo else piece
        board[fr][fc] = None
        # 王车易位：同步移动车
        if ptype == 'K' and abs(tc - fc) == 2:
            rook_fc, rook_tc = (7, 5) if tc == 6 else (0, 3)
            board[fr][rook_tc] = board[fr][rook_fc]
            board[fr][rook_fc] = None
            undo['castle_rook'] = (fr, rook_fc, fr, rook_tc)
        # 更新易位权限：王动清双侧；车离开/被吃于角落清该侧
        if ptype == 'K':
            self.castling_rights -= {'WK', 'WQ'} if color == 'white' else {'BK', 'BQ'}
        if ptype == 'R':
            for (rr, rc, key) in ((7, 0, 'WQ'), (7, 7, 'WK'), (0, 0, 'BQ'), (0, 7, 'BK')):
                if (fr, fc) == (rr, rc):
                    self.castling_rights.discard(key)
        if captured is not None and captured[1] == 'R':
            for (rr, rc, key) in ((7, 0, 'WQ'), (7, 7, 'WK'), (0, 0, 'BQ'), (0, 7, 'BK')):
                if (tr, tc) == (rr, rc):
                    self.castling_rights.discard(key)
        # 吃过路兵目标格：兵双步则设中点，否则清空
        if ptype == 'P' and abs(tr - fr) == 2:
            self.ep_target = ((fr + tr) // 2, fc)
        else:
            self.ep_target = None
        # 半步计数（吃子或动兵清零）
        self.halfmove = 0 if (ptype == 'P' or captured is not None) else self.halfmove + 1
        if color == 'black':
            self.fullmove += 1
        self.turn = self.opponent(color)
        return undo

    def _undo(self, undo):
        """按撤销记录完整还原局面与状态"""
        fr, fc, tr, tc, promo = undo['move']
        board = self.board
        color = undo['piece'][0]
        board[fr][fc] = undo['piece']     # 撤销升变，还原原始兵
        board[tr][tc] = None
        if undo['castle_rook']:
            rfr, rfc, rtr, rtc = undo['castle_rook']
            board[rfr][rfc] = board[rtr][rtc]
            board[rtr][rtc] = None
        if undo['captured'] is not None:
            cr, cc = undo['captured_at']
            board[cr][cc] = undo['captured']
        self.castling_rights = set(undo['castling'])
        self.ep_target = undo['ep']
        self.halfmove = undo['halfmove']
        self.fullmove = undo['fullmove']
        self.turn = color

    # ---- 合法着法 ----

    def legal_moves(self, color=None):
        """color 方全部合法着法（过滤走后己方被将军的着法）"""
        color = color or self.turn
        result = []
        for r in range(8):
            for c in range(8):
                piece = self.board[r][c]
                if piece and piece[0] == color:
                    for m in self._pseudo_moves(r, c):
                        undo = self._apply(m)
                        if not self.in_check(color):
                            result.append(m)
                        self._undo(undo)
        return result

    def legal_moves_from(self, r, c):
        """指定棋子 (r,c) 的合法落点列表：[(tr, tc, promo), ...]"""
        piece = self.board[r][c]
        if piece is None or piece[0] != self.turn:
            return []
        color = piece[0]
        out = []
        for m in self._pseudo_moves(r, c):
            undo = self._apply(m)
            if not self.in_check(color):
                out.append((m[2], m[3], m[4]))
            self._undo(undo)
        return out

    # ---- 落子 / 撤销（公开） ----

    def make_move(self, m):
        """校验并执行着法，压入撤销栈，返回被吃棋子；非法着法或已结束返回 'invalid'"""
        if self.game_over:
            return 'invalid'
        if m not in self.legal_moves(self.turn):
            return 'invalid'
        prev_last = self.last_move
        undo = self._apply(m)
        undo['last_move'] = prev_last
        self.history.append(undo)
        self.last_move = m
        return undo['captured']

    def unmake_move(self):
        """撤销上一步着法，完整还原局面"""
        if not self.history:
            return
        undo = self.history.pop()
        self._undo(undo)
        self.last_move = undo.get('last_move')

    # ---- 终局判定 ----

    def _insufficient_material(self):
        """子力不足和棋：无兵车后，且双方仅剩 <=1 个轻子，或仅剩同色格象"""
        minors = []
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p is None:
                    continue
                t = p[1]
                if t in ('P', 'R', 'Q'):
                    return False
                if t in ('B', 'N'):
                    minors.append((t, (r + c) % 2))
        if len(minors) <= 1:
            return True
        if all(t == 'B' for (t, _) in minors) and len({sq for (_, sq) in minors}) == 1:
            return True
        return False

    def update_status(self):
        """检查当前局面终局/将军状态，设置 game_over/winner/result_reason/check_flag"""
        color = self.turn
        moves = self.legal_moves(color)
        check = self.in_check(color)
        self.check_flag = check
        if not moves:
            self.game_over = True
            if check:
                self.winner = self.opponent(color)
                self.result_reason = '将死'
            else:
                self.winner = None
                self.result_reason = '逼和'
            return
        if self.halfmove >= 100:
            self.game_over = True
            self.winner = None
            self.result_reason = '50回合规则'
            return
        if self._insufficient_material():
            self.game_over = True
            self.winner = None
            self.result_reason = '子力不足'
            return
        self.game_over = False

    # ---- AI：Minimax + Alpha-Beta ----

    def evaluate(self):
        """局面评估（白方视角，正分利于白）：材质 + 位置价值"""
        score = 0
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p is None:
                    continue
                color, t = p
                val = MAT[t] + PST[t][r if color == 'white' else 7 - r][c]
                score += val if color == 'white' else -val
        return score

    def _order(self, moves):
        """走法排序：吃子（MVV-LVA）与升变优先，提升 Alpha-Beta 剪枝效率"""
        board = self.board

        def key(m):
            fr, fc, tr, tc, promo = m
            victim = board[tr][tc]
            s = 0
            if victim is not None:
                s += 10 * MAT[victim[1]] - MAT[board[fr][fc][1]]
            elif board[fr][fc][1] == 'P' and fc != tc:
                s += 10 * MAT['P']    # 吃过路兵
            if promo:
                s += MAT[promo]
            return s
        return sorted(moves, key=key, reverse=True)

    def _search(self, depth, alpha, beta):
        """Alpha-Beta 搜索，返回白方视角分值。超节点预算时置 _abort 并快速返回（结果被丢弃）"""
        if self._abort:
            return 0
        self._nodes += 1
        if self._budget is not None and self._nodes > self._budget:
            self._abort = True
            return 0
        moves = self.legal_moves(self.turn)
        if not moves:
            if self.in_check(self.turn):
                return (-1 if self.turn == 'white' else 1) * (MATE + depth)
            return 0    # 逼和
        if depth <= 0:
            return self.evaluate()
        if self.turn == 'white':
            best = -INF
            for m in self._order(moves):
                u = self._apply(m)
                best = max(best, self._search(depth - 1, alpha, beta))
                self._undo(u)
                alpha = max(alpha, best)
                if beta <= alpha:
                    break
            return best
        best = INF
        for m in self._order(moves):
            u = self._apply(m)
            best = min(best, self._search(depth - 1, alpha, beta))
            self._undo(u)
            beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def _root_ab(self, depth, maximizing, moves):
        """根节点 Alpha-Beta（滑动窗口剪枝），返回该深度下的最佳着法"""
        alpha, beta = -INF, INF
        best_move = moves[0]
        if maximizing:
            best = -INF
            for m in moves:
                u = self._apply(m)
                s = self._search(depth - 1, alpha, beta)
                self._undo(u)
                if s > best:
                    best, best_move = s, m
                alpha = max(alpha, best)
        else:
            best = INF
            for m in moves:
                u = self._apply(m)
                s = self._search(depth - 1, alpha, beta)
                self._undo(u)
                if s < best:
                    best, best_move = s, m
                beta = min(beta, best)
        return best_move

    def ai_move(self, difficulty='medium'):
        """按难度返回 AI 着法；无着法返回 None。

        - easy（margin>0）：低深度全宽评分，在最佳分附近的着法中随机（开销低、可被击败）；
        - medium/hard（margin==0）：迭代加深 + 根节点 Alpha-Beta，超节点预算则中止并保留
          上一层已完成搜索的最佳着法，保证思考时间可控；越深越强。
        AI 升变总是选后（legal_moves 中升后着法评分最高，自然被选中）。
        """
        cfg = DIFFICULTY.get(difficulty, DIFFICULTY['medium'])
        depth, margin, budget = cfg['depth'], cfg['margin'], cfg['budget']
        moves = self.legal_moves(self.turn)
        if not moves:
            return None
        moves = self._order(moves)
        maximizing = (self.turn == 'white')
        self._nodes = 0
        self._budget = budget
        self._abort = False

        if margin > 0:
            # easy：全宽根节点评分 + 同分随机
            scored = []
            for m in moves:
                u = self._apply(m)
                s = self._search(depth - 1, -INF, INF)
                self._undo(u)
                scored.append((s, m))
            if maximizing:
                best = max(s for s, _ in scored)
                cands = [m for s, m in scored if s >= best - margin]
            else:
                best = min(s for s, _ in scored)
                cands = [m for s, m in scored if s <= best + margin]
            return random.choice(cands)

        # medium/hard：迭代加深，超预算即中止并保留上一层结果
        best_move = moves[0]
        for d in range(1, depth + 1):
            rm = self._root_ab(d, maximizing, moves)
            if self._abort:
                break
            best_move = rm
        return best_move


# ==================== 界面绘制参数 ====================
CELL = 64
MARGIN = 34
BOARD_PX = MARGIN * 2 + 8 * CELL      # 580
LIGHT = "#F0D9B5"                     # 浅色格
DARK = "#B58863"                      # 深色格
TOKEN_R = CELL // 2 - 5               # 棋子令牌半径
PIECE_CHARS = {'K': '王', 'Q': '后', 'R': '车', 'B': '象', 'N': '马', 'P': '兵'}
DIFF_LABELS = [('简单', 'easy'), ('中等', 'medium'), ('困难', 'hard')]


class ChessUI(PDFToolBase):
    """国际象棋游戏界面（白方固定在下方、先行；黑方在上方）"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ChessLogic()
        self.vs_ai = True
        self.player_color = 'white'
        self.difficulty = 'medium'
        self.selected = None
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("国际象棋")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执子颜色、难度、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="玩家执:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.color_var = tk.StringVar(value="white")
        self.color_box = ttk.Combobox(control_frame, textvariable=self.color_var, width=5,
                                      values=["white", "black"], state="readonly", font=(font_family, 10))
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Label(control_frame, text="难度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.diff_var = tk.StringVar(value="中等")
        self.diff_box = ttk.Combobox(control_frame, textvariable=self.diff_var, width=5,
                                     values=[lbl for lbl, _ in DIFF_LABELS], state="readonly",
                                     font=(font_family, 10))
        self.diff_box.pack(side=tk.LEFT, padx=(4, 12))
        self.diff_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏
        self.status_var = tk.StringVar(value="")
        self.status_label = ttk.Label(main_frame, textvariable=self.status_var,
                                      font=(font_family, 11, "bold"), foreground="#404040")
        self.status_label.pack(anchor=tk.W, pady=(0, 6))

        # 棋盘画布
        self.canvas = tk.Canvas(main_frame, width=BOARD_PX, height=BOARD_PX,
                                bg=DARK, highlightthickness=1, highlightbackground="#6B4A1B")
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 难度映射 ----

    def _difficulty_key(self):
        for lbl, key in DIFF_LABELS:
            if lbl == self.diff_var.get():
                return key
        return 'medium'

    # ---- 坐标转换 ----

    def sq_center(self, r, c):
        return MARGIN + c * CELL + CELL // 2, MARGIN + r * CELL + CELL // 2

    def sq_topleft(self, r, c):
        return MARGIN + c * CELL, MARGIN + r * CELL

    def px_to_board(self, x, y):
        c = (x - MARGIN) // CELL
        r = (y - MARGIN) // CELL
        if 0 <= r < 8 and 0 <= c < 8:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执子/难度重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = self.color_var.get()
        self.difficulty = self._difficulty_key()
        self.selected = None
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.diff_box.config(state="readonly" if self.vs_ai else "disabled")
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
            targets = self.game.legal_moves_from(sr, sc)
            matching = [p for (tr, tc, p) in targets if (tr, tc) == (r, c)]
            if matching:
                promo = next((p for p in matching if p), None)
                if promo:                       # 升变：弹窗选择
                    promo = self.choose_promotion(self.game.turn)
                self.selected = None
                self.game.make_move((sr, sc, r, c, promo))
                self.game.update_status()
                self.finish_move()
                return
        piece = self.game.board[r][c]
        if piece and piece[0] == self.game.turn:
            self.selected = (r, c)
        else:
            self.selected = None
        self.draw()

    def finish_move(self):
        """走子后统一收尾：重绘、刷新状态、判终局或交棒 AI"""
        self.selected = None
        self.draw()
        self.update_status()
        if self.game.game_over:
            self.show_result()
        else:
            self.maybe_ai_turn()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动走棋"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.turn == self.player_color:
            return
        self.update_status()
        self.root.update_idletasks()
        self.ai_pending_id = self.root.after(450, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 走棋"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.turn == self.player_color:
            return
        move = self.game.ai_move(self.difficulty)
        if move is None:
            return
        self.game.make_move(move)
        self.game.update_status()
        self.finish_move()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时走棋"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def choose_promotion(self, color):
        """兵升变模态选择框，返回 'Q'/'R'/'B'/'N'（关闭窗口默认升后）"""
        result = {'promo': 'Q'}
        dlg = tk.Toplevel(self.root)
        dlg.title("兵升变")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        font_family = self.current_font[0]
        ttk.Label(dlg, text=f"{self.side_name(color)}兵升变为：",
                  font=(font_family, 11)).pack(padx=14, pady=(14, 6))
        btn_frame = ttk.Frame(dlg)
        btn_frame.pack(padx=14, pady=(0, 14))

        def pick(pt):
            result['promo'] = pt
            dlg.destroy()
        for pt in ('Q', 'R', 'B', 'N'):
            ttk.Button(btn_frame, text=PIECE_CHARS[pt], width=3,
                       command=lambda p=pt: pick(p)).pack(side=tk.LEFT, padx=4)
        dlg.protocol("WM_DELETE_WINDOW", lambda: pick('Q'))
        dlg.update_idletasks()
        try:
            x = self.root.winfo_rootx() + (self.root.winfo_width() - dlg.winfo_width()) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - dlg.winfo_height()) // 2
            dlg.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        except Exception:
            pass
        dlg.grab_set()
        self.root.wait_window(dlg)
        return result['promo']

    def side_name(self, color):
        return "白方" if color == 'white' else "黑方"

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
        reason = self.game.result_reason
        if self.game.winner:
            msg = f"{reason}，{self.side_name(self.game.winner)}胜！"
            if self.vs_ai:
                msg += " 你赢了！" if self.game.winner == self.player_color else " AI 获胜！"
        else:
            msg = f"{reason}，和棋！"
        messagebox.showinfo("游戏结束", msg)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘"""
        cv = self.canvas
        cv.delete("all")
        self.draw_board()
        self.draw_tints()
        self.draw_pieces()
        if self.selected:
            self.draw_selection()
            self.draw_legal_hints()

    def draw_board(self):
        """绘制 8×8 明暗格与 a-h / 1-8 坐标标注"""
        cv = self.canvas
        font_family = self.current_font[0]
        for r in range(8):
            for c in range(8):
                x0, y0 = self.sq_topleft(r, c)
                color = LIGHT if (r + c) % 2 == 0 else DARK
                cv.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, fill=color, outline=color)
        for c in range(8):    # 底部文件名 a-h
            x = MARGIN + c * CELL + CELL // 2
            cv.create_text(x, MARGIN + 8 * CELL + MARGIN // 2, text=chr(ord('a') + c),
                           font=(font_family, 10, "bold"), fill="#5A4020")
        for r in range(8):    # 左侧横线号 1-8
            y = MARGIN + r * CELL + CELL // 2
            cv.create_text(MARGIN // 2, y, text=str(8 - r),
                           font=(font_family, 10, "bold"), fill="#5A4020")

    def _tint_square(self, r, c, color):
        """用网点填充给格子着色（画在棋子下方）"""
        x0, y0 = self.sq_topleft(r, c)
        self.canvas.create_rectangle(x0, y0, x0 + CELL, y0 + CELL,
                                     fill=color, stipple="gray50", outline="")

    def draw_tints(self):
        """高亮上一步起止格与被将军的王"""
        lm = self.game.last_move
        if lm:
            self._tint_square(lm[0], lm[1], "#FFD700")
            self._tint_square(lm[2], lm[3], "#FFD700")
        if self.game.check_flag and not self.game.game_over:
            kp = self.game.find_king(self.game.board, self.game.turn)
            if kp:
                self._tint_square(kp[0], kp[1], "#FF3030")

    def draw_pieces(self):
        """绘制所有棋子：圆形令牌 + 中文字（白浅黑深）"""
        cv = self.canvas
        font_family = self.current_font[0]
        for r in range(8):
            for c in range(8):
                piece = self.game.board[r][c]
                if piece is None:
                    continue
                color, ptype = piece
                x, y = self.sq_center(r, c)
                if color == 'white':
                    fill, outline, txt = "#FBFBF6", "#5A5A5A", "#1A1A1A"
                else:
                    fill, outline, txt = "#3A3A3A", "#D8D8D8", "#F5F5F5"
                cv.create_oval(x - TOKEN_R, y - TOKEN_R, x + TOKEN_R, y + TOKEN_R,
                               fill=fill, outline=outline, width=2)
                cv.create_text(x, y, text=PIECE_CHARS[ptype],
                               font=(font_family, 24, "bold"), fill=txt)

    def _outline_square(self, r, c, color, width=3):
        x0, y0 = self.sq_topleft(r, c)
        self.canvas.create_rectangle(x0 + 1, y0 + 1, x0 + CELL - 1, y0 + CELL - 1,
                                     outline=color, width=width)

    def draw_selection(self):
        """高亮当前选中棋子所在格"""
        sr, sc = self.selected
        self._outline_square(sr, sc, "#1565C0")

    def draw_legal_hints(self):
        """绘制选中棋子的全部合法落点：空格绿点、吃子绿圈"""
        sr, sc = self.selected
        seen = set()
        for (tr, tc, _promo) in self.game.legal_moves_from(sr, sc):
            if (tr, tc) in seen:
                continue
            seen.add((tr, tc))
            x, y = self.sq_center(tr, tc)
            if self.game.board[tr][tc] is None:
                self.canvas.create_oval(x - 9, y - 9, x + 9, y + 9, fill="#2E9E4A", outline="")
            else:
                self.canvas.create_oval(x - TOKEN_R, y - TOKEN_R, x + TOKEN_R, y + TOKEN_R,
                                        outline="#2E9E4A", width=3)


if __name__ == "__main__":
    root = tk.Tk()
    app = ChessUI(root)
    if root.winfo_exists():
        root.mainloop()
