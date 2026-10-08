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


class HydraLogic:
    """Kirby–Paris 九头蛇游戏逻辑部分（纯状态与算法，不涉及界面）

    九头蛇是一棵有根树：根在底部，每个叶子（除根外）是一个"头"。
    规则（与 OEIS A372593 的算法描述一致）：
    - 砍掉一个头 h（第 m 回合）；若 h 直连根，则不再生；
    - 否则从 h 的祖父节点（h 父节点的父节点）长出 copies(m) 个新头
      （叶子），插入在其所有既有分支的最左侧。
    经典规则 copies(m)=m（线性增长）：无论玩家怎么砍、砍哪个头，
    九头蛇最终必死（Hydra 定理，等价于 ε₀ 归纳，不可在皮亚诺算术
    内证明），但所需步数随初始树规模增长极快。

    树用 父指针 + 显式有序子列表 表示：
    parent = {节点id: 父节点id}（根为 None），children = {节点id: [子节点id,...]}，
    子列表顺序即绘制时的从左到右顺序。
    """

    LINEAR = "linear"       # copies = m（经典 Kirby–Paris 规则）
    EXPONENTIAL = "exp"     # copies = 2^m
    FAST = "fast"           # copies = m^m

    # 快速模拟的节点规模上限（内存保护）；约 350 字节/节点，500 万节点约占 1.8GB
    NODE_CAP = 5000000
    # 仅对指数/快速变体生效：m >= 32 时 2^m 与 m^m 均远超 NODE_CAP，
    # 提前中止以避免计算天文数字的幂；线性变体 copies=m 很小，靠 NODE_CAP 兜底
    COPIES_TURN_CAP = 32

    def __init__(self, edges=None, variant=LINEAR):
        """edges: [(parent, child), ...]，节点 id 须为非负整数且含 0，
        根节点约定为 id=0；每个子节点只能出现一次。edges 为 None/[] 时
        构造只有根的平凡树（已死亡）。"""
        if edges is None:
            edges = []
        ids = {0}
        for p, c in edges:
            ids.add(p)
            ids.add(c)
        self.parent = {i: None for i in sorted(ids)}
        self.children = {i: [] for i in sorted(ids)}
        for p, c in edges:
            if self.parent[c] is not None:
                raise ValueError(f"节点 {c} 出现多个父节点，初始树非法")
            self.parent[c] = p
            self.children[p].append(c)
        self.root = 0
        self.variant = variant
        self.turn = 0             # 已进行的回合数（下一回合编号 = turn + 1）
        self.next_id = max(ids) + 1
        self.last_info = None     # 最近一次砍头的 (copies, nodes_after)

    def reset(self, edges=None, variant=None):
        """按新的初始树与变体重置局面"""
        if variant is not None:
            self.variant = variant
        self.__init__(edges, self.variant)

    def node_count(self):
        return len(self.parent)

    def is_dead(self):
        """只剩根节点时九头蛇死亡"""
        return len(self.parent) == 1

    def heads(self):
        """返回所有可砍的头（非根叶子），按深度优先、子列表从左到右的顺序；
        最后一个即最右边的头"""
        result = []
        stack = [self.root]
        while stack:
            node = stack.pop()
            kids = self.children[node]
            if not kids and node != self.root:
                result.append(node)
            stack.extend(reversed(kids))
        return result

    def copy_count(self, m):
        """第 m 回合（从 1 开始）砍头后再生长出的新头数"""
        if self.variant == self.LINEAR:
            return m
        if self.variant == self.EXPONENTIAL:
            return 2 ** m
        return m ** m       # FAST

    def cut_head(self, head):
        """砍掉一个头并执行再生。

        返回 (状态, 新头数)：
        - ("ok", copies): 正常砍头，已再生
        - ("dead", copies): 砍完后只剩根，九头蛇死亡
        - ("invalid", 0): head 不是合法的头（非叶子/是根/不存在）
        - ("overflow", 0): 再生规模超过内存上限，局面未改变
        """
        if self.is_dead() or head not in self.parent or head == self.root:
            return "invalid", 0
        if self.children[head]:
            return "invalid", 0
        m = self.turn + 1
        x = self.parent[head]
        p = self.parent[x]
        if p is None:
            copies = 0      # 头直连根：不再生
        else:
            # 指数/快速变体在回合数很大时 copies 是天文数字，提前中止避免慢幂运算
            if self.variant != self.LINEAR and m >= self.COPIES_TURN_CAP:
                return "overflow", 0
            copies = self.copy_count(m)
            if self.node_count() + copies > self.NODE_CAP:
                return "overflow", 0
        # 执行：移除头，再从祖父节点 p 的最左侧插入 copies 个新头
        self.turn = m
        self.children[x].remove(head)
        del self.parent[head]
        if p is not None:
            new_ids = []
            for _ in range(copies):
                nid = self.next_id
                self.next_id += 1
                self.parent[nid] = p
                new_ids.append(nid)
            self.children[p] = new_ids + self.children[p]
            for nid in new_ids:
                self.children[nid] = []
        self.last_info = (copies, self.node_count())
        if self.is_dead():
            return "dead", copies
        return "ok", copies

    def auto_pick_head(self):
        """自动模式策略：砍最右边的头（OEIS A372593 的标准策略）。
        从根沿“最后一个子节点”一路下行到叶子即最右头，O(深度)，
        与 heads()[-1] 等价但避免每步 O(N) 全树扫描（大树下快几个量级）。"""
        node = self.root
        kids = self.children[node]
        if not kids:
            return None     # 只剩根，已死亡
        while kids:
            node = kids[-1]
            kids = self.children[node]
        return node

    def run_to_death(self, max_nodes=None, max_steps=1000000):
        """后台快速模拟直到死亡或触及上限。

        返回 (dead, steps, peak_nodes, aborted_reason)：
        - dead=True 时 steps 为总步数，aborted_reason 为 None
        - aborted_reason: "nodes"（再生规模超上限）/ "steps"（步数超上限）
        """
        if max_nodes is None:
            max_nodes = self.NODE_CAP
        peak = self.node_count()
        while not self.is_dead():
            head = self.auto_pick_head()
            if head is None:
                return True, self.turn, peak, None
            status, _ = self.cut_head(head)
            if status == "overflow":
                return False, self.turn, peak, "nodes"
            peak = max(peak, self.node_count())
            if self.turn >= max_steps:
                return False, self.turn, peak, "steps"
        return True, self.turn, peak, None


