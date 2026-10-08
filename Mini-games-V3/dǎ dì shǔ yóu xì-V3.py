# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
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


class WhackAMoleLogic:
    """打地鼠游戏逻辑部分（纯状态与算法，不涉及界面）

    3×3 地鼠洞，每洞状态：
      0 = 空闲（无地鼠）
      1 = 地鼠冒出（可击中）
      2 = 被击中（短暂展示）
      3 = 地鼠逃跑（未击中，短暂展示）
    地鼠冒出后停留若干 tick 自动缩回；限时 30 秒。
    """

    GRID = 3                      # 3×3 洞位
    DIFFICULTIES = {
        "初级": (150, (0.22, 0.32), (2, 3)),
        "中级": (100, (0.28, 0.40), (2, 3)),
        "高级": (70,  (0.35, 0.50), (1, 2)),
    }
    # 元组: (得分基数, 出现概率范围, 停留 tick 范围)

    def __init__(self):
        self.reset()

    def reset(self):
        """重置一局"""
        self.holes = [0] * (self.GRID * self.GRID)
        self.score = 0
        self.combo = 0
        self.time_left = 30
        self.running = False
        self.spawn_lo = 0.25
        self.spawn_hi = 0.35
        self.stay_lo = 2
        self.stay_hi = 3
        self._ages = [0] * (self.GRID * self.GRID)
        self._max_ages = [0] * (self.GRID * self.GRID)

    def set_difficulty(self, name):
        """设置难度（仅在游戏未开始时生效）"""
        if self.running:
            return
        base, (lo, hi), (slo, shi) = self.DIFFICULTIES[name]
        self.time_left = base // 5        # 初级30s 中级20s 高级14s
        self.spawn_lo = lo
        self.spawn_hi = hi
        self.stay_lo = slo
        self.stay_hi = shi

    def start(self):
        """开始新一局"""
        self.holes = [0] * (self.GRID * self.GRID)
        self._ages = [0] * (self.GRID * self.GRID)
        self._max_ages = [0] * (self.GRID * self.GRID)
        self.score = 0
        self.combo = 0
        self.running = True

    def is_active(self):
        return self.running

    def get_hole(self, idx):
        return self.holes[idx]

    def get_time_left(self):
        return self.time_left

    def get_score(self):
        return self.score

    def get_combo(self):
        return self.combo

    def whack(self, idx):
        """击中洞 idx；返回获得的分数，0 表示未命中"""
        if not self.running or self.holes[idx] != 1:
            return 0
        self.holes[idx] = 2
        self.combo += 1
        pts = 10 * self.combo
        self.score += pts
        return pts

    def _spawn_mole(self):
        """随机在一个空格子中生出地鼠"""
        empty = [i for i in range(self.GRID * self.GRID) if self.holes[i] == 0]
        if not empty:
            return
        if random.random() < random.uniform(self.spawn_lo, self.spawn_hi):
            idx = random.choice(empty)
            self.holes[idx] = 1
            self._ages[idx] = 0
            self._max_ages[idx] = random.randint(self.stay_lo, self.stay_hi)

    def _mole_escape(self, idx):
        """地鼠 idx 超时缩回"""
        self.holes[idx] = 3
        self.combo = 0

    def tick(self):
        """每秒调用一次：推进计时、生成 / 老化地鼠"""
        if not self.running:
            return
        self.time_left -= 1
        # 先清除上一轮的击中 / 逃跑展示状态（保证即使时间耗尽也能清理）
        for i in range(self.GRID * self.GRID):
            if self.holes[i] in (2, 3):
                self.holes[i] = 0
        if self.time_left <= 0:
            self.time_left = 0
            self.running = False
            return
        self._spawn_mole()
        for i in range(self.GRID * self.GRID):
            if self.holes[i] == 1:
                self._ages[i] += 1
                if self._ages[i] >= self._max_ages[i]:
                    self._mole_escape(i)


# ── 绘制参数 ──────────────────────────────────────────────
CANVAS_SIZE = 420
HOLE_R = 50                     # 洞口半径
MOLE_R = 38                     # 地鼠半径
HIT_R = 42                      # 击中星星半径
POPUP_DURATION = 600            # 得分弹出展示时长（毫秒）
CLEAR_DELAY = 200               # 击中 / 逃跑状态保留时长（毫秒）

HOLE_COLOR = "#5D4037"          # 洞口深棕
HOLE_RIM = "#3E2723"            # 洞口边缘
MOLE_BODY = "#A1887F"           # 地鼠体色
MOLE_DARK = "#6D4C41"           # 地鼠暗部
EYE_WHITE = "#FFFFFF"
EYE_BLACK = "#212121"
NOSE_COLOR = "#D81B60"          # 鼻子粉红
STAR_COLOR = "#FFD600"          # 击中星星
SCORE_COLOR = "#FF6F00"         # 得分弹出


