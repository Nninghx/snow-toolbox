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


class OthelloLogic:
    """黑白棋游戏逻辑部分（纯状态与算法，不涉及界面）"""

    SIZE = 8
    EMPTY, BLACK, WHITE = 0, 1, 2
    DIRECTIONS = [(-1, -1), (-1, 0), (-1, 1), (0, -1),
                  (0, 1), (1, -1), (1, 0), (1, 1)]

    def __init__(self):
        self.reset()

    def reset(self):
        """重置棋盘：中心四子标准开局，黑先手"""
        self.board = [[self.EMPTY] * self.SIZE for _ in range(self.SIZE)]
        mid = self.SIZE // 2
        self.board[mid - 1][mid - 1] = self.WHITE
        self.board[mid - 1][mid] = self.BLACK
        self.board[mid][mid - 1] = self.BLACK
        self.board[mid][mid] = self.WHITE
        self.current = self.BLACK
        self.game_over = False
        self.last_move = None
        self.passed_last_turn = False

    def opponent(self, player):
        return self.WHITE if player == self.BLACK else self.BLACK

    def flips_for(self, r, c, player):
        """返回在 (r, c) 落子会翻转的坐标列表；落点非法时返回空列表"""
        if not (0 <= r < self.SIZE and 0 <= c < self.SIZE):
            return []
        if self.board[r][c] != self.EMPTY:
            return []
        flips = []
        for dr, dc in self.DIRECTIONS:
            line = []
            nr, nc = r + dr, c + dc
            while (0 <= nr < self.SIZE and 0 <= nc < self.SIZE
                   and self.board[nr][nc] == self.opponent(player)):
                line.append((nr, nc))
                nr, nc = nr + dr, nc + dc
            if line and 0 <= nr < self.SIZE and 0 <= nc < self.SIZE \
                    and self.board[nr][nc] == player:
                flips.extend(line)
        return flips

    def legal_moves(self, player=None):
        """返回 {落点坐标: 翻子列表}，无合法落点时为空字典"""
        if player is None:
            player = self.current
        moves = {}
        for r in range(self.SIZE):
            for c in range(self.SIZE):
                flips = self.flips_for(r, c, player)
                if flips:
                    moves[(r, c)] = flips
        return moves

    def make_move(self, r, c):
        """落子并切换回合。

        返回 (状态, 翻子列表)：
        - 状态 "ok": 正常落子
        - 状态 "invalid": 非法落点或游戏已结束
        - 状态 "passed": 正常落子后对手无子可下，回合自动跳回
        - 状态 "over": 正常落子后双方均无子可下，游戏结束
        """
        if self.game_over:
            return "invalid", []
        flips = self.flips_for(r, c, self.current)
        if not flips:
            return "invalid", []
        self.board[r][c] = self.current
        for fr, fc in flips:
            self.board[fr][fc] = self.current
        self.last_move = (r, c)
        self.passed_last_turn = False
        self.current = self.opponent(self.current)
        # 处理跳过回合与终局
        if not self.legal_moves():
            self.current = self.opponent(self.current)
            if not self.legal_moves():
                self.game_over = True
                return "over", flips
            self.passed_last_turn = True
            return "passed", flips
        return "ok", flips

    def ai_move(self):
        """简单 AI：贪心选翻子最多的落点，同分时随机。返回落点或 None"""
        moves = self.legal_moves()
        if not moves:
            return None
        best = max(len(f) for f in moves.values())
        candidates = [pos for pos, f in moves.items() if len(f) == best]
        return random.choice(candidates)

    def count(self):
        """统计双方子数，返回 (黑子数, 白子数)"""
        black = sum(row.count(self.BLACK) for row in self.board)
        white = sum(row.count(self.WHITE) for row in self.board)
        return black, white


# 棋盘绘制参数
CELL = 60
BOARD_PX = OthelloLogic.SIZE * CELL  # 480