# 预设初始树：{名称: [(parent, child), ...]}，根固定为 0。
# 直线树规模越大，死亡步数增长极快（OEIS A372593）：
# 3/4/5/6 节点直线分别为 3/9/49/1230 步；7 节点直线的对局长度在实践中
# 算不完（节点峰值远低于内存上限，却会一路磨到步数上限才中止），
# 用于展示“步数爆炸”现象——此时可点「停止模拟」随时中断。
PRESETS = {
    "3节点直线": [(0, 1), (1, 2)],
    "4节点直线": [(0, 1), (1, 2), (2, 3)],
    "5节点直线": [(0, 1), (1, 2), (2, 3), (3, 4)],
    "Y形小树": [(0, 1), (1, 2), (1, 3), (3, 4)],
    "6节点直线（1230步）": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5)],
    "7节点直线（步数爆炸）": [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6)],
}

# 变体中文名（m 为当前回合数）
VARIANT_NAMES = {
    HydraLogic.LINEAR: "线性 copies=m（经典）",
    HydraLogic.EXPONENTIAL: "指数 copies=2^m",
    HydraLogic.FAST: "快速 copies=m^m",
}

# 界面绘制参数
CANVAS_W = 860
CANVAS_H = 430
RENDER_NODE_LIMIT = 2000      # 超过该节点数停止绘图，转后台快速模拟
NODE_R = 9                    # 节点半径
LEVEL_H = 62                  # 层高
AUTO_STEP_MS = 120            # 自动模式单步动画间隔
FAST_CHUNK_STEPS = 5000       # 快速模拟每个 after 周期的最大步数
FAST_CHUNK_BUDGET_S = 0.1     # 快速模拟每个 after 周期的时间预算（秒）；
                              # 大树单步很慢，用时间预算保证界面不卡死、停止按钮可用


