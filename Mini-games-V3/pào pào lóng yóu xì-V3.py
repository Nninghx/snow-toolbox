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
CANVAS_W, CANVAS_H = 600, 600
BUBBLE_R = 18
COLS = 15
ROW_H = int(BUBBLE_R * 1.73)    # sqrt(3) * R
COLORS = ["#E53935", "#43A047", "#1E88E5", "#FFB300", "#8E24AA", "#00ACC1"]
SHOOT_SPEED = 12


class BubbleShooter:
    """泡泡龙游戏逻辑"""

    def __init__(self):
        self.grid = {}          # {(row, col): color_idx}
        self.score = 0
        self.game_over = False
        self.won = False
        self.current_color = 0
        self.next_color = 0
        self.shooting = False
        self.shoot_x = 0.0
        self.shoot_y = 0.0
        self.shoot_dx = 0.0
        self.shoot_dy = 0.0
        self.shoot_color = 0
        self._new_game()

    def _new_game(self):
        self.grid = {}
        self.score = 0
        self.game_over = False
        self.won = False
        self.shooting = False
        # 初始化顶部泡泡
        for r in range(6):
            cols_in_row = COLS if r % 2 == 0 else COLS - 1
            for c in range(cols_in_row):
                self.grid[(r, c)] = random.randint(0, len(COLORS)-1)
        self.current_color = self._random_color()
        self.next_color = self._random_color()

    def _random_color(self):
        """随机选取场上还存在的颜色"""
        existing = set(self.grid.values())
        if not existing:
            return random.randint(0, len(COLORS)-1)
        return random.choice(list(existing))

    def grid_to_pixel(self, row, col):
        """格子坐标转像素坐标"""
        x = col * 2 * BUBBLE_R + BUBBLE_R
        if row % 2 == 1:
            x += BUBBLE_R
        y = row * ROW_H + BUBBLE_R
        return x, y

    def pixel_to_grid(self, px, py):
        """像素坐标转最近的格子坐标"""
        row = round((py - BUBBLE_R) / ROW_H)
        if row % 2 == 1:
            col = round((px - BUBBLE_R - BUBBLE_R) / (2 * BUBBLE_R))
        else:
            col = round((px - BUBBLE_R) / (2 * BUBBLE_R))
        cols_in_row = COLS if row % 2 == 0 else COLS - 1
        col = max(0, min(col, cols_in_row - 1))
        row = max(0, row)
        return row, col

    def shoot(self, angle):
        """发射泡泡"""
        if self.shooting or self.game_over:
            return
        self.shooting = True
        self.shoot_color = self.current_color
        self.current_color = self.next_color
        self.next_color = self._random_color()
        self.shoot_x = CANVAS_W // 2
        self.shoot_y = CANVAS_H - 50
        self.shoot_dx = math.cos(angle) * SHOOT_SPEED
        self.shoot_dy = math.sin(angle) * SHOOT_SPEED

    def update_shoot(self):
        """更新飞行中的泡泡"""
        if not self.shooting:
            return
        self.shoot_x += self.shoot_dx
        self.shoot_y += self.shoot_dy
        # 左右墙壁反弹
        if self.shoot_x < BUBBLE_R or self.shoot_x > CANVAS_W - BUBBLE_R:
            self.shoot_dx = -self.shoot_dx
            self.shoot_x = max(BUBBLE_R, min(self.shoot_x, CANVAS_W - BUBBLE_R))
        # 到达顶部
        if self.shoot_y <= BUBBLE_R:
            self._land()
            return
        # 碰撞检测
        for (r, c), _ in self.grid.items():
            px, py = self.grid_to_pixel(r, c)
            dist = math.hypot(self.shoot_x - px, self.shoot_y - py)
            if dist < BUBBLE_R * 1.8:
                self._land()
                return

    def _land(self):
        """泡泡落地到格子"""
        self.shooting = False
        row, col = self.pixel_to_grid(self.shoot_x, self.shoot_y)
        if (row, col) in self.grid:
            # 找最近空格子
            neighbors = self._neighbors(row, col)
            for nr, nc in neighbors:
                if (nr, nc) not in self.grid:
                    row, col = nr, nc
                    break
            else:
                return
        self.grid[(row, col)] = self.shoot_color
        # 消除
        popped = self._find_matches(row, col)
        if len(popped) >= 3:
            for p in popped:
                del self.grid[p]
            self.score += len(popped) * 10
            # 消除悬空
            floating = self._find_floating()
            for f in floating:
                del self.grid[f]
            self.score += len(floating) * 20
        # 检查游戏结束
        for (r, _) in self.grid:
            if r >= 14:
                self.game_over = True
                return
        if not self.grid:
            self.won = True
            self.game_over = True

    def _neighbors(self, row, col):
        """获取邻居格子坐标"""
        if row % 2 == 0:
            offsets = [(-1,-1),(-1,0),(0,-1),(0,1),(1,-1),(1,0)]
        else:
            offsets = [(-1,0),(-1,1),(0,-1),(0,1),(1,0),(1,1)]
        result = []
        for dr, dc in offsets:
            r, c = row + dr, col + dc
            if 0 <= r < 20 and 0 <= c < COLS:
                result.append((r, c))
        return result

    def _find_matches(self, row, col):
        """查找与 (row,col) 同色且相连的泡泡"""
        color = self.grid.get((row, col))
        if color is None:
            return []
        visited = set()
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            if (r, c) in visited:
                continue
            visited.add((r, c))
            for nr, nc in self._neighbors(r, c):
                if (nr, nc) not in visited and self.grid.get((nr, nc)) == color:
                    stack.append((nr, nc))
        return list(visited)

    def _find_floating(self):
        """查找悬空的泡泡（不与顶部相连）"""
        connected = set()
        stack = [(r, c) for (r, c) in self.grid if r == 0]
        while stack:
            r, c = stack.pop()
            if (r, c) in connected:
                continue
            connected.add((r, c))
            for nr, nc in self._neighbors(r, c):
                if (nr, nc) in self.grid and (nr, nc) not in connected:
                    stack.append((nr, nc))
        return [k for k in self.grid if k not in connected]


