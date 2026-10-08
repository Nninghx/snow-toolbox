# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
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


class HexLogic:
    """六贯棋（Hex）游戏逻辑部分（纯状态与算法，不涉及界面）

    11×11 菱形（平行四边形）六角棋盘，黑先手：
    - 黑方连通上下两条对边（第 0 行 ↔ 第 size-1 行）获胜
    - 白方连通左右两条对边（第 0 列 ↔ 第 size-1 列）获胜
    - 棋盘每行相对上一行向右错开半格，故 6 个邻接方向为
      (1,0)=右下 / (1,-1)=左下 / (-1,0)=左上 / (-1,1)=右上 / (0,±1)=左右。
      由此一整列 (r 变、c 定) 经 (1,0) 步步相连，可连通上下。
    - 标准交换规则：黑第一手后，白方可选择交换（第一手子改归白方，
      原白方转为执黑继续走），交换机会仅一次
    - Hex 数学上已证明满盘时必有一方连通，不存在平局
    board[r][c] = EMPTY/BLACK/WHITE；着法为 (r, c)。
    """

    EMPTY, BLACK, WHITE = 0, 1, 2
    SIZE = 11
    AI_TIME_BUDGET = 2.0              # 单手 AI 思考时间预算（秒），防止界面长时间冻结
    AI_CANDIDATES = 24                # 每手 AI 评估的候选点数上限
    AI_SIMS = 24                      # 每个候选点的随机模拟局数
    # 菱形（每行右移半格）六角格的 6 个邻接方向
    DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))

    def __init__(self):
        self.reset()

    def reset(self):
        """重置为空盘，黑先手，交换窗口待黑第一手后开启"""
        size = self.SIZE
        self.size = size
        self.board = [[self.EMPTY] * size for _ in range(size)]
        self.current = self.BLACK
        self.winner = None            # 获胜方（Hex 无平局）
        self.win_chain = None         # 获胜连通链坐标列表（用于界面高亮）
        self.swap_used = False        # 交换机会是否已消耗
        self.swap_open = False        # 当前是否处于交换窗口（黑第一手后轮到白方）
        self.last_move = None
        self.move_count = 0
        self._snapshots = deque(maxlen=200)  # 悔棋快照
        self._record = True           # 模拟期间置 False，避免污染悔棋栈

    def opponent(self, player):
        return self.WHITE if player == self.BLACK else self.BLACK

    def in_board(self, r, c):
        return 0 <= r < self.size and 0 <= c < self.size

    def neighbors(self, r, c):
        """返回 (r,c) 的六邻域合法坐标"""
        for dr, dc in self.DIRS:
            nr, nc = r + dr, c + dc
            if self.in_board(nr, nc):
                yield (nr, nc)

    # ---- 胜负判定 ----

    def _connected(self, board, player):
        """判断 player 是否连通己方两条对边，连通则返回一条获胜链。

        黑：从第 0 行全部黑子出发 BFS，触达第 size-1 行即获胜；
        白：从第 0 列全部白子出发 BFS，触达第 size-1 列即获胜。
        """
        size = self.size
        vertical = player == self.BLACK
        sources = [(0, c) for c in range(size)] if vertical \
            else [(r, 0) for r in range(size)]
        parent = {}
        queue = deque()
        for s in sources:
            if board[s[0]][s[1]] == player:
                parent[s] = None
                queue.append(s)
        goal = size - 1
        reached = None
        while queue:
            p = queue.popleft()
            if (p[0] == goal if vertical else p[1] == goal):
                reached = p
                break
            for n in self.neighbors(*p):
                if n not in parent and board[n[0]][n[1]] == player:
                    parent[n] = p
                    queue.append(n)
        if reached is None:
            return None
        # 从触边点回溯到源边，得到获胜链
        chain = []
        cur = reached
        while cur is not None:
            chain.append(cur)
            cur = parent[cur]
        return chain

    def check_win(self, player):
        """检查 player 是否已连通获胜，是则记录获胜方与获胜链"""
        chain = self._connected(self.board, player)
        if chain:
            self.winner = player
            self.win_chain = chain
            return True
        return False

    # ---- 悔棋快照 ----

    def _snapshot(self):
        """返回当前局面的不可变快照元组（无副作用）"""
        return (
            [row[:] for row in self.board],
            self.current, self.winner, self.win_chain,
            self.swap_used, self.swap_open,
            self.last_move, self.move_count,
        )

    def _push_snapshot(self, snap):
        """将快照压入悔棋栈（仅对局记录模式）"""
        if self._record:
            self._snapshots.append(snap)

    def _restore(self, snap):
        (self.board, self.current, self.winner, self.win_chain,
         self.swap_used, self.swap_open, self.last_move, self.move_count) = snap

    def undo(self):
        """悔棋一步，返回实际撤销的步数"""
        if not self._snapshots:
            return 0
        self._restore(self._snapshots.pop())
        return 1

    def undo_two(self):
        """连撤两步（人机模式悔棋用），返回实际撤销步数"""
        n = self.undo()
        if self._snapshots:
            self._restore(self._snapshots.pop())
            n += 1
        return n

    # ---- 着法 ----

    def play(self, r, c):
        """落子并推进对局。

        返回 (状态, 落子方)：
        - "ok": 正常落子，已切换回合（可能同时判定获胜）
        - "invalid": 非法（越界/已占）或对局已结束
        """
        if self.winner is not None or not self.in_board(r, c) \
                or self.board[r][c] != self.EMPTY:
            return "invalid", None
        self._push_snapshot(self._snapshot())
        player = self.current
        was_swap_open = self.swap_open
        self.board[r][c] = player
        self.last_move = (r, c)
        self.move_count += 1
        # 白方在交换窗口内选择正常落子 → 放弃并消耗交换机会
        if was_swap_open:
            self.swap_used = True
        self.swap_open = False
        self.current = self.opponent(player)
        self.check_win(player)
        # 黑第一手后开启交换窗口（白方下一手可选择交换）
        if self.move_count == 1 and self.winner is None:
            self.swap_open = True
        return "ok", player

    def swap(self):
        """执行交换：第一手黑子改归白方，原白方转为执黑继续走。

        仅当处于交换窗口（黑第一手后、白尚未行棋）时合法。
        """
        if not self.swap_open or self.winner is not None \
                or self.move_count != 1 or not self.last_move:
            return False
        self._push_snapshot(self._snapshot())
        r, c = self.last_move
        self.board[r][c] = self.WHITE
        self.current = self.BLACK     # 原白方（现执黑）继续行棋
        self.swap_open = False
        self.swap_used = True
        return True

    def can_swap(self):
        """当前行棋方是否可以使用交换"""
        return self.swap_open and self.winner is None

    # ---- 蒙特卡洛随机模拟 AI ----

    def _edge_dist(self, r, c, player):
        """格子到 player 两条对边的归一化距离（0~1），用于候选点启发排序"""
        n = self.size - 1
        if player == self.BLACK:
            return (min(r, n - r) + 0.5 * min(c, n - c)) / n
        return (min(c, n - c) + 0.5 * min(r, n - r)) / n

    def _candidate_moves(self):
        """生成 AI 候选着点：按"距己方两对边距离和"启发排序截断前 N 个。

        中心格距离和最小（对己方通路贡献最大），天然优先。
        """
        player = self.current
        scored = []
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == self.EMPTY:
                    scored.append((self._edge_dist(r, c, player), r, c))
        if not scored:
            return []
        scored.sort(key=lambda t: (t[0], random.random()))
        return [(r, c) for _, r, c in scored[:self.AI_CANDIDATES]]

    def _immediate_win_cell(self, player):
        """返回 player 下一手即可连通获胜的空点，无则返回 None。

        逐个试填空点并检查连通（临时修改后立即还原，无副作用）。
        用于确定性识别"一步制胜"与"必须堵截"关键点，弥补随机模拟
        在棋盘稀疏时难以发现单点致命威胁的弱点。
        """
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] != self.EMPTY:
                    continue
                self.board[r][c] = player
                win = self._connected(self.board, player) is not None
                self.board[r][c] = self.EMPTY
                if win:
                    return (r, c)
        return None

    def _rollout(self, player):
        """从当前局面出发随机填满空点，返回连通获胜的一方。

        随机排列空点后交替填子，由 Hex 定理满盘必有一方连通。
        """
        empties = [(r, c) for r in range(self.size) for c in range(self.size)
                   if self.board[r][c] == self.EMPTY]
        random.shuffle(empties)
        board = [row[:] for row in self.board]
        # 统计各方已有子数：一方连通对边至少需 size 个子，未达阈值无需检查
        cnt = {self.BLACK: 0, self.WHITE: 0}
        for r in range(self.size):
            for c in range(self.size):
                if board[r][c] in cnt:
                    cnt[board[r][c]] += 1
        cur = player
        for (r, c) in empties:
            board[r][c] = cur
            cnt[cur] += 1
            if cnt[cur] >= self.size and self._connected(board, cur):
                return cur
            cur = self.opponent(cur)
        # 理论不可达（满盘必有胜者）；兜底双方各查一次
        for p in (self.BLACK, self.WHITE):
            if self._connected(board, p):
                return p
        return None

    def _simulate_move(self, r, c, sims):
        """虚拟落子 (r,c) 后做 sims 局随机模拟，返回 AI 胜率；
        非法着点返回 None。模拟期间关闭悔棋记录，结束后完整还原局面。"""
        player = self.current
        pre = self._snapshot()
        self._record = False
        try:
            status, _ = self.play(r, c)
            if status != "ok":
                return None
            if self.winner is not None:
                return 1.0            # 一步直接连通，必胜
            opp = self.current        # 落子后轮到对方行棋
            wins = done = 0
            for _ in range(sims):
                if self._rollout(opp) == player:
                    wins += 1
                done += 1
                # 提前放弃明显劣势的候选点
                if wins + (sims - done) < sims * 0.1:
                    break
        finally:
            self._record = True
            self._restore(pre)
        return wins / done if done else 0.0

    def ai_move(self):
        """蒙特卡洛随机模拟 AI：先确定性识别制胜/堵截关键点，否则对
        候选点逐一 rollout 估胜率选最高者。返回 (r, c)；无合法着点返回 None。
        """
        if self.winner is not None:
            return None
        player = self.current
        opp = self.opponent(player)
        # 1) 己方一手即连通，直接制胜
        win_cell = self._immediate_win_cell(player)
        if win_cell is not None:
            return win_cell
        # 2) 对方一手即连通，必须堵住唯一成点
        block_cell = self._immediate_win_cell(opp)
        if block_cell is not None:
            return block_cell
        # 3) 无即时制胜/威胁，蒙特卡洛模拟选点
        best_move, best_rate = None, -1.0
        deadline = time.time() + self.AI_TIME_BUDGET
        for (r, c) in self._candidate_moves():
            rate = self._simulate_move(r, c, self.AI_SIMS)
            if rate is None:
                continue
            if rate > best_rate:
                best_rate, best_move = rate, (r, c)
            # 已找到必胜点或超出时间预算则停止评估，直接采用当前最优
            if best_rate >= 1.0 or time.time() > deadline:
                break
        return best_move

    def ai_swap_decision(self):
        """AI 执白时的交换决策：评估交换后己方胜率，明显劣势才交换。

        返回 True 表示选择交换。仅应在交换窗口内调用。
        """
        if not self.can_swap():
            return False
        pre = self._snapshot()
        self._record = False
        try:
            self.swap()               # 交换后轮到 AI（现执黑）行棋
            wins = 0
            sims = 40
            for _ in range(sims):
                if self._rollout(self.current) == self.WHITE:
                    wins += 1
        finally:
            self._record = True
            self._restore(pre)
        return wins / sims < 0.45