class HydraUI(PDFToolBase):
    """九头蛇博弈模拟器界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = HydraLogic(PRESETS["4节点直线"], HydraLogic.LINEAR)
        self.auto_mode = False
        self.auto_pending_id = None
        self.fast_running = False
        self.head_positions = {}    # {head_id: (x, y)}，供点击命中检测
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("九头蛇博弈模拟器")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：预设、变体、模式、重置
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="初始九头蛇:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.preset_var = tk.StringVar(value="4节点直线")
        preset_box = ttk.Combobox(
            control_frame, textvariable=self.preset_var, width=16,
            values=list(PRESETS.keys()), state="readonly", font=(font_family, 10)
        )
        preset_box.pack(side=tk.LEFT, padx=(4, 12))
        preset_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Label(control_frame, text="增长变体:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.variant_var = tk.StringVar(value=HydraLogic.LINEAR)
        variant_box = ttk.Combobox(
            control_frame, textvariable=self.variant_var, width=20,
            values=list(VARIANT_NAMES.keys()), state="readonly", font=(font_family, 10)
        )
        variant_box.pack(side=tk.LEFT, padx=(4, 12))
        variant_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        self.auto_btn = ttk.Button(control_frame, text="自动模拟", command=self.toggle_auto,
                                   style='Custom.TButton')
        self.auto_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.stop_btn = ttk.Button(control_frame, text="停止模拟", command=self.stop_fast_simulation,
                                   style='Custom.TButton', state="disabled")
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(control_frame, text="重置", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏：回合、节点数、头数
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 树画布
        self.canvas = tk.Canvas(
            main_frame, width=CANVAS_W, height=CANVAS_H,
            bg="#F5F0E6", highlightthickness=1, highlightbackground="#8B7355"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.canvas.bind("<Motion>", self.on_canvas_motion)

        # 日志面板
        log_frame = ttk.LabelFrame(main_frame, text="对局日志", padding="6")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self.log_text = tk.Text(log_frame, height=7, width=100, state=tk.DISABLED,
                                font=(font_family, 9), bg="#FFFFFF", wrap=tk.WORD)
        log_scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.config(yscrollcommand=log_scroll.set)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('TLabelframe.Label', font=(font_family, 10, "bold"))

    # ---- 对局流程 ----

    def new_game(self):
        """按当前预设/变体重开一局"""
        self.cancel_auto()
        self.fast_running = False
        edges = PRESETS[self.preset_var.get()]
        self.game = HydraLogic(edges, self.variant_var.get())
        self.auto_btn.config(text="自动模拟", state="normal")
        self.stop_btn.config(state="disabled")
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)
        variant_name = VARIANT_NAMES[self.game.variant].split()[0]
        self.append_log(f"新对局：{self.preset_var.get()}，变体 {variant_name}。"
                        f"手动模式下点击金色的头砍掉它。")
        self.draw()
        self.update_status()

    def toggle_auto(self):
        """切换 手动/自动 模式"""
        if self.fast_running:
            return
        if not self.auto_mode:
            self.auto_mode = True
            self.auto_btn.config(text="停止自动")
            self.append_log("切换到自动模式：按经典策略从最右边的头开始砍。")
            self.schedule_auto_step()
        else:
            self.cancel_auto()
            self.auto_mode = False
            self.auto_btn.config(text="自动模拟")
            self.append_log("已停止自动模拟（可切换回手动继续砍头）。")

    def cancel_auto(self):
        """取消尚未执行的自动步进"""
        if self.auto_pending_id is not None:
            self.root.after_cancel(self.auto_pending_id)
            self.auto_pending_id = None

    def schedule_auto_step(self):
        if self.auto_pending_id is None:
            self.auto_pending_id = self.root.after(AUTO_STEP_MS, self.do_auto_step)

    def do_auto_step(self):
        """自动模式：执行一步砍头动画；树太大时转后台快速模拟"""
        self.auto_pending_id = None
        if not self.auto_mode or self.game.is_dead():
            return
        if self.game.node_count() > RENDER_NODE_LIMIT:
            self.start_fast_simulation()
            return
        self.do_cut(self.game.auto_pick_head(), log_prefix="自动")
        if not self.game.is_dead() and self.auto_mode:
            self.schedule_auto_step()

    def do_cut(self, head, log_prefix="手动"):
        """执行一次砍头并刷新界面"""
        if head is None or self.game.is_dead():
            return
        before = self.game.node_count()
        status, copies = self.game.cut_head(head)
        if status == "invalid":
            return
        if status == "overflow":
            # 下一步再生规模将超内存上限：转后台快速模拟，由其统一报告中止
            self.append_log(f"第 {self.game.turn + 1} 回合的再生规模将超过节点上限 "
                            f"{HydraLogic.NODE_CAP}，转入后台快速模拟。")
            self.start_fast_simulation()
            return
        after = self.game.node_count()
        self.append_log(
            f"{log_prefix} 第 {self.game.turn} 回合：砍掉头 #{head}，"
            f"从祖父节点长出 {copies} 个新头，节点 {before} → {after}")
        self.draw()
        self.update_status()
        if status == "dead":
            self.on_hydra_dead()

    def on_hydra_dead(self):
        """九头蛇死亡：停止自动模式并弹窗报告"""
        self.cancel_auto()
        self.auto_mode = False
        self.auto_btn.config(text="自动模拟")
        variant_name = VARIANT_NAMES[self.game.variant].split()[0]
        msg = (f"九头蛇死亡！\n初始树：{self.preset_var.get()}\n"
               f"增长变体：{variant_name}\n总步数：{self.game.turn}")
        self.append_log(msg.replace("\n", "，"))
        messagebox.showinfo("模拟结束", msg)

    # ---- 后台快速模拟 ----

    def start_fast_simulation(self):
        """树规模超出渲染上限：停止绘图，转后台分块快速模拟"""
        self.cancel_auto()
        self.fast_running = True
        self.auto_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.canvas.delete("all")
        self.canvas.create_text(
            CANVAS_W // 2, CANVAS_H // 2,
            text=f"节点数已超过 {RENDER_NODE_LIMIT}，停止绘图，后台快速模拟中…",
            font=(self.current_font[0], 12), fill="#8B4513", width=CANVAS_W - 60)
        self.append_log(f"节点数超过渲染上限 {RENDER_NODE_LIMIT}，转入后台快速模拟（不再逐步绘图）。")
        self.root.after(50, self.fast_sim_chunk)

    def fast_sim_chunk(self):
        """每个 after 周期执行一批步数，保持界面可响应。
        同时受“步数上限”与“时间预算”双重约束：大树单步很慢时，
        时间预算先到就先让出主循环，避免界面卡死、停止按钮失灵。"""
        if not self.fast_running:
            return
        g = self.game
        deadline = time.perf_counter() + FAST_CHUNK_BUDGET_S
        for _ in range(FAST_CHUNK_STEPS):
            if g.is_dead():
                break
            head = g.auto_pick_head()
            if head is None:
                break
            status, _ = g.cut_head(head)
            if status == "overflow":
                self.finish_fast_simulation(
                    dead=False,
                    reason=f"第 {g.turn + 1} 回合的再生规模超过节点上限 "
                           f"{HydraLogic.NODE_CAP}，模拟中止。该变体下规模增长过快，"
                           f"无法在内存限制内跑完（九头蛇理论上仍必死）。")
                return
            if g.turn >= 1000000:
                self.finish_fast_simulation(
                    dead=False,
                    reason=f"步数超过 1000000 上限，模拟中止（节点数 {g.node_count()}）。")
                return
            if time.perf_counter() > deadline:
                break
        self.update_status()
        if g.is_dead():
            self.finish_fast_simulation(dead=True, reason=None)
        else:
            self.root.after(20, self.fast_sim_chunk)

    def finish_fast_simulation(self, dead, reason):
        """快速模拟结束：恢复界面并报告结果"""
        self.fast_running = False
        self.auto_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        variant_name = VARIANT_NAMES[self.game.variant].split()[0]
        if dead:
            msg = (f"九头蛇死亡！\n初始树：{self.preset_var.get()}\n"
                   f"增长变体：{variant_name}\n总步数：{self.game.turn}\n"
                   f"（后台快速模拟完成，中途未逐步绘图）")
            self.append_log(msg.replace("\n", "，"))
            self.update_status()
            messagebox.showinfo("模拟结束", msg)
        else:
            self.append_log(reason)
            self.update_status()
            messagebox.showwarning("模拟中止", reason)

    def stop_fast_simulation(self):
        """用户手动中断后台快速模拟：停止分块循环并报告当前进度"""
        if not self.fast_running:
            return
        self.fast_running = False
        self.auto_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.canvas.delete("all")
        self.canvas.create_text(
            CANVAS_W // 2, CANVAS_H // 2,
            text="模拟已手动停止。可点击「重置」重新开始，或切换预设 / 变体。",
            font=(self.current_font[0], 12), fill="#8B4513", width=CANVAS_W - 60)
        self.append_log(f"已手动停止模拟：当前第 {self.game.turn} 回合，"
                        f"节点数 {self.game.node_count()}，九头蛇尚未死亡（理论上仍必死）。")
        self.update_status()

    # ---- 手动点击 ----

    def on_canvas_click(self, event):
        """手动模式下点击金色的头执行砍头"""
        if self.auto_mode or self.fast_running or self.game.is_dead():
            return
        head = self.hit_test_head(event.x, event.y)
        if head is not None:
            self.do_cut(head, log_prefix="手动")

    def on_canvas_motion(self, event):
        """悬停在头上时切换手型光标"""
        if self.auto_mode or self.fast_running:
            return
        head = self.hit_test_head(event.x, event.y)
        self.canvas.config(cursor="hand2" if head is not None else "")

    def hit_test_head(self, x, y):
        """像素坐标 → 命中的头 id；未命中返回 None"""
        for hid, (hx, hy) in self.head_positions.items():
            if (x - hx) ** 2 + (y - hy) ** 2 <= (NODE_R + 4) ** 2:
                return hid
        return None

    # ---- 状态与日志 ----

    def update_status(self):
        """刷新状态栏：回合、节点数、剩余头数"""
        g = self.game
        state = "已死亡" if g.is_dead() else ("自动模拟中" if self.auto_mode else "等待砍头")
        self.status_var.set(
            f"回合 {g.turn}    节点数 {g.node_count()}    "
            f"剩余头数 {len(g.heads())}    [{state}]")

    def append_log(self, text):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ---- 树布局与绘制 ----

    def compute_layout(self):
        """计算各节点像素坐标：叶子从左到右等距排列，父节点取子节点水平中点。

        根在底部（y 最大），向上生长。返回 {node_id: (x, y)}。
        """
        g = self.game
        heads_count = max(1, len(g.heads()))
        # 间距随头数自适应收缩，整体居中
        gap = max(4.0, min(48.0, (CANVAS_W - 40) / heads_count))

        # 自根向下层序遍历计算深度
        depth = {g.root: 0}
        order = [g.root]
        idx = 0
        while idx < len(order):
            node = order[idx]
            idx += 1
            for k in g.children[node]:
                depth[k] = depth[node] + 1
                order.append(k)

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
            y = CANVAS_H - 30 - depth[node] * LEVEL_H
            pos[node] = (x, y)
            return x

        layout(g.root)

        # 水平整体平移到画布中心
        if pos:
            xs = [p[0] for p in pos.values()]
            offset = (CANVAS_W - (max(xs) - min(xs))) / 2 - min(xs)
            pos = {n: (x + offset, y) for n, (x, y) in pos.items()}
        return pos

    def draw(self):
        """重绘整棵九头蛇树；节点数超限时只显示提示文字"""
        self.canvas.delete("all")
        self.head_positions = {}
        g = self.game
        if g.node_count() > RENDER_NODE_LIMIT:
            self.canvas.create_text(
                CANVAS_W // 2, CANVAS_H // 2,
                text=f"当前节点数 {g.node_count()}，超过渲染上限 {RENDER_NODE_LIMIT}，暂停绘图。",
                font=(self.current_font[0], 12), fill="#8B4513", width=CANVAS_W - 60)
            return
        pos = self.compute_layout()
        head_set = set(g.heads())

        # 先画连线，再画节点（节点覆盖在线上）
        for node, (x, y) in pos.items():
            p = g.parent.get(node)
            if p is not None and p in pos:
                px, py = pos[p]
                self.canvas.create_line(px, py, x, y, fill="#6B8E23", width=2)

        font_family = self.current_font[0]
        for node, (x, y) in pos.items():
            if node == g.root:
                fill, outline = "#8B4513", "#5C2E0D"     # 根：棕色
            elif node in head_set:
                fill, outline = "#FFD700", "#DAA520"     # 头：金色可点击
                self.head_positions[node] = (x, y)
            else:
                fill, outline = "#2E8B57", "#1F5F3B"     # 普通枝干：绿色
            self.canvas.create_oval(x - NODE_R, y - NODE_R, x + NODE_R, y + NODE_R,
                                    fill=fill, outline=outline, width=2)
            # 节点太多时不写编号，避免糊成一团
            if len(pos) <= 120:
                self.canvas.create_text(x, y, text=str(node),
                                        font=(font_family, 7), fill="#FFFFFF")
        # 根部标注
        if g.root in pos:
            rx, ry = pos[g.root]
            self.canvas.create_text(rx, ry + NODE_R + 12, text="根",
                                    font=(font_family, 9), fill="#8B4513")


if __name__ == "__main__":
    root = tk.Tk()
    app = HydraUI(root)
    if root.winfo_exists():
        root.mainloop()
