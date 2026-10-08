# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import math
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


# ============================= 境界定义 =============================
REALMS = [
    "行星级", "恒星级", "银河级", "星系级", "超星系级",
    "星系团级", "超星系团级", "可视宇宙级", "宇宙级",
]
STAGES_PER_REALM = 10  # 每个境界 10 阶

# 每阶所需灵力 = base * growth^stage_index（跨大境界递增）
QI_BASE = 100
QI_GROWTH = 1.35

# 突破成功率基础值（大境界间），阶内突破 100%
BREAKTHROUGH_BASE_RATE = {
    1: 0.95,  # 行星→恒星
    2: 0.85,  # 恒星→银河
    3: 0.75,  # 银河→星系
    4: 0.65,  # 星系→超星系
    5: 0.55,  # 超星系→星系团
    6: 0.45,  # 星系团→超星系团
    7: 0.35,  # 超星系团→可视宇宙
    8: 0.25,  # 可视宇宙→宇宙
}

# 灵根及修炼速度倍率
SPIRIT_ROOTS = {
    "金": 1.0, "木": 1.1, "水": 1.0, "火": 0.9, "土": 1.2,
}

# ============================= 怪物/敌人定义 =============================
# (名称, 境界索引, 阶数, 攻击力, 生命值, 灵石奖励, 材料奖励)
def _make_enemy(realm_idx, stage, name):
    """根据境界生成敌人属性"""
    base_hp = 50 + realm_idx * 80 + stage * 15
    base_atk = 5 + realm_idx * 12 + stage * 3
    hp = int(base_hp * (1 + random.uniform(-0.1, 0.1)))
    atk = int(base_atk * (1 + random.uniform(-0.1, 0.1)))
    stone_reward = (realm_idx + 1) * 10 + stage * 5 + random.randint(0, 10)
    mat_chance = min(0.3 + realm_idx * 0.05, 0.7)
    return {
        "name": name, "realm_idx": realm_idx, "stage": stage,
        "hp": hp, "max_hp": hp, "atk": atk,
        "stone_reward": stone_reward, "mat_chance": mat_chance,
    }

# 历练场景池
ENCOUNTER_POOLS = {
    0: [("星际游尘", 0, 3), ("行星碎片兽", 0, 7), ("陨石精", 0, 9)],
    1: [("恒星焰灵", 1, 2), ("日冕巨兽", 1, 6), ("太阳风妖", 1, 9)],
    2: [("银河旋臂蛇", 2, 1), ("银心守卫", 2, 5), ("暗物质幽灵", 2, 8)],
    3: [("星系碰撞者", 3, 2), ("引力透镜兽", 3, 6), ("星际尘埃龙", 3, 9)],
    4: [("超星系游龙", 4, 1), ("宇宙纤维蛇", 4, 5), ("虚空巨鲸", 4, 9)],
    5: [("星系团霸主", 5, 2), ("引力井魔", 5, 6), ("暗能量巨人", 5, 9)],
    6: [("超星系团之王", 6, 3), ("宇宙网蜘蛛", 6, 7), ("大尺度结构兽", 6, 9)],
    7: [("可视宇宙守护者", 7, 2), ("宇宙微波精", 7, 6), ("红移巨兽", 7, 9)],
    8: [("宇宙终极意志", 8, 3), ("混沌本源体", 8, 7), ("创世星神", 8, 10)],
}

# ============================= 丹药配方 =============================
PILL_RECIPES = {
    "聚灵丹": {"material_cost": 3, "effect": "qi_boost", "value": 0.5,
               "desc": "恢复当前所需灵力的 50%"},
    "破境丹": {"material_cost": 5, "effect": "breakthrough_boost", "value": 0.2,
               "desc": "下次突破成功率 +20%"},
    "疗伤丹": {"material_cost": 2, "effect": "heal", "value": 0.4,
               "desc": "恢复 40% 最大生命值"},
    "强化丹": {"material_cost": 4, "effect": "atk_boost", "value": 0.3,
               "desc": "下次战斗攻击力 +30%"},
}


