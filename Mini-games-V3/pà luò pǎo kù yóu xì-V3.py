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
CANVAS_W, CANVAS_H = 400, 600
WALL_W = 30                          # 左右墙壁宽度

# ── 玩家 ──
P_SIZE = 28                          # 玩家碰撞盒宽高
P_SPEED = 5.0                        # 左右移动速度
P_Y = 120                            # 玩家固定在屏幕的 y 坐标（靠近顶部）

# ── 物理 ──
INITIAL_FALL_SPEED = 3.0             # 初始下落速度
MAX_FALL_SPEED = 10.0                # 最大下落速度
FALL_ACCEL = 0.002                   # 下落加速度

# ── 障碍物 ──
OBS_SPIKE_W = 30                     # 地刺宽
OBS_SPIKE_H = 25                     # 地刺高
OBS_BLOCK_MIN_W = 50                 # 横挡最小宽
OBS_BLOCK_MAX_W = 120                # 横挡最大宽
OBS_BLOCK_H = 18                     # 横挡高
OBS_MOVING_W = 35                    # 移动障碍宽
OBS_MOVING_H = 20                    # 移动障碍高

# ── 金币 ──
COIN_R = 10                          # 金币半径

# ── 颜色 ──
BG_TOP = "#1A237E"                   # 背景顶部（深蓝夜空）
BG_BOT = "#0D47A1"                   # 背景底部
WALL_COLOR = "#37474F"               # 墙壁颜色
WALL_EDGE = "#546E7A"                # 墙壁边缘
PLAYER_BODY = "#FFD600"              # 玩家体色
PLAYER_OUTLINE = "#F9A825"           # 玩家描边
PLAYER_EYE = "#212121"               # 玩家眼睛
SPIKE_COLOR = "#E53935"              # 地刺红色
SPIKE_EDGE = "#B71C1C"               # 地刺边缘
BLOCK_COLOR = "#78909C"              # 横挡颜色
BLOCK_EDGE = "#455A64"               # 横挡边缘
MOVING_COLOR = "#AB47BC"             # 移动障碍颜色
MOVING_EDGE = "#7B1FA2"              # 移动障碍边缘
COIN_COLOR = "#FFD600"               # 金币颜色
COIN_EDGE = "#FF8F00"                # 金币边缘
STAR_COLOR = "#FFFFFF"               # 背景星星
SCARF_COLOR = "#E53935"              # 围巾颜色


