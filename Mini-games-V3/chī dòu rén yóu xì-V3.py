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


# ── 迷宫地图 ─────────────────────────────────────────
# 0=空地 1=墙 2=豆 3=大力丸 4=鬼屋
MAZE = [
    [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1],
    [1,2,2,2,2,2,2,2,2,1,2,2,2,2,2,2,2,2,1],
    [1,3,1,1,2,1,1,1,2,1,2,1,1,1,2,1,1,3,1],
    [1,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,1],
    [1,2,1,1,2,1,2,1,1,1,1,1,2,1,2,1,1,2,1],
    [1,2,2,2,2,1,2,2,2,1,2,2,2,1,2,2,2,2,1],
    [1,1,1,1,2,1,1,1,0,1,0,1,1,1,2,1,1,1,1],
    [0,0,0,1,2,1,0,0,0,0,0,0,0,1,2,1,0,0,0],
    [1,1,1,1,2,1,0,1,1,4,1,1,0,1,2,1,1,1,1],
    [0,0,0,0,2,0,0,1,4,4,4,1,0,0,2,0,0,0,0],
    [1,1,1,1,2,1,0,1,1,1,1,1,0,1,2,1,1,1,1],
    [0,0,0,1,2,1,0,0,0,0,0,0,0,1,2,1,0,0,0],
    [1,1,1,1,2,1,0,1,1,1,1,1,0,1,2,1,1,1,1],
    [1,2,2,2,2,2,2,2,2,1,2,2,2,2,2,2,2,2,1],
    [1,2,1,1,2,1,1,1,2,1,2,1,1,1,2,1,1,2,1],
    [1,3,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,3,1],
    [1,1,2,1,2,1,2,1,1,1,1,1,2,1,2,1,2,1,1],
    [1,2,2,1,2,2,2,2,2,1,2,2,2,2,2,1,2,2,1],
    [1,2,2,2,2,1,1,1,2,1,2,1,1,1,2,2,2,2,1],
    [1,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,2,1],
    [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1],
]

ROWS = len(MAZE)
COLS = len(MAZE[0])
CELL = 28          # 每格像素
GHOST_COLORS = ["#FF0000", "#FFB8FF", "#00FFFF", "#FFB852"]


class PacManGame:
    """吃豆人游戏"""

    def __init__(self, root):
        self.root = root
        self.reset()

    def reset(self):
        """重置游戏状态"""
        self.maze = [row[:] for row in MAZE]
        self.pac_r, self.pac_c = 15, 9
        self.pac_dir = (0, 0)
        self.next_dir = (0, 0)
        self.ghosts = [
            {"r": 9, "c": 8, "dr": 0, "dc": -1, "color": GHOST_COLORS[0], "scared": 0},
            {"r": 9, "c": 9, "dr": 0, "dc": 1,  "color": GHOST_COLORS[1], "scared": 0},
            {"r": 9, "c": 10,"dr": -1,"dc": 0,  "color": GHOST_COLORS[2], "scared": 0},
            {"r": 8, "c": 9, "dr": 1, "dc": 0,  "color": GHOST_COLORS[3], "scared": 0},
        ]
        self.score = 0
        self.lives = 3
        self.power = 0        # 大力丸剩余帧数
        self.game_over = False
        self.won = False
        self.total_dots = sum(
            1 for r in range(ROWS) for c in range(COLS) if self.maze[r][c] in (2, 3)
        )
        self.eaten_dots = 0

    def move_pac(self):
        """移动吃豆人"""
        nr = self.pac_r + self.next_dir[0]
        nc = self.pac_c + self.next_dir[1]
        if 0 <= nr < ROWS and 0 <= nc < COLS and self.maze[nr][nc] != 1:
            self.pac_dir = self.next_dir
        dr, dc = self.pac_dir
        nr = self.pac_r + dr
        nc = self.pac_c + dc
        # 隧道穿越
        if nc < 0:
            nc = COLS - 1
        elif nc >= COLS:
            nc = 0
        if 0 <= nr < ROWS and 0 <= nc < COLS and self.maze[nr][nc] != 1:
            self.pac_r = nr
            self.pac_c = nc
        # 吃豆/大力丸
        cell = self.maze[self.pac_r][self.pac_c]
        if cell == 2:
            self.maze[self.pac_r][self.pac_c] = 0
            self.score += 10
            self.eaten_dots += 1
        elif cell == 3:
            self.maze[self.pac_r][self.pac_c] = 0
            self.score += 50
            self.eaten_dots += 1
            self.power = 40
            for g in self.ghosts:
                g["scared"] = 40
        if self.eaten_dots >= self.total_dots:
            self.won = True
            self.game_over = True
        if self.power > 0:
            self.power -= 1

    def move_ghosts(self):
        """移动鬼魂（随机方向）"""
        for g in self.ghosts:
            dirs = [(-1,0),(1,0),(0,-1),(0,1)]
            random.shuffle(dirs)
            moved = False
            for dr, dc in dirs:
                nr = g["r"] + dr
                nc = g["c"] + dc
                if 0 <= nr < ROWS and 0 <= nc < COLS and self.maze[nr][nc] != 1:
                    g["r"], g["c"] = nr, nc
                    g["dr"], g["dc"] = dr, dc
                    moved = True
                    break
            if not moved:
                # 反向
                g["dr"], g["dc"] = -g["dr"], -g["dc"]
                nr = g["r"] + g["dr"]
                nc = g["c"] + g["dc"]
                if 0 <= nr < ROWS and 0 <= nc < COLS and self.maze[nr][nc] != 1:
                    g["r"], g["c"] = nr, nc
            if g["scared"] > 0:
                g["scared"] -= 1

    def check_collision(self):
        """检测碰撞"""
        for g in self.ghosts:
            if g["r"] == self.pac_r and g["c"] == self.pac_c:
                if g["scared"] > 0:
                    g["r"], g["c"] = 9, 9
                    g["scared"] = 0
                    self.score += 200
                else:
                    self.lives -= 1
                    if self.lives <= 0:
                        self.game_over = True
                    else:
                        self.pac_r, self.pac_c = 15, 9
                        self.pac_dir = (0, 0)
                        self.next_dir = (0, 0)