# ============================= 游戏逻辑 =============================
class XiuxianLogic:
    """修仙游戏纯逻辑层（不涉及界面）"""

    def __init__(self):
        self.reset()

    def reset(self):
        """重置游戏状态"""
        # 灵根随机
        self.spirit_root = random.choice(list(SPIRIT_ROOTS.keys()))
        self.spirit_mult = SPIRIT_ROOTS[self.spirit_root]
        # 境界
        self.realm_idx = 0
        self.stage = 1
        # 资源
        self.qi = 0          # 当前灵力
        self.stones = 0      # 灵石
        self.materials = 0   # 炼丹材料
        # 生命
        self.max_hp = 100
        self.hp = 100
        # 攻击力
        self.base_atk = 10
        # 丹药增益（临时）
        self.breakthrough_bonus = 0.0  # 突破成功率加成
        self.atk_bonus = 0.0           # 攻击力加成比例
        # 统计
        self.total_cultivations = 0
        self.battles_won = 0
        self.battles_lost = 0
        self.pills_crafted = 0
        # 背包
        self.inventory = {
            "聚灵丹": 0, "破境丹": 0, "疗伤丹": 0, "强化丹": 0,
        }

    # ---------- 属性计算 ----------
    @property
    def realm_name(self):
        return REALMS[self.realm_idx]

    @property
    def full_title(self):
        return f"{self.realm_name} {self.stage}阶"

    @property
    def qi_needed(self):
        """当前阶升到下一阶所需灵力"""
        global_stage = self.realm_idx * STAGES_PER_REALM + self.stage
        return int(QI_BASE * (QI_GROWTH ** global_stage))

    @property
    def attack_power(self):
        """当前攻击力（含增益）"""
        bonus = 1.0 + self.atk_bonus
        return int(self.base_atk * bonus)

    @property
    def cultivation_amount(self):
        """每次修炼获得的灵力"""
        base = int(10 + self.realm_idx * 5 + self.stage * 2)
        return max(1, int(base * self.spirit_mult))

    # ---------- 修炼 ----------
    def cultivate(self):
        """执行一次修炼，返回获得的灵力量"""
        amount = self.cultivation_amount
        self.qi += amount
        self.total_cultivations += 1
        return amount

    def can_advance(self):
        """是否可以提升当前阶"""
        if self.stage >= STAGES_PER_REALM:
            return False  # 需要突破
        return self.qi >= self.qi_needed

    def advance_stage(self):
        """提升 1 阶（阶内，100% 成功）。返回 True 表示成功"""
        if not self.can_advance():
            return False
        self.qi -= self.qi_needed
        self.stage += 1
        self._on_realm_up()
        return True

    def can_breakthrough(self):
        """是否可以尝试突破到下一大境界"""
        return self.stage >= STAGES_PER_REALM and self.qi >= self.qi_needed

    def breakthrough(self):
        """尝试突破到下一大境界。返回 (成功, 信息)"""
        if not self.can_breakthrough():
            return False, "尚未满足突破条件"
        if self.realm_idx >= len(REALMS) - 1:
            return False, "已达最高境界——宇宙级！"
        cost = self.qi_needed
        self.qi -= cost
        rate = BREAKTHROUGH_BASE_RATE.get(self.realm_idx + 1, 0.2) + self.breakthrough_bonus
        self.breakthrough_bonus = 0.0
        if random.random() < rate:
            self.realm_idx += 1
            self.stage = 1
            self._on_realm_up()
            return True, f"突破成功！晋升为 {self.full_title}！"
        else:
            # 突破失败，损失部分灵力和生命
            loss = int(cost * 0.3)
            self.qi = max(0, self.qi - loss)
            self.hp = max(1, self.hp - int(self.max_hp * 0.2))
            return False, f"突破失败！损失 {loss} 灵力，修为受损。"

    def _on_realm_up(self):
        """境界提升时的属性成长"""
        self.max_hp += 20 + self.realm_idx * 15
        self.hp = min(self.hp + 30, self.max_hp)
        self.base_atk += 5 + self.realm_idx * 3

    # ---------- 战斗 ----------
    def get_encounter(self):
        """获取一个历练敌人（根据当前境界）"""
        pool = ENCOUNTER_POOLS.get(self.realm_idx, ENCOUNTER_POOLS[8])
        name, r_idx, r_stage = random.choice(pool)
        # 敌人强度在当前境界范围内浮动
        stage_var = random.randint(max(1, self.stage - 3), self.stage + 2)
        stage_var = min(stage_var, STAGES_PER_REALM)
        return _make_enemy(r_idx, stage_var, name)

    def fight(self, enemy):
        """回合制战斗。返回 (胜利, 战斗日志列表, 奖励信息)"""
        log = []
        player_hp = self.hp
        player_atk = self.attack_power
        enemy_hp = enemy["hp"]
        enemy_atk = enemy["atk"]
        rounds = 0
        max_rounds = 50

        log.append(f"遭遇 {enemy['name']}（{REALMS[enemy['realm_idx']]} {enemy['stage']}阶）")
        log.append(f"我方 HP:{player_hp} ATK:{player_atk}  vs  敌方 HP:{enemy_hp} ATK:{enemy_atk}")
        log.append("——— 战斗开始 ———")

        while player_hp > 0 and enemy_hp > 0 and rounds < max_rounds:
            rounds += 1
            # 玩家攻击
            dmg_to_enemy = max(1, player_atk + random.randint(-3, 5))
            enemy_hp -= dmg_to_enemy
            log.append(f"第{rounds}回合：你造成 {dmg_to_enemy} 伤害（敌方剩余 {max(0, enemy_hp)} HP）")
            if enemy_hp <= 0:
                break
            # 敌人攻击
            dmg_to_player = max(1, enemy_atk + random.randint(-2, 4))
            player_hp -= dmg_to_player
            log.append(f"  → {enemy['name']} 反击 {dmg_to_player} 伤害（你剩余 {max(0, player_hp)} HP）")

        self.hp = max(0, player_hp)
        self.atk_bonus = 0.0  # 清除攻击增益

        if enemy_hp <= 0:
            self.battles_won += 1
            stones = enemy["stone_reward"]
            self.stones += stones
            mat_got = 0
            if random.random() < enemy["mat_chance"]:
                mat_got = random.randint(1, 2 + self.realm_idx)
                self.materials += mat_got
            reward_parts = [f"灵石 +{stones}"]
            if mat_got > 0:
                reward_parts.append(f"材料 +{mat_got}")
            log.append(f"——— 胜利！获得：{', '.join(reward_parts)} ———")
            return True, log, ", ".join(reward_parts)
        else:
            self.battles_lost += 1
            log.append("——— 战败！你被击败了…… ———")
            return False, log, "无"

    def rest(self):
        """休息恢复生命值"""
        if self.hp >= self.max_hp:
            return 0
        heal = int(self.max_hp * 0.3)
        self.hp = min(self.hp + heal, self.max_hp)
        return heal

    # ---------- 炼丹 ----------
    def can_craft(self, pill_name):
        """是否可以炼制某丹药"""
        if pill_name not in PILL_RECIPES:
            return False
        return self.materials >= PILL_RECIPES[pill_name]["material_cost"]

    def craft_pill(self, pill_name):
        """炼制丹药。返回 (成功, 信息)"""
        if not self.can_craft(pill_name):
            cost = PILL_RECIPES[pill_name]["material_cost"]
            return False, f"材料不足（需要 {cost}，拥有 {self.materials}）"
        self.materials -= PILL_RECIPES[pill_name]["material_cost"]
        self.inventory[pill_name] = self.inventory.get(pill_name, 0) + 1
        self.pills_crafted += 1
        return True, f"成功炼制 {pill_name}！"

    def use_pill(self, pill_name):
        """使用丹药。返回 (成功, 信息)"""
        if self.inventory.get(pill_name, 0) <= 0:
            return False, f"没有 {pill_name}"
        self.inventory[pill_name] -= 1
        recipe = PILL_RECIPES[pill_name]
        if recipe["effect"] == "qi_boost":
            boost = int(self.qi_needed * recipe["value"])
            self.qi += boost
            return True, f"灵力 +{boost}"
        elif recipe["effect"] == "breakthrough_boost":
            self.breakthrough_bonus += recipe["value"]
            return True, f"突破成功率 +{recipe['value']*100:.0f}%"
        elif recipe["effect"] == "heal":
            heal = int(self.max_hp * recipe["value"])
            self.hp = min(self.hp + heal, self.max_hp)
            return True, f"生命 +{heal}"
        elif recipe["effect"] == "atk_boost":
            self.atk_bonus += recipe["value"]
            return True, f"攻击力 +{recipe['value']*100:.0f}%（下次战斗有效）"
        return False, "未知丹药效果"


