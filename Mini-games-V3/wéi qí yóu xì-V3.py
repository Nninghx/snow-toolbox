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


class WeiqiLogic:
    """围棋游戏逻辑部分（纯状态与算法，不涉及界面）

    支持 9/13/19 路棋盘，黑先手，中国规则：
    - 气尽提子（先提对方，再判己方自尽，禁自杀）
    - 禁全局同形（位置性超级劫，用棋盘散列历史判定）
    - 双方连续虚手终局，终局后可标记死子再数子
    - 数子法：己方活子 + 己方围住的空点，黑贴 3¾ 子（3.75）
    board[r][c] = EMPTY/BLACK/WHITE；着法为 (r, c)。
    """

    EMPTY, BLACK, WHITE = 0, 1, 2
    KOMI = 3.75                       # 中国规则黑贴 3¾ 子
    AI_TIME_BUDGET = 2.0              # 单手 AI 思考时间预算（秒），防止界面长时间冻结

    def __init__(self, size=9):
        self.reset(size)

    def reset(self, size=9):
        """按指定规格重置为空盘，黑先手"""
        self.size = size
        self.board = [[self.EMPTY] * size for _ in range(size)]
        self.current = self.BLACK
        self.pass_count = 0           # 连续虚手次数，落子后清零
        self.game_over = False        # 双虚手终局（进入数子阶段）
        self.captured = {self.BLACK: 0, self.WHITE: 0}  # 各方提掉的子数
        self.last_move = None
        self.move_count = 0
        self.history = {self._hash()}  # 出现过的局面散列（禁全局同形）
        self._snapshots = deque(maxlen=200)  # 悔棋快照
        self._record = True          # 模拟期间置 False，避免污染悔棋栈
        self.ai_sim_counts = {9: (24, 48), 13: (18, 26), 19: (16, 12)}

    def _hash(self):
        """当前棋盘局面的散列（用于超级劫判定）"""
        return hash(bytes(v for row in self.board for v in row))

    def opponent(self, player):
        return self.WHITE if player == self.BLACK else self.BLACK

    def in_board(self, r, c):
        return 0 <= r < self.size and 0 <= c < self.size

    def neighbors(self, r, c):
        """返回 (r,c) 的四邻域合法坐标"""
        if r > 0:
            yield (r - 1, c)
        if r + 1 < self.size:
            yield (r + 1, c)
        if c > 0:
            yield (r, c - 1)
        if c + 1 < self.size:
            yield (r, c + 1)

    def get_group(self, r, c):
        """洪水填充返回 (r,c) 所在棋块的坐标集合与气点集合"""
        color = self.board[r][c]
        if color == self.EMPTY:
            return set(), set()
        group, liberties, stack = set(), set(), [(r, c)]
        while stack:
            pr, pc = stack.pop()
            if (pr, pc) in group:
                continue
            group.add((pr, pc))
            for nr, nc in self.neighbors(pr, pc):
                v = self.board[nr][nc]
                if v == self.EMPTY:
                    liberties.add((nr, nc))
                elif v == color and (nr, nc) not in group:
                    stack.append((nr, nc))
        return group, liberties

    def _snapshot(self):
        """返回当前局面的不可变快照元组（无副作用）"""
        return (
            [row[:] for row in self.board],
            self.current, self.pass_count, self.game_over,
            dict(self.captured), self.last_move, self.move_count,
            set(self.history),
        )

    def _push_snapshot(self, snap):
        """将快照压入悔棋栈（仅对局记录模式）"""
        if self._record:
            self._snapshots.append(snap)

    def play(self, r, c):
        """落子并推进对局。

        返回 (状态, 落子方)：
        - "ok": 正常落子（可能含提子），已切换回合
        - "invalid": 非法（越界/已占/自尽/全局同形）或对局已结束
        """
        if self.game_over or not self.in_board(r, c) \
                or self.board[r][c] != self.EMPTY:
            return "invalid", None
        pre = self._snapshot()          # 落子前快照，仅着法合法时才入栈
        player = self.current
        opp = self.opponent(player)
        self.board[r][c] = player
        # 先提取相邻气尽的对方棋块
        removed = []
        for nr, nc in self.neighbors(r, c):
            if self.board[nr][nc] == opp:
                group, libs = self.get_group(nr, nc)
                if not libs:
                    removed.extend(group)
        for gr, gc in removed:
            self.board[gr][gc] = self.EMPTY
        if removed:
            removed = set(removed)
        # 无提子时己方气尽 → 自杀，非法
        if not removed:
            _, my_libs = self.get_group(r, c)
            if not my_libs:
                self.board[r][c] = self.EMPTY
                return "invalid", None
        # 禁全局同形：新局面此前出现过（含打劫还原）则非法
        h = self._hash()
        if h in self.history:
            self.board[r][c] = self.EMPTY
            for gr, gc in removed:
                self.board[gr][gc] = opp
            return "invalid", None
        self._push_snapshot(pre)
        self.history.add(h)
        self.captured[player] += len(removed)
        self.last_move = (r, c)
        self.move_count += 1
        self.pass_count = 0
        self.current = opp
        return "ok", player

    def pass_move(self):
        """虚手；双方连续虚手则终局进入数子阶段"""
        if self.game_over:
            return False
        self._push_snapshot(self._snapshot())
        self.pass_count += 1
        self.move_count += 1
        self.last_move = None
        if self.pass_count >= 2:
            self.game_over = True
        self.current = self.opponent(self.current)
        return True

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

    def _restore(self, snap):
        (self.board, self.current, self.pass_count, self.game_over,
         self.captured, self.last_move, self.move_count, self.history) = snap

    # ---- 数子（中国规则） ----

    def score(self, dead=None):
        """数子并判定胜负。

        dead: 标记为死子的坐标集合（这些子从盘面移除并算作对方俘虏）。
        返回字典：black/white 为双方数子结果，winner 为 BLACK/WHITE，
        margin 为胜差（子）。黑贴 3¾ 子，不会出现整数平局。
        """
        board = [row[:] for row in self.board]
        dead = set(dead or ())
        for (r, c) in dead:
            board[r][c] = self.EMPTY
        black = sum(row.count(self.BLACK) for row in board)
        white = sum(row.count(self.WHITE) for row in board)
        size = self.size
        seen = [[False] * size for _ in range(size)]
        for r in range(size):
            for c in range(size):
                if board[r][c] != self.EMPTY or seen[r][c]:
                    continue
                # 洪水填充一个空区域，统计其接壤的棋色
                region, stack = [], [(r, c)]
                seen[r][c] = True
                touches = set()
                while stack:
                    pr, pc = stack.pop()
                    region.append((pr, pc))
                    for nr, nc in self.neighbors(pr, pc):
                        v = board[nr][nc]
                        if v == self.EMPTY:
                            if not seen[nr][nc]:
                                seen[nr][nc] = True
                                stack.append((nr, nc))
                        else:
                            touches.add(v)
                if len(touches) == 1:
                    owner = touches.pop()
                    if owner == self.BLACK:
                        black += len(region)
                    else:
                        white += len(region)
        black_total = float(black)
        white_total = white + self.KOMI
        if black_total > white_total:
            winner, margin = self.BLACK, black_total - white_total
        else:
            winner, margin = self.WHITE, white_total - black_total
        return {"black": black_total, "white": white_total,
                "winner": winner, "margin": margin}

    # ---- 蒙特卡洛随机模拟 AI ----

    def legal_moves(self, player=None):
        """返回 player（默认当前方）的全部合法着点"""
        player = player or self.current
        moves = []
        saved = self.current
        self.current = player
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] == self.EMPTY:
                    self.board[r][c] = player
                    ok = True
                    # 快速自尽/同形粗筛：有气或能提子即视为合法候选
                    _, libs = self.get_group(r, c)
                    if not libs:
                        opp = self.opponent(player)
                        ok = any(
                            not self.get_group(nr, nc)[1]
                            for nr, nc in self.neighbors(r, c)
                            if self.board[nr][nc] == opp
                        )
                    self.board[r][c] = self.EMPTY
                    if ok:
                        moves.append((r, c))
        self.current = saved
        return moves

    def _candidate_moves(self):
        """生成 AI 候选着点：吃子/救子优先，其次已有棋子 2 格邻域空点"""
        player = self.current
        opp = self.opponent(player)
        scores = {}
        has_stone = False
        for r in range(self.size):
            for c in range(self.size):
                v = self.board[r][c]
                if v == self.EMPTY:
                    continue
                has_stone = True
                _, libs = self.get_group(r, c)
                if len(libs) != 1:
                    continue
                lib = next(iter(libs))
                if v == opp:
                    scores[lib] = scores.get(lib, 0) + 100   # 提对方子
                else:
                    scores[lib] = scores.get(lib, 0) + 60     # 救己方打吃
        if not has_stone:
            # 空盘开局：优先天元与四星位
            mid = self.size // 2
            stars = [(mid, mid), (2, 2), (2, self.size - 3),
                     (self.size - 3, 2), (self.size - 3, self.size - 3)]
            stars = [p for p in stars if self.in_board(*p)
                     and self.board[p[0]][p[1]] == self.EMPTY]
            return stars or [(mid, mid)]
        for r in range(self.size):
            for c in range(self.size):
                if self.board[r][c] != self.EMPTY:
                    continue
                near = False
                for dr in range(-2, 3):
                    for dc in range(-2, 3):
                        nr, nc = r + dr, c + dc
                        if self.in_board(nr, nc) and self.board[nr][nc] != self.EMPTY:
                            near = True
                            break
                    if near:
                        break
                if near:
                    scores[(r, c)] = scores.get((r, c), 0) + 10
        if not scores:
            # 极端情况（有子但无邻域候选，如满盘）：退回全部空点
            return [(r, c) for r in range(self.size) for c in range(self.size)
                    if self.board[r][c] == self.EMPTY]
        limit, _ = self.ai_sim_counts.get(self.size, (22, 14))
        ranked = sorted(scores.items(),
                        key=lambda kv: (-kv[1], random.random()))
        return [p for p, _ in ranked[:limit]]

    @staticmethod
    def _rollout_score(board, size, dead=None):
        """对 flat 棋盘按中国规则数子，返回 (黑, 白+贴子)"""
        b = list(board)
        if dead:
            for p in dead:
                b[p] = WeiqiLogic.EMPTY
        black = b.count(WeiqiLogic.BLACK)
        white = b.count(WeiqiLogic.WHITE)
        seen = [False] * (size * size)
        for idx in range(size * size):
            if b[idx] != WeiqiLogic.EMPTY or seen[idx]:
                continue
            region, stack, touches = [], [idx], set()
            seen[idx] = True
            while stack:
                p = stack.pop()
                region.append(p)
                pr, pc = divmod(p, size)
                for nr, nc in ((pr - 1, pc), (pr + 1, pc),
                               (pr, pc - 1), (pr, pc + 1)):
                    if not (0 <= nr < size and 0 <= nc < size):
                        continue
                    n = nr * size + nc
                    v = b[n]
                    if v == WeiqiLogic.EMPTY:
                        if not seen[n]:
                            seen[n] = True
                            stack.append(n)
                    else:
                        touches.add(v)
            if len(touches) == 1:
                if touches.pop() == WeiqiLogic.BLACK:
                    black += len(region)
                else:
                    white += len(region)
        return black, white + WeiqiLogic.KOMI

    def _rollout(self, player):
        """从当前局面出发，双方随机着子至双虚手或步数上限，返回获胜方。

        采用扁平数组 + 增量 zobrist 散列的轻量实现（不复用主引擎以保证速度），
        随机策略避开己方单点真眼以免填掉自己的空。
        """
        E, B, W = self.EMPTY, self.BLACK, self.WHITE
        size = self.size
        n = size * size
        board = [self.board[p // size][p % size] for p in range(n)]
        table = [random.getrandbits(60) for _ in range(n * 3)]
        zh = 0
        for p in range(n):
            if board[p]:
                zh ^= table[p * 3 + board[p]]
        seen = {zh}
        cur = player
        passes = 0
        max_moves = n * 3
        for _ in range(max_moves):
            if passes >= 2:
                break
            empties = [p for p in range(n) if board[p] == E]
            if not empties:
                break
            random.shuffle(empties)
            chosen = None
            tried = 0
            for p in empties:
                tried += 1
                if tried > 30:
                    break
                pr, pc = divmod(p, size)
                # 己方单点真眼不填（四邻皆己方且斜邻安全）
                nbrs = [nr * size + nc for nr, nc in
                        ((pr - 1, pc), (pr + 1, pc), (pr, pc - 1), (pr, pc + 1))
                        if 0 <= nr < size and 0 <= nc < size]
                if len(nbrs) == 4 and all(board[q] == cur for q in nbrs):
                    diag_ok = True
                    for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                        nr, nc = pr + dr, pc + dc
                        if 0 <= nr < size and 0 <= nc < size:
                            v = board[nr * size + nc]
                            if v != E and v != cur:
                                diag_ok = False
                                break
                    if diag_ok:
                        continue
                # 试落子：提子 / 禁自尽 / 禁同形
                board[p] = cur
                zh2 = zh ^ table[p * 3 + cur]
                removed = []
                opp = W if cur == B else B
                for nb in nbrs:
                    if board[nb] != opp:
                        continue
                    group, libs, stack = set(), 0, [nb]
                    while stack:
                        q = stack.pop()
                        if q in group:
                            continue
                        group.add(q)
                        qr, qc = divmod(q, size)
                        for mr, mc in ((qr - 1, qc), (qr + 1, qc),
                                       (qr, qc - 1), (qr, qc + 1)):
                            if not (0 <= mr < size and 0 <= mc < size):
                                continue
                            m = mr * size + mc
                            v = board[m]
                            if v == E:
                                libs += 1
                            elif v == opp and m not in group:
                                stack.append(m)
                        if libs > 1:
                            break
                    if libs == 0:
                        removed.extend(group)
                for q in removed:
                    board[q] = E
                    zh2 ^= table[q * 3 + opp]
                if not removed:
                    # 检查己方是否有气
                    group, libs, stack = set(), 0, [p]
                    while stack:
                        q = stack.pop()
                        if q in group:
                            continue
                        group.add(q)
                        qr, qc = divmod(q, size)
                        for mr, mc in ((qr - 1, qc), (qr + 1, qc),
                                       (qr, qc - 1), (qr, qc + 1)):
                            if not (0 <= mr < size and 0 <= mc < size):
                                continue
                            m = mr * size + mc
                            v = board[m]
                            if v == E:
                                libs += 1
                            elif v == cur and m not in group:
                                stack.append(m)
                        if libs > 1:
                            break
                    if libs == 0:
                        for q in removed:
                            board[q] = opp
                        board[p] = E
                        continue
                if zh2 in seen:
                    for q in removed:
                        board[q] = opp
                    board[p] = E
                    continue
                chosen = p
                zh = zh2
                seen.add(zh)
                break
            if chosen is None:
                passes += 1
            else:
                passes = 0
            cur = W if cur == B else B
        black, white = self._rollout_score(board, size)
        return B if black > white else W

    def _simulate_move(self, r, c, sims):
        """虚拟落子 (r,c) 后做 sims 局随机模拟，返回 AI 胜率（含提子战术加成）；
        非法着点返回 None。模拟期间关闭悔棋记录，结束后完整还原局面。"""
        player = self.current
        opp = self.opponent(player)
        pre = self._snapshot()
        pre_cap = self.captured[player]
        self._record = False
        try:
            status, _ = self.play(r, c)
            if status != "ok":
                return None
            gained = self.captured[player] - pre_cap   # 本手提掉对方子数
            wins = done = 0
            for _ in range(sims):
                if self._rollout(opp) == player:      # 落子后轮到对方行棋
                    wins += 1
                done += 1
                # 提前放弃明显劣势的候选点
                if wins + (sims - done) < sims * 0.1:
                    break
        finally:
            self._record = True
            self._restore(pre)
        rate = wins / done
        if gained > 0:
            rate += 0.15 + 0.02 * gained   # 少量模拟难以体现的提子价值，直接加成
        return min(rate, 1.0)

    def _pass_winrate(self, sims):
        """虚手后随机模拟，返回当前方胜率"""
        player = self.current
        pre = self._snapshot()
        self._record = False
        try:
            self.pass_move()              # 轮到对方行棋
            opp = self.current
            wins = sum(1 for _ in range(sims) if self._rollout(opp) == player)
        finally:
            self._record = True
            self._restore(pre)
        return wins / sims

    def ai_move(self):
        """蒙特卡洛随机模拟 AI：对候选点逐一 rollout 估胜率，选最高者。

        返回 (r, c) 或 "pass"（无合法着点，或残局/明显劣势时虚手更优）。
        """
        _, sims = self.ai_sim_counts.get(self.size, (22, 14))
        candidates = self._candidate_moves()
        best_move, best_rate = None, 0.0
        deadline = time.time() + self.AI_TIME_BUDGET
        for (r, c) in candidates:
            rate = self._simulate_move(r, c, sims)
            if rate is None:
                continue
            if rate > best_rate:
                best_rate, best_move = rate, (r, c)
            # 超出时间预算则停止评估更多候选，直接采用当前最优
            # （候选按启发分排序，提子/救子等战术点已在预算内优先评估）
            if time.time() > deadline:
                break
        if best_move is None:
            return "pass"
        # 仅残局（空点很少）或明显劣势时才考虑虚手，避免开局因贴子误判而过早 pass
        empties = sum(row.count(self.EMPTY) for row in self.board)
        if empties <= self.size or best_rate < 0.25:
            if self._pass_winrate(sims) > best_rate + 0.05:
                return "pass"
        return best_move


# 棋盘绘制参数（画布固定，格距随路数自适应）
CANVAS_PX = 600                     # 画布边长
MARGIN = 32                         # 边距
STAR_FRACS = [(0.25, 0.25), (0.25, 0.75), (0.75, 0.25),
              (0.75, 0.75), (0.5, 0.5)]   # 星位比例坐标（含天元）


class WeiqiUI(PDFToolBase):
    """围棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = WeiqiLogic(9)
        self.vs_ai = True
        self.player_color = WeiqiLogic.BLACK
        self.phase = "play"           # play 对局中 / mark 点死子 / done 已结束
        self.dead = set()             # 标记的死子坐标
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    # ---- 界面搭建 ----

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("围棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：路数、模式、执色
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="棋盘:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.size_var = tk.StringVar(value="9")
        self.size_box = ttk.Combobox(
            control_frame, textvariable=self.size_var, width=4,
            values=["9", "13", "19"], state="readonly", font=(font_family, 10)
        )
        self.size_box.pack(side=tk.LEFT, padx=(4, 12))
        self.size_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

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

        # 按钮区：新对局、悔棋、虚手、确认数子
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 6))
        self.new_btn = ttk.Button(btn_frame, text="新对局", command=self.new_game,
                                  style='Custom.TButton')
        self.new_btn.pack(side=tk.LEFT)
        self.undo_btn = ttk.Button(btn_frame, text="悔棋", command=self.on_undo,
                                   style='Custom.TButton')
        self.undo_btn.pack(side=tk.LEFT, padx=6)
        self.pass_btn = ttk.Button(btn_frame, text="虚手", command=self.on_pass,
                                   style='Custom.TButton')
        self.pass_btn.pack(side=tk.LEFT)
        self.done_btn = ttk.Button(btn_frame, text="确认数子", command=self.on_finish_mark,
                                   style='Custom.TButton')
        self.skip_btn = ttk.Button(btn_frame, text="跳过标记", command=self.on_skip_mark,
                                   style='Custom.TButton')

        # 状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=CANVAS_PX, height=CANVAS_PX,
            bg="#E3C088", highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 几何参数与坐标转换 ----

    def cell(self):
        """当前路数对应的格距"""
        return (CANVAS_PX - 2 * MARGIN) / (self.game.size - 1)

    def piece_r(self):
        return self.cell() * 0.45

    def to_px(self, r, c):
        """交叉点 (r,c) → 画布像素中心 (x,y)"""
        cell = self.cell()
        return MARGIN + c * cell, MARGIN + r * cell

    def px_to_board(self, x, y):
        """画布像素 → 最近交叉点；超出容差返回 None"""
        cell = self.cell()
        c = round((x - MARGIN) / cell)
        r = round((y - MARGIN) / cell)
        if not (0 <= r < self.game.size and 0 <= c < self.game.size):
            return None
        cx, cy = self.to_px(r, c)
        if abs(x - cx) <= cell * 0.45 and abs(y - cy) <= cell * 0.45:
            return (r, c)
        return None

    def star_points(self):
        """按比例换算当前路数的星位坐标"""
        size = self.game.size
        pts = []
        for fr, fc in STAR_FRACS:
            r = int(round(fr * (size - 1)))
            c = int(round(fc * (size - 1)))
            if (r, c) not in pts:
                pts.append((r, c))
        return pts

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前路数/模式/执色重新开始一局"""
        self.cancel_ai_pending()
        size = int(self.size_var.get())
        self.game.reset(size)
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = WeiqiLogic.BLACK if self.color_var.get() == "black" \
            else WeiqiLogic.WHITE
        self.phase = "play"
        self.dead = set()
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.update_buttons()
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """棋盘点击：对局中落子，点死子阶段切换整块死活标记"""
        cell = self.px_to_board(event.x, event.y)
        if cell is None:
            return
        if self.phase == "mark":
            self.toggle_dead(cell)
            return
        if self.phase != "play" or self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return  # AI 回合不接受点击
        self.do_move(*cell)

    def do_move(self, r, c):
        """执行一次落子并推进回合；非法落点提示"""
        status, _ = self.game.play(r, c)
        if status == "invalid":
            self.status_var.set("此处不可落子（占位/自尽/劫争禁着）")
            return
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_pass(self):
        """玩家虚手"""
        if self.phase != "play" or self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return
        self.game.pass_move()
        self.after_pass_or_move()

    def after_pass_or_move(self):
        """虚手/落子后的公共推进：检查终局，否则轮到 AI"""
        if self.game.game_over:
            self.enter_mark_phase()
            return
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def enter_mark_phase(self):
        """双方虚手后进入点死子阶段"""
        self.phase = "mark"
        self.dead = set()
        self.update_buttons()
        self.draw()
        self.status_var.set("对局结束：点击棋块标记死子（红叉），完成后点“确认数子”")

    def toggle_dead(self, cell):
        """点死子阶段：点击棋子整块切换死/活标记"""
        r, c = cell
        if self.game.board[r][c] == WeiqiLogic.EMPTY:
            return
        group, _ = self.game.get_group(r, c)
        if group & self.dead:
            self.dead -= group
        else:
            self.dead |= group
        self.draw()

    def on_finish_mark(self):
        """确认死子标记并数子"""
        self.finish_game(self.dead)

    def on_skip_mark(self):
        """跳过死子标记，直接按盘面数子"""
        self.finish_game(set())

    def finish_game(self, dead):
        self.phase = "done"
        self.update_buttons()
        result = self.game.score(dead)
        self.draw()
        self.show_result(result)

    def on_undo(self):
        """悔棋：人机模式一次撤销两步（AI + 玩家），双人一步"""
        if self.phase != "play":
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
        """人机模式下轮到 AI 时延时自动着子"""
        self.update_buttons()
        if not self.vs_ai or self.phase != "play" or self.game.game_over:
            return
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(300, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 着子（落子或虚手）"""
        self.ai_pending_id = None
        if self.phase != "play" or self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_color:
            return  # 局面已变化（重开/切换模式），放弃本次着子
        move = self.game.ai_move()
        if move == "pass":
            self.game.pass_move()
            self.after_pass_or_move()
            return
        if move is None:
            return
        self.game.play(*move)
        self.after_pass_or_move()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时着子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def color_name(self, player):
        return "黑棋" if player == WeiqiLogic.BLACK else "白棋"

    def update_buttons(self):
        """按阶段启用/隐藏按钮"""
        playing = self.phase == "play" and not self.game.game_over
        marking = self.phase == "mark"
        state = "normal" if playing else "disabled"
        self.undo_btn.config(state=state)
        ai_thinking = self.vs_ai and playing \
            and self.game.current != self.player_color
        self.pass_btn.config(state="disabled" if ai_thinking else state)
        if marking:
            self.done_btn.pack(side=tk.LEFT, padx=6)
            self.skip_btn.pack(side=tk.LEFT)
        else:
            self.done_btn.pack_forget()
            self.skip_btn.pack_forget()

    def update_status(self):
        """刷新状态栏：回合、手数、提子数"""
        g = self.game
        if self.phase == "mark":
            return  # 点死子阶段有专属提示，不覆盖
        if self.phase == "done":
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if g.current == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.color_name(g.current)}回合"
        self.status_var.set(
            f"{turn_text}    第 {g.move_count} 手    "
            f"提子 黑{g.captured[WeiqiLogic.BLACK]} : 白{g.captured[WeiqiLogic.WHITE]}"
        )

    def show_result(self, result):
        """终局弹窗：数子结果与胜负"""
        winner_name = self.color_name(result["winner"])
        text = (f"{winner_name}胜 {result['margin']:.2f} 子\n"
                f"黑 {result['black']:.2f}（含贴 {WeiqiLogic.KOMI} 子归白）\n"
                f"白 {result['white']:.2f}")
        if self.vs_ai:
            ai_color = self.game.opponent(self.player_color)
            text += "\n你赢了！" if result["winner"] == self.player_color \
                else "\nAI 获胜！" if result["winner"] == ai_color else ""
        self.status_var.set(f"对局结束：{winner_name}胜 {result['margin']:.2f} 子")
        messagebox.showinfo("游戏结束", text)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：网格、星位、棋子、最后一手、死子标记"""
        self.canvas.delete("all")
        self.draw_board()
        self.draw_pieces()
        self.draw_last_move()
        self.draw_dead_marks()

    def draw_board(self):
        """绘制网格线与星位/天元"""
        size = self.game.size
        cell = self.cell()
        end = MARGIN + cell * (size - 1)
        for i in range(size):
            p = MARGIN + i * cell
            self.canvas.create_line(MARGIN, p, end, p, fill="#6B4A20")   # 横线
            self.canvas.create_line(p, MARGIN, p, end, fill="#6B4A20")   # 竖线
        for (r, c) in self.star_points():
            x, y = self.to_px(r, c)
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3,
                                    fill="#3A2A10", outline="")

    def draw_pieces(self):
        """绘制黑白棋子"""
        pr = self.piece_r()
        for r in range(self.game.size):
            for c in range(self.game.size):
                p = self.game.board[r][c]
                if p == WeiqiLogic.EMPTY:
                    continue
                x, y = self.to_px(r, c)
                if p == WeiqiLogic.BLACK:
                    fill, outline = "#1A1A1A", "#000000"
                else:
                    fill, outline = "#F8F8F8", "#A0A0A0"
                self.canvas.create_oval(
                    x - pr, y - pr, x + pr, y + pr,
                    fill=fill, outline=outline, width=1
                )

    def draw_last_move(self):
        """最后一手中心红点标记"""
        if not self.game.last_move or self.phase != "play":
            return
        r, c = self.game.last_move
        x, y = self.to_px(r, c)
        self.canvas.create_oval(x - 4, y - 4, x + 4, y + 4,
                                fill="#FF4040", outline="")

    def draw_dead_marks(self):
        """点死子阶段：被标记的死子上画红叉"""
        if self.phase != "mark" or not self.dead:
            return
        pr = self.piece_r() * 0.7
        for (r, c) in self.dead:
            x, y = self.to_px(r, c)
            self.canvas.create_line(x - pr, y - pr, x + pr, y + pr,
                                    fill="#FF2020", width=2)
            self.canvas.create_line(x - pr, y + pr, x + pr, y - pr,
                                    fill="#FF2020", width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = WeiqiUI(root)
    if root.winfo_exists():
        root.mainloop()
