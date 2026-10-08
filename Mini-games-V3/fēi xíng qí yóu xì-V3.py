# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import math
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


# ============================ 棋盘几何常量 ============================
# 15×15 网格棋盘：四角为停机坪，十字形主航线 56 格，中心为终点
GRID = 15
CELL = 44          # 单元格像素
MARGIN = 10        # 画布边距
BOARD_PX = MARGIN * 2 + GRID * CELL  # 680

RED = 'red'
GREEN = 'green'
BLUE = 'blue'
ORANGE = 'orange'
PLAYERS = [RED, GREEN, BLUE, ORANGE]   # 固定回合顺序
PLAYER_NAME = {RED: '红方', GREEN: '绿方', BLUE: '蓝方', ORANGE: '橙方'}

# 颜色主题（参考截图配色）
COLOR_MAIN = {
    RED: '#D81E5B',
    GREEN: '#6DBE45',
    BLUE: '#5BC0EB',
    ORANGE: '#F39237',
}
COLOR_LIGHT = {         # 浅色（停机坪/支线底色）
    RED: '#F9C9D8',
    GREEN: '#DCF2CC',
    BLUE: '#D2EFFA',
    ORANGE: '#FCE3C2',
}
COLOR_DARK = {          # 深色（文字/描边）
    RED: '#A4123F',
    GREEN: '#3E8C22',
    BLUE: '#1F8AB8',
    ORANGE: '#C46A12',
}
BG_BOARD = '#FFFDE7'    # 棋盘米黄底色
GAS_COLOR = '#E1D6F2'   # 加油站格底色

# 主航线 56 格（顺时针，坐标为 (行, 列)）
LOOP = [
    (6, 0), (6, 1), (6, 2), (6, 3), (6, 4), (6, 5), (6, 6),
    (5, 6), (4, 6), (3, 6), (2, 6), (1, 6), (0, 6),
    (0, 7), (0, 8),
    (1, 8), (2, 8), (3, 8), (4, 8), (5, 8), (6, 8),
    (6, 9), (6, 10), (6, 11), (6, 12), (6, 13), (6, 14),
    (7, 14),
    (8, 14), (8, 13), (8, 12), (8, 11), (8, 10), (8, 9), (8, 8),
    (9, 8), (10, 8), (11, 8), (12, 8), (13, 8), (14, 8),
    (14, 7), (14, 6),
    (13, 6), (12, 6), (11, 6), (10, 6), (9, 6), (8, 6),
    (8, 5), (8, 4), (8, 3), (8, 2), (8, 1), (8, 0),
    (7, 0),
]
LOOP_N = len(LOOP)

# 四个加油站位于内圈拐角格，落在上面可瞬移到对角加油站
GAS_IDX = [6, 20, 34, 48]
GAS_PAIR = {6: 34, 34: 6, 20: 48, 48: 20}

# 每位玩家的起飞格、回家入口格、支线 6 格（从外到中心）
PLAYER_CFG = {
    GREEN:  dict(start=1, entry=53, home=[(7, 1), (7, 2), (7, 3), (7, 4), (7, 5), (7, 6)]),
    RED:    dict(start=15, entry=11, home=[(1, 7), (2, 7), (3, 7), (4, 7), (5, 7), (6, 7)]),
    BLUE:   dict(start=29, entry=25, home=[(7, 13), (7, 12), (7, 11), (7, 10), (7, 9), (7, 8)]),
    ORANGE: dict(start=43, entry=39, home=[(13, 7), (12, 7), (11, 7), (10, 7), (9, 7), (8, 7)]),
}
# 同色跳跃格：起飞格之后 4 格为己方色格，落在上面可前跳 4 格
COLOR_IDX = {p: [(cfg['start'] + k) % LOOP_N for k in range(1, 5)]
             for p, cfg in PLAYER_CFG.items()}

