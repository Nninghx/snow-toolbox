# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import time
import tkinter as tk
from tkinter import ttk, messagebox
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


# ============================= 游戏规则常量 =============================
TOTAL_ACTS = 10           # 总目数；目 a 的再生头数 k = a + 1（目1长2头 … 目10长11头）
CUT_BUDGET = 60000        # 每目最难一关的目标刀数上限，据此自动定每目关卡规模，保证可通关
LEVEL_BASE_NODES = 3      # 每目第 1 关初始节点数；本目第 N 关 = LEVEL_BASE_NODES + (N-1)


def act_regrow(act):
    """目 act 的再生头数 k：砍 1 个头从祖父长出 k 个新头（直连根不再生）。目1=2 … 目10=11。"""
    return act + 1


def head_weight(d, k):
    """势函数中深度 d 节点的权重 f(d) = (k^d - 1)/(k - 1)；k=1 时退化为 f(d)=d。"""
    if k == 1:
        return d
    return (k ** d - 1) // (k - 1)


def potential_line(n, k):
    """n 节点直线树、再生头数 k 时的砍光刀数 Φ = Σ_{d=1}^{n-1} f(d)。"""
    return sum(head_weight(d, k) for d in range(1, n))


_ACT_MAX_NODES_CACHE = {}


def act_max_nodes(act):
    """目 act 允许的最大关卡节点数：最大的 n 使 Φ(n, k) ≤ CUT_BUDGET（k=act+1）。"""
    if act in _ACT_MAX_NODES_CACHE:
        return _ACT_MAX_NODES_CACHE[act]
    k = act_regrow(act)
    n = LEVEL_BASE_NODES
    while potential_line(n + 1, k) <= CUT_BUDGET:
        n += 1
    _ACT_MAX_NODES_CACHE[act] = n
    return n


def act_level_count(act):
    """目 act 的关卡数：关卡节点数从 LEVEL_BASE_NODES 到 act_max_nodes，每关 +1。"""
    return act_max_nodes(act) - (LEVEL_BASE_NODES - 1)

# ============================= 经济常量 =============================
GOLD_PER_CUT = 1              # 每砍 1 个头获得的基础金币
CLEAR_BONUS_PER_LEVEL = 20    # 过关奖励 = 关卡号 × 该值（再乘贪婪倍率）

# 升级定义：升到下一级的花费 = round(base × growth^当前等级)
UPGRADES = {
    "blade": {"name": "利刃", "base": 15, "growth": 1.6, "max": 40,
              "desc": "每次砍击额外多砍 1 个头（手动与自动都受益）"},
    "gale": {"name": "疾风", "base": 40, "growth": 1.7, "max": 40,
             "desc": "自动砍头：每秒砍「等级 × 每次砍击数」个头"},
    "greed": {"name": "贪婪", "base": 25, "growth": 1.5, "max": 40,
              "desc": "所有金币获取 ×(1 + 0.5 × 等级)"},
}

# ============================= 界面常量 =============================
CANVAS_W = 600
CANVAS_H = 440
PANEL_W = 300
NODE_R = 9
LEVEL_H = 62
DRAW_LIMIT = 1200             # 节点数超过此值改用「蜂群」简化绘制，保证流畅
SWARM_DOTS = 800              # 蜂群视图最多绘制多少个头
TICK_MS = 100                 # 自动砍头 / 界面刷新心跳间隔
DRAW_MIN_INTERVAL_MS = 120    # 自动砍头时的最小重绘间隔（节流，防卡顿）

# 配色（沿用九头蛇模拟器）
COL_BG = "#F5F0E6"
COL_EDGE = "#6B8E23"
COL_ROOT = ("#8B4513", "#5C2E0D")
COL_HEAD = ("#FFD700", "#DAA520")
COL_BRANCH = ("#2E8B57", "#1F5F3B")