# 棋盘绘制参数（尖顶六角形、每行右移半格的菱形布局）
HEX_R = 21                          # 六角格中心到上/下顶点距离（外接圆半径）
HEX_W = HEX_R * 1.7320508           # 格宽（左右两平边间距）= √3 × R
ROW_H = HEX_R * 1.5                 # 行距 = 1.5 × R
MARGIN = 30                         # 画布边距
BAND = 13                           # 四边目标色带宽度
_X0 = MARGIN + BAND + HEX_W * 0.5   # (0,0) 格心 x
_Y0 = MARGIN + BAND + HEX_R         # (0,0) 格心 y
CANVAS_W = int(_X0 + HEX_W * 10 + HEX_W * 0.5 * 10
               + HEX_W * 0.5 + BAND + MARGIN) + 2
CANVAS_H = int(_Y0 + ROW_H * 10 + HEX_R + BAND + MARGIN) + 2
BLACK_BAND = "#2B2B2B"              # 黑方目标色带（上下）
WHITE_BAND = "#EDEDED"              # 白方目标色带（左右）
CELL_FILL = "#EFD9A7"               # 空格底色（木纹黄）
CELL_EDGE = "#8B7355"               # 六角格描边


class HexUI(PDFToolBase):
    """六贯棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = HexLogic()
        self.vs_ai = True
        self.player_color = HexLogic.BLACK
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    # ---- 界面搭建 ----

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("六贯棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执色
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

        # 按钮区：新对局、悔棋、交换
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 6))
        self.btn_frame = btn_frame
        self.new_btn = ttk.Button(btn_frame, text="新对局", command=self.new_game,
                                  style='Custom.TButton')
        self.new_btn.pack(side=tk.LEFT)
        self.undo_btn = ttk.Button(btn_frame, text="悔棋", command=self.on_undo,
                                   style='Custom.TButton')
        self.undo_btn.pack(side=tk.LEFT, padx=6)
        self.swap_btn = ttk.Button(btn_frame, text="交换", command=self.on_swap,
                                   style='Custom.TButton')

        # 状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=CANVAS_W, height=CANVAS_H,
            bg="#E3C088", highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 几何参数与坐标转换 ----

    def to_px(self, r, c):
        """格子 (r,c) → 画布像素中心 (x,y)；菱形布局每行向右错开半个格宽"""
        x = _X0 + HEX_W * c + HEX_W * 0.5 * r
        y = _Y0 + ROW_H * r
        return x, y

    def px_to_board(self, x, y):
        """画布像素 → 最近格子中心；超出容差返回 None"""
        fy = (y - _Y0) / ROW_H
        r0 = int(round(fy))
        best = None
        best_d2 = None
        for r in range(max(0, r0 - 1), min(HexLogic.SIZE, r0 + 2)):
            fx = (x - _X0 - HEX_W * 0.5 * r) / HEX_W
            c0 = int(round(fx))
            for c in range(max(0, c0 - 1), min(HexLogic.SIZE, c0 + 2)):
                cx, cy = self.to_px(r, c)
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                if best_d2 is None or d2 < best_d2:
                    best_d2, best = d2, (r, c)
        if best is not None and best_d2 <= (HEX_W * 0.5 * 0.98) ** 2:
            return best
        return None

    def hex_points(self, x, y):
        """尖顶六角形的 6 个顶点坐标（上下两顶点 + 左右各两顶点）"""
        hw = HEX_W * 0.5
        hr = HEX_R * 0.5
        pts = [(x, y - HEX_R), (x + hw, y - hr), (x + hw, y + hr),
               (x, y + HEX_R), (x - hw, y + hr), (x - hw, y - hr)]
        return [v for p in pts for v in p]

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执色重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = HexLogic.BLACK if self.color_var.get() == "black" \
            else HexLogic.WHITE
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.update_buttons()
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """棋盘点击：对局中在空格落子"""
        if self.game.winner is not None:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return  # AI 回合不接受点击
        cell = self.px_to_board(event.x, event.y)
        if cell is None:
            return
        self.do_move(*cell)

    def do_move(self, r, c):
        """执行一次落子并推进回合；非法落点提示"""
        status, _ = self.game.play(r, c)
        if status == "invalid":
            self.status_var.set("此处不可落子（已被占用）")
            return
        self.after_move()

    def on_swap(self):
        """玩家点击交换按钮（仅交换窗口内可见）"""
        if not self.game.can_swap():
            return
        if self.vs_ai and self.game.current != self.player_color:
            return
        self.game.swap()
        self.after_move()

    def after_move(self):
        """落子/交换后的公共推进：检查终局，否则轮到 AI"""
        if self.game.winner is not None:
            self.draw()
            self.show_result()
            return
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_undo(self):
        """悔棋：人机模式一次撤销两步（AI + 玩家），双人一步"""
        if self.game.winner is not None:
            return
        self.cancel_ai_pending()
        if self.vs_ai:
            # 若上一手是玩家的（AI 尚未应答），撤一步即可
            if self.game.current != self.player_color:
                self.game.undo_two()
            else:
                self.game.undo()
        else:
            self.game.undo()
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动着子（含交换决策）"""
        self.update_buttons()
        if not self.vs_ai or self.game.winner is not None:
            return
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(400, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 着子：交换窗口内先决定是否交换，否则蒙特卡洛选点"""
        self.ai_pending_id = None
        if self.game.winner is not None or not self.vs_ai \
                or self.game.current == self.player_color:
            return  # 局面已变化（重开/切换模式），放弃本次着子
        if self.game.can_swap():
            if self.game.ai_swap_decision():
                self.game.swap()
                self.after_move()
                return
        move = self.game.ai_move()
        if move is None:
            return
        self.game.play(*move)
        self.after_move()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时着子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def color_name(self, player):
        return "黑方" if player == HexLogic.BLACK else "白方"

    def update_buttons(self):
        """按局面启用/隐藏按钮；交换按钮仅在人类玩家的交换窗口显示"""
        playing = self.game.winner is None
        self.undo_btn.config(state="normal" if playing else "disabled")
        show_swap = playing and self.game.can_swap() \
            and (not self.vs_ai or self.game.current == self.player_color)
        if show_swap:
            self.swap_btn.pack(side=tk.LEFT)
        else:
            self.swap_btn.pack_forget()

    def update_status(self):
        """刷新状态栏：回合、手数与交换提示"""
        g = self.game
        if g.winner is not None:
            self.status_var.set(f"对局结束：{self.color_name(g.winner)}连通获胜")
            return
        if self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.color_name(g.current)}回合"
        side_text = "（连上下）" if g.current == HexLogic.BLACK else "（连左右）"
        hint = "    可点击“交换”接管黑方第一手" \
            if g.can_swap() and (not self.vs_ai
                                 or g.current == self.player_color) else ""
        self.status_var.set(f"{turn_text}{side_text}    第 {g.move_count} 手{hint}")

    def show_result(self):
        """终局弹窗：获胜方与连通方向"""
        winner = self.game.winner
        goal = "连通上下两边" if winner == HexLogic.BLACK else "连通左右两边"
        text = f"{self.color_name(winner)}获胜！\n{goal}，共用 {self.game.move_count} 手。"
        if self.vs_ai:
            text += "\n你赢了！" if winner == self.player_color else "\nAI 获胜！"
        self.update_buttons()
        self.update_status()
        messagebox.showinfo("游戏结束", text)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：目标色带、六角格、棋子、最后一手、获胜链"""
        self.canvas.delete("all")
        self.draw_bands()
        self.draw_cells()
        self.draw_pieces()
        self.draw_last_move()
        self.draw_win_chain()

    def draw_bands(self):
        """绘制四边目标色带：黑方上下（水平边）、白方左右（斜边）"""
        n = HexLogic.SIZE - 1
        hw = HEX_W * 0.5
        # 上边（黑）：第 0 行各格上顶点连成的水平边
        x0, y0 = self.to_px(0, 0)
        xn, _ = self.to_px(0, n)
        self.canvas.create_line(x0 - hw, y0 - HEX_R - BAND * 0.5,
                                xn + hw, y0 - HEX_R - BAND * 0.5,
                                fill=BLACK_BAND, width=BAND)
        # 下边（黑）：第 n 行各格下顶点连成的水平边
        x0b, y0b = self.to_px(n, 0)
        xnb, _ = self.to_px(n, n)
        self.canvas.create_line(x0b - hw, y0b + HEX_R + BAND * 0.5,
                                xnb + hw, y0b + HEX_R + BAND * 0.5,
                                fill=BLACK_BAND, width=BAND)
        # 左边（白）：第 0 列各格左顶点连成的斜边
        pts = []
        for r in range(HexLogic.SIZE):
            x, y = self.to_px(r, 0)
            pts += [x - hw - BAND * 0.5, y]
        self.canvas.create_line(*pts, fill=WHITE_BAND, width=BAND)
        # 右边（白）：第 n 列各格右顶点连成的斜边
        pts = []
        for r in range(HexLogic.SIZE):
            x, y = self.to_px(r, n)
            pts += [x + hw + BAND * 0.5, y]
        self.canvas.create_line(*pts, fill=WHITE_BAND, width=BAND)

    def draw_cells(self):
        """绘制 121 个六角格"""
        for r in range(HexLogic.SIZE):
            for c in range(HexLogic.SIZE):
                x, y = self.to_px(r, c)
                self.canvas.create_polygon(
                    *self.hex_points(x, y),
                    fill=CELL_FILL, outline=CELL_EDGE, width=1)

    def draw_pieces(self):
        """绘制黑白棋子（六角格内圆形）"""
        pr = HEX_R * 0.62
        for r in range(HexLogic.SIZE):
            for c in range(HexLogic.SIZE):
                p = self.game.board[r][c]
                if p == HexLogic.EMPTY:
                    continue
                x, y = self.to_px(r, c)
                if p == HexLogic.BLACK:
                    fill, outline = "#1A1A1A", "#000000"
                else:
                    fill, outline = "#F8F8F8", "#A0A0A0"
                self.canvas.create_oval(
                    x - pr, y - pr, x + pr, y + pr,
                    fill=fill, outline=outline, width=1)

    def draw_last_move(self):
        """最后一手中心红点标记"""
        if not self.game.last_move or self.game.winner is not None:
            return
        r, c = self.game.last_move
        x, y = self.to_px(r, c)
        self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                                fill="#FF4040", outline="")

    def draw_win_chain(self):
        """获胜连通链金色高亮"""
        if not self.game.win_chain:
            return
        pr = HEX_R * 0.78
        for (r, c) in self.game.win_chain:
            x, y = self.to_px(r, c)
            self.canvas.create_oval(x - pr, y - pr, x + pr, y + pr,
                                    outline="#FFC800", width=3)


if __name__ == "__main__":
    root = tk.Tk()
    app = HexUI(root)
    if root.winfo_exists():
        root.mainloop()
