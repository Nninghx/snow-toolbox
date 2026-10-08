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


class SnakeLogic:
    """贪吃蛇游戏逻辑部分（纯状态与算法，不涉及界面）"""

    ROWS = 18          # 网格行数
    COLS = 24          # 网格列数
    DIRECTIONS = {
        "up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1),
    }
    OPPOSITES = {"up": "down", "down": "up", "left": "right", "right": "left"}

    def __init__(self):
        self.reset()

    def reset(self):
        """重置局面：蛇位于中间偏左，长度 3，向右移动"""
        center_r = self.ROWS // 2
        self.snake = [(center_r, 4), (center_r, 3), (center_r, 2)]  # 头在前
        self.direction = "right"
        self.direction_queue = []
        self.score = 0
        self.game_over = False
        self.food = None
        self.spawn_food()

    def set_direction(self, new_dir):
        """记录转向输入（缓冲队列，避免一帧内连按导致 180° 掉头）"""
        if new_dir not in self.DIRECTIONS:
            return
        last = self.direction_queue[-1] if self.direction_queue else self.direction
        if new_dir == last or self.OPPOSITES[new_dir] == last:
            return
        if len(self.direction_queue) < 2:
            self.direction_queue.append(new_dir)

    def spawn_food(self):
        """在蛇身以外的空格随机生成食物"""
        occupied = set(self.snake)
        free = [
            (r, c)
            for r in range(self.ROWS)
            for c in range(self.COLS)
            if (r, c) not in occupied
        ]
        self.food = random.choice(free) if free else None

    def step(self):
        """推进一步。

        返回 (状态, 新头坐标)：
        - 状态 "moved": 正常移动
        - 状态 "ate": 吃到食物，蛇身变长、得分 +10
        - 状态 "dead": 撞墙或撞到自己，游戏失败
        - 状态 "over": 游戏已结束，不再推进
        """
        if self.game_over:
            return "over", self.snake[0]
        if self.direction_queue:
            self.direction = self.direction_queue.pop(0)
        dr, dc = self.DIRECTIONS[self.direction]
        head_r, head_c = self.snake[0]
        new_head = (head_r + dr, head_c + dc)
        # 撞墙判定
        nr, nc = new_head
        if not (0 <= nr < self.ROWS and 0 <= nc < self.COLS):
            self.game_over = True
            return "dead", new_head
        # 撞自己判定（尾巴即将移开的格子不算，除非这一步吃到食物）
        body = self.snake if new_head == self.food else self.snake[:-1]
        if new_head in body:
            self.game_over = True
            return "dead", new_head
        self.snake.insert(0, new_head)
        if new_head == self.food:
            self.score += 10
            self.spawn_food()
            return "ate", new_head
        self.snake.pop()
        return "moved", new_head


# 网格绘制参数
CELL_SIZE = 20
GRID_WIDTH = SnakeLogic.COLS * CELL_SIZE    # 480
GRID_HEIGHT = SnakeLogic.ROWS * CELL_SIZE   # 360

# 速度档位：每步间隔（毫秒）
SPEED_LEVELS = {"慢速": 200, "中速": 130, "快速": 80}


