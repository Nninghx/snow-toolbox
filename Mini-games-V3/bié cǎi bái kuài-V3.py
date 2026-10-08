# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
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


class PianoTilesLogic:
    """别踩白块游戏逻辑部分（纯状态与算法，不涉及界面）

    4 列下落式节奏游戏：每行恰好 1 个黑块 + 3 个白块，
    玩家须点击黑块（音符），点白块或漏掉黑块（滚出底部）即游戏结束。
    速度随得分递增，连击有额外加分。
    """

    COLS = 4
    INIT_SPEED = 2          # 初始下落速度（像素/帧）
    MAX_SPEED = 10           # 最大下落速度
    ROW_HEIGHT = 140         # 每行像素高度
    NUM_ROWS = 5             # 同时存在于屏幕的行数
    CANVAS_W = 320           # 内部画布宽度 (4×80)
    CANVAS_H = 700           # 内部画布高度

    def __init__(self):
        self.reset()

    def reset(self):
        """重置一局"""
        self.rows = []
        self.score = 0
        self.combo = 0
        self.speed = self.INIT_SPEED
        self.game_over = False
        self.paused = False
        for _ in range(self.NUM_ROWS):
            self._spawn_row()

    # ---- 行管理 ----

    def _spawn_row(self):
        """在最下方生成一行（黑块列不与相邻行重复）"""
        col = random.randint(0, self.COLS - 1)
        if self.rows:
            adj_col = self.rows[-1]['col']
            others = [c for c in range(self.COLS) if c != adj_col]
            col = random.choice(others)
        y = self.rows[-1]['y'] + self.ROW_HEIGHT if self.rows else 0
        self.rows.append({'y': y, 'col': col, 'clicked': False})

    # ---- 每帧推进 ----

    def tick(self):
        """推进一帧：移动行、回收越界行、检测漏击"""
        if self.game_over or self.paused:
            return
        for row in self.rows:
            row['y'] += self.speed
        # 最顶行（rows[0]，y 最小）完全滚出画布顶部 → 回收并在底部生成新行
        if self.rows and self.rows[0]['y'] + self.ROW_HEIGHT < 0:
            self.rows.pop(0)
            self._spawn_row()
        # 漏击检测：未点击的行完全滚出画布底部
        for row in self.rows:
            if not row['clicked'] and row['y'] >= self.CANVAS_H:
                self.game_over = True
                return

    # ---- 点击处理 ----

    def handle_click(self, px, py):
        """处理画布坐标 (px, py) 处的点击。

        返回:
            "correct"  — 正确点击黑块
            "wrong"    — 点了白块或错误列
            "none"     — 游戏未在进行
        """
        if self.game_over:
            return "none"
        col = int(px // (self.CANVAS_W // self.COLS))
        col = max(0, min(col, self.COLS - 1))
        # 找到被点击的行（y 范围包含 py 的那一行）
        target = None
        for row in self.rows:
            if row['y'] <= py < row['y'] + self.ROW_HEIGHT:
                target = row
                break
        if target is None:
            return "none"
        if target['clicked']:
            return "none"
        if col != target['col']:
            self.game_over = True
            return "wrong"
        # 正确点击
        target['clicked'] = True
        self.combo += 1
        bonus = self.combo // 10
        self.score += 1 + bonus
        self._update_speed()
        # 所有行都已点击 → 整体上移，底部生成新行
        if all(r['clicked'] for r in self.rows):
            for r in self.rows:
                r['y'] -= self.NUM_ROWS * self.ROW_HEIGHT
                r['clicked'] = False
            self._spawn_row()
        return "correct"

    def _update_speed(self):
        """每 10 分加速一次"""
        self.speed = min(self.INIT_SPEED + self.score // 10, self.MAX_SPEED)

    # ---- 查询接口 ----

    def get_rows(self):
        return self.rows

    def get_score(self):
        return self.score

    def get_combo(self):
        return self.combo

    def get_speed(self):
        return self.speed

    def is_game_over(self):
        return self.game_over


# ── 绘制参数 ──────────────────────────────────────────────
CELL_W = PianoTilesLogic.CANVAS_W // PianoTilesLogic.COLS   # 80
ROW_H = PianoTilesLogic.ROW_HEIGHT                           # 140
DISP_W = 400   # 显示宽度
DISP_H = 600   # 显示高度
SCALE = DISP_W / PianoTilesLogic.CANVAS_W                    # 1.25

BG_COLOR = "#1A1A2E"
BLACK_TILE = "#16213E"
BLACK_TILE_HIT = "#0F3460"
WHITE_TILE = "#E8E8E8"
GRID_COLOR = "#2A2A4A"
TEXT_ON_BLACK = "#E94560"
TEXT_ON_WHITE = "#333333"
NOTE_SYMBOLS = ["♪", "♩", "♫", "♬"]


class PianoTilesUI(PDFToolBase):
    """别踩白块游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = PianoTilesLogic()
        self.loop_id = None
        self._setup_ui()
        self._draw()

    def _setup_ui(self):
        self.root.title("别踩白块游戏")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ── 顶部状态栏 ──
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))

        self.score_var = tk.StringVar(value="得分: 0")
        ttk.Label(status_frame, textvariable=self.score_var,
                  font=(font_family, 12, "bold"),
                  foreground="#E94560").pack(side=tk.LEFT)

        self.combo_var = tk.StringVar(value="连击: 0")
        ttk.Label(status_frame, textvariable=self.combo_var,
                  font=(font_family, 11),
                  foreground="#F5A623").pack(side=tk.LEFT, padx=(20, 0))

        self.speed_var = tk.StringVar(value="速度: 2")
        ttk.Label(status_frame, textvariable=self.speed_var,
                  font=(font_family, 11),
                  foreground="#1565C0").pack(side=tk.RIGHT)

        # ── 控制按钮 ──
        ctrl_frame = ttk.Frame(main_frame)
        ctrl_frame.pack(fill=tk.X, pady=(0, 6))

        self.start_btn = ttk.Button(ctrl_frame, text="开始游戏",
                                    command=self._start_game,
                                    style='Custom.TButton')
        self.start_btn.pack(side=tk.LEFT)
        ttk.Button(ctrl_frame, text="重新开始",
                   command=self._restart,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))

        self.msg_var = tk.StringVar(value="点击黑块（音符），不要踩白块！")
        ttk.Label(ctrl_frame, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575"
                  ).pack(side=tk.LEFT, padx=(16, 0))

        # ── 游戏画布 ──
        self.canvas = tk.Canvas(
            main_frame, width=DISP_W, height=DISP_H,
            bg=BG_COLOR, highlightthickness=2,
            highlightbackground="#4A4A6A"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self._on_click)

        # ── 开始提示覆盖层 ──
        self.canvas.create_text(
            DISP_W // 2, DISP_H // 2 - 20,
            text="♪ 别踩白块 ♪",
            font=(font_family, 22, "bold"), fill="#E94560",
            tags="overlay"
        )
        self.canvas.create_text(
            DISP_W // 2, DISP_H // 2 + 20,
            text="点击「开始游戏」",
            font=(font_family, 13), fill="#AAAAAA",
            tags="overlay"
        )

        # 样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    # ── 游戏控制 ──────────────────────────────────────────

    def _start_game(self):
        if self.loop_id is not None:
            return
        self.game.reset()
        self._update_status()
        self.msg_var.set("点击黑块（音符），不要踩白块！")
        self.canvas.delete("overlay")
        self._tick()

    def _restart(self):
        if self.loop_id is not None:
            self.root.after_cancel(self.loop_id)
            self.loop_id = None
        self._start_game()

    def _tick(self):
        """主循环：每帧推进 + 重绘"""
        if self.game.is_game_over():
            self._game_over()
            return
        self.game.tick()
        self._draw()
        self._update_status()
        if self.game.is_game_over():
            self._game_over()
            return
        self.loop_id = self.root.after(16, self._tick)   # ~60 FPS

    def _game_over(self):
        self.loop_id = None
        self._draw()
        self._draw_game_over()
        score = self.game.get_score()
        self.msg_var.set(f"游戏结束！最终得分: {score}")
        messagebox.showinfo("游戏结束", f"游戏结束！\n最终得分: {score}")

    # ── 点击处理 ──────────────────────────────────────────

    def _on_click(self, event):
        if self.loop_id is None:
            return
        # 将显示坐标转换为内部画布坐标
        px = event.x * SCALE
        py = event.y * SCALE
        result = self.game.handle_click(px, py)
        if result == "wrong":
            self._draw()
            self._game_over()
            return
        if result == "correct":
            self._draw()
            self._update_status()
            if self.game.is_game_over():
                self._game_over()

    # ── 绘制 ──────────────────────────────────────────────

    def _draw(self):
        """重绘整个画面"""
        self.canvas.delete("all")
        rows = self.game.get_rows()
        for row in rows:
            y = row['y']
            col = row['col']
            clicked = row['clicked']
            # 逐列绘制白块底色
            for c in range(PianoTilesLogic.COLS):
                x0 = c * CELL_W * SCALE
                y0 = y * SCALE
                w = CELL_W * SCALE
                h = ROW_H * SCALE
                if y0 + h < 0 or y0 > DISP_H:
                    continue
                if c == col:
                    fill = BLACK_TILE_HIT if clicked else BLACK_TILE
                else:
                    fill = WHITE_TILE
                self.canvas.create_rectangle(
                    x0, y0, x0 + w, y0 + h,
                    fill=fill, outline=GRID_COLOR, width=1
                )
                # 黑块上画音符符号
                if c == col:
                    sym = NOTE_SYMBOLS[c]
                    text_color = "#FFFFFF" if not clicked else "#8888CC"
                    self.canvas.create_text(
                        x0 + w / 2, y0 + h / 2,
                        text=sym,
                        font=("Arial", 28, "bold"),
                        fill=text_color
                    )
            # 已点击的黑块叠加半透明绿框
            if clicked:
                x0 = col * CELL_W * SCALE
                y0 = y * SCALE
                w = CELL_W * SCALE
                h = ROW_H * SCALE
                self.canvas.create_rectangle(
                    x0 + 2, y0 + 2, x0 + w - 2, y0 + h - 2,
                    fill="", outline="#4CAF50", width=3
                )

    def _draw_game_over(self):
        """游戏结束覆盖层"""
        font_family = self.current_font[0]
        self.canvas.create_rectangle(
            0, DISP_H // 2 - 50, DISP_W, DISP_H // 2 + 50,
            fill="#000000", stipple="gray50", outline="",
            tags="overlay"
        )
        self.canvas.create_text(
            DISP_W // 2, DISP_H // 2 - 15,
            text="游戏结束",
            font=(font_family, 22, "bold"), fill="#FFFFFF",
            tags="overlay"
        )
        self.canvas.create_text(
            DISP_W // 2, DISP_H // 2 + 20,
            text=f"得分: {self.game.get_score()}",
            font=(font_family, 14), fill="#FFD700",
            tags="overlay"
        )

    # ── 状态更新 ──────────────────────────────────────────

    def _update_status(self):
        self.score_var.set(f"得分: {self.game.get_score()}")
        combo = self.game.get_combo()
        if combo >= 10:
            self.combo_var.set(f"连击: {combo} (×{combo // 10 + 1})")
        else:
            self.combo_var.set(f"连击: {combo}")
        self.speed_var.set(f"速度: {self.game.get_speed()}")


if __name__ == "__main__":
    root = tk.Tk()
    app = PianoTilesUI(root)
    if root.winfo_exists():
        root.mainloop()