class HydraTree:
    """九头蛇树（纯逻辑，不涉及界面与经济）。

    有根树：根 id=0 在底部，每个非根叶子是一个「头」。
    砍头规则：砍掉头 h，若 h 直连根（h 的父节点是根）则不再生、永久消失；
    否则从 h 的祖父节点最左侧长出 regrow(=k) 个新叶子头。k 由所在「目」决定（目1=2 … 目10=11）。

    关键性质：定义势函数 Φ = Σ(每个非根节点 v) f(depth(v))，f(d)=(k^d-1)/(k-1)，
    可证每砍一刀 Φ 恰好 -1，因此任意初始树都必死，且「砍光所需刀数」= 初始 Φ，与砍的顺序无关。
    （砍深度 d 的头：Φ 减 f(d)，祖父处新增 k 个深度 d-1 节点各贡献 f(d-1)，
    被砍头的父节点深度不变、贡献不变；由 f(d)=k·f(d-1)+1 得净变化 = -1。）
    对 n 节点直线树 Φ = Σ_{d=1}^{n-1} (k^d-1)/(k-1)；k=2 时即 2^n - n - 1。

    树用「父指针 parent + 显式有序子列表 children」表示，子列表顺序即绘制左右序。
    """

    def __init__(self, edges=None, regrow=2):
        if edges is None:
            edges = []
        self.regrow = max(1, int(regrow))
        ids = {0}
        for p, c in edges:
            ids.add(p)
            ids.add(c)
        self.root = 0
        self.parent = {i: None for i in sorted(ids)}
        self.children = {i: [] for i in sorted(ids)}
        for p, c in edges:
            if self.parent[c] is not None:
                raise ValueError(f"节点 {c} 出现多个父节点，初始树非法")
            self.parent[c] = p
            self.children[p].append(c)
        self.next_id = max(ids) + 1
        self.turn = 0                       # 已砍刀数（本关）
        self.initial_work = self._compute_work()

    # ---- 基础查询 ----

    def node_count(self):
        return len(self.parent)

    def is_dead(self):
        """只剩根节点时九头蛇死亡"""
        return len(self.parent) == 1

    def is_head(self, h):
        """h 是否为可砍的头（存在、非根、是叶子）"""
        return (h is not None and h in self.parent
                and h != self.root and not self.children[h])

    def depth_map(self):
        """BFS 计算每个节点的深度（根为 0）"""
        depth = {self.root: 0}
        order = [self.root]
        idx = 0
        while idx < len(order):
            node = order[idx]
            idx += 1
            for k in self.children[node]:
                depth[k] = depth[node] + 1
                order.append(k)
        return depth

    def heads(self):
        """所有可砍的头（非根叶子），深度优先、子列表从左到右；最后一个即最右头"""
        result = []
        stack = [self.root]
        while stack:
            node = stack.pop()
            kids = self.children[node]
            if not kids and node != self.root:
                result.append(node)
            stack.extend(reversed(kids))
        return result

    def auto_pick_head(self):
        """自动策略：砍最右边的头。从根沿「最后一个子节点」下行到叶子，O(深度)。"""
        node = self.root
        kids = self.children[node]
        if not kids:
            return None
        while kids:
            node = kids[-1]
            kids = self.children[node]
        return node

    def _compute_work(self):
        """势函数 Φ = Σ over 所有非根节点 f(depth)，f(d)=(k^d-1)/(k-1)，k=self.regrow。
        每砍一刀 Φ 恰好 -1，故砍光所需刀数 = 初始 Φ（与砍的顺序无关）。"""
        depth = self.depth_map()
        k = self.regrow
        work = 0
        for node in self.parent:
            if node != self.root:
                work += head_weight(depth[node], k)
        return work

    def work_remaining(self):
        """剩余需砍刀数（每砍一刀 -1，故 = 初始工作量 - 已砍刀数）"""
        return max(0, self.initial_work - self.turn)

    # ---- 砍头 ----

    def cut_head(self, head):
        """砍掉一个头并执行再生。返回 (状态, 再生数)：
        - ("ok", r)：正常砍头
        - ("dead", r)：砍完后只剩根，九头蛇死亡
        - ("invalid", 0)：head 不是合法的头
        """
        if not self.is_head(head):
            return "invalid", 0
        x = self.parent[head]           # 头的父节点
        p = self.parent[x]              # 祖父节点（x 为根时 p 为 None）
        self.turn += 1
        self.children[x].remove(head)
        del self.parent[head]
        del self.children[head]
        regrown = 0
        if p is not None:               # 头不直连根 → 从祖父最左侧长出 regrow 个新头
            new_ids = []
            for _ in range(self.regrow):
                nid = self.next_id
                self.next_id += 1
                self.parent[nid] = p
                self.children[nid] = []
                new_ids.append(nid)
            self.children[p] = new_ids + self.children[p]
            regrown = self.regrow
        if self.is_dead():
            return "dead", regrown
        return "ok", regrown

    def run_to_death(self, max_steps=10000000, rng=None, verify_invariant=False):
        """一直砍到死亡（无上限）。返回 (dead, steps, peak_nodes)。

        rng 不为 None 时随机选头砍（用于验证「与顺序无关」）；否则砍最右头。
        verify_invariant=True 时每步校验「实际工作量 == work_remaining()」。
        """
        peak = self.node_count()
        steps = 0
        while not self.is_dead():
            if rng is not None:
                hs = self.heads()
                if not hs:
                    break
                head = rng.choice(hs)
            else:
                head = self.auto_pick_head()
            if head is None:
                break
            status, _ = self.cut_head(head)
            if status == "invalid":
                continue
            steps += 1
            peak = max(peak, self.node_count())
            if verify_invariant:
                assert self._compute_work() == self.work_remaining(), \
                    f"工作量不变式被破坏：实际 {self._compute_work()} != 记录 {self.work_remaining()}"
            if steps >= max_steps:
                return False, steps, peak
        return True, steps, peak