class WhackAMoleUI(PDFToolBase):
    """打地鼠游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = WhackAMoleLogic()
        self._popup_id = None
        self._popup_timer = None
        self._setup_ui()
        self._draw()

    def _setup_ui(self):
        self.root.title("打地鼠游戏")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ── 顶部状态栏 ──
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.score_var = tk.StringVar(value="得分: 0")
        self.combo_var = tk.StringVar(value="连击: 0")
        self.time_var = tk.StringVar(value="时间: 30")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 11), foreground="#404040").pack(side=tk.LEFT)
        ttk.Label(status_frame, textvariable=self.combo_var,
                  font=(font_family, 11), foreground="#E65100").pack(side=tk.LEFT, padx=(20, 0))
        ttk.Label(status_frame, textvariable=self.time_var,
                  font=(font_family, 11), foreground="#1565C0").pack(side=tk.RIGHT)

        # ── 难度选择 + 按钮 ──
        ctrl_frame = ttk.Frame(main_frame)
        ctrl_frame.pack(fill=tk.X, pady=(0, 6))
        self.diff_var = tk.StringVar(value="初级")
        for name in ("初级", "中级", "高级"):
            ttk.Radiobutton(ctrl_frame, text=name, variable=self.diff_var,
                            value=name, command=self._on_diff_change).pack(side=tk.LEFT)
        ttk.Button(ctrl_frame, text="开始游戏", command=self._start_game,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(16, 0))
        ttk.Button(ctrl_frame, text="重新开始", command=self._restart,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))

        # ── 提示文字 ──
        self.msg_var = tk.StringVar(value="点击「开始游戏」，快速点击冒出的地鼠！")
        ttk.Label(ctrl_frame, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(side=tk.LEFT, padx=(16, 0))

        # ── 画布 ──
        self.canvas = tk.Canvas(main_frame, width=CANVAS_SIZE, height=CANVAS_SIZE,
                                bg="#FFF8E1", highlightthickness=1,
                                highlightbackground="#BDBDBD")
        self.canvas.pack(pady=(0, 4))
        self.canvas.bind("<Button-1>", self._on_click)

        # 预计算 9 个洞位中心坐标
        step = CANVAS_SIZE // WhackAMoleLogic.GRID
        self._centers = []
        for r in range(WhackAMoleLogic.GRID):
            for c in range(WhackAMoleLogic.GRID):
                cx = step * c + step // 2
                cy = step * r + step // 2
                self._centers.append((cx, cy))

    # ── 游戏控制 ──────────────────────────────────────────

    def _on_diff_change(self):
        if self.game.is_active():
            return               # 游戏中不允许切换难度
        self.game.set_difficulty(self.diff_var.get())
        self._update_time_display()

    def _start_game(self):
        if self.game.is_active():
            return
        self.game.set_difficulty(self.diff_var.get())
        self.game.start()
        self._update_status()
        self._draw()
        self.msg_var.set("快！点击冒出的地鼠！")
        self._tick_id = self.root.after(1000, self._tick)

    def _restart(self):
        self.game.running = False
        self._start_game()

    def _tick(self):
        """每秒驱动一次"""
        if not self.game.is_active():
            self._game_over()
            return
        self.game.tick()
        self._update_status()
        self._draw()
        self._tick_id = self.root.after(1000, self._tick)

    def _game_over(self):
        self.game.running = False
        self._update_status()
        self._draw()
        score = self.game.get_score()
        self.msg_var.set(f"游戏结束！最终得分: {score}")
        messagebox.showinfo("游戏结束", f"时间到！\n最终得分: {score}")

    # ── 点击处理 ──────────────────────────────────────────

    def _on_click(self, event):
        if not self.game.is_active():
            return
        # 找最近洞位
        best_idx = -1
        best_dist = float('inf')
        for i, (cx, cy) in enumerate(self._centers):
            d = (event.x - cx) ** 2 + (event.y - cy) ** 2
            if d < best_dist:
                best_dist = d
                best_idx = i
        if best_dist > HOLE_R * HOLE_R:
            return               # 点击不在任何洞位范围内
        pts = self.game.whack(best_idx)
        if pts > 0:
            cx, cy = self._centers[best_idx]
            self._show_hit(cx, cy, pts)
        self._update_status()
        self._draw()

    # ── 绘制 ──────────────────────────────────────────────

    def _draw(self):
        self.canvas.delete("all")
        grid = WhackAMoleLogic.GRID
        step = CANVAS_SIZE // grid
        # 画网格分隔线（浅色）
        for i in range(1, grid):
            pos = step * i
            self.canvas.create_line(pos, 0, pos, CANVAS_SIZE,
                                    fill="#E0E0E0", width=1)
            self.canvas.create_line(0, pos, CANVAS_SIZE, pos,
                                    fill="#E0E0E0", width=1)
        for i in range(grid * grid):
            cx, cy = self._centers[i]
            state = self.game.get_hole(i)
            if state == 0:
                self._draw_empty_hole(cx, cy)
            elif state == 1:
                self._draw_mole(cx, cy)
            elif state == 2:
                self._draw_hit_star(cx, cy)
            elif state == 3:
                self._draw_empty_hole(cx, cy)   # 逃跑后展示空洞

    def _draw_empty_hole(self, cx, cy):
        """画一个空洞口"""
        self.canvas.create_oval(cx - HOLE_R, cy - HOLE_R, cx + HOLE_R, cy + HOLE_R,
                                fill=HOLE_COLOR, outline=HOLE_RIM, width=3)
        # 内部高光弧线，营造凹陷感
        self.canvas.create_arc(cx - HOLE_R + 8, cy - HOLE_R + 8,
                               cx + HOLE_R - 8, cy + HOLE_R - 8,
                               start=20, extent=140,
                                style=tk.ARC, outline="#795548", width=2)

    def _draw_mole(self, cx, cy):
        """画一只冒出的地鼠"""
        # 洞口底
        self.canvas.create_oval(cx - HOLE_R, cy - HOLE_R, cx + HOLE_R, cy + HOLE_R,
                                fill=HOLE_COLOR, outline=HOLE_RIM, width=3)
        # 身体
        self.canvas.create_oval(cx - MOLE_R, cy - MOLE_R, cx + MOLE_R, cy + MOLE_R,
                                fill=MOLE_BODY, outline=MOLE_DARK, width=2)
        # 耳朵
        ear_r = 12
        self.canvas.create_oval(cx - MOLE_R - 4, cy - MOLE_R - 2,
                                cx - MOLE_R + ear_r, cy - MOLE_R + ear_r,
                                fill=MOLE_BODY, outline=MOLE_DARK, width=1)
        self.canvas.create_oval(cx + MOLE_R - ear_r + 4, cy - MOLE_R - 2,
                                cx + MOLE_R + 4, cy - MOLE_R + ear_r,
                                fill=MOLE_BODY, outline=MOLE_DARK, width=1)
        # 眼睛
        eye_y = cy - 8
        for dx in (-12, 12):
            self.canvas.create_oval(cx + dx - 6, eye_y - 6, cx + dx + 6, eye_y + 6,
                                    fill=EYE_WHITE, outline=MOLE_DARK, width=1)
            self.canvas.create_oval(cx + dx - 3, eye_y - 3, cx + dx + 3, eye_y + 3,
                                    fill=EYE_BLACK)
            # 高光
            self.canvas.create_oval(cx + dx - 1, eye_y - 4, cx + dx + 2, eye_y - 1,
                                    fill=EYE_WHITE, outline="")
        # 鼻子
        self.canvas.create_oval(cx - 4, cy + 2, cx + 4, cy + 10,
                                fill=NOSE_COLOR, outline="#AD1457", width=1)
        # 嘴巴
        self.canvas.create_arc(cx - 8, cy + 6, cx + 8, cy + 20,
                               start=0, extent=-180,
                               style=tk.ARC, outline=MOLE_DARK, width=2)

    def _draw_hit_star(self, cx, cy):
        """被击中的星星特效"""
        self.canvas.create_oval(cx - HOLE_R, cy - HOLE_R, cx + HOLE_R, cy + HOLE_R,
                                fill=HOLE_COLOR, outline=HOLE_RIM, width=3)
        # 五角星（用多边形近似）
        import math
        points = []
        for i in range(10):
            angle = math.pi / 2 + i * math.pi / 5
            r = HIT_R if i % 2 == 0 else HIT_R * 0.45
            px = cx + r * math.cos(angle)
            py = cy - r * math.sin(angle)
            points.extend([px, py])
        self.canvas.create_polygon(points, fill=STAR_COLOR,
                                   outline="#F57F17", width=2)
        self.canvas.create_text(cx, cy, text="✦", fill="#FFFFFF",
                                font=("Arial", 16, "bold"))

    def _show_hit(self, cx, cy, pts):
        """得分弹出动画"""
        # 清除旧弹出
        if self._popup_id:
            self.canvas.delete(self._popup_id)
        if self._popup_timer:
            self.root.after_cancel(self._popup_timer)
        self._popup_id = self.canvas.create_text(
            cx, cy - HOLE_R - 10, text=f"+{pts}",
            fill=SCORE_COLOR, font=("Arial", 16, "bold"))
        self._popup_timer = self.root.after(
            POPUP_DURATION, lambda: self.canvas.delete(self._popup_id))

    # ── 状态更新 ──────────────────────────────────────────

    def _update_status(self):
        self.score_var.set(f"得分: {self.game.get_score()}")
        combo = self.game.get_combo()
        if combo > 1:
            self.combo_var.set(f"连击: {combo} (×{combo})")
        else:
            self.combo_var.set(f"连击: {combo}")
        self._update_time_display()

    def _update_time_display(self):
        t = self.game.get_time_left()
        self.time_var.set(f"时间: {t}")


if __name__ == "__main__":
    root = tk.Tk()
    app = WhackAMoleUI(root)
    if root.winfo_exists():
        root.mainloop()
