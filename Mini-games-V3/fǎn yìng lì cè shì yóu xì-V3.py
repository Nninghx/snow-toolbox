# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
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


# ── 状态枚举 ──
STATE_WAITING = "waiting"       # 等待变绿
STATE_READY = "ready"           # 绿色，可以点击
STATE_TOO_EARLY = "too_early"  # 太早点击
STATE_RESULT = "result"        # 显示结果
STATE_DONE = "done"            # 全部轮次结束

TOTAL_ROUNDS = 5


class ReactionGame:
    """反应力测试逻辑"""

    def __init__(self):
        self.reset()

    def reset(self):
        self.round = 0
        self.results = []       # 每轮反应时间(ms)
        self.state = STATE_WAITING
        self.start_time = None
        self.penalty_count = 0
        self.wait_delay = 0     # 随机等待毫秒数

    def start_round(self):
        """开始新一轮"""
        self.round += 1
        self.state = STATE_WAITING
        self.start_time = None
        self.wait_delay = random.randint(1500, 5000)

    def go_green(self):
        """变绿"""
        self.state = STATE_READY
        self.start_time = time.time()

    def click(self):
        """处理点击"""
        if self.state == STATE_WAITING:
            self.state = STATE_TOO_EARLY
            self.penalty_count += 1
            return "too_early"
        elif self.state == STATE_READY:
            reaction_ms = (time.time() - self.start_time) * 1000
            self.results.append(reaction_ms)
            self.state = STATE_RESULT
            return reaction_ms
        return None

    def get_average(self):
        if not self.results:
            return 0
        return sum(self.results) / len(self.results)

    def get_best(self):
        return min(self.results) if self.results else 0

    def get_rating(self, avg_ms):
        if avg_ms < 200:
            return "⚡ 超人级"
        elif avg_ms < 250:
            return "🏆 优秀"
        elif avg_ms < 350:
            return "👍 良好"
        elif avg_ms < 500:
            return "😐 一般"
        else:
            return "🐌 较慢"