# ============================= UI 层 =============================
class XiuxianUI(PDFToolBase):
    """修仙游戏界面"""

    # 配色方案（宇宙深空主题）
    BG_DARK = "#0a0a1a"
    BG_PANEL = "#111128"
    BG_CARD = "#1a1a3a"
    GOLD = "#ffd700"
    CYAN = "#00e5ff"
    RED = "#ff4444"
    GREEN = "#44ff88"
    WHITE = "#e0e0e0"
    GRAY = "#888888"
    PURPLE = "#bb88ff"

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.logic = XiuxianLogic()
        self._setup_window()
        self._build_ui()
        self._refresh_all()
        self._log("欢迎来到修仙世界！", "gold")
        self._log(f"你觉醒了 {self.logic.spirit_root}系灵根，开始修炼之旅……", "cyan")
        self._log("点击「修炼」积累灵力，提升境界！", "info")
        self.root.mainloop()

    def _setup_window(self):
        self.root.title("修仙模拟器")
        self.root.configure(bg=self.BG_DARK)
        self.root.resizable(True, True)
        self.root.minsize(900, 600)

    def _build_ui(self):
        # 主框架
        main = tk.Frame(self.root, bg=self.BG_DARK)
        main.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # 左：角色信息
        left = tk.Frame(main, bg=self.BG_PANEL, width=220)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
        left.pack_propagate(False)
        self._build_info_panel(left)

        # 中：操作区
        center = tk.Frame(main, bg=self.BG_PANEL)
        center.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        self._build_action_panel(center)

        # 右：日志
        right = tk.Frame(main, bg=self.BG_PANEL, width=280)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))
        self._build_log_panel(right)

    # ---------- 左侧角色信息 ----------
    def _build_info_panel(self, parent):
        lbl_opts = dict(bg=self.BG_PANEL, fg=self.GOLD, font=(self.current_font[0], 11, "bold"))

        tk.Label(parent, text="【角色信息】", **lbl_opts).pack(pady=(10, 6))

        self.lbl_title = tk.Label(parent, text="", bg=self.BG_PANEL, fg=self.CYAN,
                                  font=(self.current_font[0], 13, "bold"))
        self.lbl_title.pack(pady=(0, 8))

        info_opts = dict(bg=self.BG_PANEL, fg=self.WHITE, font=(self.current_font[0], 10), anchor="w")
        self.lbl_spirit_root = tk.Label(parent, text="", **info_opts)
        self.lbl_spirit_root.pack(fill=tk.X, padx=12, pady=2)

        self.lbl_realm = tk.Label(parent, text="", **info_opts)
        self.lbl_realm.pack(fill=tk.X, padx=12, pady=2)

        self.lbl_hp = tk.Label(parent, text="", **info_opts)
        self.lbl_hp.pack(fill=tk.X, padx=12, pady=2)

        self.lbl_atk = tk.Label(parent, text="", **info_opts)
        self.lbl_atk.pack(fill=tk.X, padx=12, pady=2)

        # 灵力进度条
        tk.Label(parent, text="—— 灵力 ——", bg=self.BG_PANEL, fg=self.GRAY,
                 font=(self.current_font[0], 9)).pack(pady=(12, 2))
        self.qi_bar_canvas = tk.Canvas(parent, height=22, bg=self.BG_CARD, highlightthickness=0)
        self.qi_bar_canvas.pack(fill=tk.X, padx=12, pady=2)
        self.lbl_qi_text = tk.Label(parent, text="", bg=self.BG_PANEL, fg=self.CYAN,
                                    font=(self.current_font[0], 9))
        self.lbl_qi_text.pack(pady=(0, 4))

        # 资源
        tk.Label(parent, text="—— 资源 ——", bg=self.BG_PANEL, fg=self.GRAY,
                 font=(self.current_font[0], 9)).pack(pady=(8, 2))
        self.lbl_stones = tk.Label(parent, text="", **info_opts)
        self.lbl_stones.pack(fill=tk.X, padx=12, pady=1)
        self.lbl_materials = tk.Label(parent, text="", **info_opts)
        self.lbl_materials.pack(fill=tk.X, padx=12, pady=1)

        # 统计
        tk.Label(parent, text="—— 统计 ——", bg=self.BG_PANEL, fg=self.GRAY,
                 font=(self.current_font[0], 9)).pack(pady=(8, 2))
        self.lbl_stats = tk.Label(parent, text="", bg=self.BG_PANEL, fg=self.GRAY,
                                  font=(self.current_font[0], 9), anchor="w", justify="left")
        self.lbl_stats.pack(fill=tk.X, padx=12, pady=1)

        # 重新开始
        tk.Button(parent, text="重新开始", bg=self.BG_CARD, fg=self.GRAY,
                  font=(self.current_font[0], 9), relief=tk.FLAT, cursor="hand2",
                  command=self._on_restart).pack(side=tk.BOTTOM, pady=10)

    # ---------- 中间操作区 ----------
    def _build_action_panel(self, parent):
        tk.Label(parent, text="【修炼场】", bg=self.BG_PANEL, fg=self.GOLD,
                 font=(self.current_font[0], 11, "bold")).pack(pady=(10, 8))

        btn_opts = dict(
            font=(self.current_font[0], 11), relief=tk.FLAT, cursor="hand2",
            activebackground=self.BG_CARD, width=18, height=2,
        )

        # 修炼按钮
        self.btn_cultivate = tk.Button(
            parent, text="⚡ 修炼", bg="#1a2a4a", fg=self.CYAN,
            command=self._on_cultivate, **btn_opts)
        self.btn_cultivate.pack(pady=6)

        # 突破按钮
        self.btn_breakthrough = tk.Button(
            parent, text="🔥 突破大境界", bg="#3a1a1a", fg=self.RED,
            command=self._on_breakthrough, **btn_opts)
        self.btn_breakthrough.pack(pady=6)

        # 历练按钮
        self.btn_fight = tk.Button(
            parent, text="⚔ 外出历练", bg="#1a3a1a", fg=self.GREEN,
            command=self._on_fight, **btn_opts)
        self.btn_fight.pack(pady=6)

        # 休息按钮
        self.btn_rest = tk.Button(
            parent, text="💤 休息恢复", bg="#2a2a3a", fg=self.WHITE,
            command=self._on_rest, **btn_opts)
        self.btn_rest.pack(pady=6)

        # 分隔
        tk.Label(parent, text="——————————", bg=self.BG_PANEL, fg=self.GRAY,
                 font=(self.current_font[0], 9)).pack(pady=6)

        # 炼丹区
        tk.Label(parent, text="【炼丹炉】", bg=self.BG_PANEL, fg=self.PURPLE,
                 font=(self.current_font[0], 11, "bold")).pack(pady=(4, 6))

        pill_frame = tk.Frame(parent, bg=self.BG_PANEL)
        pill_frame.pack(fill=tk.X, padx=20)

        for i, (pill_name, recipe) in enumerate(PILL_RECIPES.items()):
            row = tk.Frame(pill_frame, bg=self.BG_PANEL)
            row.pack(fill=tk.X, pady=2)
            tk.Button(
                row, text=f"炼制 {pill_name}（材料×{recipe['material_cost']}）",
                bg=self.BG_CARD, fg=self.PURPLE, font=(self.current_font[0], 9),
                relief=tk.FLAT, cursor="hand2", width=24,
                command=lambda p=pill_name: self._on_craft(p)
            ).pack(side=tk.LEFT, padx=2)
            tk.Button(
                row, text="服用", bg="#2a1a3a", fg=self.PURPLE,
                font=(self.current_font[0], 9), relief=tk.FLAT, cursor="hand2", width=6,
                command=lambda p=pill_name: self._on_use_pill(p)
            ).pack(side=tk.LEFT, padx=2)

    # ---------- 右侧日志 ----------
    def _build_log_panel(self, parent):
        tk.Label(parent, text="【修仙日志】", bg=self.BG_PANEL, fg=self.GOLD,
                 font=(self.current_font[0], 11, "bold")).pack(pady=(10, 6))

        self.log_text = tk.Text(
            parent, bg=self.BG_DARK, fg=self.WHITE,
            font=(self.current_font[0], 10), relief=tk.FLAT,
            wrap=tk.WORD, state=tk.DISABLED, padx=8, pady=8,
            insertbackground=self.WHITE,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # 日志颜色标签
        self.log_text.tag_configure("info", foreground=self.WHITE)
        self.log_text.tag_configure("success", foreground=self.GREEN)
        self.log_text.tag_configure("danger", foreground=self.RED)
        self.log_text.tag_configure("gold", foreground=self.GOLD)
        self.log_text.tag_configure("cyan", foreground=self.CYAN)
        self.log_text.tag_configure("purple", foreground=self.PURPLE)

    # ---------- 日志写入 ----------
    def _log(self, msg, tag="info"):
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n", tag)
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _log_lines(self, lines, tag="info"):
        self.log_text.configure(state=tk.NORMAL)
        for line in lines:
            self.log_text.insert(tk.END, line + "\n", tag)
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    # ---------- 刷新 UI ----------
    def _refresh_all(self):
        lg = self.logic
        self.lbl_title.configure(text=lg.full_title)
        self.lbl_spirit_root.configure(text=f"灵根：{lg.spirit_root}系（×{lg.spirit_mult}）")
        self.lbl_realm.configure(text=f"境界：{lg.realm_name}")
        self.lbl_hp.configure(text=f"生命：{lg.hp} / {lg.max_hp}")
        self.lbl_atk.configure(text=f"攻击：{lg.attack_power}")
        self.lbl_stones.configure(text=f"灵石：{lg.stones}")
        self.lbl_materials.configure(text=f"材料：{lg.materials}")
        self.lbl_stats.configure(
            text=f"修炼次数：{lg.total_cultivations}\n"
                 f"战斗胜/负：{lg.battles_won}/{lg.battles_lost}\n"
                 f"炼丹次数：{lg.pills_crafted}"
        )
        # 灵力进度条
        self._draw_qi_bar()
        # 按钮状态
        self.btn_breakthrough.configure(
            state=tk.NORMAL if lg.can_breakthrough() else tk.DISABLED)

    def _draw_qi_bar(self):
        lg = self.logic
        canvas = self.qi_bar_canvas
        canvas.update_idletasks()
        w = max(canvas.winfo_width(), 100)
        h = 22
        canvas.delete("all")
        ratio = min(1.0, lg.qi / max(1, lg.qi_needed))
        # 背景
        canvas.create_rectangle(0, 0, w, h, fill=self.BG_DARK, outline="")
        # 进度
        bar_color = self.CYAN if lg.stage < STAGES_PER_REALM else self.GOLD
        canvas.create_rectangle(0, 0, int(w * ratio), h, fill=bar_color, outline="")
        # 文字
        self.lbl_qi_text.configure(text=f"{lg.qi} / {lg.qi_needed}")

    # ---------- 事件处理 ----------
    def _on_cultivate(self):
        amount = self.logic.cultivate()
        self._log(f"修炼一次，灵力 +{amount}", "cyan")
        # 自动升阶
        while self.logic.can_advance():
            self.logic.advance_stage()
            self._log(f"★ 阶位提升！当前：{self.logic.full_title}", "gold")
        self._refresh_all()

    def _on_breakthrough(self):
        success, msg = self.logic.breakthrough()
        if success:
            self._log(f"✦ {msg}", "gold")
        else:
            self._log(f"✗ {msg}", "danger")
        self._refresh_all()

    def _on_fight(self):
        if self.logic.hp <= 0:
            self._log("你已重伤，请先休息恢复！", "danger")
            return
        enemy = self.logic.get_encounter()
        won, battle_log, reward = self.logic.fight(enemy)
        tag = "success" if won else "danger"
        self._log_lines(battle_log, tag)
        if won:
            self._log(f"战利品：{reward}", "gold")
        else:
            self._log("你被击败了，建议休息恢复后再战。", "danger")
        self._refresh_all()

    def _on_rest(self):
        heal = self.logic.rest()
        if heal == 0:
            self._log("你已满血，无需休息。", "info")
        else:
            self._log(f"休息片刻，生命 +{heal}", "success")
        self._refresh_all()

    def _on_craft(self, pill_name):
        ok, msg = self.logic.craft_pill(pill_name)
        tag = "purple" if ok else "danger"
        self._log(msg, tag)
        self._refresh_all()

    def _on_use_pill(self, pill_name):
        ok, msg = self.logic.use_pill(pill_name)
        tag = "purple" if ok else "danger"
        self._log(f"服用 {pill_name}：{msg}", tag)
        self._refresh_all()

    def _on_restart(self):
        if messagebox.askyesno("确认", "确定要重新开始吗？所有进度将丢失。"):
            self.logic.reset()
            # 清空日志
            self.log_text.configure(state=tk.NORMAL)
            self.log_text.delete("1.0", tk.END)
            self.log_text.configure(state=tk.DISABLED)
            self._log("新的修仙之旅开始了……", "gold")
            self._log(f"你觉醒了 {self.logic.spirit_root}系灵根！", "cyan")
            self._refresh_all()


# ============================= 入口 =============================
if __name__ == "__main__":
    root = tk.Tk()
    app = XiuxianUI(root)
    if root.winfo_exists():
        root.mainloop()