class HydraGameLogic:
    """游戏进程 + 经济 + 升级（纯逻辑，不涉及界面）。持有一棵 HydraTree。"""

    def __init__(self):
        self.gold = 0.0
        self.total_gold = 0.0
        self.total_cuts = 0
        self.upgrades = {"blade": 0, "gale": 0, "greed": 0}
        self.current_act = 1
        self.current_level = 1
        self.max_unlocked = 1          # 当前目内已解锁到的关卡
        self.game_complete = False     # 通过目 TOTAL_ACTS 的最后一关 = 游戏结束
        self.act_cleared = False       # 刚通过本目最后一关（待进入下一目）
        self.level_cleared = False
        self.last_clear_bonus = 0.0
        self.tree = None
        self.start_level(1, 1)

    # ---- 关卡 ----

    @staticmethod
    def level_nodes(level):
        """本目第 level 关的初始节点数（第 1 关 3 个，逐关 +1）"""
        return LEVEL_BASE_NODES + (level - 1)

    @staticmethod
    def line_edges(n):
        """n 节点直线树的边表：0-1-2-…-(n-1)"""
        return [(i, i + 1) for i in range(n - 1)]

    def start_level(self, act, level):
        act = max(1, min(TOTAL_ACTS, act))
        level = max(1, min(act_level_count(act), level))
        self.current_act = act
        self.current_level = level
        self.tree = HydraTree(self.line_edges(self.level_nodes(level)),
                              regrow=act_regrow(act))
        self.level_cleared = False
        self.act_cleared = False
        self.last_clear_bonus = 0.0
        return self.tree

    # ---- 升级效果 ----

    def blade_count(self):
        """每次砍击砍掉的头数"""
        return 1 + self.upgrades["blade"]

    def auto_heads_per_sec(self):
        """疾风自动砍头速率（个/秒）= 疾风等级 × 每次砍击数"""
        return self.upgrades["gale"] * self.blade_count()

    def gold_mult(self):
        """贪婪金币倍率"""
        return 1.0 + 0.5 * self.upgrades["greed"]

    def upgrade_cost(self, key):
        """升到下一级所需金币；满级返回 None"""
        cfg = UPGRADES[key]
        lvl = self.upgrades[key]
        if lvl >= cfg["max"]:
            return None
        return int(round(cfg["base"] * (cfg["growth"] ** lvl)))

    def buy_upgrade(self, key):
        cost = self.upgrade_cost(key)
        if cost is None or self.gold < cost:
            return False
        self.gold -= cost
        self.upgrades[key] += 1
        return True

    # ---- 砍头（含金币结算） ----

    def perform_cut(self, count, first_head=None):
        """砍至多 count 个头：优先砍 first_head（若合法），其余自动砍最右头。

        返回 (实际砍头数, 是否死亡)。每砍 1 个头得 GOLD_PER_CUT×贪婪倍率 金币；
        砍光则触发过关结算。
        """
        tree = self.tree
        if tree.is_dead() or count <= 0:
            return 0, False
        cut = 0
        for i in range(count):
            if tree.is_dead():
                break
            head = first_head if (i == 0 and tree.is_head(first_head)) else tree.auto_pick_head()
            if head is None:
                break
            status, _ = tree.cut_head(head)
            if status == "invalid":
                break
            cut += 1
        earned = cut * GOLD_PER_CUT * self.gold_mult()
        self.gold += earned
        self.total_gold += earned
        self.total_cuts += cut
        died = tree.is_dead()
        if died:
            self._on_level_clear()
        return cut, died

    def _on_level_clear(self):
        bonus = self.current_level * CLEAR_BONUS_PER_LEVEL * self.gold_mult()
        self.gold += bonus
        self.total_gold += bonus
        self.last_clear_bonus = bonus
        self.level_cleared = True
        last_level = act_level_count(self.current_act)
        if self.current_level >= last_level:
            # 本目最后一关通关：进入下一目，或（已是最后一目）游戏结束
            if self.current_act >= TOTAL_ACTS:
                self.game_complete = True
            else:
                self.act_cleared = True
        elif self.current_level >= self.max_unlocked:
            self.max_unlocked = self.current_level + 1

    def advance_act(self):
        """进入下一目第 1 关（在 act_cleared 后由界面调用）。返回是否成功推进。"""
        if self.current_act < TOTAL_ACTS:
            self.max_unlocked = 1
            self.start_level(self.current_act + 1, 1)
            return True
        return False


