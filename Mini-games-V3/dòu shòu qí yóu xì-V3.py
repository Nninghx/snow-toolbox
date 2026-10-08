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
ROWS, COLS = 9, 7                 # 纵九行、横七列
RED, BLUE = 1, 2                  # RED 先手（上方）

# 动物等级（数值越大越强）
ELEPHANT, LION, TIGER, LEOPARD, WOLF, DOG, CAT, RAT = 8, 7, 6, 5, 4, 3, 2, 1
ANIMAL_NAME = {
    ELEPHANT: '象', LION: '狮', TIGER: '虎', LEOPARD: '豹',
    WOLF: '狼', DOG: '狗', CAT: '猫', RAT: '鼠',
}
ANIMAL_VALUE = {
    ELEPHANT: 9, LION: 8, TIGER: 7, LEOPARD: 6,
    WOLF: 5, DOG: 4, CAT: 3, RAT: 6,   # 鼠能吃象，价值偏高
}
DIRS4 = [(-1, 0), (1, 0), (0, -1), (0, 1)]

# 兽穴：底线正中，归属该方
DENS = {(0, 3): RED, (8, 3): BLUE}
# 陷阱：每方 3 个（品字形，兽穴两侧 + 前方），归属该方
TRAPS = {
    RED: {(0, 2), (0, 4), (1, 3)},
    BLUE: {(8, 2), (8, 4), (7, 3)},
}
# 河流：两片 2 列 × 3 行的水域（仅鼠可入）
WATER = {(r, c) for r in (3, 4, 5) for c in (1, 2, 4, 5)}

# 初始布局（180° 旋转对称，每方 8 子全种）
INITIAL = {
    (0, 1): (RED, TIGER), (0, 5): (RED, LION),
    (1, 1): (RED, WOLF), (1, 5): (RED, DOG),
    (2, 1): (RED, RAT), (2, 5): (RED, CAT),
    (3, 0): (RED, LEOPARD), (3, 6): (RED, ELEPHANT),
    (8, 5): (BLUE, TIGER), (8, 1): (BLUE, LION),
    (7, 5): (BLUE, WOLF), (7, 1): (BLUE, DOG),
    (6, 5): (BLUE, RAT), (6, 1): (BLUE, CAT),
    (5, 6): (BLUE, LEOPARD), (5, 0): (BLUE, ELEPHANT),
}


