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


# ════════════════════════════════════════════════════════════
# 绘制参数
# ════════════════════════════════════════════════════════════
CANVAS_W, CANVAS_H = 500, 700

# ── 玩家 ──
P_W, P_H = 40, 44
P_SPEED = 5.5
P_INIT_LIVES = 3
P_INVINCIBLE_MS = 2000          # 受伤后无敌时长（毫秒）

# ── 子弹 ──
BULLET_W, BULLET_H = 4, 14
BULLET_SPEED = 9
SHOOT_CD_MS = 180               # 射击冷却（毫秒）

# ── 敌机类型 ──
# (名称, 宽, 高, 血量, 得分, 颜色)
ENEMY_TYPES = [
    ("small",  28, 28, 1, 100, "#E53935"),
    ("medium", 42, 42, 3, 300, "#E64A19"),
    ("large",  58, 58, 6, 600, "#AD1457"),
]

# ── 难度 ──
DIFFICULTIES = {
    "初级": {"spawn_lo": 55, "spawn_hi": 90,  "e_speed": (1.5, 3.0)},
    "中级": {"spawn_lo": 35, "spawn_hi": 60,  "e_speed": (2.0, 4.0)},
    "高级": {"spawn_lo": 20, "spawn_hi": 40,  "e_speed": (3.0, 5.5)},
}

# ── 颜色 ──
BG_COLOR = "#0D1B2A"
STAR_COLOR = "#FFFFFF"
PLAYER_BODY = "#42A5F5"
PLAYER_WING = "#1E88E5"
PLAYER_COCKPIT = "#90CAF9"
BULLET_COLOR = "#FFEB3B"
HP_BG = "#37474F"
HP_FG = "#66BB6A"
HP_LOW = "#EF5350"
SCORE_COLOR = "#FFD54F"