class FallingParkourLogic:
    """下落跑酷游戏逻辑部分（纯状态与算法，不涉及界面）

    角色不断下落，玩家控制左右移动躲避障碍物。
    障碍物类型：地面尖刺（固定）、横挡板（固定）、移动挡板（水平移动）。
    收集金币加分，碰到障碍物游戏结束，下落速度逐渐加快。
    """

    # 障碍物模板
    OBS_TYPES = ["spike", "block", "moving"]

    DIFFICULTIES = {
        "初级": (2.5, 0.0015, 0.08),
        "中级": (3.5, 0.003, 0.15),
        "高级": (5.0, 0.005, 0.22),
    }
    # (初始速度, 加速度, 障碍物密度系数)

    def __init__(self):
        self.reset()

    def reset(self):
        """重置一局"""
        # 玩家位置（x 为左边缘）
        self.player_x = (CANVAS_W - P_SIZE) // 2
        self.player_vx = 0.0

        # 游戏状态
        self.obstacles = []
        self.coins = []
        self.score = 0
        self.coin_count = 0
        self.fall_speed = INITIAL_FALL_SPEED
        self.game_over = False
        self.frame = 0
        self.distance = 0.0

        # 生成参数
        self._accel = FALL_ACCEL
        self._density = 0.12
        self._next_obs = 100
        self._next_coin = 60

        # 移动方向控制
        self._move_left = False
        self._move_right = False

    def set_difficulty(self, name):
        if self.frame > 0 or self.game_over:
            return
        spd, acc, dens = self.DIFFICULTIES[name]
        self.fall_speed = spd
        self._accel = acc
        self._density = dens

    # ── 玩家操作 ──

    def start_move_left(self):
        self._move_left = True

    def stop_move_left(self):
        self._move_left = False

    def start_move_right(self):
        self._move_right = True

    def stop_move_right(self):
        self._move_right = False

    # ── 查询 ──

    def get_score(self):
        return self.score

    def get_coin_count(self):
        return self.coin_count

    def get_fall_speed(self):
        return self.fall_speed

    def get_distance(self):
        return int(self.distance)

    def is_game_over(self):
        return self.game_over

    def get_frame(self):
        return self.frame

    def get_player_pos(self):
        return {"x": self.player_x, "y": P_Y, "w": P_SIZE, "h": P_SIZE}

    def get_obstacles(self):
        return list(self.obstacles)

    def get_coins(self):
        return list(self.coins)

    # ── 游戏推进 ──

    def tick(self):
        if self.game_over:
            return

        self.frame += 1

        # 1. 玩家左右移动
        vx = 0.0
        if self._move_left:
            vx -= P_SPEED
        if self._move_right:
            vx += P_SPEED
        self.player_x += vx

        # 边界限制（不能进入墙壁）
        left_bound = WALL_W + 4
        right_bound = CANVAS_W - WALL_W - P_SIZE - 4
        self.player_x = max(left_bound, min(right_bound, self.player_x))

        # 2. 下落速度递增
        self.fall_speed = min(MAX_FALL_SPEED, self.fall_speed + self._accel)
        self.distance += self.fall_speed

        # 3. 生成障碍物
        self._next_obs -= 1
        if self._next_obs <= 0:
            self._spawn_obstacle()

        # 4. 生成金币
        self._next_coin -= 1
        if self._next_coin <= 0:
            self._spawn_coin()

        # 5. 移动障碍物（向下滚动 + 水平移动）
        for obs in self.obstacles:
            obs["y"] += self.fall_speed
            if obs.get("moving"):
                obs["x"] += obs.get("vx", 0)
                # 碰到墙壁反弹
                if obs["x"] <= WALL_W + 4:
                    obs["x"] = WALL_W + 4
                    obs["vx"] = abs(obs["vx"])
                elif obs["x"] + obs["w"] >= CANVAS_W - WALL_W - 4:
                    obs["x"] = CANVAS_W - WALL_W - obs["w"] - 4
                    obs["vx"] = -abs(obs["vx"])

        # 6. 移动金币
        for coin in self.coins:
            coin["y"] += self.fall_speed

        # 7. 清除出屏对象
        self.obstacles = [o for o in self.obstacles if o["y"] < CANVAS_H + 50]
        self.coins = [c for c in self.coins if c["y"] < CANVAS_H + 50]

        # 8. 金币收集
        self._collect_coins()

        # 9. 碰撞检测
        if self._check_collision():
            self.game_over = True
            return

        # 10. 计分（每帧 +1）
        self.score += 1

    def _spawn_obstacle(self):
        """随机生成障碍物"""
        play_area_left = WALL_W + 8
        play_area_right = CANVAS_W - WALL_W - 8
        play_area_w = play_area_right - play_area_left

        # 根据难度和速度选择障碍物类型
        weights = [4, 4, 2]  # spike, block, moving
        obs_type = random.choices(self.OBS_TYPES, weights=weights, k=1)[0]

        if obs_type == "spike":
            # 一组尖刺（1-3个并排）
            count = random.randint(1, 3)
            for i in range(count):
                x = random.randint(play_area_left, play_area_right - OBS_SPIKE_W)
                self.obstacles.append({
                    "type": "spike", "x": x, "y": -OBS_SPIKE_H - i * 15,
                    "w": OBS_SPIKE_W, "h": OBS_SPIKE_H,
                })
        elif obs_type == "block":
            # 横挡板（留出可通过的间隙）
            gap = random.randint(60, 90)
            gap_x = random.randint(play_area_left + 20, play_area_right - gap - 20)
            # 左侧挡板
            left_w = gap_x - play_area_left
            if left_w > 10:
                self.obstacles.append({
                    "type": "block", "x": play_area_left, "y": -OBS_BLOCK_H,
                    "w": left_w, "h": OBS_BLOCK_H,
                })
            # 右侧挡板
            right_x = gap_x + gap
            right_w = play_area_right - right_x
            if right_w > 10:
                self.obstacles.append({
                    "type": "block", "x": right_x, "y": -OBS_BLOCK_H,
                    "w": right_w, "h": OBS_BLOCK_H,
                })
        elif obs_type == "moving":
            x = random.randint(play_area_left, play_area_right - OBS_MOVING_W)
            vx = random.choice([-2.5, -2.0, 2.0, 2.5])
            self.obstacles.append({
                "type": "moving", "x": x, "y": -OBS_MOVING_H,
                "w": OBS_MOVING_W, "h": OBS_MOVING_H,
                "moving": True, "vx": vx,
            })

        # 下次生成间隔
        gap = random.randint(
            max(40, int(140 - self.fall_speed * 10)),
            max(80, int(220 - self.fall_speed * 14)),
        )
        self._next_obs = gap

    def _spawn_coin(self):
        """生成金币"""
        play_area_left = WALL_W + 20
        play_area_right = CANVAS_W - WALL_W - 20
        x = random.randint(play_area_left, play_area_right)
        self.coins.append({
            "x": x, "y": -COIN_R * 2,
            "r": COIN_R,
        })
        self._next_coin = random.randint(40, 90)

    def _collect_coins(self):
        """检测金币收集"""
        px, py = self.player_x, P_Y
        pw, ph = P_SIZE, P_SIZE

        collected = []
        for coin in self.coins:
            cx, cy, cr = coin["x"], coin["y"], coin["r"]
            # 简单圆形碰撞
            closest_x = max(px, min(cx, px + pw))
            closest_y = max(py, min(cy, py + ph))
            dist = math.sqrt((cx - closest_x) ** 2 + (cy - closest_y) ** 2)
            if dist <= cr:
                collected.append(coin)
                self.coin_count += 1
                self.score += 50

        for coin in collected:
            self.coins.remove(coin)

    def _check_collision(self):
        """AABB 碰撞检测（玩家 vs 障碍物）"""
        px = self.player_x
        py = P_Y
        pw = P_SIZE
        ph = P_SIZE

        # 碰撞盒缩进 4 像素
        pl = px + 4
        pr = px + pw - 4
        pt = py + 4
        pb = py + ph - 4

        for obs in self.obstacles:
            ol = obs["x"]
            orr = obs["x"] + obs["w"]
            ot = obs["y"]
            ob = obs["y"] + obs["h"]
            if pr > ol and pl < orr and pb > ot and pt < ob:
                return True
        return False


