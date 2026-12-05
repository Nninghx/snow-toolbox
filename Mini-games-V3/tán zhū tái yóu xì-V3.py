# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import math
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
CANVAS_W, CANVAS_H = 600, 700
BALL_R = 10
GRAVITY = 0.15
FLIPPER_LEN = 70
FLIPPER_SPEED = 0.25
FLIPPER_MAX_ANGLE = 0.5      # 弧度


class PinballGame:
    """弹珠台游戏逻辑"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.ball_x = CANVAS_W // 2
        self.ball_y = 100
        self.ball_dx = 2.0 * random.choice([-1, 1])
        self.ball_dy = 3.0
        self.score = 0
        self.lives = 3
        self.game_over = False
        # 挡板（flipper）
        self.left_angle = 0.3    # 静止角度
        self.right_angle = 0.3
        self.left_active = False
        self.right_active = False
        # 挡板位置
        self.left_pivot = (160, CANVAS_H - 80)
        self.right_pivot = (CANVAS_W - 160, CANVAS_H - 80)
        # 弹珠器（bumper）
        self.bumpers = [
            {"x": 200, "y": 200, "r": 25, "color": "#E53935", "points": 100, "flash": 0},
            {"x": 400, "y": 200, "r": 25, "color": "#1E88E5", "points": 100, "flash": 0},
            {"x": 300, "y": 300, "r": 30, "color": "#FFB300", "points": 200, "flash": 0},
            {"x": 150, "y": 380, "r": 20, "color": "#43A047", "points": 50,  "flash": 0},
            {"x": 450, "y": 380, "r": 20, "color": "#8E24AA", "points": 50,  "flash": 0},
            {"x": 300, "y": 150, "r": 22, "color": "#00ACC1", "points": 150, "flash": 0},
        ]
        # 弹弓（slingshot）
        self.slingshots = [
            {"x1": 80, "y1": 450, "x2": 80, "y2": 550, "points": 30},
            {"x1": CANVAS_W - 80, "y1": 450, "x2": CANVAS_W - 80, "y2": 550, "points": 30},
        ]
        self.launching = True  # 初始发射状态

    def update(self):
        if self.game_over:
            return
        # 重力
        self.ball_dy += GRAVITY
        # 移动
        self.ball_x += self.ball_dx
        self.ball_y += self.ball_dy
        # 左右墙壁
        if self.ball_x - BALL_R <= 0:
            self.ball_x = BALL_R
            self.ball_dx = abs(self.ball_dx)
        if self.ball_x + BALL_R >= CANVAS_W:
            self.ball_x = CANVAS_W - BALL_R
            self.ball_dx = -abs(self.ball_dx)
        # 顶部
        if self.ball_y - BALL_R <= 0:
            self.ball_y = BALL_R
            self.ball_dy = abs(self.ball_dy)
        # 弹珠器碰撞
        for b in self.bumpers:
            if b["flash"] > 0:
                b["flash"] -= 1
            dist = math.hypot(self.ball_x - b["x"], self.ball_y - b["y"])
            if dist < BALL_R + b["r"]:
                # 反弹
                angle = math.atan2(self.ball_y - b["y"], self.ball_x - b["x"])
                speed = math.hypot(self.ball_dx, self.ball_dy)
                speed = max(speed, 5)
                self.ball_dx = math.cos(angle) * speed
                self.ball_dy = math.sin(angle) * speed
                # 推开
                self.ball_x = b["x"] + math.cos(angle) * (BALL_R + b["r"] + 1)
                self.ball_y = b["y"] + math.sin(angle) * (BALL_R + b["r"] + 1)
                self.score += b["points"]
                b["flash"] = 8
        # 挡板碰撞
        self._update_flipper_angles()
        self._check_flipper_collision("left")
        self._check_flipper_collision("right")
        # 底部掉球
        if self.ball_y - BALL_R > CANVAS_H:
            self.lives -= 1
            if self.lives <= 0:
                self.game_over = True
            else:
                self._reset_ball()

    def _reset_ball(self):
        self.ball_x = CANVAS_W // 2
        self.ball_y = 100
        self.ball_dx = 2.0 * random.choice([-1, 1])
        self.ball_dy = 3.0

    def _update_flipper_angles(self):
        if self.left_active:
            self.left_angle = max(-FLIPPER_MAX_ANGLE, self.left_angle - FLIPPER_SPEED)
        else:
            self.left_angle = min(0.3, self.left_angle + FLIPPER_SPEED * 0.5)
        if self.right_active:
            self.right_angle = min(FLIPPER_MAX_ANGLE, self.right_angle + FLIPPER_SPEED)
        else:
            self.right_angle = max(-0.3, self.right_angle - FLIPPER_SPEED * 0.5)

    def _get_flipper_end(self, side):
        if side == "left":
            px, py = self.left_pivot
            angle = self.left_angle
            return px + FLIPPER_LEN * math.cos(math.pi - angle), py - FLIPPER_LEN * math.sin(math.pi - angle)
        else:
            px, py = self.right_pivot
            angle = self.right_angle
            return px - FLIPPER_LEN * math.cos(math.pi + angle), py + FLIPPER_LEN * math.sin(math.pi + angle)

    def _check_flipper_collision(self, side):
        if side == "left":
            px, py = self.left_pivot
            ex, ey = self._get_flipper_end("left")
            active = self.left_active
        else:
            px, py = self.right_pivot
            ex, ey = self._get_flipper_end("right")
            active = self.right_active
        # 点到线段距离
        dist = self._point_to_segment(self.ball_x, self.ball_y, px, py, ex, ey)
        if dist < BALL_R + 6:
            # 反弹
            if active:
                self.ball_dy = -abs(self.ball_dy) - 3
                self.ball_dx += (1 if side == "left" else -1) * 2
            else:
                self.ball_dy = -abs(self.ball_dy) * 0.7
            self.ball_y = min(py - BALL_R - 8, self.ball_y)

    def _point_to_segment(self, px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            return math.hypot(px - x1, py - y1)
        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / length_sq))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(px - proj_x, py - proj_y)


class PinballUI(PDFToolBase):
    """弹珠台游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = PinballGame()
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("弹珠台游戏")
        self.root.geometry(f"{CANVAS_W}x{CANVAS_H + 60}")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.score_var = tk.StringVar(value="分数: 0")
        self.lives_var = tk.StringVar(value="弹珠: ●●●")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 13, "bold"), foreground="#FFD600").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.lives_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.RIGHT)

        # 画布
        self.canvas = tk.Canvas(self.root, width=CANVAS_W, height=CANVAS_H,
                                bg="#1A1A2E", highlightthickness=0)
        self.canvas.pack(pady=4)

        # 键盘绑定
        self.root.bind("<Left>", lambda e: setattr(self.game, 'left_active', True))
        self.root.bind("<Right>", lambda e: setattr(self.game, 'right_active', True))
        self.root.bind("<KeyRelease-Left>", lambda e: setattr(self.game, 'left_active', False))
        self.root.bind("<KeyRelease-Right>", lambda e: setattr(self.game, 'right_active', False))

        self.menu_frame = tk.Frame(self.root, bg="#000000")
        self._anim_id = None

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🎯 弹珠台游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFD600").pack(pady=(180, 10))
        tk.Label(self.menu_frame, text="← → 控制左右挡板\n弹球撞击弹珠器得分\n3颗弹珠，尽量拿高分！",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#FFD600", fg="#1A1A2E", width=12,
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
        self._update_info()
        self._draw()
        self._anim_id = self.root.after(16, self._game_loop)

    def _update_info(self):
        self.score_var.set(f"分数: {self.game.score}")
        self.lives_var.set(f"弹珠: {'●' * self.game.lives}")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        # 边框装饰
        c.create_rectangle(0, 0, CANVAS_W, 6, fill="#FFD600")
        c.create_rectangle(0, 0, 6, CANVAS_H, fill="#37474F")
        c.create_rectangle(CANVAS_W - 6, 0, CANVAS_W, CANVAS_H, fill="#37474F")
        # 引导轨道
        c.create_line(80, 450, 80, 550, fill="#455A64", width=4)
        c.create_line(CANVAS_W - 80, 450, CANVAS_W - 80, 550, fill="#455A64", width=4)
        # 底部V形导流板
        c.create_polygon(0, CANVAS_H, 120, CANVAS_H - 100, 130, CANVAS_H - 95,
                         10, CANVAS_H, fill="#37474F", outline="")
        c.create_polygon(CANVAS_W, CANVAS_H, CANVAS_W - 120, CANVAS_H - 100,
                         CANVAS_W - 130, CANVAS_H - 95, CANVAS_W - 10, CANVAS_H,
                         fill="#37474F", outline="")
        # 弹珠器
        for b in self.game.bumpers:
            r = b["r"]
            color = "#FFFFFF" if b["flash"] > 0 else b["color"]
            c.create_oval(b["x"] - r, b["y"] - r, b["x"] + r, b["y"] + r,
                          fill=color, outline="#808080", width=2)
            # 分数文字
            c.create_text(b["x"], b["y"], text=str(b["points"]), fill="white",
                          font=("Arial", 10, "bold"))
        # 挡板
        self._draw_flipper("left")
        self._draw_flipper("right")
        # 弹珠
        bx, by = self.game.ball_x, self.game.ball_y
        c.create_oval(bx - BALL_R, by - BALL_R, bx + BALL_R, by + BALL_R,
                      fill="#C0C0C0", outline="#FFFFFF", width=2)
        # 高光
        c.create_oval(bx - 4, by - 4, bx - 1, by - 1, fill="#FFFFFF")

    def _draw_flipper(self, side):
        c = self.canvas
        if side == "left":
            px, py = self.game.left_pivot
            ex, ey = self.game._get_flipper_end("left")
        else:
            px, py = self.game.right_pivot
            ex, ey = self.game._get_flipper_end("right")
        c.create_line(px, py, ex, ey, fill="#42A5F5", width=12, capstyle=tk.ROUND)
        c.create_oval(px - 6, py - 6, px + 6, py + 6, fill="#1E88E5")

    def _end_game(self):
        messagebox.showinfo("游戏结束",
                            f"🎯 弹珠全部掉落！\n最终分数: {self.game.score}")
        self._show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = PinballUI(root)
    if root.winfo_exists():
        root.mainloop()