class PacManUI(PDFToolBase):
    """吃豆人游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = PacManGame(root)
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("吃豆人游戏")
        self.root.geometry("600x660")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 顶部信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.score_var = tk.StringVar(value="分数: 0")
        self.lives_var = tk.StringVar(value="生命: 3")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 13, "bold"), foreground="#FFD600").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.lives_var,
                  font=(font_family, 13, "bold"), foreground="#E53935").pack(side=tk.RIGHT)

        # 画布
        w = COLS * CELL
        h = ROWS * CELL
        self.canvas = tk.Canvas(self.root, width=w, height=h, bg="black",
                                highlightthickness=0)
        self.canvas.pack(padx=(600 - w)//2, pady=4)

        # 方向键绑定
        self.root.bind("<Up>",    lambda e: setattr(self.game, 'next_dir', (-1, 0)))
        self.root.bind("<Down>",  lambda e: setattr(self.game, 'next_dir', (1, 0)))
        self.root.bind("<Left>",  lambda e: setattr(self.game, 'next_dir', (0, -1)))
        self.root.bind("<Right>", lambda e: setattr(self.game, 'next_dir', (0, 1)))

        # 菜单覆盖层
        self.menu_frame = tk.Frame(self.root, bg="#1A1A2E")

        self._timer_id = None

    def _show_menu(self):
        """显示开始菜单"""
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🟡 吃豆人游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFD600").pack(pady=(160, 10))
        tk.Label(self.menu_frame, text="方向键移动，吃掉所有豆子！\n大力丸可以让你吃掉鬼魂",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#FFD600", fg="#1A1A2E", width=12,
                  command=self._start_game).pack(pady=6)

    def _start_game(self):
        """开始游戏"""
        self.menu_frame.place_forget()
        self.game.reset()
        self._update_info()
        self._draw()
        self._game_loop()

    def _game_loop(self):
        """游戏主循环"""
        if self.game.game_over:
            self._end_game()
            return
        self.game.move_pac()
        self.game.move_ghosts()
        self.game.check_collision()
        self._update_info()
        self._draw()
        self._timer_id = self.root.after(150, self._game_loop)

    def _update_info(self):
        self.score_var.set(f"分数: {self.game.score}")
        self.lives_var.set(f"生命: {'♥' * self.game.lives}")

    def _draw(self):
        c = self.canvas
        c.delete("all")
        C = CELL
        # 绘制迷宫
        for r in range(ROWS):
            for col in range(COLS):
                v = self.game.maze[r][col]
                x, y = col * C, r * C
                if v == 1:
                    c.create_rectangle(x, y, x+C, y+C, fill="#1A237E", outline="#283593")
                elif v == 2:
                    c.create_oval(x+C//2-2, y+C//2-2, x+C//2+2, y+C//2+2, fill="#FFD600")
                elif v == 3:
                    c.create_oval(x+C//2-6, y+C//2-6, x+C//2+6, y+C//2+6, fill="#FFD600")
        # 绘制吃豆人
        px = self.game.pac_c * C + C//2
        py = self.game.pac_r * C + C//2
        c.create_oval(px-C//2+2, py-C//2+2, px+C//2-2, py+C//2-2, fill="#FFD600", outline="")
        # 绘制鬼魂
        for g in self.game.ghosts:
            gx = g["c"] * C + C//2
            gy = g["r"] * C + C//2
            color = "#2020FF" if g["scared"] > 0 else g["color"]
            c.create_oval(gx-C//2+2, gy-C//2+2, gx+C//2-2, gy+C//2-2, fill=color, outline="")
            if g["scared"] > 0:
                c.create_text(gx, gy, text="😨", font=("Segoe UI Emoji", 10))

    def _end_game(self):
        """游戏结束"""
        if self._timer_id:
            self.root.after_cancel(self._timer_id)
            self._timer_id = None
        self._draw()
        font_family = self.current_font[0]
        msg = "🎉 恭喜通关！" if self.game.won else "💀 游戏结束"
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        tk.Label(self.menu_frame, text=msg, font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFD600").pack(pady=(160, 10))
        tk.Label(self.menu_frame, text=f"最终分数: {self.game.score}",
                 font=(font_family, 16), bg="#1A1A2E", fg="#E0E0E0").pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="重新开始", font=(font_family, 14, "bold"),
                  bg="#FFD600", fg="#1A1A2E", width=12,
                  command=self._start_game).pack(pady=6)


if __name__ == "__main__":
    root = tk.Tk()
    app = PacManUI(root)
    if root.winfo_exists():
        root.mainloop()