class OthelloUI(PDFToolBase):
    """黑白棋游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = OthelloLogic()
        self.vs_ai = True
        self.player_color = OthelloLogic.BLACK
        self.ai_pending_id = None
        self.setup_ui()
        self.new_game()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("黑白棋游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部控制区：模式、执色、重新开始
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(control_frame, text="模式:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.mode_var = tk.StringVar(value="ai")
        ttk.Radiobutton(control_frame, text="人机对战", variable=self.mode_var, value="ai",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT)
        ttk.Radiobutton(control_frame, text="双人对战", variable=self.mode_var, value="pvp",
                        command=self.new_game, style='Custom.TRadiobutton').pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(control_frame, text="玩家执:", font=(font_family, 10)).pack(side=tk.LEFT)
        self.color_var = tk.StringVar(value="black")
        self.color_box = ttk.Combobox(
            control_frame, textvariable=self.color_var, width=4,
            values=["black", "white"], state="readonly", font=(font_family, 10)
        )
        self.color_box.pack(side=tk.LEFT, padx=(4, 12))
        self.color_box.bind("<<ComboboxSelected>>", lambda e: self.new_game())

        ttk.Button(control_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)

        # 状态栏：回合、双方子数、提示
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="")
        ttk.Label(status_frame, textvariable=self.status_var,
                  font=(font_family, 10), foreground="#404040").pack(side=tk.LEFT)

        # 棋盘画布
        self.canvas = tk.Canvas(
            main_frame, width=BOARD_PX, height=BOARD_PX,
            bg="#1B7A3D", highlightthickness=1, highlightbackground="#606060"
        )
        self.canvas.pack()
        self.canvas.bind("<Button-1>", self.on_click)

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))
        style.configure('Custom.TRadiobutton', font=(font_family, 10))

    # ---- 游戏流程 ----

    def new_game(self):
        """按当前模式/执色重新开始一局"""
        self.cancel_ai_pending()
        self.game.reset()
        self.vs_ai = self.mode_var.get() == "ai"
        self.player_color = OthelloLogic.BLACK if self.color_var.get() == "black" else OthelloLogic.WHITE
        # 双人模式下执色选择无效，置灰
        self.color_box.config(state="readonly" if self.vs_ai else "disabled")
        self.draw()
        self.update_status()
        self.maybe_ai_turn()

    def on_click(self, event):
        """处理棋盘点击落子"""
        if self.game.game_over:
            return
        if self.vs_ai and self.game.current != self.player_color:
            return  # AI 回合不接受点击
        r, c = event.y // CELL, event.x // CELL
        status, _ = self.game.make_move(r, c)
        if status == "invalid":
            return
        self.draw()
        self.update_status(status)
        if status != "over":
            self.maybe_ai_turn()
        else:
            self.show_result()

    def maybe_ai_turn(self):
        """人机模式下轮到 AI 时延时自动落子"""
        if not self.vs_ai or self.game.game_over:
            return
        if self.game.current == self.player_color:
            return
        self.update_status()
        self.ai_pending_id = self.root.after(600, self.do_ai_move)

    def do_ai_move(self):
        """执行 AI 落子"""
        self.ai_pending_id = None
        if self.game.game_over or not self.vs_ai \
                or self.game.current == self.player_color:
            return  # 局面已变化（重开/切换模式），放弃本次落子
        pos = self.game.ai_move()
        if pos is None:
            return
        status, _ = self.game.make_move(*pos)
        self.draw()
        self.update_status(status)
        if status == "over":
            self.show_result()

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时落子"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    def color_name(self, player):
        return "黑棋" if player == OthelloLogic.BLACK else "白棋"

    def update_status(self, status=None):
        """刷新状态栏：回合、子数、跳过提示"""
        black, white = self.game.count()
        if self.game.game_over:
            turn_text = "已结束"
        elif self.vs_ai:
            turn_text = "你的回合" if self.game.current == self.player_color else "AI 思考中…"
        else:
            turn_text = f"{self.color_name(self.game.current)}回合"
        hint = ""
        if status == "passed":
            hint = "（对方无子可下，已跳过回合）"
        elif self.game.passed_last_turn and not self.game.game_over:
            hint = "（对方无子可下，已跳过回合）"
        self.status_var.set(f"{turn_text}{hint}    ⚫ {black} : {white} ⚪")

    def show_result(self):
        """终局弹窗显示胜负与比分"""
        black, white = self.game.count()
        if black > white:
            result = "黑棋胜！"
        elif white > black:
            result = "白棋胜！"
        else:
            result = "平局！"
        if self.vs_ai:
            won = (black > white and self.player_color == OthelloLogic.BLACK) or \
                  (white > black and self.player_color == OthelloLogic.WHITE)
            draw = black == white
            result += " 你赢了！" if won else (" 平局！" if draw else " AI 获胜！")
        messagebox.showinfo("游戏结束", f"{result}\n最终比分 ⚫ {black} : {white} ⚪")

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘：网格、棋子、合法落点提示、最后一手标记"""
        self.canvas.delete("all")
        # 网格线
        for i in range(1, OthelloLogic.SIZE):
            self.canvas.create_line(i * CELL, 0, i * CELL, BOARD_PX, fill="#0E5A2A")
            self.canvas.create_line(0, i * CELL, BOARD_PX, i * CELL, fill="#0E5A2A")
        # 合法落点灰色小点提示（仅当前可操作方）
        if not self.game.game_over:
            show_hints = not self.vs_ai or self.game.current == self.player_color
            if show_hints:
                for (r, c) in self.game.legal_moves():
                    self.canvas.create_oval(
                        c * CELL + CELL // 2 - 6, r * CELL + CELL // 2 - 6,
                        c * CELL + CELL // 2 + 6, r * CELL + CELL // 2 + 6,
                        fill="#A0A0A0", outline=""
                    )
        # 棋子
        for r in range(OthelloLogic.SIZE):
            for c in range(OthelloLogic.SIZE):
                piece = self.game.board[r][c]
                if piece == OthelloLogic.EMPTY:
                    continue
                x0, y0 = c * CELL + 5, r * CELL + 5
                fill = "#1A1A1A" if piece == OthelloLogic.BLACK else "#F8F8F8"
                outline = "#000000" if piece == OthelloLogic.BLACK else "#B0B0B0"
                self.canvas.create_oval(x0, y0, x0 + CELL - 10, y0 + CELL - 10,
                                        fill=fill, outline=outline, width=2)
        # 最后一手红框标记
        if self.game.last_move:
            r, c = self.game.last_move
            self.canvas.create_rectangle(
                c * CELL + 2, r * CELL + 2,
                c * CELL + CELL - 2, r * CELL + CELL - 2,
                outline="#FF4040", width=2
            )


if __name__ == "__main__":
    root = tk.Tk()
    app = OthelloUI(root)
    if root.winfo_exists():
        root.mainloop()
