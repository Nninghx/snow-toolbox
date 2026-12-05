# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
from pathlib import Path
import os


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


# ── 常量 ──
CANVAS_W, CANVAS_H = 600, 650
ROAD_LEFT = 100
ROAD_RIGHT = 500
LANES = [175, 250, 325, 400]    # 4车道中心x
CAR_W, CAR_H = 50, 80
PLAYER_Y = CANVAS_H - 120
ENEMY_COLORS = ["#E53935", "#FFB300", "#8E24AA", "#00ACC1", "#43A047"]


class RacingGame:
    """赛车躲避游戏"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.player_lane = 1        # 0-3
        self.player_y = PLAYER_Y
        self.enemies = []           # [(lane, y, color), ...]
        self.score = 0
        self.lives = 3
        self.speed = 4
        self.game_over = False
        self.distance = 0
        self.spawn_timer = 0

    def update(self):
        """每帧更新"""
        if self.game_over:
            return
        self.distance += self.speed
        self.score = int(self.distance // 10)
        # 逐渐加速
        if self.score > 0 and self.score % 100 == 0:
            self.speed = min(12, 4 + self.score // 100)
        # 生成敌车
        self.spawn_timer += 1
        if self.spawn_timer >= max(20, 50 - self.speed * 2):
            self.spawn_timer = 0
            lane = random.randint(0, 3)
            color = random.choice(ENEMY_COLORS)
            self.enemies.append([lane, -CAR_H, color])
        # 移动敌车
        for e in self.enemies:
            e[1] += self.speed
        # 移除离开屏幕的车
        self.enemies = [e for e in self.enemies if e[1] < CANVAS_H + 20]
        # 碰撞检测
        px = LANES[self.player_lane]
        for e in self.enemies:
            ex = LANES[e[0]]
            ey = e[1]
            if abs(px - ex) < CAR_W - 10 and abs(self.player_y - ey) < CAR_H - 10:
                self.lives -= 1
                self.enemies.remove(e)
                if self.lives <= 0:
                    self.game_over = True
                break


class RacingUI(PDFToolBase):
    """赛车游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = RacingGame()
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("赛车游戏")
        self.root.geometry(f"{CANVAS_W}x{CANVAS_H + 60}")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.score_var = tk.StringVar(value="分数: 0")
        self.lives_var = tk.StringVar(value="生命: ♥♥♥")
        self.speed_var = tk.StringVar(value="速度: 4")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.speed_var,
                  font=(font_family, 11), foreground="#1565C0").pack(side=tk.LEFT, padx=30)
        ttk.Label(self.info_frame, textvariable=self.lives_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.RIGHT)

        # 画布
        self.canvas = tk.Canvas(self.root, width=CANVAS_W, height=CANVAS_H,
                                bg="#37474F", highlightthickness=0)
        self.canvas.pack(pady=4)

        # 键盘绑定
        self.root.bind("<Left>",  lambda e: self._move(-1))
        self.root.bind("<Right>", lambda e: self._move(1))
        self.root.bind("<Up>",    lambda e: self._move_v(-1))
        self.root.bind("<Down>",  lambda e: self._move_v(1))

        self.menu_frame = tk.Frame(self.root, bg="#000000CC")
        self._anim_id = None
        self._road_offset = 0

    def _move(self, d):
        if not self.game.game_over:
            self.game.player_lane = max(0, min(3, self.game.player_lane + d))

    def _move_v(self, d):
        if not self.game.game_over:
            self.game.player_y = max(100, min(CANVAS_H - 50, self.game.player_y + d * 20))

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🏎️ 赛车游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFB300").pack(pady=(180, 10))
        tk.Label(self.menu_frame, text="← → 切换车道，↑ ↓ 上下移动\n躲避迎面而来的车辆！",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#FFB300", fg="#1A1A2E", width=12,
                  command=self._new_game).pack(pady=6)

    def _new_game(self):
        self.menu_frame.place_forget()
        self.game.reset()
        if self._anim_id:
            self.root.after_cancel(self._anim_id)
        self._game_loop()

    def _game_loop(self):
        if self.game.game_over:
            self._draw()
            self._end_game()
            return
        self.game.update()
        self._road_offset = (self._road_offset + self.game.speed) % 40
        self._update_info()
        self._draw()
        self._anim_id = self.root.after(30, self._game_loop)

    def _update_info(self):
        self.score_var.set(f"分数: {self.game.score}")
        self.lives_var.set(f"生命: {'♥' * self.game.lives}")
        self.speed_var.set(f"速度: {self.game.speed}")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        # 草地
        c.create_rectangle(0, 0, ROAD_LEFT, CANVAS_H, fill="#2E7D32")
        c.create_rectangle(ROAD_RIGHT, 0, CANVAS_W, CANVAS_H, fill="#2E7D32")
        # 道路
        c.create_rectangle(ROAD_LEFT, 0, ROAD_RIGHT, CANVAS_H, fill="#424242")
        # 车道线（虚线，动态滚动）
        for lane_x in [200, 275, 350]:
            y = -40 + self._road_offset
            while y < CANVAS_H:
                c.create_rectangle(lane_x - 2, y, lane_x + 2, y + 20, fill="#FFD600")
                y += 40
        # 路边线
        c.create_rectangle(ROAD_LEFT - 3, 0, ROAD_LEFT + 3, CANVAS_H, fill="white")
        c.create_rectangle(ROAD_RIGHT - 3, 0, ROAD_RIGHT + 3, CANVAS_H, fill="white")
        # 玩家车辆
        px = LANES[self.game.player_lane]
        py = self.game.player_y
        self._draw_car(c, px, py, "#1E88E5", is_player=True)
        # 敌车
        for lane, ey, color in self.game.enemies:
            ex = LANES[lane]
            self._draw_car(c, ex, ey, color)

    def _draw_car(self, c, cx, cy, color, is_player=False):
        """绘制一辆车"""
        x1 = cx - CAR_W // 2
        y1 = cy - CAR_H // 2
        x2 = cx + CAR_W // 2
        y2 = cy + CAR_H // 2
        # 车身
        c.create_rounded_rect = c.create_rectangle  # fallback
        c.create_rectangle(x1 + 4, y1, x2 - 4, y2, fill=color, outline="#000000", width=1)
        c.create_rectangle(x1, y1 + 10, x2, y2 - 10, fill=color, outline="#000000", width=1)
        # 车窗
        win_color = "#80DEEA" if is_player else "#FFCC80"
        c.create_rectangle(x1 + 8, y1 + 12, x2 - 8, y1 + 28, fill=win_color)
        c.create_rectangle(x1 + 8, y2 - 28, x2 - 8, y2 - 12, fill=win_color)
        # 车轮
        for wx in [x1 - 3, x2 - 5]:
            c.create_rectangle(wx, y1 + 8, wx + 8, y1 + 22, fill="#212121")
            c.create_rectangle(wx, y2 - 22, wx + 8, y2 - 8, fill="#212121")

    def _end_game(self):
        messagebox.showinfo("游戏结束",
                            f"💀 车辆碰撞了！\n最终分数: {self.game.score}\n最高速度: {self.game.speed}")
        self._show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = RacingUI(root)
    if root.winfo_exists():
        root.mainloop()
