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
CANVAS_W, CANVAS_H = 750, 300
GROUND_Y = 258                       # 地面 y 坐标

# ── 玩家碰撞盒 ──
P_STAND_X, P_STAND_W = 90, 28       # 站立 x / 宽
P_STAND_H = 80                       # 站立高（脚底 = GROUND_Y）
P_DUCK_H = 36                        # 下蹲高
P_DUCK_W = 36                        # 下蹲宽（稍宽）

# ── 物理 ──
GRAVITY = 0.7
JUMP_VEL = -11.5
MAX_JUMPS = 2

# ── 颜色 ──
SKY_COLOR = "#E3F2FD"
GROUND_COLOR = "#8D6E63"
GRASS_COLOR = "#66BB6A"
PLAYER_COLOR = "#1565C0"
PLAYER_HEAD = "#1976D2"
CACTUS_COLOR = "#2E7D32"
CACTUS_DARK = "#1B5E20"
BIRD_BODY = "#E64A19"
BIRD_WING = "#BF360C"
CLOUD_COLOR = "#FFFFFF"
HILL_COLOR = "#A5D6A7"
HILL_DARK = "#81C784"
SCORE_COLOR = "#FF6F00"


class ParkourLogic:
    """跑酷游戏逻辑部分（纯状态与算法，不涉及界面）

    角色自动奔跑，玩家控制跳跃（空格/↑，支持二段跳）与下蹲（↓）。
    障碍物从右侧生成并向左移动：地面仙人掌需跳跃，空中飞鸟需下蹲。
    碰到障碍物即游戏结束，分数随距离递增，速度逐渐加快。
    """

    # 障碍物模板：(类型, 宽, 高, y坐标)
    # y 坐标 = GROUND_Y - h（地面障碍）或固定高度（空中障碍）
    OBS_TEMPLATES = [
        ("cactus_s", 18, 38, GROUND_Y - 38),   # 小仙人掌
        ("cactus_l", 24, 52, GROUND_Y - 52),   # 大仙人掌
        ("bird",     42, 28, 200),              # 飞鸟（需下蹲）
    ]

    DIFFICULTIES = {
        "初级": (4.0, 0.002),
        "中级": (5.5, 0.004),
        "高级": (7.0, 0.006),
    }

    def __init__(self):
        self.reset()

    def reset(self):
        """重置一局"""
        self.player_y = GROUND_Y - P_STAND_H
        self.player_vy = 0.0
        self.is_ducking = False
        self.jump_count = 0
        self.on_ground = True

        self.obstacles = []
        self.score = 0
        self.speed = 4.0
        self.game_over = False
        self.frame = 0

        self._next_spawn = 180          # 距下次生成的帧数
        self._accel = 0.003
        self._initial_speed = 4.0

    # ── 难度 ──

    def set_difficulty(self, name):
        if self.frame > 0 or self.game_over:
            return
        spd, acc = self.DIFFICULTIES[name]
        self.speed = spd
        self._initial_speed = spd
        self._accel = acc

    # ── 玩家操作 ──

    def jump(self):
        """跳跃；空中可二段跳"""
        if self.game_over:
            return
        if self.jump_count < MAX_JUMPS:
            self.player_vy = JUMP_VEL
            self.jump_count += 1
            self.on_ground = False
            self.is_ducking = False

    def start_duck(self):
        if not self.game_over and self.on_ground:
            self.is_ducking = True

    def stop_duck(self):
        self.is_ducking = False

    # ── 查询 ──

    def get_score(self):
        return self.score

    def get_speed(self):
        return self.speed

    def is_game_over(self):
        return self.game_over

    def get_frame(self):
        return self.frame

    def get_player_state(self):
        """返回玩家状态字典，供 UI 绘制"""
        if self.is_ducking:
            return {
                "x": P_STAND_X, "y": GROUND_Y - P_DUCK_H,
                "w": P_DUCK_W, "h": P_DUCK_H, "mode": "duck",
            }
        return {
            "x": P_STAND_X, "y": self.player_y,
            "w": P_STAND_W, "h": P_STAND_H,
            "mode": "jump" if not self.on_ground else "run",
        }

    def get_obstacles(self):
        return list(self.obstacles)

    # ── 游戏推进 ──

    def tick(self):
        """每帧调用一次，推进游戏状态"""
        if self.game_over:
            return

        self.frame += 1

        # 1. 玩家物理
        if not self.on_ground:
            self.player_vy += GRAVITY
            self.player_y += self.player_vy
            stand_y = GROUND_Y - P_STAND_H
            if self.player_y >= stand_y:
                self.player_y = stand_y
                self.player_vy = 0
                self.on_ground = True
                self.jump_count = 0

        # 2. 速度递增
        self.speed = min(12.0, self.speed + self._accel)

        # 3. 生成障碍物
        self._next_spawn -= 1
        if self._next_spawn <= 0:
            self._spawn_obstacle()

        # 4. 移动障碍物
        for obs in self.obstacles:
            obs["x"] -= self.speed
        self.obstacles = [o for o in self.obstacles if o["x"] + o["w"] > -60]

        # 5. 碰撞检测
        if self._check_collision():
            self.game_over = True
            return

        # 6. 计分
        self.score += 1

    def _spawn_obstacle(self):
        """随机生成一个障碍物"""
        # 权重：仙人掌多、飞鸟少
        weights = [4, 3, 3]
        template = random.choices(self.OBS_TEMPLATES, weights=weights, k=1)[0]
        self.obstacles.append({
            "type": template[0], "x": CANVAS_W + 20,
            "w": template[1], "h": template[2], "y": template[3],
        })
        # 下次生成间隔：速度越快越短
        gap = random.randint(
            max(80, int(260 - self.speed * 16)),
            max(160, int(420 - self.speed * 20)),
        )
        self._next_spawn = gap

    def _check_collision(self):
        """AABB 碰撞检测"""
        ps = self.get_player_state()
        # 碰撞盒缩进 4 像素，手感更宽容
        pl = ps["x"] + 4
        pr = ps["x"] + ps["w"] - 4
        pt = ps["y"] + 4
        pb = ps["y"] + ps["h"] - 2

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
class ParkourUI(PDFToolBase):
    """跑酷游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ParkourLogic()
        self._running = False
        self._high_score = 0
        self._setup_ui()
        self._init_background()
        self._draw()

    # ── 界面搭建 ──

    def _setup_ui(self):
        self.root.title("跑酷游戏")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部状态栏
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.score_var = tk.StringVar(value="得分: 0")
        self.speed_var = tk.StringVar(value="速度: 4.0")
        self.high_var = tk.StringVar(value="最高: 0")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 11), foreground="#404040").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.speed_var,
                  font=(font_family, 11), foreground="#E65100").pack(side=tk.LEFT, padx=(20, 0))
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
        self.msg_var = tk.StringVar(value="空格/↑ 跳跃（支持二段跳），↓ 下蹲")
        ttk.Label(ctrl_frame, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(side=tk.LEFT, padx=(12, 0))

        # 画布
        self.canvas = tk.Canvas(main_frame, width=CANVAS_W, height=CANVAS_H,
                                bg=SKY_COLOR, highlightthickness=1,
                                highlightbackground="#BDBDBD")
        self.canvas.pack(pady=(0, 4))

        # 键盘事件
        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)

    def _init_background(self):
        """初始化随机背景元素（云朵 / 山丘）"""
        self._clouds = []
        for _ in range(4):
            self._clouds.append({
                "x": random.randint(0, CANVAS_W),
                "y": random.randint(25, 90),
                "s": random.uniform(0.6, 1.2),
            })
        self._hills = []
        for _ in range(3):
            self._hills.append({
                "x": random.randint(0, CANVAS_W),
                "w": random.randint(100, 180),
                "h": random.randint(25, 50),
            })

    # ── 事件处理 ──

    def _on_diff_change(self):
        if self._running:
            return
        self.game.set_difficulty(self.diff_var.get())
        self._draw()

    def _on_key_press(self, event):
        if event.keysym in ("space", "Up"):
            if not self._running:
                self._start_game()
            else:
                self.game.jump()
        elif event.keysym == "Down":
            if self._running:
                self.game.start_duck()

    def _on_key_release(self, event):
        if event.keysym == "Down":
            self.game.stop_duck()

    # ── 游戏控制 ──

    def _start_game(self):
        if self._running:
            return
        self.game = ParkourLogic()
        self.game.set_difficulty(self.diff_var.get())
        self._running = True
        self.msg_var.set("空格/↑ 跳跃，↓ 下蹲")
        self._init_background()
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
        self.root.after(20, self._tick)          # ~50 FPS

    def _game_over(self):
        self._running = False
        score = self.game.get_score()
        if score > self._high_score:
            self._high_score = score
            self.high_var.set(f"最高: {score}")
        self.msg_var.set(f"游戏结束！得分: {score}")
        self._draw()
        messagebox.showinfo("游戏结束", f"得分: {score}\n最高分: {self._high_score}")

    def _update_status(self):
        self.score_var.set(f"得分: {self.game.get_score()}")
        self.speed_var.set(f"速度: {self.game.get_speed():.1f}")

    # ════════════════════════════════════════════════════════
    # 绘制
    # ════════════════════════════════════════════════════════

    def _draw(self):
        self.canvas.delete("all")
        self._draw_sky()
        self._draw_hills()
        self._draw_clouds()
        self._draw_ground()
        self._draw_obstacles()
        self._draw_player()

    # ── 背景 ──

    def _draw_sky(self):
        self.canvas.create_rectangle(0, 0, CANVAS_W, CANVAS_H,
                                     fill=SKY_COLOR, outline="")

    def _draw_ground(self):
        self.canvas.create_rectangle(0, GROUND_Y, CANVAS_W, CANVAS_H,
                                     fill=GROUND_COLOR, outline="")
        self.canvas.create_line(0, GROUND_Y, CANVAS_W, GROUND_Y,
                                fill=GRASS_COLOR, width=3)
        # 地面纹理小点
        for x in range(0, CANVAS_W, 30):
            self.canvas.create_line(x + 5, GROUND_Y + 8, x + 15, GROUND_Y + 8,
                                    fill="#795548", width=1)

    def _draw_clouds(self):
        for c in self._clouds:
            x, y, s = c["x"], c["y"], c["s"]
            r = int(14 * s)
            self.canvas.create_oval(x - r, y - r, x + r, y + r,
                                    fill=CLOUD_COLOR, outline="")
            self.canvas.create_oval(x - int(20 * s), y - int(6 * s),
                                    x - int(4 * s), y + int(10 * s),
                                    fill=CLOUD_COLOR, outline="")
            self.canvas.create_oval(x + int(4 * s), y - int(8 * s),
                                    x + int(22 * s), y + int(8 * s),
                                    fill=CLOUD_COLOR, outline="")

    def _draw_hills(self):
        for h in self._hills:
            x, w, ht = h["x"], h["w"], h["h"]
            self.canvas.create_polygon(
                x - w // 2, GROUND_Y,
                x, GROUND_Y - ht,
                x + w // 2, GROUND_Y,
                fill=HILL_COLOR, outline=HILL_DARK, width=1)

    # ── 玩家（火柴人） ──

    def _draw_player(self):
        ps = self.game.get_player_state()
        x = ps["x"]
        y = ps["y"]
        w = ps["w"]
        h = ps["h"]
        mode = ps["mode"]
        cx = x + w // 2                    # 水平中心

        if mode == "duck":
            self._draw_player_duck(cx, y, w, h)
        elif mode == "jump":
            self._draw_player_jump(cx, y, w, h)
        else:
            self._draw_player_run(cx, y, w, h)

    def _draw_player_run(self, cx, y, w, h):
        """跑步火柴人，四肢随 frame 摆动"""
        frame = self.game.get_frame()
        angle = math.sin(frame * 0.35) * 0.55

        # 头
        head_r = 10
        head_cy = y + head_r + 2
        self.canvas.create_oval(cx - head_r, y + 2, cx + head_r, y + head_r * 2 + 2,
                                fill=PLAYER_HEAD, outline=PLAYER_COLOR, width=2)
        # 眼睛
        self.canvas.create_oval(cx + 2, head_cy - 3, cx + 6, head_cy + 1,
                                fill="white", outline="")
        self.canvas.create_oval(cx + 3, head_cy - 2, cx + 5, head_cy,
                                fill="black", outline="")

        # 身体
        body_top = y + head_r * 2 + 4
        body_bot = y + h - 28
        self.canvas.create_line(cx, body_top, cx, body_bot,
                                fill=PLAYER_COLOR, width=3)

        # 手臂
        arm_y = body_top + 8
        arm_len = 18
        self.canvas.create_line(
            cx, arm_y,
            cx + arm_len * math.sin(angle), arm_y + arm_len * math.cos(angle),
            fill=PLAYER_COLOR, width=2)
        self.canvas.create_line(
            cx, arm_y,
            cx - arm_len * math.sin(angle), arm_y - arm_len * math.cos(angle),
            fill=PLAYER_COLOR, width=2)

        # 腿
        leg_len = 24
        foot_y = body_bot + leg_len
        self.canvas.create_line(
            cx, body_bot,
            cx + leg_len * math.sin(angle), foot_y,
            fill=PLAYER_COLOR, width=2)
        self.canvas.create_line(
            cx, body_bot,
            cx - leg_len * math.sin(angle), foot_y,
            fill=PLAYER_COLOR, width=2)

    def _draw_player_jump(self, cx, y, w, h):
        """跳跃火柴人，双腿收起"""
        head_r = 10
        head_cy = y + head_r + 2
        self.canvas.create_oval(cx - head_r, y + 2, cx + head_r, y + head_r * 2 + 2,
                                fill=PLAYER_HEAD, outline=PLAYER_COLOR, width=2)
        self.canvas.create_oval(cx + 2, head_cy - 3, cx + 6, head_cy + 1,
                                fill="white", outline="")
        self.canvas.create_oval(cx + 3, head_cy - 2, cx + 5, head_cy,
                                fill="black", outline="")

        body_top = y + head_r * 2 + 4
        body_bot = y + h - 20
        self.canvas.create_line(cx, body_top, cx, body_bot,
                                fill=PLAYER_COLOR, width=3)

        # 手臂上举
        self.canvas.create_line(cx, body_top + 8, cx - 14, body_top - 4,
                                fill=PLAYER_COLOR, width=2)
        self.canvas.create_line(cx, body_top + 8, cx + 14, body_top - 4,
                                fill=PLAYER_COLOR, width=2)

        # 腿收起
        self.canvas.create_line(cx, body_bot, cx - 10, body_bot + 10,
                                fill=PLAYER_COLOR, width=2)
        self.canvas.create_line(cx, body_bot, cx + 10, body_bot + 10,
                                fill=PLAYER_COLOR, width=2)

    def _draw_player_duck(self, cx, y, w, h):
        """下蹲火柴人，身体压低"""
        head_r = 8
        head_cy = y + head_r + 2
        self.canvas.create_oval(cx - head_r, y + 2, cx + head_r, y + head_r * 2 + 2,
                                fill=PLAYER_HEAD, outline=PLAYER_COLOR, width=2)
        self.canvas.create_oval(cx + 2, head_cy - 2, cx + 5, head_cy + 1,
                                fill="white", outline="")
        self.canvas.create_oval(cx + 3, head_cy - 1, cx + 5, head_cy,
                                fill="black", outline="")

        body_top = y + head_r * 2 + 4
        body_bot = y + h - 10
        self.canvas.create_line(cx, body_top, cx, body_bot,
                                fill=PLAYER_COLOR, width=3)

        # 手臂前伸
        self.canvas.create_line(cx, body_top + 4, cx + 16, body_top + 2,
                                fill=PLAYER_COLOR, width=2)

        # 腿弯曲
        self.canvas.create_line(cx, body_bot, cx - 10, body_bot + 8,
                                fill=PLAYER_COLOR, width=2)
        self.canvas.create_line(cx, body_bot, cx + 10, body_bot + 8,
                                fill=PLAYER_COLOR, width=2)

    # ── 障碍物 ──

    def _draw_obstacles(self):
        for obs in self.game.get_obstacles():
            if obs["type"] in ("cactus_s", "cactus_l"):
                self._draw_cactus(obs)
            elif obs["type"] == "bird":
                self._draw_bird(obs)

    def _draw_cactus(self, obs):
        x, y, w, h = obs["x"], obs["y"], obs["w"], obs["h"]
        # 主干
        self.canvas.create_rectangle(x, y, x + w, y + h,
                                     fill=CACTUS_COLOR, outline=CACTUS_DARK, width=2)
        # 分支（大仙人掌多一对分支）
        arm_h = h // 3
        arm_w = w // 2
        self.canvas.create_rectangle(x - arm_w, y + arm_h,
                                     x, y + arm_h + arm_w,
                                     fill=CACTUS_COLOR, outline=CACTUS_DARK, width=1)
        self.canvas.create_rectangle(x + w, y + arm_h * 2,
                                     x + w + arm_w, y + arm_h * 2 + arm_w,
                                     fill=CACTUS_COLOR, outline=CACTUS_DARK, width=1)
        # 刺
        for dy in range(4, h - 4, 8):
            self.canvas.create_line(x + 2, y + dy, x - 3, y + dy - 3,
                                    fill=CACTUS_DARK, width=1)
            self.canvas.create_line(x + w - 2, y + dy, x + w + 3, y + dy - 3,
                                    fill=CACTUS_DARK, width=1)

    def _draw_bird(self, obs):
        x, y, w, h = obs["x"], obs["y"], obs["w"], obs["h"]
        cx, cy = x + w // 2, y + h // 2
        frame = self.game.get_frame()

        # 身体（椭圆）
        self.canvas.create_oval(x + 4, cy - 7, x + w - 4, cy + 7,
                                fill=BIRD_BODY, outline=BIRD_WING, width=1)
        # 翅膀（上下扇动）
        wing_dy = 10 if (frame // 6) % 2 == 0 else -6
        self.canvas.create_polygon(
            cx - 6, cy, cx + 6, cy, cx, cy + wing_dy,
            fill=BIRD_WING, outline=BIRD_WING)
        # 喙
        self.canvas.create_polygon(x + w - 4, cy - 3, x + w + 6, cy,
                                   x + w - 4, cy + 3,
                                   fill="#FF8F00", outline="#E65100")
        # 眼
        self.canvas.create_oval(x + w - 12, cy - 4, x + w - 8, cy,
                                fill="white", outline="")
        self.canvas.create_oval(x + w - 11, cy - 3, x + w - 9, cy - 1,
                                fill="black", outline="")


# ════════════════════════════════════════════════════════════
# 入口
# ════════════════════════════════════════════════════════════
if __name__ == "__main__":
    root = tk.Tk()
    app = ParkourUI(root)
    if root.winfo_exists():
        root.mainloop()