class ReactionUI(PDFToolBase):
    """反应力测试界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ReactionGame()
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("反应力测试")
        self.root.geometry("700x550")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 主画布（用于大面积颜色显示）
        self.canvas = tk.Canvas(self.root, width=700, height=400, highlightthickness=0)
        self.canvas.pack(pady=4)
        self.canvas.bind("<Button-1>", self._on_click)

        # 信息栏
        self.info_frame = ttk.Frame(self.root)
        self.info_frame.pack(fill=tk.X, padx=10, pady=4)
        self.round_var = tk.StringVar(value="第 0/5 轮")
        self.result_var = tk.StringVar(value="")
        ttk.Label(self.info_frame, textvariable=self.round_var,
                  font=(font_family, 12, "bold"), foreground="#1565C0").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.result_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.RIGHT)

        # 历史记录
        self.history_frame = ttk.Frame(self.root)
        self.history_frame.pack(fill=tk.X, padx=10, pady=4)
        self.history_var = tk.StringVar(value="")
        ttk.Label(self.history_frame, textvariable=self.history_var,
                  font=(font_family, 10), foreground="#5D4037").pack()

        self.menu_frame = tk.Frame(self.root, bg="#000000CC")
        self._wait_id = None

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="⚡ 反应力测试", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFD600").pack(pady=(140, 10))
        tk.Label(self.menu_frame, text="等待屏幕变绿，然后点击！\n共5轮测试，计算平均反应时间\n太早点击会受到惩罚",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始测试", font=(font_family, 14, "bold"),
                  bg="#FFD600", fg="#1A1A2E", width=12,
                  command=self._start_game).pack(pady=6)

    def _start_game(self):
        self.menu_frame.place_forget()
        self.game.reset()
        self.history_var.set("")
        self._next_round()

    def _next_round(self):
        if self.game.round >= TOTAL_ROUNDS:
            self._show_results()
            return
        self.game.start_round()
        self.round_var.set(f"第 {self.game.round}/{TOTAL_ROUNDS} 轮")
        self.result_var.set("")
        self._draw_waiting()
        # 随机延迟后变绿
        self._wait_id = self.root.after(self.game.wait_delay, self._go_green)

    def _go_green(self):
        self.game.go_green()
        self._draw_ready()

    def _on_click(self, event):
        result = self.game.click()
        if result == "too_early":
            self._draw_too_early()
            if self._wait_id:
                self.root.after_cancel(self._wait_id)
            self.result_var.set("❌ 太早了！本轮作废")
            self.root.after(1500, self._next_round)
        elif isinstance(result, float):
            ms = result
            self._draw_result(ms)
            self.result_var.set(f"反应时间: {ms:.0f} ms")
            self._update_history()
            self.root.after(1500, self._next_round)

    def _update_history(self):
        parts = []
        for i, ms in enumerate(self.game.results):
            parts.append(f"第{i+1}轮: {ms:.0f}ms")
        avg = self.game.get_average()
        if self.game.results:
            parts.append(f" | 平均: {avg:.0f}ms")
        self.history_var.set("  ".join(parts))

    def _draw_waiting(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 700, 400, fill="#E53935")
        font_family = self.current_font[0]
        c.create_text(350, 160, text="等待...", fill="white",
                      font=(font_family, 36, "bold"))
        c.create_text(350, 220, text="屏幕变绿时立刻点击！", fill="#FFCDD2",
                      font=(font_family, 16))
        c.create_text(350, 280, text="不要提前点击哦", fill="#FFCDD2",
                      font=(font_family, 14))

    def _draw_ready(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 700, 400, fill="#43A047")
        font_family = self.current_font[0]
        c.create_text(350, 180, text="点击！", fill="white",
                      font=(font_family, 48, "bold"))
        c.create_text(350, 260, text="快！", fill="#C8E6C9",
                      font=(font_family, 24, "bold"))

    def _draw_too_early(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 700, 400, fill="#FF6F00")
        font_family = self.current_font[0]
        c.create_text(350, 180, text="太早了！", fill="white",
                      font=(font_family, 36, "bold"))
        c.create_text(350, 240, text="请等待屏幕变绿", fill="#FFE0B2",
                      font=(font_family, 16))

    def _draw_result(self, ms):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 700, 400, fill="#1565C0")
        font_family = self.current_font[0]
        c.create_text(350, 150, text=f"{ms:.0f} ms", fill="white",
                      font=(font_family, 48, "bold"))
        rating = self.game.get_rating(ms)
        c.create_text(350, 230, text=rating, fill="#BBDEFB",
                      font=(font_family, 20))

    def _show_results(self):
        self.game.state = STATE_DONE
        avg = self.game.get_average()
        best = self.game.get_best()
        rating = self.game.get_rating(avg)
        self._update_history()

        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, 700, 400, fill="#1A1A2E")
        font_family = self.current_font[0]
        c.create_text(350, 80, text="测试完成！", fill="#FFD600",
                      font=(font_family, 28, "bold"))
        c.create_text(350, 140, text=f"平均反应时间: {avg:.0f} ms", fill="white",
                      font=(font_family, 20))
        c.create_text(350, 185, text=f"最快反应: {best:.0f} ms", fill="#43A047",
                      font=(font_family, 16))
        c.create_text(350, 225, text=f"评级: {rating}", fill="#FFD600",
                      font=(font_family, 18, "bold"))
        c.create_text(350, 270, text=f"提前点击次数: {self.game.penalty_count}", fill="#FF7043",
                      font=(font_family, 14))

        self.round_var.set("测试完成")
        self.result_var.set(f"平均: {avg:.0f}ms")

        # 重新显示菜单（覆盖层）
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        tk.Label(self.menu_frame, text="⚡ 测试完成", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#FFD600").pack(pady=(100, 10))
        tk.Label(self.menu_frame,
                 text=f"平均: {avg:.0f} ms\n最快: {best:.0f} ms\n评级: {rating}\n提前点击: {self.game.penalty_count} 次",
                 font=(font_family, 14), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="再测一次", font=(font_family, 14, "bold"),
                  bg="#FFD600", fg="#1A1A2E", width=12,
                  command=self._start_game).pack(pady=6)


if __name__ == "__main__":
    root = tk.Tk()
    app = ReactionUI(root)
    if root.winfo_exists():
        root.mainloop()