class JungleLogic:
    """斗兽棋游戏逻辑部分（纯状态与算法，不涉及界面）

    9 行 7 列棋盘，红方在上先手。等级 象8>狮7>虎6>豹5>狼4>狗3>猫2>鼠1，
    鼠可吃象、象不能吃鼠、同类互吃。地形含兽穴、陷阱、两片河流。
    board[r][c] = None 或 (side, rank)。
    胜负：占领对方兽穴 / 吃光对方 / 对方困毙。
    """

    def __init__(self):
        self._snapshots = deque(maxlen=400)   # 悔棋快照栈
        self.reset()

    def reset(self):
        """重置为标准开局，红方先手"""
        self.board = [[None] * COLS for _ in range(ROWS)]
        for (r, c), piece in INITIAL.items():
            self.board[r][c] = piece
        self.current = RED
        self.game_over = False
        self.winner = None
        self.last_move = None          # ((fr,fc),(tr,tc))
        self.move_count = 0
        self.captured = {RED: 0, BLUE: 0}   # 各方吃掉的对方子数
        self._snapshots.clear()

    # ---- 基础工具 ----

    def opponent(self, side):
        return BLUE if side == RED else RED

    def in_board(self, r, c):
        return 0 <= r < ROWS and 0 <= c < COLS

    def is_water(self, r, c):
        return (r, c) in WATER

    def is_den(self, r, c):
        return (r, c) in DENS

    def den_owner(self, r, c):
        return DENS.get((r, c))

    def is_trap(self, r, c):
        return (r, c) in TRAPS[RED] or (r, c) in TRAPS[BLUE]

    def trap_owner(self, r, c):
        if (r, c) in TRAPS[RED]:
            return RED
        if (r, c) in TRAPS[BLUE]:
            return BLUE
        return None

    def enemy_den(self, side):
        """返回 side 需要攻占的对方兽穴坐标"""
        return (8, 3) if side == RED else (0, 3)

    # ---- 吃子判定 ----

    def can_capture(self, ar, apos, dr, dpos, aside):
        """判断攻击子能否吃掉目标子。

        ar/apos: 攻击子等级与当前位置；dr/dpos: 目标子等级与位置；aside: 攻击方。
        规则：陷阱弱化 > 水陆互吃限制 > 鼠吃象特例 > 等级比较。
        """
        # 目标站在攻击方的陷阱里 → 弱化，任意子可吃
        if dpos in TRAPS[aside]:
            return True
        aw = apos in WATER
        dw = dpos in WATER
        # 一方在水中、一方在陆地 → 不能互吃
        if aw != dw:
            return False
        # 双方都在水中（必为两鼠）→ 互吃
        if aw and dw:
            return ar >= dr
        # 双方都在陆地
        if ar == RAT and dr == ELEPHANT:
            return True          # 鼠吃象
        if ar == ELEPHANT and dr == RAT:
            return False         # 象不能吃鼠
        return ar >= dr

    # ---- 走法生成 ----

    def legal_moves_from(self, r, c):
        """返回 (r,c) 上棋子的所有合法落点 [(nr,nc), ...]"""
        piece = self.board[r][c]
        if piece is None:
            return []
        side, rank = piece
        moves = []
        # 普通一步移动
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            if not self.in_board(nr, nc):
                continue
            if self._dest_blocked(side, nr, nc):
                continue
            if self.is_water(nr, nc) and rank != RAT:
                continue         # 非鼠不能入水
            if self._can_land(side, rank, (r, c), (nr, nc)):
                moves.append((nr, nc))
        # 狮、虎跳河
        if rank in (LION, TIGER):
            moves.extend(self._jump_moves(side, rank, r, c))
        return moves

    def _dest_blocked(self, side, nr, nc):
        """目标格是否为不可进入的己方兽穴"""
        return self.is_den(nr, nc) and self.den_owner(nr, nc) == side

    def _can_land(self, side, rank, apos, dpos):
        """落点 dpos 是否可落脚（空格或可吃的敌子）"""
        nr, nc = dpos
        target = self.board[nr][nc]
        if target is None:
            return True
        tside, trank = target
        if tside == side:
            return False         # 己方子阻挡
        return self.can_capture(rank, apos, trank, dpos, side)

    def _jump_moves(self, side, rank, r, c):
        """狮虎跳河：沿四方向跳过连续水格到对岸第一个陆地格"""
        jumps = []
        for dr, dc in DIRS4:
            nr, nc = r + dr, c + dc
            water = 0
            blocked = False
            while self.in_board(nr, nc) and self.is_water(nr, nc):
                occ = self.board[nr][nc]
                # 水中若有鼠（任一方）阻挡，则不能跳
                if occ is not None and occ[1] == RAT:
                    blocked = True
                    break
                water += 1
                nr += dr
                nc += dc
            if blocked or water == 0:
                continue
            if not self.in_board(nr, nc):
                continue         # 跳出棋盘
            # (nr,nc) 为对岸第一个陆地格
            if self._dest_blocked(side, nr, nc):
                continue
            if self._can_land(side, rank, (r, c), (nr, nc)):
                jumps.append((nr, nc))
        return jumps

    def all_legal_moves(self, side):
        """返回 side 的全部合法着法 [((fr,fc),(tr,tc)), ...]"""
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

    # ---- 落子与终局 ----

    def _snapshot(self):
        return (
            [row[:] for row in self.board],
            self.current, self.game_over, self.winner,
            self.last_move, self.move_count, dict(self.captured),
        )

    def _restore(self, snap):
        (self.board, self.current, self.game_over, self.winner,
         self.last_move, self.move_count, self.captured) = snap

    def make_move(self, fr, fc, tr, tc):
        """执行一次走子。返回 (状态, 走子方)：ok / invalid / over"""
        if self.game_over:
            return "invalid", None
        piece = self.board[fr][fc]
        if piece is None or piece[0] != self.current:
            return "invalid", None
        if (tr, tc) not in self.legal_moves_from(fr, fc):
            return "invalid", None
        pre = self._snapshot()
        side, rank = piece
        target = self.board[tr][tc]
        if target is not None:
            self.captured[side] += 1
        self.board[tr][tc] = piece
        self.board[fr][fc] = None
        self.last_move = ((fr, fc), (tr, tc))
        self.move_count += 1
        self._snapshots.append(pre)
        # 占领对方兽穴 → 立即获胜
        if self.is_den(tr, tc) and self.den_owner(tr, tc) != side:
            self.game_over = True
            self.winner = side
            return "over", side
        opp = self.opponent(side)
        # 吃光对方 → 获胜
        if self.count_pieces(opp) == 0:
            self.game_over = True
            self.winner = side
            return "over", side
        self.current = opp
        # 对方困毙（无合法着法）→ 获胜
        if not self.all_legal_moves(opp):
            self.game_over = True
            self.winner = side
            return "over", side
        return "ok", side

    def undo(self):
        """悔棋一步，返回实际撤销步数"""
        if not self._snapshots:
            return 0
        self._restore(self._snapshots.pop())
        return 1

    def undo_two(self):
        """连撤两步（人机模式悔棋用），返回实际撤销步数"""
        n = self.undo()
        if self._snapshots and n:
            self._restore(self._snapshots.pop())
            n += 1
        return n

    # ---- 贪心 AI ----

    def _would_be_captured(self, side, pos):
        """模拟 side 的子落到 pos 后，对方是否存在能吃掉它的着法"""
        opp = self.opponent(side)
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board[r][c]
                if piece is None or piece[0] != opp:
                    continue
                if pos in self.legal_moves_from(r, c):
                    return True
        return False

    def ai_move(self):
        """贪心评分 AI：吃子价值 + 逼近兽穴 + 跳河机动 − 被吃惩罚。

        返回 ((fr,fc),(tr,tc))；无着法时返回 None。同分随机。
        """
        side = self.current
        moves = self.all_legal_moves(side)
        if not moves:
            return None
        target_den = self.enemy_den(side)
        best_score = None
        best_moves = []
        for (fr, fc), (tr, tc) in moves:
            piece = self.board[fr][fc]
            rank = piece[1]
            score = 0
            # 占领对方兽穴 → 直接胜
            if self.is_den(tr, tc) and self.den_owner(tr, tc) != side:
                score += 100000
            # 吃子奖励（陷阱中的敌兽可吃则按实际等级计）
            victim = self.board[tr][tc]
            if victim is not None:
                score += ANIMAL_VALUE[victim[1]] * 12
            # 逼近对方兽穴
            old_d = abs(fr - target_den[0]) + abs(fc - target_den[1])
            new_d = abs(tr - target_den[0]) + abs(tc - target_den[1])
            score += (old_d - new_d) * 3
            # 跳河机动小幅奖励（鼓励狮虎展开）
            if abs(tr - fr) + abs(tc - fc) > 1:
                score += 4
            # 被吃惩罚（模拟落点后对方能否反吃）
            saved = self.board[tr][tc]
            origin = self.board[fr][fc]
            self.board[tr][tc] = origin
            self.board[fr][fc] = None
            if self._would_be_captured(side, (tr, tc)):
                # 若吃到的子价值高于自身损失则减轻惩罚
                penalty = ANIMAL_VALUE[rank] * 10
                if saved is not None:
                    penalty -= ANIMAL_VALUE[saved[1]] * 8
                score -= max(penalty, 0)
            self.board[fr][fc] = origin
            self.board[tr][tc] = saved
            if best_score is None or score > best_score:
                best_score = score
                best_moves = [((fr, fc), (tr, tc))]
            elif score == best_score:
                best_moves.append(((fr, fc), (tr, tc)))
        return random.choice(best_moves)