class ShooterLogic:
    """飞机大战游戏逻辑部分（纯状态与算法，不涉及界面）

    玩家飞机在屏幕底部，方向键 / WASD 移动，空格射击。
    敌机从顶部随机生成并向下移动，击落敌机得分。
    三档难度控制敌机生成频率和速度；难度随时间递增。
    三条命，被撞或敌机飞出底线扣一条命，全部用完游戏结束。
    """

    def __init__(self):
        self.reset()

    def reset(self):
        """重置一局"""
        self.px = CANVAS_W // 2
        self.py = CANVAS_H - 60
        self.lives = P_INIT_LIVES
        self.score = 0
        self.bullets = []
        self.enemies = []
        self.stars = []
        self.particles = []
        self.game_over = False
        self.paused = False
        self.running = False
        self.shoot_cd = 0
        self.spawn_timer = 0
        self.spawn_interval = 60
        self.frame = 0
        self.difficulty = "初级"
        self.e_speed_lo = 1.5
        self.e_speed_hi = 3.0
        self.invincible = 0
        self._init_stars()

    def _init_stars(self):
        self.stars = []
        for _ in range(60):
            self.stars.append((
                random.uniform(0, CANVAS_W),
                random.uniform(0, CANVAS_H),
                random.uniform(0.3, 1.8),
                random.choice(["#FFFFFF", "#B0BEC5", "#90CAF9"]),
            ))

    def set_difficulty(self, name):
        if self.running:
            return
        self.difficulty = name
        cfg = DIFFICULTIES[name]
        self.e_speed_lo, self.e_speed_hi = cfg["e_speed"]

    def start(self):
        self.reset()
        self.running = True

    # ── 输入 ──

    def move(self, dx, dy):
        if not self.running or self.game_over or self.paused:
            return
        self.px = max(P_W // 2, min(CANVAS_W - P_W // 2, self.px + dx))
        self.py = max(P_H // 2, min(CANVAS_H - P_H // 2, self.py + dy))

    def shoot(self):
        if not self.running or self.game_over or self.paused:
            return
        if self.shoot_cd > 0:
            return
        self.bullets.append([self.px, self.py - P_H // 2])
        self.shoot_cd = SHOOT_CD_MS

    # ── 帧更新 ──

    def step(self):
        if not self.running or self.game_over or self.paused:
            return
        self.frame += 1
        if self.shoot_cd > 0:
            self.shoot_cd -= 16
        if self.invincible > 0:
            self.invincible -= 16

        # 难度递增：每 600 帧（≈10 秒）缩短生成间隔
        if self.frame % 600 == 0 and self.spawn_interval > 15:
            self.spawn_interval = max(15, self.spawn_interval - 3)

        # 星空滚动
        for s in self.stars:
            s[1] += s[2]
            if s[1] > CANVAS_H:
                s[0] = random.uniform(0, CANVAS_W)
                s[1] = 0

        # 生成敌机
        self.spawn_timer += 1
        if self.spawn_timer >= self.spawn_interval:
            self.spawn_timer = 0
            self._spawn_enemy()

        # 更新子弹
        for b in self.bullets:
            b[1] -= BULLET_SPEED
        self.bullets = [b for b in self.bullets if b[1] > -BULLET_H]

        # 更新敌机
        for e in self.enemies:
            e[1] += e[3]
            e[4] += e[5]                     # 横向摆动

        # 碰撞：子弹 vs 敌机
        dead_bullets = set()
        dead_enemies = set()
        for bi, b in enumerate(self.bullets):
            for ei, e in enumerate(self.enemies):
                if ei in dead_enemies:
                    continue
                if abs(b[0] - e[0]) < e[1] // 2 + BULLET_W and abs(b[1] - e[1]) < e[2] // 2 + BULLET_H:
                    dead_bullets.add(bi)
                    e[6] -= 1
                    if e[6] <= 0:
                        dead_enemies.add(ei)
                        self.score += e[7]
                        self._explode(e[0], e[1], e[8])
        self.bullets = [b for bi, b in enumerate(self.bullets) if bi not in dead_bullets]
        self.enemies = [e for ei, e in enumerate(self.enemies) if ei not in dead_enemies]

        # 碰撞：敌机 vs 玩家
        if self.invincible <= 0:
            for e in self.enemies:
                if abs(self.px - e[0]) < (P_W + e[1]) // 2 - 4 and abs(self.py - e[1]) < (P_H + e[2]) // 2 - 4:
                    self._hit()
                    self._explode(e[0], e[1], e[8])
                    self.enemies.remove(e)
                    break

        # 敌机飞出底线
        leaked = [e for e in self.enemies if e[1] > CANVAS_H + e[2]]
        if leaked and self.invincible <= 0:
            for e in leaked:
                if e in self.enemies:
                    self.enemies.remove(e)
            self._hit()

        # 更新粒子
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]

    def _spawn_enemy(self):
        weights = [5, 3, 1]
        idx = random.choices(range(len(ENEMY_TYPES)), weights=weights)[0]
        name, w, h, hp, pts, color = ENEMY_TYPES[idx]
        x = random.uniform(w // 2 + 10, CANVAS_W - w // 2 - 10)
        speed = random.uniform(self.e_speed_lo, self.e_speed_hi)
        sway = random.uniform(-0.5, 0.5) if name != "small" else 0.0
        self.enemies.append([x, -h // 2, w, h, speed, sway, hp, pts, color])

    def _hit(self):
        self.lives -= 1
        self.invincible = P_INVINCIBLE_MS
        self._explode(self.px, self.py, PLAYER_BODY)
        if self.lives <= 0:
            self.game_over = True
            self.running = False

    def _explode(self, x, y, color):
        for _ in range(8):
            angle = random.uniform(0, 2 * math.pi)
            speed = random.uniform(1, 4)
            self.particles.append([
                x, y,
                speed * math.cos(angle),
                speed * math.sin(angle),
                random.randint(10, 20),
                color,
            ])


# ════════════════════════════════════════════════════════════
# 界面
# ════════════════════════════════════════════════════════════

class ShooterUI(PDFToolBase):
    """飞机大战游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ShooterLogic()
        self._keys = set()
        self._setup_ui()
        self._draw()

    def _setup_ui(self):
        self.root.title("飞机大战")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main = ttk.Frame(self.root, padding="8")
        main.pack(fill=tk.BOTH, expand=True)

        # ── 顶部信息栏 ──
        info = ttk.Frame(main)
        info.pack(fill=tk.X, pady=(0, 4))
        self.score_var = tk.StringVar(value="得分: 0")
        self.lives_var = tk.StringVar(value="❤ × 3")
        self.diff_display = tk.StringVar(value="初级")
        ttk.Label(info, textvariable=self.score_var,
                  font=(font_family, 12, "bold"), foreground=SCORE_COLOR).pack(side=tk.LEFT)
        ttk.Label(info, textvariable=self.diff_display,
                  font=(font_family, 10), foreground="#90A4AE").pack(side=tk.LEFT, padx=(20, 0))
        ttk.Label(info, textvariable=self.lives_var,
                  font=(font_family, 12), foreground="#EF5350").pack(side=tk.RIGHT)

        # ── 控制栏 ──
        ctrl = ttk.Frame(main)
        ctrl.pack(fill=tk.X, pady=(0, 4))
        self.diff_var = tk.StringVar(value="初级")
        for n in ("初级", "中级", "高级"):
            ttk.Radiobutton(ctrl, text=n, variable=self.diff_var,
                            value=n, command=self._on_diff).pack(side=tk.LEFT)
        ttk.Button(ctrl, text="开始游戏", command=self._start,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(14, 0))
        ttk.Button(ctrl, text="重新开始", command=self._restart,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(6, 0))
        self.msg_var = tk.StringVar(value="方向键/WASD 移动，空格射击")
        ttk.Label(ctrl, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(side=tk.LEFT, padx=(14, 0))

        # ── 画布 ──
        self.canvas = tk.Canvas(main, width=CANVAS_W, height=CANVAS_H,
                                bg=BG_COLOR, highlightthickness=1,
                                highlightbackground="#263238")
        self.canvas.pack()

        # ── 键盘绑定 ──
        self.canvas.focus_set()
        self.canvas.bind("<KeyPress>", self._on_key_down)
        self.canvas.bind("<KeyRelease>", self._on_key_up)

        self._loop_id = None

    # ── 游戏控制 ──

    def _on_diff(self):
        if self.game.running:
            return
        self.game.set_difficulty(self.diff_var.get())
        self.diff_display.set(self.diff_var.get())

    def _start(self):
        if self.game.running:
            return
        self.game.set_difficulty(self.diff_var.get())
        self.diff_display.set(self.diff_var.get())
        self.game.start()
        self.msg_var.set("方向键/WASD 移动，空格射击")
        self._update_info()
        self._loop()

    def _restart(self):
        if self._loop_id:
            self.root.after_cancel(self._loop_id)
            self._loop_id = None
        self._start()

    def _loop(self):
        if not self.game.running:
            self._game_over()
            return
        self._process_input()
        self.game.step()
        self._update_info()
        self._draw()
        self._loop_id = self.root.after(16, self._loop)

    def _process_input(self):
        dx, dy = 0, 0
        if "Left" in self._keys or "a" in self._keys:
            dx -= P_SPEED
        if "Right" in self._keys or "d" in self._keys:
            dx += P_SPEED
        if "Up" in self._keys or "w" in self._keys:
            dy -= P_SPEED
        if "Down" in self._keys or "s" in self._keys:
            dy += P_SPEED
        if dx or dy:
            self.game.move(dx, dy)
        if "space" in self._keys:
            self.game.shoot()

    def _game_over(self):
        self._update_info()
        self._draw()
        self.msg_var.set(f"游戏结束！得分: {self.game.score}")
        messagebox.showinfo("游戏结束",
                            f"最终得分: {self.game.score}\n难度: {self.game.difficulty}")

    # ── 键盘事件 ──

    def _on_key_down(self, event):
        key = event.keysym
        if key == "p" or key == "P":
            if self.game.running and not self.game.game_over:
                self.game.paused = not self.game.paused
                self.msg_var.set("已暂停" if self.game.paused else "继续游戏")
                if not self.game.paused:
                    self._loop()
            return
        self._keys.add(key)

    def _on_key_up(self, event):
        self._keys.discard(event.keysym)

    # ── 信息更新 ──

    def _update_info(self):
        self.score_var.set(f"得分: {self.game.score}")
        lives = max(0, self.game.lives)
        self.lives_var.set(f"❤ × {lives}")

    # ── 绘制 ──

    def _draw(self):
        c = self.canvas
        c.delete("all")

        # 星空
        for sx, sy, _, sc in self.game.stars:
            c.create_oval(sx - 1, sy - 1, sx + 1, sy + 1, fill=sc, outline="")

        if not self.game.running and not self.game.game_over:
            c.create_text(CANVAS_W // 2, CANVAS_H // 2 - 30,
                          text="飞 机 大 战", fill="#FFFFFF",
                          font=("Arial", 32, "bold"))
            c.create_text(CANVAS_W // 2, CANVAS_H // 2 + 20,
                          text="点击「开始游戏」", fill="#90A4AE",
                          font=("Arial", 14))
            c.create_text(CANVAS_W // 2, CANVAS_H // 2 + 50,
                          text="方向键 / WASD 移动  |  空格 射击  |  P 暂停",
                          fill="#607D8B", font=("Arial", 10))
            return

        # 子弹
        for b in self.game.bullets:
            c.create_rectangle(b[0] - BULLET_W // 2, b[1] - BULLET_H // 2,
                               b[0] + BULLET_W // 2, b[1] + BULLET_H // 2,
                               fill=BULLET_COLOR, outline="")

        # 敌机
        for e in self.game.enemies:
            self._draw_enemy(e)

        # 粒子
        for p in self.game.particles:
            r = max(1, p[4] // 4)
            c.create_oval(p[0] - r, p[1] - r, p[0] + r, p[1] + r,
                          fill=p[5], outline="")

        # 玩家
        if not self.game.game_over:
            blink = self.game.invincible > 0 and (self.game.frame // 4) % 2 == 0
            if not blink:
                self._draw_player()

        # 暂停遮罩
        if self.game.paused:
            c.create_rectangle(0, 0, CANVAS_W, CANVAS_H,
                               fill="#000000", stipple="gray50")
            c.create_text(CANVAS_W // 2, CANVAS_H // 2,
                          text="已 暂 停", fill="#FFFFFF",
                          font=("Arial", 28, "bold"))

        # 游戏结束遮罩
        if self.game.game_over:
            c.create_rectangle(0, 0, CANVAS_W, CANVAS_H,
                               fill="#000000", stipple="gray50")
            c.create_text(CANVAS_W // 2, CANVAS_H // 2 - 30,
                          text="游 戏 结 束", fill="#EF5350",
                          font=("Arial", 28, "bold"))
            c.create_text(CANVAS_W // 2, CANVAS_H // 2 + 10,
                          text=f"最终得分: {self.game.score}",
                          fill="#FFD54F", font=("Arial", 16))

    def _draw_player(self):
        c = self.canvas
        x, y = self.game.px, self.game.py
        # 机身
        c.create_polygon(x, y - P_H // 2,
                         x - P_W // 2, y + P_H // 3,
                         x + P_W // 2, y + P_H // 3,
                         fill=PLAYER_BODY, outline="#1565C0", width=2)
        # 机翼
        c.create_polygon(x - P_W // 2 - 6, y + P_H // 6,
                         x - P_W // 4, y - P_H // 6,
                         x - P_W // 4, y + P_H // 3,
                         fill=PLAYER_WING, outline="#1565C0", width=1)
        c.create_polygon(x + P_W // 2 + 6, y + P_H // 6,
                         x + P_W // 4, y - P_H // 6,
                         x + P_W // 4, y + P_H // 3,
                         fill=PLAYER_WING, outline="#1565C0", width=1)
        # 座舱
        c.create_oval(x - 6, y - P_H // 4, x + 6, y + 2,
                      fill=PLAYER_COCKPIT, outline="#1565C0", width=1)
        # 尾焰
        flame_h = random.randint(6, 14)
        c.create_polygon(x - 5, y + P_H // 3,
                         x, y + P_H // 3 + flame_h,
                         x + 5, y + P_H // 3,
                         fill="#FF6D00", outline="")

    def _draw_enemy(self, e):
        c = self.canvas
        x, y, w, h = e[0], e[1], e[2], e[3]
        color = e[8]
        # 机身（倒三角）
        c.create_polygon(x, y + h // 2,
                         x - w // 2, y - h // 3,
                         x + w // 2, y - h // 3,
                         fill=color, outline="#B71C1C", width=2)
        # 机翼
        c.create_polygon(x - w // 2 - 4, y - h // 4,
                         x - w // 4, y - h // 2,
                         x - w // 4, y,
                         fill=color, outline="#B71C1C", width=1)
        c.create_polygon(x + w // 2 + 4, y - h // 4,
                         x + w // 4, y - h // 2,
                         x + w // 4, y,
                         fill=color, outline="#B71C1C", width=1)
        # 血条（多血敌机）
        max_hp = {28: 1, 42: 3, 58: 6}.get(w, 1)
        if max_hp > 1:
            bar_w = w - 4
            bar_h = 4
            bx = x - bar_w // 2
            by = y - h // 2 - 8
            c.create_rectangle(bx, by, bx + bar_w, by + bar_h,
                               fill=HP_BG, outline="")
            ratio = e[6] / max_hp
            fg = HP_FG if ratio > 0.3 else HP_LOW
            c.create_rectangle(bx, by, bx + int(bar_w * ratio), by + bar_h,
                               fill=fg, outline="")


if __name__ == "__main__":
    root = tk.Tk()
    app = ShooterUI(root)
    if root.winfo_exists():
        root.mainloop()