class BubbleShooterUI(PDFToolBase):
    """泡泡龙游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = BubbleShooter()
        self.aim_angle = -math.pi / 2
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("泡泡龙游戏")
        self.root.geometry(f"{CANVAS_W}x{CANVAS_H + 80}")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.score_var = tk.StringVar(value="分数: 0")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 13, "bold"), foreground="#E53935").pack(side=tk.LEFT)
        ttk.Button(self.info_frame, text="新游戏", command=self._new_game).pack(side=tk.RIGHT)

        # 画布
        self.canvas = tk.Canvas(self.root, width=CANVAS_W, height=CANVAS_H,
                                bg="#1A1A2E", highlightthickness=0)
        self.canvas.pack(pady=4)
        self.canvas.bind("<Motion>", self._on_mouse_move)
        self.canvas.bind("<Button-1>", self._on_click)

        self.menu_frame = tk.Frame(self.root, bg="#1A1A2E")
        self._anim_id = None

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🫧 泡泡龙游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#00ACC1").pack(pady=(180, 10))
        tk.Label(self.menu_frame, text="鼠标瞄准，点击发射\n三个同色泡泡相连即可消除",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#00ACC1", fg="#1A1A2E", width=12,
                  command=self._new_game).pack(pady=6)

    def _new_game(self):
        self.menu_frame.place_forget()
        self.game = BubbleShooter()
        self._update_info()
        self._draw()
        self._game_loop()

    def _on_mouse_move(self, event):
        """更新瞄准角度"""
        sx = CANVAS_W // 2
        sy = CANVAS_H - 50
        dx = event.x - sx
        dy = event.y - sy
        if dy < -10:
            self.aim_angle = math.atan2(dy, dx)
            if self.aim_angle > -0.1:
                self.aim_angle = -0.1
            elif self.aim_angle < -math.pi + 0.1:
                self.aim_angle = -math.pi + 0.1
            self._draw()

    def _on_click(self, event):
        if not self.game.shooting and not self.game.game_over:
            self.game.shoot(self.aim_angle)

    def _game_loop(self):
        if self.game.game_over:
            self._draw()
            self._end_game()
            return
        self.game.update_shoot()
        self._update_info()
        self._draw()
        self._anim_id = self.root.after(20, self._game_loop)

    def _update_info(self):
        self.score_var.set(f"分数: {self.game.score}")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        # 绘制网格泡泡
        for (r, col_idx), color_idx in self.game.grid.items():
            px, py = self.game.grid_to_pixel(r, col_idx)
            c.create_oval(px - BUBBLE_R, py - BUBBLE_R, px + BUBBLE_R, py + BUBBLE_R,
                          fill=COLORS[color_idx], outline="#535362", width=1)
        # 发射器位置
        sx = CANVAS_W // 2
        sy = CANVAS_H - 50
        # 瞄准线
        line_len = 120
        ex = sx + math.cos(self.aim_angle) * line_len
        ey = sy + math.sin(self.aim_angle) * line_len
        c.create_line(sx, sy, ex, ey, fill="#8D8D97", width=2, dash=(6, 4))
        # 当前泡泡
        c.create_oval(sx - BUBBLE_R, sy - BUBBLE_R, sx + BUBBLE_R, sy + BUBBLE_R,
                      fill=COLORS[self.game.current_color], outline="white", width=2)
        # 下一个泡泡预览
        nx, ny = sx + 60, sy
        c.create_oval(nx - 10, ny - 10, nx + 10, ny + 10,
                      fill=COLORS[self.game.next_color], outline="#8D8D97")
        c.create_text(nx, ny - 20, text="下一个", fill="#8D8D97", font=("微软雅黑", 8))
        # 飞行中的泡泡
        if self.game.shooting:
            bx, by = self.game.shoot_x, self.game.shoot_y
            c.create_oval(bx - BUBBLE_R, by - BUBBLE_R, bx + BUBBLE_R, by + BUBBLE_R,
                          fill=COLORS[self.game.shoot_color], outline="white", width=2)

    def _end_game(self):
        msg = "🎉 恭喜通关！" if self.game.won else "💀 泡泡到底部了！"
        messagebox.showinfo("游戏结束", f"{msg}\n最终分数: {self.game.score}")
        self._show_menu()


if __name__ == "__main__":
    root = tk.Tk()
    app = BubbleShooterUI(root)
    if root.winfo_exists():
        root.mainloop()