# ════════════════════════════════════════════════════════════
# UI
# ════════════════════════════════════════════════════════════
class FallingParkourUI(PDFToolBase):
    """下落跑酷游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = FallingParkourLogic()
        self._running = False
        self._high_score = 0
        self._keys_held = set()
        self._setup_ui()
        self._init_stars()
        self._draw()

    # ── 界面搭建 ──

    def _setup_ui(self):
        self.root.title("下落跑酷")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.score_var = tk.StringVar(value="得分: 0")
        self.coin_var = tk.StringVar(value="金币: 0")
        self.speed_var = tk.StringVar(value="速度: 3.0")
        self.high_var = tk.StringVar(value="最高: 0")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 11), foreground="#404040").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.coin_var,
                  font=(font_family, 11), foreground="#FF8F00").pack(side=tk.LEFT, padx=(15, 0))
        ttk.Label(status_frame, textvariable=self.speed_var,
                  font=(font_family, 11), foreground="#E65100").pack(side=tk.LEFT, padx=(15, 0))
        ttk.Label(status_frame, textvariable=self.high_var,
                  font=(font_family, 11), foreground="#1565C0").pack(side=tk.RIGHT)

        # 控制栏
        ctrl_frame = ttk.Frame(main_frame)
        ctrl_frame.pack(fill=tk.X, pady=(0, 6))
        self.diff_var = tk.StringVar(value="初级")
        for name in ("初级", "中级", "高级"):
            ttk.Radiobutton(ctrl_frame, text=name, variable=self.diff_var,
                            value=name, command=self._on_diff_change).pack(side=tk.LEFT)
        ttk.Button(ctrl_frame, text="开始游戏", command=self._start_game).pack(
            side=tk.LEFT, padx=(16, 0))
        self.msg_var = tk.StringVar(value="← → 或 A D 左右移动，躲避障碍，收集金币！")
        ttk.Label(ctrl_frame, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(side=tk.LEFT, padx=(12, 0))

        # 画布
        self.canvas = tk.Canvas(main_frame, width=CANVAS_W, height=CANVAS_H,
                                bg=BG_TOP, highlightthickness=1,
                                highlightbackground="#BDBDBD")
        self.canvas.pack(pady=(0, 4))

        # 键盘事件
        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)

    def _init_stars(self):
        """初始化背景星星"""
        self._stars = []
        for _ in range(30):
            self._stars.append({
                "x": random.randint(WALL_W, CANVAS_W - WALL_W),
                "y": random.randint(0, CANVAS_H),
                "s": random.uniform(0.5, 2.0),
                "b": random.uniform(0.3, 1.0),
            })

    # ── 事件处理 ──

    def _on_diff_change(self):
        if self._running:
            return
        self.game.set_difficulty(self.diff_var.get())
        self._draw()

    def _on_key_press(self, event):
        key = event.keysym
        if key in ("Left", "a", "A"):
            self.game.start_move_left()
            self._keys_held.add("left")
        elif key in ("Right", "d", "D"):
            self.game.start_move_right()
            self._keys_held.add("right")
        elif key in ("space", "Up"):
            if not self._running:
                self._start_game()

    def _on_key_release(self, event):
        key = event.keysym
        if key in ("Left", "a", "A"):
            self.game.stop_move_left()
            self._keys_held.discard("left")
        elif key in ("Right", "d", "D"):
            self.game.stop_move_right()
            self._keys_held.discard("right")

    # ── 游戏控制 ──

    def _start_game(self):
        if self._running:
            return
        self.game = FallingParkourLogic()
        self.game.set_difficulty(self.diff_var.get())
        self._running = True
        self._keys_held.clear()
        self.msg_var.set("← → 移动，收集金币！")
        self._init_stars()
        self._tick()

    def _tick(self):
        if not self._running:
            return
        self.game.tick()
        self._update_status()
        self._draw()
        if self.game.is_game_over():
            self._game_over()
            return
        self.root.after(20, self._tick)

    def _game_over(self):
        self._running = False
        score = self.game.get_score()
        if score > self._high_score:
            self._high_score = score
            self.high_var.set(f"最高: {score}")
        coins = self.game.get_coin_count()
        dist = self.game.get_distance()
        self.msg_var.set(f"游戏结束！得分: {score}")
        self._draw()
        messagebox.showinfo(
            "游戏结束",
            f"得分: {score}\n金币: {coins}\n下落距离: {dist}m\n最高分: {self._high_score}"
        )

    def _update_status(self):
        self.score_var.set(f"得分: {self.game.get_score()}")
        self.coin_var.set(f"金币: {self.game.get_coin_count()}")
        self.speed_var.set(f"速度: {self.game.get_fall_speed():.1f}")

    # ════════════════════════════════════════════════════════
    # 绘制
    # ════════════════════════════════════════════════════════

    def _draw(self):
        self.canvas.delete("all")
        self._draw_background()
        self._draw_walls()
        self._draw_obstacles()
        self._draw_coins()
        self._draw_player()
        self._draw_speed_lines()

    # ── 背景 ──

    def _draw_background(self):
        # 渐变背景（用多条横线模拟）
        steps = 20
        for i in range(steps):
            y1 = int(CANVAS_H * i / steps)
            y2 = int(CANVAS_H * (i + 1) / steps)
            r1, g1, b1 = 0x1A, 0x23, 0x7E
            r2, g2, b2 = 0x0D, 0x47, 0xA1
            r = int(r1 + (r2 - r1) * i / steps)
            g = int(g1 + (g2 - g1) * i / steps)
            b = int(b1 + (b2 - b1) * i / steps)
            color = f"#{r:02x}{g:02x}{b:02x}"
            self.canvas.create_rectangle(0, y1, CANVAS_W, y2,
                                         fill=color, outline="")

        # 星星
        for star in self._stars:
            x, y, s, b = star["x"], star["y"], star["s"], star["b"]
            alpha = int(255 * b)
            color = f"#{alpha:02x}{alpha:02x}{alpha:02x}"
            r = int(2 * s)
            self.canvas.create_oval(x - r, y - r, x + r, y + r,
                                    fill=color, outline="")

    def _draw_walls(self):
        # 左墙
        self.canvas.create_rectangle(0, 0, WALL_W, CANVAS_H,
                                     fill=WALL_COLOR, outline="")
        self.canvas.create_line(WALL_W, 0, WALL_W, CANVAS_H,
                                fill=WALL_EDGE, width=2)
        # 右墙
        self.canvas.create_rectangle(CANVAS_W - WALL_W, 0, CANVAS_W, CANVAS_H,
                                     fill=WALL_COLOR, outline="")
        self.canvas.create_line(CANVAS_W - WALL_W, 0, CANVAS_W - WALL_W, CANVAS_H,
                                fill=WALL_EDGE, width=2)
        # 墙壁纹理
        for y in range(0, CANVAS_H, 40):
            self.canvas.create_line(5, y, WALL_W - 5, y,
                                    fill="#455A64", width=1)
            self.canvas.create_line(CANVAS_W - WALL_W + 5, y, CANVAS_W - 5, y,
                                    fill="#455A64", width=1)

    def _draw_speed_lines(self):
        """速度线效果（下落时显示）"""
        if not self._running:
            return
        speed = self.game.get_fall_speed()
        if speed < 4:
            return
        # 速度越快线条越多
        count = int((speed - 4) * 3)
        frame = self.game.get_frame()
        for i in range(count):
            x = random.randint(WALL_W + 10, CANVAS_W - WALL_W - 10)
            y = (frame * 8 + i * 73) % CANVAS_H
            length = int(speed * 3)
            self.canvas.create_line(x, y, x, y + length,
                                    fill="#FFFFFF", width=1)

    # ── 玩家（小人） ──

    def _draw_player(self):
        ps = self.game.get_player_pos()
        x, y = ps["x"], ps["y"]
        w, h = ps["w"], ps["h"]
        cx = x + w // 2
        frame = self.game.get_frame()

        # 围巾飘动效果（下落时向上飘）
        scarf_len = 12 + int(math.sin(frame * 0.3) * 4)
        self.canvas.create_line(cx - 4, y + 4, cx - 8, y - scarf_len,
                                fill=SCARF_COLOR, width=3)
        self.canvas.create_line(cx + 4, y + 4, cx + 6, y - scarf_len + 2,
                                fill=SCARF_COLOR, width=3)

        # 身体（圆形）
        self.canvas.create_oval(x + 2, y + 2, x + w - 2, y + h - 2,
                                fill=PLAYER_BODY, outline=PLAYER_OUTLINE, width=2)

        # 眼睛（看下落方向，即向下看）
        eye_y = y + h // 2 + 2
        self.canvas.create_oval(cx - 8, eye_y - 4, cx - 2, eye_y + 2,
                                fill="white", outline="")
        self.canvas.create_oval(cx + 2, eye_y - 4, cx + 8, eye_y + 2,
                                fill="white", outline="")
        # 瞳孔（向下）
        self.canvas.create_oval(cx - 6, eye_y - 1, cx - 4, eye_y + 1,
                                fill=PLAYER_EYE, outline="")
        self.canvas.create_oval(cx + 4, eye_y - 1, cx + 6, eye_y + 1,
                                fill=PLAYER_EYE, outline="")

        # 嘴巴（紧张的表情）
        mouth_y = y + h // 2 + 8
        self.canvas.create_line(cx - 4, mouth_y, cx + 4, mouth_y,
                                fill=PLAYER_EYE, width=2)

        # 手臂（张开保持平衡）
        arm_y = y + h // 2
        arm_wave = math.sin(frame * 0.2) * 5
        self.canvas.create_line(x + 2, arm_y, x - 8, arm_y - 5 + arm_wave,
                                fill=PLAYER_OUTLINE, width=2)
        self.canvas.create_line(x + w - 2, arm_y, x + w + 8, arm_y - 5 - arm_wave,
                                fill=PLAYER_OUTLINE, width=2)

        # 腿（并拢向下）
        leg_y = y + h - 4
        self.canvas.create_line(cx - 4, leg_y, cx - 6, leg_y + 8,
                                fill=PLAYER_OUTLINE, width=2)
        self.canvas.create_line(cx + 4, leg_y, cx + 6, leg_y + 8,
                                fill=PLAYER_OUTLINE, width=2)

    # ── 障碍物 ──

    def _draw_obstacles(self):
        for obs in self.game.get_obstacles():
            if obs["type"] == "spike":
                self._draw_spike(obs)
            elif obs["type"] == "block":
                self._draw_block(obs)
            elif obs["type"] == "moving":
                self._draw_moving(obs)

    def _draw_spike(self, obs):
        x, y, w, h = obs["x"], obs["y"], obs["w"], obs["h"]
        # 三角形尖刺
        self.canvas.create_polygon(
            x, y + h,
            x + w // 2, y,
            x + w, y + h,
            fill=SPIKE_COLOR, outline=SPIKE_EDGE, width=2)
        # 高光
        self.canvas.create_line(x + w // 2, y + 3, x + w // 2 - 3, y + h - 3,
                                fill="#EF5350", width=1)

    def _draw_block(self, obs):
        x, y, w, h = obs["x"], obs["y"], obs["w"], obs["h"]
        self.canvas.create_rectangle(x, y, x + w, y + h,
                                     fill=BLOCK_COLOR, outline=BLOCK_EDGE, width=2)
        # 纹理线
        for dx in range(8, w, 16):
            self.canvas.create_line(x + dx, y + 2, x + dx, y + h - 2,
                                    fill="#607D8B", width=1)

    def _draw_moving(self, obs):
        x, y, w, h = obs["x"], obs["y"], obs["w"], obs["h"]
        # 圆角矩形（用 oval 近似）
        self.canvas.create_oval(x, y, x + w, y + h,
                                fill=MOVING_COLOR, outline=MOVING_EDGE, width=2)
        # 箭头指示方向
        vx = obs.get("vx", 0)
        if vx > 0:
            # 向右箭头
            ax = x + w - 6
            self.canvas.create_polygon(ax - 4, y + h // 2 - 3,
                                       ax + 2, y + h // 2,
                                       ax - 4, y + h // 2 + 3,
                                       fill="white", outline="")
        else:
            # 向左箭头
            ax = x + 6
            self.canvas.create_polygon(ax + 4, y + h // 2 - 3,
                                       ax - 2, y + h // 2,
                                       ax + 4, y + h // 2 + 3,
                                       fill="white", outline="")

    # ── 金币 ──

    def _draw_coins(self):
        for coin in self.game.get_coins():
            x, y, r = coin["x"], coin["y"], coin["r"]
            self.canvas.create_oval(x - r, y - r, x + r, y + r,
                                    fill=COIN_COLOR, outline=COIN_EDGE, width=2)
            # 金币上的 $ 符号
            self.canvas.create_text(x, y, text="$", fill="#F57F17",
                                    font=("Arial", int(r * 1.2), "bold"))


# ════════════════════════════════════════════════════════════
# 入口
# ════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    app = FallingParkourUI(root)
    if root.winfo_exists():
        root.mainloop()