# 停机坪：区域左上角行列 + 4 个停机位所在格
HANGAR = {
    GREEN:  dict(r0=0, c0=0),
    RED:    dict(r0=0, c0=9),
    ORANGE: dict(r0=9, c0=0),
    BLUE:   dict(r0=9, c0=9),
}
PAD_CELLS = [(1, 1), (1, 3), (3, 1), (3, 3)]  # 6×6 区域内 4 个停机位


def cell_center(r, c):
    """格 (r,c) 的像素中心"""
    return MARGIN + c * CELL + CELL / 2, MARGIN + r * CELL + CELL / 2


# ============================ 游戏逻辑 ============================

class Plane:
    """一架飞机：zone ∈ hangar/loop/home/goal"""

    def __init__(self, owner, idx):
        self.owner = owner
        self.idx = idx            # 停机位编号 0-3
        self.zone = 'hangar'
        self.loop_i = None        # zone=loop 时的主航线格号
        self.home_j = None        # zone=home 时的支线格号 0-5


class FlyingChessLogic:
    """飞行棋纯逻辑：棋盘状态、移动合法性、特殊格效果、AI 决策"""

    SIXES_LIMIT = 3   # 同一回合连续掷出三次 6 点作废

    def __init__(self):
        self.reset(PLAYERS)

    def reset(self, players):
        self.players = list(players)
        self.planes = {p: [Plane(p, i) for i in range(4)] for p in self.players}
        self.turn = 0
        self.dice = None
        self.rolled = False       # 当前回合是否已掷骰
        self.six_count = 0
        self.winner = None
        self.finished = {p: 0 for p in self.players}   # 已抵达终点飞机数

    # ---- 基础查询 ----

    @property
    def current(self):
        return self.players[self.turn % len(self.players)]

    def plane_cell(self, plane):
        """飞机当前所在格 (r,c)；停机坪/终点返回 None"""
        if plane.zone == 'loop':
            return LOOP[plane.loop_i]
        if plane.zone == 'home':
            return PLAYER_CFG[plane.owner]['home'][plane.home_j]
        return None

    def occupants(self):
        """按格汇总飞机，用于叠机偏移绘制"""
        table = {}
        for p in self.players:
            for pl in self.planes[p]:
                cell = self.plane_cell(pl)
                if cell:
                    table.setdefault(cell, []).append(pl)
        return table

    # ---- 移动计算 ----

    def _advance_loop(self, plane, loop_i, steps):
        """从主航线 loop_i 前进 steps 格；越过回家入口则折入支线/终点"""
        entry = PLAYER_CFG[plane.owner]['entry']
        dist = (entry - loop_i) % LOOP_N
        if steps <= dist:
            return ('loop', (loop_i + steps) % LOOP_N, None)
        over = steps - dist
        if over <= 6:
            return ('home', None, over - 1)
        if over == 7:
            return ('goal', None, None)
        return None   # 超过终点所需点数，不可移动

    def raw_target(self, plane, steps):
        """不含特殊格效果的落点；None 表示不可移动"""
        if plane.zone == 'hangar':
            if steps == 6:
                return ('loop', PLAYER_CFG[plane.owner]['start'], None)
            return None
        if plane.zone == 'loop':
            return self._advance_loop(plane, plane.loop_i, steps)
        if plane.zone == 'home':
            j = plane.home_j + steps
            if j <= 5:
                return ('home', None, j)
            if j == 6:
                return ('goal', None, None)
            return None
        return None

    def resolve_target(self, plane, target):
        """应用同色跳跃 / 加油站瞬移（单次生效不连锁），返回 (落点, 事件)"""
        events = []
        zone, loop_i, home_j = target
        if zone == 'loop':
            if loop_i in COLOR_IDX[plane.owner]:
                loop_i = (loop_i + 4) % LOOP_N
                events.append('jump')
            elif loop_i in GAS_IDX:
                loop_i = GAS_PAIR[loop_i]
                events.append('gas')
        return (zone, loop_i, home_j), events

    def can_move(self, plane, steps):
        """该飞机在给定骰子点数下是否可动"""
        if self.winner or not self.rolled or steps is None:
            return False
        if plane.owner != self.current or plane.zone == 'goal':
            return False
        return self.raw_target(plane, steps) is not None

    def movable_planes(self):
        return [pl for pl in self.planes[self.current] if self.can_move(pl, self.dice)]

    def apply_move(self, plane, steps):
        """结算移动，返回 (事件列表, 是否获得再掷权)；None 表示不可移动"""
        target = self.raw_target(plane, steps)
        if target is None:
            return None
        (zone, loop_i, home_j), events = self.resolve_target(plane, target)
        if plane.zone == 'hangar':
            events.append('takeoff')

        plane.zone, plane.loop_i, plane.home_j = zone, loop_i, home_j
        if zone == 'goal':
            self.finished[plane.owner] += 1
            events.append('goal')
            if self.finished[plane.owner] == 4:
                self.winner = plane.owner

        # 主航线撞机：敌机停在落点格则撞回停机坪
        if zone == 'loop':
            for other in self._planes_at_loop(loop_i):
                if other.owner != plane.owner:
                    other.zone, other.loop_i, other.home_j = 'hangar', None, None
                    events.append('capture')

        extra = ('capture' in events) or ('goal' in events) or steps == 6
        return events, extra

    def _planes_at_loop(self, loop_i):
        return [pl for p in self.players for pl in self.planes[p]
                if pl.zone == 'loop' and pl.loop_i == loop_i]

    # ---- 回合流程 ----

    def roll(self):
        """掷骰，返回 (点数, 是否因三连 6 作废回合)"""
        self.dice = random.randint(1, 6)
        if self.dice == 6:
            self.six_count += 1
            if self.six_count >= self.SIXES_LIMIT:
                return self.dice, True
        self.rolled = True
        return self.dice, False

    def pass_turn(self):
        """结束当前回合并轮到下一位玩家"""
        self.rolled = False
        self.dice = None
        self.six_count = 0
        self.turn += 1

    # ---- AI 决策 ----

    def ai_choose(self):
        """启发式选机：撞机 > 进终点 > 起飞 > 加油站/跳跃 > 靠前推进"""
        best, best_score = None, -1e9
        for pl in self.planes[self.current]:
            if not self.can_move(pl, self.dice):
                continue
            target, events = self.resolve_target(self.raw_target(pl, self.dice))
            score = self.dice + random.uniform(0, 5)
            if 'capture' in events:
                score += 60
            if 'goal' in events:
                score += 55
            if 'takeoff' in events:
                score += 40
            if 'gas' in events:
                score += 30
            if 'jump' in events:
                score += 22
            if target[0] == 'home':
                score += 18
            score += self._progress(pl) * 0.3
            if score > best_score:
                best_score, best = score, pl
        return best

    def _progress(self, plane):
        """粗略进度值，供 AI 评估"""
        if plane.zone == 'hangar':
            return 0
        if plane.zone == 'loop':
            return (plane.loop_i - PLAYER_CFG[plane.owner]['start']) % LOOP_N
        if plane.zone == 'home':
            return LOOP_N + plane.home_j
        return LOOP_N + 10