class HydraGameUI(PDFToolBase):
    """九头蛇小游戏界面：左侧 Canvas 画树（点击砍头），右侧金币 / 进度 / 装备升级 / 关卡导航。"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.logic = HydraGameLogic()
        self.head_positions = {}
        self.auto_acc = 0.0
        self.last_draw = 0.0
        self.tick_id = None
        self.complete_shown = False
        self.setup_ui()
        self.refresh_all()
        self.append_log(
            f"欢迎挑战九头蛇！规则：砍掉一个头，若它不直连根，就从祖父节点长出 k 个新头"
            f"（k 随目数递增：目1长2头 … 目{TOTAL_ACTS}长{TOTAL_ACTS + 1}头）；直连根的头砍掉不再生。"
            f"把整棵树砍到只剩根即过关。")
        self.append_log(
            f"共 {TOTAL_ACTS} 目，每目关卡数随再生头数自动调整（越长越快、树越小）。"
            f"目1第1关是 {self.logic.tree.node_count()} 节点直线树，需砍 {self.logic.tree.initial_work} 次击杀。"
            f"点击金色的头砍它，赚金币升级装备，一路打到目 {TOTAL_ACTS} 通关！")
        self.start_tick()

    # ---- 界面搭建 ----

    def setup_ui(self):
        self.root.title("九头蛇小游戏")
        self.root.resizable(False, False)
        ff = self.current_font[0]

        main = ttk.Frame(self.root, padding="10")
        main.pack(fill=tk.BOTH, expand=True)

        # 顶部状态栏
        status_frame = ttk.Frame(main)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(ff, 11), foreground="#404040").pack(side=tk.LEFT)

        # 中部：左画布 + 右面板
        body = ttk.Frame(main)
        body.pack(fill=tk.X)

        self.canvas = tk.Canvas(body, width=CANVAS_W, height=CANVAS_H, bg=COL_BG,
                                highlightthickness=1, highlightbackground="#8B7355")
        self.canvas.pack(side=tk.LEFT)
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<Motion>", self.on_canvas_motion)

        panel = ttk.Frame(body, width=PANEL_W, padding=(10, 0, 0, 0))
        panel.pack(side=tk.LEFT, fill=tk.Y)
        panel.pack_propagate(False)

        self.gold_var = tk.StringVar(value="金币：0")
        ttk.Label(panel, textvariable=self.gold_var, font=(ff, 14, "bold"),
                  foreground="#B8860B").pack(anchor="w", pady=(0, 4))
        self.level_var = tk.StringVar(value="")
        ttk.Label(panel, textvariable=self.level_var, font=(ff, 10),
                  foreground="#404040").pack(anchor="w")
        self.progress = ttk.Progressbar(panel, length=PANEL_W - 20, mode="determinate")
        self.progress.pack(anchor="w", pady=(6, 2))
        self.work_var = tk.StringVar(value="")
        ttk.Label(panel, textvariable=self.work_var, font=(ff, 9),
                  foreground="#404040").pack(anchor="w", pady=(0, 10))

        ttk.Label(panel, text="装备升级", font=(ff, 11, "bold"),
                  foreground="#8B4513").pack(anchor="w", pady=(0, 4))
        self.upg_btns = {}
        for key in ("blade", "gale", "greed"):
            btn = ttk.Button(panel, text="", command=lambda k=key: self.on_buy(k),
                             style='Upg.TButton', width=34)
            btn.pack(anchor="w", pady=(0, 6))
            self.upg_btns[key] = btn

        nav = ttk.Frame(panel)
        nav.pack(anchor="w", pady=(8, 0))
        self.prev_btn = ttk.Button(nav, text="上一关", command=self.prev_level, style='Custom.TButton')
        self.prev_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.next_btn = ttk.Button(nav, text="下一关", command=self.next_level, style='Custom.TButton')
        self.next_btn.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(nav, text="重置本关", command=self.reset_level, style='Custom.TButton').pack(side=tk.LEFT)

        # 底部日志
        log_frame = ttk.LabelFrame(main, text="游戏日志", padding="6")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self.log_text = tk.Text(log_frame, height=6, width=100, state=tk.DISABLED,
                                font=(ff, 9), bg="#FFFFFF", wrap=tk.WORD)
        scroller = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.config(yscrollcommand=scroller.set)
        scroller.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        style = ttk.Style()
        style.configure('Custom.TButton', font=(ff, 10))
        style.configure('Upg.TButton', font=(ff, 9))
        style.configure('TLabelframe.Label', font=(ff, 10, "bold"))

    # ---- 自动砍头心跳 ----

    def start_tick(self):
        if self.tick_id is None:
            self.tick_id = self.root.after(TICK_MS, self.tick)

    def tick(self):
        self.tick_id = None
        if not self.root.winfo_exists():
            return
        lg = self.logic
        rate = lg.auto_heads_per_sec()
        if rate > 0 and not lg.tree.is_dead():
            self.auto_acc += rate * (TICK_MS / 1000.0)
            n = int(self.auto_acc)
            if n > 0:
                self.auto_acc -= n
                cut, died = lg.perform_cut(n)
                if cut > 0:
                    self.refresh_panel()
                    self.update_status()
                    self._throttled_draw()
                if died:
                    self.on_level_cleared()
        self.tick_id = self.root.after(TICK_MS, self.tick)

    def _throttled_draw(self):
        now = time.perf_counter() * 1000
        if now - self.last_draw >= DRAW_MIN_INTERVAL_MS:
            self.draw()

    # ---- 交互 ----

    def on_canvas_click(self, event):
        lg = self.logic
        if lg.tree.is_dead():
            return
        head = self.hit_test_head(event.x, event.y)
        cut, died = lg.perform_cut(lg.blade_count(), first_head=head)
        if cut > 0:
            self.refresh_panel()
            self.update_status()
            self.draw()
        if died:
            self.on_level_cleared()

    def on_canvas_motion(self, event):
        if self.logic.tree.is_dead():
            self.canvas.config(cursor="")
            return
        head = self.hit_test_head(event.x, event.y)
        self.canvas.config(cursor="hand2" if head is not None else "")

    def hit_test_head(self, x, y):
        for hid, (hx, hy) in self.head_positions.items():
            if (x - hx) ** 2 + (y - hy) ** 2 <= (NODE_R + 4) ** 2:
                return hid
        return None

    def on_buy(self, key):
        lg = self.logic
        if lg.buy_upgrade(key):
            self.append_log(f"升级「{UPGRADES[key]['name']}」到 Lv{lg.upgrades[key]}，"
                            f"剩余金币 {int(lg.gold)}。")
            self.refresh_panel()
            self.update_status()

    def next_level(self):
        lg = self.logic
        if lg.current_level < lg.max_unlocked:
            lg.start_level(lg.current_act, lg.current_level + 1)
            self._after_level_change()

    def prev_level(self):
        lg = self.logic
        if lg.current_level > 1:
            lg.start_level(lg.current_act, lg.current_level - 1)
            self._after_level_change()

    def reset_level(self):
        self.logic.start_level(self.logic.current_act, self.logic.current_level)
        self._after_level_change()

    def _after_level_change(self):
        self.auto_acc = 0.0
        lg = self.logic
        t = lg.tree
        self.append_log(f"进入目 {lg.current_act} 第 {lg.current_level} 关：{t.node_count()} 节点直线树"
                        f"（砍1头长{t.regrow}头），需砍 {t.initial_work} 次才能击杀。")
        self.refresh_all()

    def on_level_cleared(self):
        lg = self.logic
        self.auto_acc = 0.0
        cleared_act, cleared_level = lg.current_act, lg.current_level
        self.append_log(f"目 {cleared_act} 第 {cleared_level} 关通关！奖励 {int(lg.last_clear_bonus)} 金币，"
                        f"总金币 {int(lg.gold)}。")
        self.draw()
        self.refresh_panel()
        self.update_status()
        if lg.game_complete:
            if not self.complete_shown:
                self.complete_shown = True
                messagebox.showinfo(
                    "最终通关！",
                    f"你征服了全部 {TOTAL_ACTS} 目九头蛇！\n"
                    f"累计金币：{int(lg.total_gold)}\n累计砍头：{lg.total_cuts} 次\n\n"
                    f"游戏结束，恭喜通关！仍可「重置本关」自由重刷。")
        elif lg.act_cleared:
            nxt = cleared_act + 1
            messagebox.showinfo(
                f"第 {cleared_act} 目通关！",
                f"第 {cleared_act} 目全部关卡已征服！\n进入第 {nxt} 目：砍 1 个头会长 "
                f"{act_regrow(nxt)} 个新头，更难了。\n金币与装备已保留，继续加油！")
            lg.advance_act()
            self._after_level_change()

    # ---- 状态 / 面板 / 日志 ----

    def update_status(self):
        lg = self.logic
        state = "已通关" if lg.tree.is_dead() else (
            "自动砍头中" if lg.auto_heads_per_sec() > 0 else "点击砍头")
        self.status_var.set(
            f"金币 {int(lg.gold)}    目 {lg.current_act}/{TOTAL_ACTS} · 关 {lg.current_level}/{act_level_count(lg.current_act)}"
            f"（已解锁至 {lg.max_unlocked}）    剩余需砍 {lg.tree.work_remaining()}    [{state}]")

    def refresh_panel(self):
        lg = self.logic
        self.gold_var.set(f"金币：{int(lg.gold)}")
        self.level_var.set(f"目 {lg.current_act} / {TOTAL_ACTS}    关卡：{lg.current_level} / {act_level_count(lg.current_act)}    已解锁至：{lg.max_unlocked}")
        iw = max(1, lg.tree.initial_work)
        self.progress.config(maximum=iw, value=min(iw, lg.tree.turn))
        self.work_var.set(f"本关进度：已砍 {lg.tree.turn} / {iw}（剩余 {lg.tree.work_remaining()}）")
        for key, btn in self.upg_btns.items():
            self._refresh_upg_btn(key, btn)
        self.prev_btn.config(state="normal" if lg.current_level > 1 else "disabled")
        self.next_btn.config(state="normal" if lg.current_level < lg.max_unlocked else "disabled")

    def _refresh_upg_btn(self, key, btn):
        lg = self.logic
        cfg = UPGRADES[key]
        lvl = lg.upgrades[key]
        cost = lg.upgrade_cost(key)
        effect = self._effect_text(key)
        if cost is None:
            btn.config(text=f"{cfg['name']}  Lv{lvl}（满级）\n{effect}", state="disabled")
        else:
            btn.config(text=f"{cfg['name']}  Lv{lvl}\n{effect}\n升级花费：{cost} 金币",
                       state="normal" if lg.gold >= cost else "disabled")

    def _effect_text(self, key):
        lg = self.logic
        if key == "blade":
            return f"每次砍击砍 {lg.blade_count()} 个头"
        if key == "gale":
            return f"自动每秒砍 {lg.auto_heads_per_sec()} 个头"
        return f"金币 ×{lg.gold_mult():.1f}"

    def refresh_all(self):
        self.draw()
        self.refresh_panel()
        self.update_status()

    def append_log(self, text):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ---- 树布局与绘制 ----

    def compute_layout(self):
        """叶子从左到右等距排列，父节点取子节点水平中点；根在底部向上生长。"""
        g = self.logic.tree
        heads_count = max(1, len(g.heads()))
        gap = max(3.0, min(46.0, (CANVAS_W - 40) / heads_count))
        depths = g.depth_map()
        max_depth = max(depths.values()) if depths else 1
        level_h = min(LEVEL_H, (CANVAS_H - 60) / max(1, max_depth))
        pos = {}
        counter = [0]

        def layout(node):
            kids = g.children[node]
            if not kids:
                x = 20 + counter[0] * gap
                counter[0] += 1
            else:
                child_xs = [layout(k) for k in kids]
                x = (child_xs[0] + child_xs[-1]) / 2
            y = CANVAS_H - 30 - depths[node] * level_h
            pos[node] = (x, y)
            return x

        layout(g.root)
        if pos:
            xs = [p[0] for p in pos.values()]
            offset = (CANVAS_W - (max(xs) - min(xs))) / 2 - min(xs)
            pos = {n: (x + offset, y) for n, (x, y) in pos.items()}
        return pos

    def draw(self):
        self.last_draw = time.perf_counter() * 1000
        c = self.canvas
        c.delete("all")
        self.head_positions = {}
        g = self.logic.tree
        if g.is_dead():
            self._draw_dead_overlay()
            return
        if g.node_count() > DRAW_LIMIT:
            self._draw_swarm(g)
            return

        pos = self.compute_layout()
        head_set = set(g.heads())
        n = len(pos)
        r = NODE_R if n <= 300 else (6 if n <= 700 else 4)
        lw = 2 if n <= 300 else 1

        for node, (x, y) in pos.items():
            p = g.parent.get(node)
            if p is not None and p in pos:
                px, py = pos[p]
                c.create_line(px, py, x, y, fill=COL_EDGE, width=lw)

        ff = self.current_font[0]
        for node, (x, y) in pos.items():
            if node == g.root:
                fill, outline = COL_ROOT
            elif node in head_set:
                fill, outline = COL_HEAD
                self.head_positions[node] = (x, y)
            else:
                fill, outline = COL_BRANCH
            c.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline, width=lw)
            if n <= 120:
                c.create_text(x, y, text=str(node), font=(ff, 7), fill="#FFFFFF")
        if g.root in pos:
            rx, ry = pos[g.root]
            c.create_text(rx, ry + r + 10, text="根", font=(ff, 9), fill=COL_ROOT[0])

    def _draw_dead_overlay(self):
        c = self.canvas
        ff = self.current_font[0]
        c.create_oval(CANVAS_W // 2 - NODE_R, CANVAS_H - 40 - NODE_R,
                      CANVAS_W // 2 + NODE_R, CANVAS_H - 40 + NODE_R,
                      fill=COL_ROOT[0], outline=COL_ROOT[1], width=2)
        c.create_text(CANVAS_W // 2, CANVAS_H - 60, text="根", font=(ff, 9), fill=COL_ROOT[0])
        lg = self.logic
        if lg.game_complete:
            title = f"全部 {TOTAL_ACTS} 目通关！游戏结束"
        elif lg.act_cleared:
            title = f"第 {lg.current_act} 目通关！"
        else:
            title = f"目 {lg.current_act} 第 {lg.current_level} 关通关！"
        c.create_text(CANVAS_W // 2, CANVAS_H // 2 - 20, text=title,
                      font=(ff, 18, "bold"), fill="#B8860B")
        c.create_text(CANVAS_W // 2, CANVAS_H // 2 + 16,
                      text=f"奖励 {int(lg.last_clear_bonus)} 金币",
                      font=(ff, 12), fill="#8B4513")
        hint = "可点「重置本关」重刷金币，或升级装备后点「下一关」" if not lg.game_complete \
            else "已通关全部目，可自由重刷继续堆升级"
        c.create_text(CANVAS_W // 2, CANVAS_H // 2 + 44, text=hint,
                      font=(ff, 10), fill="#404040")

    def _draw_swarm(self, g):
        """节点数过大时的简化绘制：用密集金点表示头，避免上万图元卡死界面。"""
        c = self.canvas
        ff = self.current_font[0]
        heads = g.heads()
        total = len(heads)
        shown = min(total, SWARM_DOTS)
        c.create_text(CANVAS_W // 2, 22,
                      text=f"九头蛇规模过大（{g.node_count()} 节点 / {total} 个头），已简化显示",
                      font=(ff, 11), fill="#8B4513")
        c.create_text(CANVAS_W // 2, 44,
                      text=f"剩余需砍 {g.work_remaining()} 次 —— 升级「疾风」可自动砍头",
                      font=(ff, 10), fill="#404040")
        cols = 40
        area_top, area_bot = 68, CANVAS_H - 24
        dx = (CANVAS_W - 40) / cols
        rows = max(1, int((area_bot - area_top) / dx))
        r = max(2.0, min(6.0, dx / 2.6))
        for i in range(shown):
            row, col = divmod(i, cols)
            if row >= rows:
                break
            x = 20 + col * dx + dx / 2
            y = area_top + row * dx + dx / 2
            c.create_oval(x - r, y - r, x + r, y + r, fill=COL_HEAD[0], outline=COL_HEAD[1], width=1)
        c.create_rectangle(18, area_bot + 2, CANVAS_W - 18, area_bot + 10, fill=COL_ROOT[0], outline="")


if __name__ == "__main__":
    root = tk.Tk()
    app = HydraGameUI(root)
    if root.winfo_exists():
        root.mainloop()