class SnakeUI(PDFToolBase):
    """贪吃蛇游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = SnakeLogic()
        self.paused = False
        self.loop_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("贪吃蛇游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：得分、速度选择、暂停、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(control_frame, text="得分:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.score_var = tk.StringVar(value="0")
        ttk.Label(control_frame, textvariable=self.score_var, width=5,
                  font=(font_family, 11, "bold"), foreground="#0060C0").pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(control_frame, text="速度:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.speed_var = tk.StringVar(value="中速")
        speed_box = ttk.Combobox(
            control_frame, textvariable=self.speed_var, width=5,
            values=list(SPEED_LEVELS.keys()),
            state="readonly", font=(font_family, 10)
        )
        speed_box.pack(side=tk.LEFT, padx=(4, 12))
        speed_box.bind("<<ComboboxSelected>>", lambda e: self.restart_loop())

        ttk.Button(control_frame, text="暂停/继续", command=self.toggle_pause,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        ttk.Label(main_frame, text="方向键/WASD 控制移动，空格键暂停/继续",
                  font=(font_family, 9), foreground="#606060").pack(anchor=tk.W, pady=(0, 6))

        # 游戏画布
        self.canvas = tk.Canvas(
            main_frame, width=GRID_WIDTH, height=GRID_HEIGHT,
            bg="#F5F5F0", highlightthickness=1, highlightbackground="#909090"
        )
        self.canvas.pack()

        # 键盘绑定
        key_map = {
            "<Up>": "up", "<Down>": "down", "<Left>": "left", "<Right>": "right",
            "<w>": "up", "<s>": "down", "<a>": "left", "<d>": "right",
            "<W>": "up", "<S>": "down", "<A>": "left", "<D>": "right",
        }
        for key, direction in key_map.items():
            self.root.bind(key, lambda e, d=direction: self.on_key_direction(d))
        self.root.bind("<space>", lambda e: self.toggle_pause())

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    # ---- 游戏流程 ----

    def new_game(self):
        """重新开始一局"""
        self.game.reset()
        self.paused = False
        self.score_var.set("0")
        self.draw()
        self.restart_loop()

    def restart_loop(self):
        """按当前速度档位重启游戏主循环"""
        if self.loop_id is not None:
            self.root.after_cancel(self.loop_id)
        self.tick()

    def tick(self):
        """主循环：推进一步 -> 重绘 -> 安排下一帧"""
        if self.game.game_over:
            return
        if not self.paused:
            status, _ = self.game.step()
            self.draw()
            if status == "dead":
                self.on_dead()
                return
        interval = SPEED_LEVELS[self.speed_var.get()]
        self.loop_id = self.root.after(interval, self.tick)

    def on_dead(self):
        """游戏失败处理"""
        self.loop_id = None
        self.draw_game_over()
        messagebox.showerror("游戏结束", f"撞到障碍了！最终得分 {self.game.score}")

    def toggle_pause(self):
        """暂停/继续"""
        if self.game.game_over:
            return
        self.paused = not self.paused
        if self.paused:
            self.canvas.create_text(
                GRID_WIDTH // 2, GRID_HEIGHT // 2, text="已暂停",
                font=(self.current_font[0], 20, "bold"), fill="#606060", tags="overlay"
            )
        else:
            self.canvas.delete("overlay")

    def on_key_direction(self, direction):
        """方向键输入"""
        if self.game.game_over:
            return
        self.game.set_direction(direction)

    # ---- 绘制 ----

    def draw(self):
        """重绘整个画面：食物 + 蛇"""
        self.canvas.delete("all")
        # 食物（红色圆形）
        if self.game.food:
            fr, fc = self.game.food
            x0, y0 = fc * CELL_SIZE, fr * CELL_SIZE
            self.canvas.create_oval(
                x0 + 3, y0 + 3, x0 + CELL_SIZE - 3, y0 + CELL_SIZE - 3,
                fill="#E03030", outline="#A01010"
            )
        # 蛇身（绿色方块，蛇头深绿）
        for i, (r, c) in enumerate(self.game.snake):
            x0, y0 = c * CELL_SIZE, r * CELL_SIZE
            color = "#2E7D32" if i == 0 else "#66BB6A"
            self.canvas.create_rectangle(
                x0 + 1, y0 + 1, x0 + CELL_SIZE - 1, y0 + CELL_SIZE - 1,
                fill=color, outline=""
            )

    def draw_game_over(self):
        """失败后在画布上叠加提示"""
        self.canvas.create_rectangle(
            0, GRID_HEIGHT // 2 - 30, GRID_WIDTH, GRID_HEIGHT // 2 + 30,
            fill="#000000", stipple="gray50", outline="", tags="overlay"
        )
        self.canvas.create_text(
            GRID_WIDTH // 2, GRID_HEIGHT // 2, text="游戏结束",
            font=(self.current_font[0], 20, "bold"), fill="#FFFFFF", tags="overlay"
        )


if __name__ == "__main__":
    root = tk.Tk()
    app = SnakeUI(root)
    if root.winfo_exists():
        root.mainloop()