# ============================ 界面 ============================

class FlyingChessUI(PDFToolBase):
    """飞行棋游戏界面部分"""

    STEP_DELAY = 110      # 飞行动画每格间隔 ms
    AI_DELAY = 700        # AI 思考延时 ms

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = FlyingChessLogic()
        self.seat_vars = {}       # 玩家颜色 → StringVar('player'/'ai')
        self.pending_id = None    # 可取消的 after 延时任务
        self.animating = False
        self.anim_plane = None    # 动画中暂不绘制的移动飞机
        self.setup_ui()
        self.new_game()

    # ---- 界面搭建 ----

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("飞行棋游戏")
        self.root.resizable(False, False)
        font_family = self.current_font[0]
        self.font_family = font_family

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 左侧：棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_PX, height=BOARD_PX,
            bg=BG_BOARD, highlightthickness=1, highlightbackground="#B8A87A"
        )
        self.canvas.pack(side=tk.LEFT)
        self.canvas.bind("<Button-1>", self.on_click)

        # 右侧：控制面板
        panel = ttk.Frame(main_frame, padding=(12, 0, 0, 0))
        panel.pack(side=tk.LEFT, fill=tk.Y)

        # 玩家设置
        seat_frame = ttk.LabelFrame(panel, text="玩家设置（改后自动重开）", padding="8")
        seat_frame.pack(fill=tk.X, pady=(0, 8))
        for color in PLAYERS:
            row = ttk.Frame(seat_frame)
            row.pack(fill=tk.X, pady=2)
            tk.Label(row, text="●", fg=COLOR_MAIN[color],
                     font=(font_family, 14)).pack(side=tk.LEFT)
            ttk.Label(row, text=PLAYER_NAME[color]).pack(side=tk.LEFT, padx=(4, 8))
            var = tk.StringVar(value='玩家' if color in (RED, BLUE) else '电脑')
            self.seat_vars[color] = var
            combo = ttk.Combobox(row, textvariable=var, width=6, state="readonly",
                                 values=["玩家", "电脑"], font=(font_family, 9))
            combo.pack(side=tk.RIGHT)
            combo.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        # 骰子区
        dice_frame = ttk.LabelFrame(panel, text="骰子", padding="8")
        dice_frame.pack(fill=tk.X, pady=(0, 8))
        self.dice_var = tk.StringVar(value="–")
        tk.Label(dice_frame, textvariable=self.dice_var, font=(font_family, 44),
                 fg="#333333").pack()
        self.roll_btn = ttk.Button(dice_frame, text="投 骰", command=self.on_roll,
                                   style='Custom.TButton')
        self.roll_btn.pack(fill=tk.X, pady=(4, 0))

        # 状态区
        status_frame = ttk.LabelFrame(panel, text="状态", padding="8")
        status_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        self.turn_var = tk.StringVar(value="")
        tk.Label(status_frame, textvariable=self.turn_var,
                 font=(font_family, 13, "bold")).pack(anchor="w")
        self.msg_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.msg_var, wraplength=170,
                  justify=tk.LEFT, font=(font_family, 9)).pack(anchor="w", pady=(6, 0))

        # 按钮区
        btn_frame = ttk.Frame(panel)
        btn_frame.pack(fill=tk.X)
        ttk.Button(btn_frame, text="跳过回合", command=self.on_pass,
                   style='Custom.TButton').pack(side=tk.LEFT, expand=True,
                                                fill=tk.X, padx=(0, 4))
        ttk.Button(btn_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT, expand=True,
                                                fill=tk.X, padx=(4, 0))
        ttk.Button(panel, text="游戏规则", command=self.show_rules,
                   style='Custom.TButton').pack(fill=tk.X, pady=(8, 0))

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    def show_rules(self):
        """弹窗显示规则说明"""
        messagebox.showinfo(
            "飞行棋规则",
            "1. 每人 4 架飞机，掷出 6 点才能从停机坪起飞。\n"
            "2. 飞机绕主航线飞行一圈后进入同色支线，\n"
            "   抵达中心终点需恰好点数，超出则不能移动。\n"
            "3. 掷 6 点、撞落敌机、抵达终点均可再掷一次。\n"
            "4. 落在己方同色格可前跳 4 格；\n"
            "   落在紫色加油站格可瞬移到对角加油站。\n"
            "5. 同一回合连续掷出三个 6 点，回合作废。\n"
            "6. 不同颜色飞机同格时，敌机被撞回停机坪。\n"
            "7. 率先让全部 4 架飞机抵达终点者获胜。",
        )

    # ---- 游戏流程 ----

    def is_ai(self, color):
        return self.seat_vars[color].get() == '电脑'

    def new_game(self):
        """按当前玩家设置重开一局"""
        self.cancel_pending()
        self.animating = False
        self.anim_plane = None
        self.game.reset(PLAYERS)
        self.dice_var.set("–")
        self.msg_var.set("点击“投骰”开始游戏")
        self.begin_turn()

    def begin_turn(self):
        """回合开始：刷新提示，AI 自动掷骰"""
        if self.game.winner:
            self.turn_var.set("游戏结束")
            self.roll_btn.config(state=tk.DISABLED)
            self.draw()
            return
        cur = self.game.current
        self.turn_var.set(f"轮到 {PLAYER_NAME[cur]}")
        self.draw()
        if self.is_ai(cur):
            self.roll_btn.config(state=tk.DISABLED)
            self.pending_id = self.root.after(self.AI_DELAY, self.ai_turn)
        else:
            self.roll_btn.config(state=tk.NORMAL)

    def on_roll(self):
        """人类玩家掷骰"""
        if self.animating or self.game.rolled or self.game.winner:
            return
        if self.is_ai(self.game.current):
            return
        self.do_roll_and_act(is_ai=False)

    def ai_turn(self):
        """AI 回合：自动掷骰并选机移动"""
        self.pending_id = None
        if self.game.winner or self.game.rolled or self.animating:
            return
        self.do_roll_and_act(is_ai=True)

    def do_roll_and_act(self, is_ai):
        """掷骰后按可动情况分流：作废/无子可动/行动"""
        cur = self.game.current
        dice, busted = self.game.roll()
        self.dice_var.set(str(dice))
        if busted:
            self.msg_var.set(f"{PLAYER_NAME[cur]} 连续三次 6 点，回合作废")
            self.draw()
            self.pending_id = self.root.after(900, self._advance)
            return
        movable = self.game.movable_planes()
        if not movable:
            self.msg_var.set(f"掷出 {dice} 点，无飞机可动")
            self.draw()
            self.pending_id = self.root.after(900, self._advance)
            return
        if is_ai:
            self.msg_var.set(f"{PLAYER_NAME[cur]} 掷出 {dice} 点")
            plane = self.game.ai_choose()
            self.start_move(plane)
        else:
            self.msg_var.set(f"掷出 {dice} 点，点击高亮飞机移动")
            self.draw()   # 高亮可动飞机

    def on_pass(self):
        """手动跳过回合"""
        if self.animating or not self.game.rolled or self.game.winner:
            return
        if self.is_ai(self.game.current):
            return
        self.cancel_pending()
        self._advance()

    def _advance(self):
        """结束回合并推进"""
        self.pending_id = None
        if self.game.winner:
            self.show_winner()
            return
        self.game.pass_turn()
        self.begin_turn()

    # ---- 移动与动画 ----

    def start_move(self, plane):
        """逐格动画展示飞行路径，落定后结算"""
        self.animating = True
        self.roll_btn.config(state=tk.DISABLED)
        seq = self._flight_sequence(plane, self.game.dice)
        self.anim_plane = plane
        self._anim_tick(seq, 0)

    def _flight_sequence(self, plane, steps):
        """重现移动规则生成途经格序列（含跳跃/瞬移展示帧）"""
        cfg = PLAYER_CFG[plane.owner]
        seq = []
        if plane.zone == 'hangar':
            return [LOOP[cfg['start']]]
        if plane.zone == 'loop':
            entry = cfg['entry']
            dist = (entry - plane.loop_i) % LOOP_N
            if steps <= dist:
                for s in range(1, steps + 1):
                    seq.append(LOOP[(plane.loop_i + s) % LOOP_N])
                landed = (plane.loop_i + steps) % LOOP_N
                if landed in COLOR_IDX[plane.owner]:
                    seq.append(LOOP[(landed + 4) % LOOP_N])       # 同色跳跃
                elif landed in GAS_IDX:
                    seq.append(LOOP[GAS_PAIR[landed]])            # 加油站瞬移
            else:
                for s in range(1, dist + 1):
                    seq.append(LOOP[(plane.loop_i + s) % LOOP_N])
                over = steps - dist
                for j in range(min(over, 6) - 1):
                    seq.append(cfg['home'][j])
                if over >= 6:
                    seq.append((7, 7))    # 终点
        elif plane.zone == 'home':
            for s in range(1, steps + 1):
                j = plane.home_j + s
                seq.append(cfg['home'][j] if j <= 5 else (7, 7))
        return seq

    def _anim_tick(self, seq, i):
        """动画帧：在第 i 个途经格绘制幽灵飞机"""
        self.draw()
        if i < len(seq):
            cx, cy = cell_center(*seq[i])
            self._plane_icon(cx, cy, self.anim_plane.owner, False)
            self.pending_id = self.root.after(self.STEP_DELAY,
                                              lambda: self._anim_tick(seq, i + 1))
            return
        self.pending_id = None
        self.animating = False
        plane = self.anim_plane
        self.anim_plane = None
        self.execute_move(plane)

    def execute_move(self, plane):
        """结算移动结果并决定再掷/换手"""
        steps = self.game.dice
        result = self.game.apply_move(plane, steps)
        if result is None:
            self.roll_btn.config(state=tk.NORMAL)
            return
        events, extra = result
        msgs = []
        if 'takeoff' in events:
            msgs.append("起飞！")
        if 'jump' in events:
            msgs.append("同色格跳跃")
        if 'gas' in events:
            msgs.append("加油站瞬移")
        if 'capture' in events:
            msgs.append("撞落敌机！")
        if 'goal' in events:
            msgs.append("一架飞机抵达终点")
        self.draw()
        if self.game.winner:
            self.msg_var.set("；".join(msgs))
            self.turn_var.set("游戏结束")
            self.pending_id = self.root.after(400, self.show_winner)
            return
        if extra:
            cur = self.game.current
            self.msg_var.set("；".join(msgs) + " → 再掷一次")
            self.game.rolled = False
            self.game.dice = None
            self.dice_var.set("–")
            if self.is_ai(cur):
                self.pending_id = self.root.after(self.AI_DELAY, self.ai_turn)
            else:
                self.roll_btn.config(state=tk.NORMAL)
        else:
            self.msg_var.set("；".join(msgs) or "移动完成")
            self.pending_id = self.root.after(650, self._advance)

    def show_winner(self):
        """终局弹窗"""
        self.pending_id = None
        w = self.game.winner
        if not w:
            return
        self.draw()
        who = "电脑" if self.is_ai(w) else "玩家"
        messagebox.showinfo("游戏结束", f"{PLAYER_NAME[w]}（{who}）获胜！")

    def cancel_pending(self):
        """取消尚未执行的延时任务"""
        if self.pending_id is not None:
            self.root.after_cancel(self.pending_id)
            self.pending_id = None

    # ---- 交互 ----

    def on_click(self, event):
        """人类回合点击高亮飞机执行移动"""
        if self.animating or self.game.winner or not self.game.rolled:
            return
        if self.is_ai(self.game.current):
            return
        for pl in self.game.movable_planes():
            cell = self.game.plane_cell(pl)
            if cell is None:  # 停机坪中的飞机
                info = HANGAR[pl.owner]
                pr, pc = PAD_CELLS[pl.idx]
                cx, cy = cell_center(info['r0'] + pr, info['c0'] + pc)
                if (event.x - cx) ** 2 + (event.y - cy) ** 2 <= 24 ** 2:
                    self.start_move(pl)
                    return
            else:
                cx, cy = cell_center(*cell)
                if abs(event.x - cx) <= CELL / 2 and abs(event.y - cy) <= CELL / 2:
                    self.start_move(pl)
                    return

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘与飞机"""
        self.canvas.delete("all")
        self._draw_hangars()
        self._draw_loop()
        self._draw_homes()
        self._draw_center()
        self._draw_planes()

    def _rect(self, r, c, pad=2, **kw):
        """在格 (r,c) 内绘制矩形"""
        x = MARGIN + c * CELL + pad
        y = MARGIN + r * CELL + pad
        self.canvas.create_rectangle(x, y, x + CELL - pad * 2, y + CELL - pad * 2, **kw)

    def _draw_loop(self):
        """主航线格：起飞格/同色格/加油站/普通格"""
        start_of_idx = {cfg['start']: p for p, cfg in PLAYER_CFG.items()}
        owner_of_idx = {i: p for p, idxs in COLOR_IDX.items() for i in idxs}
        for i, (r, c) in enumerate(LOOP):
            if i in start_of_idx:
                p = start_of_idx[i]
                self._rect(r, c, fill=COLOR_MAIN[p], outline="#C9B98C", width=1)
                cx, cy = cell_center(r, c)
                self.canvas.create_text(cx, cy, text="✈", fill="white",
                                        font=(self.font_family, 12))
            elif i in owner_of_idx:
                p = owner_of_idx[i]
                self._rect(r, c, fill=COLOR_MAIN[p], outline="#C9B98C", width=1)
                cx, cy = cell_center(r, c)
                self.canvas.create_oval(cx - 6, cy - 6, cx + 6, cy + 6,
                                        fill="white", outline=COLOR_DARK[p], tags=0)
            elif i in GAS_IDX:
                self._rect(r, c, fill=GAS_COLOR, outline="#9B7FC4", width=2)
                cx, cy = cell_center(r, c)
                self.canvas.create_text(cx, cy, text="站", fill="#6A4E9C",
                                        font=(self.font_family, 11, "bold"))
            else:
                self._rect(r, c, fill="white", outline="#C9B98C", width=1)
                cx, cy = cell_center(r, c)
                self.canvas.create_oval(cx - 6, cy - 6, cx + 6, cy + 6,
                                        fill="#F3EAD0", outline="#D8CB9F")

    def _draw_homes(self):
        """支线（回家通道）与入口虚线箭头"""
        for p, cfg in PLAYER_CFG.items():
            for (r, c) in cfg['home']:
                self._rect(r, c, fill=COLOR_LIGHT[p], outline=COLOR_MAIN[p], width=2)
            er, ec = LOOP[cfg['entry']]
            hr, hc = cfg['home'][0]
            x1, y1 = cell_center(er, ec)
            x2, y2 = cell_center(hr, hc)
            self.canvas.create_line(x1, y1, x2, y2, fill=COLOR_DARK[p],
                                    width=2, arrow=tk.LAST, dash=(4, 3))

    def _draw_center(self):
        """中心终点：四条彩色箭头由支线末端指向中心，不遮挡四角加油站格"""
        c0 = MARGIN + 7 * CELL          # 中心格左上
        c1 = MARGIN + 8 * CELL          # 中心格右下
        m6 = MARGIN + 6 * CELL
        m9 = MARGIN + 9 * CELL
        cx, cy = cell_center(7, 7)
        # 红：上格 (6,7) 向下指；绿：左格 (7,6) 向右指；
        # 蓝：右格 (7,8) 向左指；橙：下格 (8,7) 向上指
        self.canvas.create_polygon(c0, m6, c1, m6, c1, c0, cx, cy, c0, c0,
                                   fill=COLOR_MAIN[RED])
        self.canvas.create_polygon(m6, c0, m6, c1, c0, c1, cx, cy, c0, c0,
                                   fill=COLOR_MAIN[GREEN])
        self.canvas.create_polygon(m9, c0, m9, c1, c1, c1, cx, cy, c1, c0,
                                   fill=COLOR_MAIN[BLUE])
        self.canvas.create_polygon(c0, m9, c1, m9, c1, c1, cx, cy, c0, c1,
                                   fill=COLOR_MAIN[ORANGE])
        self.canvas.create_oval(cx - 12, cy - 12, cx + 12, cy + 12,
                                fill="white", outline="#8A8A8A", width=2)
        self.canvas.create_text(cx, cy, text="终", fill="#C0392B",
                                font=(self.font_family, 11, "bold"))

    def _draw_hangars(self):
        """四角停机坪：浅色底 + 4 个停机位圆圈，当前玩家显示“请投骰”"""
        cur = self.game.current
        for p, info in HANGAR.items():
            r0, c0 = info['r0'], info['c0']
            x = MARGIN + c0 * CELL + 4
            y = MARGIN + r0 * CELL + 4
            x2 = MARGIN + (c0 + 6) * CELL - 4
            y2 = MARGIN + (r0 + 6) * CELL - 4
            self.canvas.create_rectangle(x, y, x2, y2, fill=COLOR_LIGHT[p],
                                         outline=COLOR_MAIN[p], width=3)
            self.canvas.create_text(x + 34, y + 14, text=PLAYER_NAME[p],
                                    fill=COLOR_DARK[p],
                                    font=(self.font_family, 11, "bold"))
            if p == cur and not self.game.winner:
                self.canvas.create_text((x + x2) / 2, y2 - 14, text="请投骰",
                                        fill=COLOR_DARK[p],
                                        font=(self.font_family, 11, "bold"))
            for (pr, pc) in PAD_CELLS:
                cx, cy = cell_center(r0 + pr, c0 + pc)
                self.canvas.create_oval(cx - 20, cy - 20, cx + 20, cy + 20,
                                        fill="white", outline=COLOR_MAIN[p], width=2)

    def _draw_planes(self):
        """绘制所有飞机；人类回合可动飞机加高亮圈"""
        movable = set()
        if (self.game.rolled and not self.game.winner
                and not self.is_ai(self.game.current)):
            movable = {id(pl) for pl in self.game.movable_planes()}
        table = self.game.occupants()
        for p in self.game.players:
            for pl in self.game.planes[p]:
                if pl is self.anim_plane:
                    continue    # 动画中的飞机由幽灵帧绘制
                if pl.zone == 'goal':
                    self._draw_goal_plane(pl)
                    continue
                if pl.zone == 'hangar':
                    info = HANGAR[p]
                    pr, pc = PAD_CELLS[pl.idx]
                    cx, cy = cell_center(info['r0'] + pr, info['c0'] + pc)
                    self._plane_icon(cx, cy, p, id(pl) in movable)
                    continue
                cell = self.game.plane_cell(pl)
                cx, cy = cell_center(*cell)
                stack = table[cell]
                if len(stack) > 1:    # 叠机绕圈偏移
                    k = stack.index(pl)
                    ang = math.radians(k * (360 / len(stack)))
                    cx += 9 * math.cos(ang)
                    cy += 9 * math.sin(ang)
                self._plane_icon(cx, cy, p, id(pl) in movable)

    def _draw_goal_plane(self, pl):
        """抵达终点的飞机沿中心三角方向缩小排列"""
        base_angle = {RED: 270, GREEN: 180, ORANGE: 90, BLUE: 0}[pl.owner]
        k = self.game.planes[pl.owner].index(pl)
        cx, cy = cell_center(7, 7)
        ang = math.radians(base_angle + (k - 1.5) * 16)
        x = cx + 30 * math.cos(ang)
        y = cy + 30 * math.sin(ang)
        self._plane_icon(x, y, pl.owner, False, scale=0.55)

    def _plane_icon(self, cx, cy, color, highlight, scale=1.0):
        """圆形底 + 飞机符号；highlight 为可动提示圈"""
        r = 14 * scale
        if highlight:
            self.canvas.create_oval(cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5,
                                    outline="#FF3B30", width=3, stipple='gray50')
        self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                fill=COLOR_MAIN[color], outline=COLOR_DARK[color], width=2)
        self.canvas.create_text(cx, cy, text="✈", fill="white",
                                font=(self.font_family, max(8, int(15 * scale))))


if __name__ == "__main__":
    root = tk.Tk()
    app = FlyingChessUI(root)
    if root.winfo_exists():
        root.mainloop()
