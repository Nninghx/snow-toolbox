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
CANVAS_W, CANVAS_H = 700, 550
PADDLE_W, PADDLE_H = 100, 14
BALL_R = 8
BRICK_ROWS = 6
BRICK_COLS = 10
BRICK_W = 62
BRICK_H = 22
BRICK_PAD = 4
BRICK_TOP = 60
BRICK_LEFT = (CANVAS_W - BRICK_COLS * (BRICK_W + BRICK_PAD)) // 2

ROW_COLORS = ["#E53935", "#FF7043", "#FFB300", "#43A047", "#1E88E5", "#8E24AA"]


class BreakoutGame:
    """打砖块游戏逻辑"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.paddle_x = CANVAS_W // 2 - PADDLE_W // 2
        self.ball_x = CANVAS_W // 2
        self.ball_y = CANVAS_H - 60
        self.ball_dx = 4.5 * random.choice([-1, 1])
        self.ball_dy = -4.5
        self.bricks = []
        for r in range(BRICK_ROWS):
            for c in range(BRICK_COLS):
                x = BRICK_LEFT + c * (BRICK_W + BRICK_PAD)
                y = BRICK_TOP + r * (BRICK_H + BRICK_PAD)
                self.bricks.append([x, y, True, ROW_COLORS[r % len(ROW_COLORS)]])
        self.score = 0
        self.lives = 3
        self.game_over = False
        self.won = False

    def update(self):
        if self.game_over:
            return
        # 移动球
        self.ball_x += self.ball_dx
        self.ball_y += self.ball_dy
        # 左右墙壁
        if self.ball_x - BALL_R <= 0 or self.ball_x + BALL_R >= CANVAS_W:
            self.ball_dx = -self.ball_dx
            self.ball_x = max(BALL_R, min(self.ball_x, CANVAS_W - BALL_R))
        # 顶部
        if self.ball_y - BALL_R <= 0:
            self.ball_dy = -self.ball_dy
            self.ball_y = BALL_R
        # 底部（掉球）
        if self.ball_y + BALL_R >= CANVAS_H:
            self.lives -= 1
            if self.lives <= 0:
                self.game_over = True
            else:
                self.ball_x = self.paddle_x + PADDLE_W // 2
                self.ball_y = CANVAS_H - 60
                self.ball_dx = 4.5 * random.choice([-1, 1])
                self.ball_dy = -4.5
        # 挡板碰撞
        if (CANVAS_H - 40 <= self.ball_y + BALL_R <= CANVAS_H - 30 and
                self.paddle_x <= self.ball_x <= self.paddle_x + PADDLE_W and
                self.ball_dy > 0):
            self.ball_dy = -abs(self.ball_dy)
            # 根据碰撞位置改变水平速度
            hit_pos = (self.ball_x - self.paddle_x) / PADDLE_W
            self.ball_dx = (hit_pos - 0.5) * 10
        # 砖块碰撞
        all_broken = True
        for brick in self.bricks:
            if not brick[2]:
                continue
            all_broken = False
            bx, by = brick[0], brick[1]
            if (bx <= self.ball_x <= bx + BRICK_W and
                    by <= self.ball_y <= by + BRICK_H):
                brick[2] = False
                self.score += 10
                self.ball_dy = -self.ball_dy
                break
        if all_broken:
            self.won = True
            self.game_over = True

    def move_paddle(self, dx):
        self.paddle_x = max(0, min(CANVAS_W - PADDLE_W, self.paddle_x + dx))


class BreakoutUI(PDFToolBase):
    """打砖块游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = BreakoutGame()
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("打砖块游戏")
        self.root.geometry(f"{CANVAS_W}x{CANVAS_H + 60}")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.score_var = tk.StringVar(value="分数: 0")
        self.lives_var = tk.StringVar(value="生命: ♥♥♥")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.lives_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.RIGHT)

        # 画布
        self.canvas = tk.Canvas(self.root, width=CANVAS_W, height=CANVAS_H,
                                bg="#1A1A2E", highlightthickness=0)
        self.canvas.pack(pady=4)

        # 键盘绑定
        self.root.bind("<Left>",  lambda e: self._move_paddle(-30))
        self.root.bind("<Right>", lambda e: self._move_paddle(30))
        # 鼠标绑定
        self.canvas.bind("<Motion>", self._on_mouse_move)

        self.menu_frame = tk.Frame(self.root, bg="#000000CC")
        self._anim_id = None

    def _move_paddle(self, dx):
        self.game.move_paddle(dx)

    def _on_mouse_move(self, event):
        self.game.paddle_x = max(0, min(CANVAS_W - PADDLE_W, event.x - PADDLE_W // 2))

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🧱 打砖块游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FF7043").pack(pady=(150, 10))
        tk.Label(self.menu_frame, text="鼠标或 ← → 移动挡板\n弹球打碎所有砖块！",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#FF7043", fg="#1A1A2E", width=12,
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
        self.lives_var.set(f"生命: {'♥' * self.game.lives}")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        # 砖块
        for brick in self.game.bricks:
            if not brick[2]:
                continue
            bx, by = brick[0], brick[1]
            c.create_rectangle(bx, by, bx + BRICK_W, by + BRICK_H,
                               fill=brick[3], outline="#FFFFFF20", width=1)
            # 高光
            c.create_rectangle(bx + 2, by + 2, bx + BRICK_W - 2, by + 6,
                               fill="#FFFFFF40", outline="")
        # 挡板
        px = self.game.paddle_x
        c.create_rectangle(px, CANVAS_H - 40, px + PADDLE_W, CANVAS_H - 40 + PADDLE_H,
                           fill="#42A5F5", outline="#BBDEFB", width=2)
        # 球
        bx, by = self.game.ball_x, self.game.ball_y
        c.create_oval(bx - BALL_R, by - BALL_R, bx + BALL_R, by + BALL_R,
                      fill="#FFD600", outline="#FFF9C4", width=2)

    def _end_game(self):
        msg = "🎉 恭喜通关！" if self.game.won else "💀 球掉了！"
        messagebox.showinfo("游戏结束", f"{msg}\n最终分数: {self.game.score}")
        self._show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = BreakoutUI(root)
    if root.winfo_exists():
        root.mainloop()