# ---- 棋盘绘制参数 ----
MARGIN = 28
CELL = 56
BOARD_W = MARGIN * 2 + CELL * COLS      # 448
BOARD_H = MARGIN * 2 + CELL * ROWS      # 560
PIECE_R = 23

CLR_BOARD = "#E3C088"
CLR_WATER = "#A9CCE3"
CLR_TRAP = "#F6DDCC"
CLR_DEN = "#D5F5E3"
CLR_GRID = "#8B6B3D"
RED_FILL, RED_EDGE = "#C0392B", "#7B241C"
BLUE_FILL, BLUE_EDGE = "#2471A3", "#154360"


class JungleUI(PDFToolBase):
    """斗兽棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = JungleLogic()
        self.vs_ai = True
        self.player_color = RED
        self.ai_pending_id = None
        self.selected = None           # 当前选中棋子 (r,c)
        self.hint_moves = []           # 选中棋子的合法落点
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("斗兽棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执色、悔棋、重开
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
            control_frame, textvariable=self.color_var, width=5,
            values=["red", "blue"], state="readonly", font=(font_family, 10)
        )
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="悔棋", command=self.on_undo,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_W, height=BOARD_H,
            bg=CLR_BOARD, highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 坐标转换 ----

    def cell_center(self, r, c):
        """格子 (r,c) → 画布像素中心 (x,y)"""
        return MARGIN + c * CELL + CELL // 2, MARGIN + r * CELL + CELL // 2

    def px_to_cell(self, x, y):
        """画布像素 → 格子 (r,c)；越界返回 None"""
        c = (x - MARGIN) // CELL
        r = (y - MARGIN) // CELL
        if 0 <= r < ROWS and 0 <= c < COLS:
            return (r, c)
        return None

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执色重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = RED if self.color_var.get() == "red" else BLUE
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.selected = None
        self.hint_moves = []
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """处理棋盘点击：选子 / 落子 / 换选"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return                       # AI 回合不接受点击
        cell = self.px_to_cell(event.x, event.y)
        if cell is None:
            return
        r, c = cell
        piece = self.game.board[r][c]
        # 已选中棋子且点击合法落点 → 落子
        if self.selected and (r, c) in self.hint_moves:
            fr, fc = self.selected
            self.selected = None
            self.hint_moves = []
            self.do_move(fr, fc, r, c)
            return
        # 点击己方棋子 → 选中并显示落点
        if piece is not None and piece[0] == self.game.current:
            self.selected = (r, c)
            self.hint_moves = self.game.legal_moves_from(r, c)
            self.draw()
            return
        # 其他点击 → 取消选中
        self.selected = None
        self.hint_moves = []
        self.draw()

    def do_move(self, fr, fc, tr, tc):
        """执行一次走子并推进回合"""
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
        """悔棋：人机模式撤两步（含 AI 的一步），双人模式撤一步"""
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
        """人机模式下轮到 AI 时延时自动走子"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 走子"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_color:
            return
        move = self.game.ai_move()
        if move is None:
            return
        (fr, fc), (tr, tc) = move
        status, _ = self.game.make_move(fr, fc, tr, tc)
        self.draw()
        self.update_status()
        if status == "over":
            self.show_result()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时走子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def color_name(self, side):
        return "红方" if side == RED else "蓝方"

    def update_status(self):
        """刷新状态栏：回合与手数"""
        g = self.game
        if g.game_over:
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.color_name(g.current)}回合"
        self.status_var.set(
            f"{turn_text}    第 {g.move_count} 手    "
            f"红吃 {g.captured[RED]} / 蓝吃 {g.captured[BLUE]}"
        )

    def show_result(self):
        """终局弹窗显示胜负与手数"""
        g = self.game
        result = f"{self.color_name(g.winner)}胜！"
        if self.vs_ai:
            result += " 你赢了！" if g.winner == self.player_color else " AI 获胜！"
        messagebox.showinfo("游戏结束", f"{result}\n共 {g.move_count} 手")

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘"""
        self.canvas.delete("all")
        self.draw_terrain()
        self.draw_grid()
        self.draw_pieces()
        self.draw_selection()
        self.draw_last_move()

    def _rect(self, r, c, **kw):
        x0 = MARGIN + c * CELL
        y0 = MARGIN + r * CELL
        return self.canvas.create_rectangle(x0, y0, x0 + CELL, y0 + CELL, **kw)

    def draw_terrain(self):
        """绘制河流、陷阱、兽穴底色"""
        for (r, c) in WATER:
            self._rect(r, c, fill=CLR_WATER, outline="")
        for side, traps in TRAPS.items():
            for (r, c) in traps:
                self._rect(r, c, fill=CLR_TRAP, outline="")
        for (r, c) in DENS:
            self._rect(r, c, fill=CLR_DEN, outline="")
        # 兽穴 / 陷阱文字标记
        for (r, c) in DENS:
            x, y = self.cell_center(r, c)
            self.canvas.create_text(x, y, text="穴", fill="#5D6D7E",
                                    font=(self.current_font[0], 11, "bold"))
        for traps in TRAPS.values():
            for (r, c) in traps:
                if self.game.board[r][c] is None:
                    x, y = self.cell_center(r, c)
                    self.canvas.create_text(x, y, text="阱", fill="#B9770E",
                                            font=(self.current_font[0], 11))

    def draw_grid(self):
        """绘制棋盘网格线"""
        for r in range(ROWS + 1):
            y = MARGIN + r * CELL
            self.canvas.create_line(MARGIN, y, MARGIN + COLS * CELL, y, fill=CLR_GRID)
        for c in range(COLS + 1):
            x = MARGIN + c * CELL
            self.canvas.create_line(x, MARGIN, x, MARGIN + ROWS * CELL, fill=CLR_GRID)

    def draw_pieces(self):
        """绘制所有棋子（圆形 + 汉字动物名，红蓝双色）"""
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.game.board[r][c]
                if piece is None:
                    continue
                side, rank = piece
                x, y = self.cell_center(r, c)
                if side == RED:
                    fill, edge = RED_FILL, RED_EDGE
                else:
                    fill, edge = BLUE_FILL, BLUE_EDGE
                self.canvas.create_oval(
                    x - PIECE_R, y - PIECE_R, x + PIECE_R, y + PIECE_R,
                    fill=fill, outline=edge, width=2
                )
                self.canvas.create_text(
                    x, y, text=ANIMAL_NAME[rank], fill="#FFFFFF",
                    font=(self.current_font[0], 16, "bold")
                )

    def draw_selection(self):
        """绘制选中高亮与合法落点提示"""
        if self.selected:
            r, c = self.selected
            x, y = self.cell_center(r, c)
            self.canvas.create_oval(
                x - PIECE_R - 3, y - PIECE_R - 3,
                x + PIECE_R + 3, y + PIECE_R + 3,
                outline="#F1C40F", width=3
            )
        for (r, c) in self.hint_moves:
            x, y = self.cell_center(r, c)
            if self.game.board[r][c] is not None:
                # 可吃子：红圈提示
                self.canvas.create_oval(
                    x - PIECE_R - 2, y - PIECE_R - 2,
                    x + PIECE_R + 2, y + PIECE_R + 2,
                    outline="#E74C3C", width=3
                )
            else:
                self.canvas.create_oval(
                    x - 6, y - 6, x + 6, y + 6,
                    fill="#27AE60", outline=""
                )

    def draw_last_move(self):
        """最后一手红角标记（起点与终点）"""
        if not self.game.last_move:
            return
        for (r, c) in self.game.last_move:
            x0 = MARGIN + c * CELL
            y0 = MARGIN + r * CELL
            self.canvas.create_rectangle(
                x0 + 2, y0 + 2, x0 + CELL - 2, y0 + CELL - 2,
                outline="#E67E22", width=2
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = JungleUI(root)
    if root.winfo_exists():
        root.mainloop()
