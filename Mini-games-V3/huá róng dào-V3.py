# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import copy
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


# ════════════════════════════════════════════════════════════
# 经典布局
# ════════════════════════════════════════════════════════════
# 每个布局: [(col, row, w, h, name), ...]
# 棋盘 4 列 × 5 行，出口在底部中间（col 1-2, row 4-5）

LAYOUTS = {
    "横刀立马": [
        (0, 0, 2, 2, "曹操"), (2, 0, 2, 1, "关羽"),
        (0, 2, 1, 2, "张飞"), (3, 2, 1, 2, "马超"),
        (1, 2, 1, 2, "赵云"), (2, 2, 1, 2, "黄忠"),
        (0, 4, 1, 1, "兵"), (1, 4, 1, 1, "兵"),
        (2, 4, 1, 1, "兵"), (3, 4, 1, 1, "兵"),
    ],
    "兵分三路": [
        (1, 0, 2, 2, "曹操"), (0, 0, 1, 2, "张飞"),
        (3, 0, 1, 2, "马超"), (0, 2, 1, 2, "赵云"),
        (3, 2, 1, 2, "黄忠"), (1, 2, 2, 1, "关羽"),
        (0, 4, 1, 1, "兵"), (1, 4, 1, 1, "兵"),
        (2, 4, 1, 1, "兵"), (3, 4, 1, 1, "兵"),
    ],
    "四面楚歌": [
        (1, 0, 2, 2, "曹操"), (0, 0, 1, 2, "张飞"),
        (3, 0, 1, 2, "马超"), (0, 2, 1, 2, "赵云"),
        (3, 2, 1, 2, "黄忠"), (1, 2, 2, 1, "关羽"),
        (1, 3, 1, 1, "兵"), (2, 3, 1, 1, "兵"),
        (0, 4, 1, 1, "兵"), (3, 4, 1, 1, "兵"),
    ],
    "近在咫尺": [
        (1, 0, 2, 2, "曹操"), (0, 0, 1, 1, "兵"),
        (3, 0, 1, 1, "兵"), (0, 1, 1, 2, "张飞"),
        (3, 1, 1, 2, "马超"), (1, 2, 2, 1, "关羽"),
        (0, 3, 1, 2, "赵云"), (3, 3, 1, 2, "黄忠"),
        (1, 3, 1, 1, "兵"), (2, 3, 1, 1, "兵"),
    ],
    "水泄不通": [
        (0, 0, 2, 2, "曹操"), (2, 0, 1, 2, "张飞"),
        (3, 0, 1, 2, "马超"), (0, 2, 1, 2, "赵云"),
        (3, 2, 1, 2, "黄忠"), (1, 2, 2, 1, "关羽"),
        (1, 3, 1, 1, "兵"), (2, 3, 1, 1, "兵"),
        (0, 4, 1, 1, "兵"), (3, 4, 1, 1, "兵"),
    ],
}

# ── 棋子配色 ──
PIECE_COLORS = {
    "曹操": ("#D81B60", "#FFFFFF"),
    "关羽": ("#2E7D32", "#FFFFFF"),
    "张飞": ("#1565C0", "#FFFFFF"),
    "赵云": ("#6A1B9A", "#FFFFFF"),
    "马超": ("#E65100", "#FFFFFF"),
    "黄忠": ("#F9A825", "#212121"),
    "兵":   ("#78909C", "#FFFFFF"),
}

# ── 绘制参数 ──
COLS, ROWS = 4, 5
CELL_SIZE = 100
PAD = 4
BOARD_W = COLS * CELL_SIZE
BOARD_H = ROWS * CELL_SIZE

# ── 颜色 ──
BG_COLOR = "#3E2723"
GRID_COLOR = "#5D4037"
EXIT_COLOR = "#66BB6A"
SELECT_COLOR = "#FFD600"
HINT_COLOR = "#80CBC4"


class HuarongDaoLogic:
    """华容道游戏逻辑部分（纯状态与算法，不涉及界面）

    4×5 棋盘，棋子有 2×2（曹操）、1×2（关羽横）、2×1（竖将）、1×1（兵）。
    目标：将曹操移到出口（底部中间 col=1, row=3）。
    """

    def __init__(self):
        self.pieces = []
        self.moves = 0
        self.history = []
        self.selected = None
        self.won = False
        self.layout_name = "横刀立马"

    def reset(self, layout_name=None):
        if layout_name:
            self.layout_name = layout_name
        layout = LAYOUTS[self.layout_name]
        self.pieces = [list(p) for p in layout]
        self.moves = 0
        self.history = []
        self.selected = None
        self.won = False

    def get_piece(self, idx):
        return self.pieces[idx]

    def _occupied(self, exclude_idx):
        """返回占用网格 {(col, row): piece_idx}"""
        grid = {}
        for i, p in enumerate(self.pieces):
            if i == exclude_idx:
                continue
            for dr in range(p[3]):
                for dc in range(p[4]):
                    grid[(p[0] + dc, p[1] + dr)] = i
        return grid

    def can_move(self, idx, dc, dr):
        """检查棋子 idx 能否向 (dc, dr) 方向移动一格"""
        p = self.pieces[idx]
        nc, nr = p[0] + dc, p[1] + dr
        if nc < 0 or nr < 0 or nc + p[2] > COLS or nr + p[3] > ROWS:
            return False
        occ = self._occupied(idx)
        for row in range(nr, nr + p[3]):
            for col in range(nc, nc + p[2]):
                if (col, row) in occ:
                    return False
        return True

    def do_move(self, idx, dc, dr):
        """移动棋子，返回 True 表示成功"""
        if not self.can_move(idx, dc, dr):
            return False
        self.history.append(copy.deepcopy(self.pieces))
        self.pieces[idx][0] += dc
        self.pieces[idx][1] += dr
        self.moves += 1
        if self.check_win():
            self.won = True
        return True

    def undo(self):
        if not self.history:
            return False
        self.pieces = self.history.pop()
        self.moves = max(0, self.moves - 1)
        self.won = False
        return True

    def check_win(self):
        """曹操到达出口：col=1, row=3"""
        for p in self.pieces:
            if p[4] == "曹操":
                return p[0] == 1 and p[1] == 3
        return False

    def get_movable(self):
        """返回所有可移动的棋子索引"""
        result = []
        for i in range(len(self.pieces)):
            for dc, dr in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                if self.can_move(i, dc, dr):
                    result.append(i)
                    break
        return result

    def get_exit_col_row(self):
        return 1, 3


# ════════════════════════════════════════════════════════════
# 界面
# ════════════════════════════════════════════════════════════

class HuarongDaoUI(PDFToolBase):
    """华容道游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = HuarongDaoLogic()
        self._drag_data = {}
        self._setup_ui()
        self.game.reset()
        self._draw()

    def _setup_ui(self):
        self.root.title("华容道")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        main = ttk.Frame(self.root, padding="8")
        main.pack(fill=tk.BOTH, expand=True)

        # ── 标题 ──
        ttk.Label(main, text="华 容 道",
                  font=(font_family, 18, "bold"),
                  foreground="#5D4037").pack(pady=(0, 4))

        # ── 信息栏 ──
        info = ttk.Frame(main)
        info.pack(fill=tk.X, pady=(0, 4))
        self.moves_var = tk.StringVar(value="步数: 0")
        self.sel_var = tk.StringVar(value="未选中")
        self.layout_var = tk.StringVar(value="横刀立马")
        ttk.Label(info, textvariable=self.moves_var,
                  font=(font_family, 12, "bold"), foreground="#5D4037").pack(side=tk.LEFT)
        ttk.Label(info, textvariable=self.sel_var,
                  font=(font_family, 10), foreground="#795548").pack(side=tk.LEFT, padx=(20, 0))
        ttk.Label(info, textvariable=self.layout_var,
                  font=(font_family, 10), foreground="#9E9E9E").pack(side=tk.RIGHT)

        # ── 布局选择 + 按钮 ──
        ctrl = ttk.Frame(main)
        ctrl.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(ctrl, text="关卡:", font=(font_family, 10),
                  foreground="#757575").pack(side=tk.LEFT)
        self.layout_combo = ttk.Combobox(ctrl, values=list(LAYOUTS.keys()),
                                         state="readonly", width=10)
        self.layout_combo.set("横刀立马")
        self.layout_combo.pack(side=tk.LEFT, padx=(4, 0))
        self.layout_combo.bind("<<ComboboxSelected>>", self._on_layout_change)
        ttk.Button(ctrl, text="新局", command=self._new_game,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(10, 0))
        ttk.Button(ctrl, text="撤销", command=self._undo,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(6, 0))
        ttk.Button(ctrl, text="提示", command=self._hint,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(6, 0))

        # ── 提示文字 ──
        self.msg_var = tk.StringVar(value="点击选中棋子，再用方向键或点击目标位置移动")
        ttk.Label(main, textvariable=self.msg_var,
                  font=(font_family, 9), foreground="#757575").pack(pady=(0, 2))

        # ── 画布 ──
        self.canvas = tk.Canvas(main, width=BOARD_W, height=BOARD_H,
                                bg=BG_COLOR, highlightthickness=2,
                                highlightbackground="#4E342E")
        self.canvas.pack(pady=(0, 4))

        # ── 事件绑定 ──
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.root.bind("<KeyPress>", self._on_key)

        self._hint_list = []

    # ── 游戏控制 ──

    def _on_layout_change(self, event=None):
        name = self.layout_combo.get()
        self.layout_var.set(name)
        self.game.reset(name)
        self.game.selected = None
        self._hint_list = []
        self._update_info()
        self._draw()

    def _new_game(self):
        name = self.layout_combo.get()
        self.game.reset(name)
        self.game.selected = None
        self._hint_list = []
        self.msg_var.set("点击选中棋子，再用方向键或点击目标位置移动")
        self._update_info()
        self._draw()

    def _undo(self):
        if self.game.undo():
            self.game.selected = None
            self._hint_list = []
            self._update_info()
            self._draw()

    def _hint(self):
        movable = self.game.get_movable()
        if movable:
            self._hint_list = movable
            names = [self.game.get_piece(i)[4] for i in movable]
            self.msg_var.set(f"可移动: {', '.join(names)}")
            self._draw()
            self.root.after(2000, self._clear_hint)
        else:
            self.msg_var.set("没有可移动的棋子")

    def _clear_hint(self):
        self._hint_list = []
        self._draw()

    # ── 交互 ──

    def _pixel_to_cell(self, x, y):
        col = x // CELL_SIZE
        row = y // CELL_SIZE
        return int(col), int(row)

    def _find_piece_at(self, col, row):
        for i, p in enumerate(self.game.pieces):
            if p[0] <= col < p[0] + p[2] and p[1] <= row < p[1] + p[3]:
                return i
        return -1

    def _try_move_toward(self, from_col, from_row, to_col, to_row):
        """尝试将选中棋子从 from 位置向 to 位置方向移动"""
        idx = self.game.selected
        if idx is None:
            return
        dc = 0
        dr = 0
        if to_col > from_col:
            dc = 1
        elif to_col < from_col:
            dc = -1
        elif to_row > from_row:
            dr = 1
        elif to_row < from_row:
            dr = -1
        if dc or dr:
            if self.game.do_move(idx, dc, dr):
                self._hint_list = []
                if self.game.won:
                    self._win()
            self._update_info()
            self._draw()

    def _on_click(self, event):
        col, row = self._pixel_to_cell(event.x, event.y)
        if col < 0 or col >= COLS or row < 0 or row >= ROWS:
            return

        clicked_idx = self._find_piece_at(col, row)

        if self.game.selected is not None:
            if clicked_idx == self.game.selected:
                # 点击已选中的棋子 → 取消选中
                self.game.selected = None
                self.sel_var.set("未选中")
                self._draw()
                return
            if clicked_idx >= 0:
                # 点击另一个棋子 → 切换选中
                self.game.selected = clicked_idx
                name = self.game.get_piece(clicked_idx)[4]
                self.sel_var.set(f"选中: {name}")
                self._draw()
                return
            # 点击空格 → 尝试向该方向移动
            p = self.game.get_piece(self.game.selected)
            self._try_move_toward(p[0], p[1], col, row)
            return

        if clicked_idx >= 0:
            self.game.selected = clicked_idx
            name = self.game.get_piece(clicked_idx)[4]
            self.sel_var.set(f"选中: {name}")
            self._drag_data = {"start_col": col, "start_row": row, "idx": clicked_idx}
            self._draw()

    def _on_drag(self, event):
        if not self._drag_data or self.game.selected is None:
            return
        col, row = self._pixel_to_cell(event.x, event.y)
        start_col = self._drag_data.get("last_col", self._drag_data["start_col"])
        start_row = self._drag_data.get("last_row", self._drag_data["start_row"])
        if col == start_col and row == start_row:
            return
        p = self.game.get_piece(self.game.selected)
        self._try_move_toward(p[0], p[1], col, row)
        self._drag_data["last_col"] = col
        self._drag_data["last_row"] = row

    def _on_release(self, event):
        self._drag_data = {}

    def _on_key(self, event):
        if self.game.selected is None:
            return
        key = event.keysym
        direction_map = {
            "Up": (0, -1), "Down": (0, 1), "Left": (-1, 0), "Right": (1, 0),
            "w": (0, -1), "s": (0, 1), "a": (-1, 0), "d": (1, 0),
        }
        if key in direction_map:
            dc, dr = direction_map[key]
            if self.game.do_move(self.game.selected, dc, dr):
                self._hint_list = []
                if self.game.won:
                    self._win()
            self._update_info()
            self._draw()

    def _win(self):
        self.msg_var.set(f"恭喜通关！共用了 {self.game.moves} 步")
        messagebox.showinfo("通关",
                            f"恭喜完成「{self.game.layout_name}」！\n"
                            f"总步数: {self.game.moves}")

    # ── 信息更新 ──

    def _update_info(self):
        self.moves_var.set(f"步数: {self.game.moves}")
        if self.game.selected is not None:
            name = self.game.get_piece(self.game.selected)[4]
            self.sel_var.set(f"选中: {name}")
        else:
            self.sel_var.set("未选中")

    # ── 绘制 ──

    def _draw(self):
        c = self.canvas
        c.delete("all")

        # 棋盘背景
        c.create_rectangle(0, 0, BOARD_W, BOARD_H, fill=BG_COLOR, outline="")

        # 网格线
        for col in range(COLS + 1):
            x = col * CELL_SIZE
            c.create_line(x, 0, x, BOARD_H, fill=GRID_COLOR, width=1)
        for row in range(ROWS + 1):
            y = row * CELL_SIZE
            c.create_line(0, y, BOARD_W, y, fill=GRID_COLOR, width=1)

        # 出口标记
        ex, ey = 1, 3
        c.create_rectangle(ex * CELL_SIZE + 2, ey * CELL_SIZE + 2,
                           (ex + 2) * CELL_SIZE - 2, (ey + 2) * CELL_SIZE - 2,
                           outline=EXIT_COLOR, width=3, dash=(6, 3))
        c.create_text((ex + 1) * CELL_SIZE, (ey + 1) * CELL_SIZE,
                      text="出口 ▼", fill=EXIT_COLOR,
                      font=("Arial", 12, "bold"))

        # 棋子
        movable_set = set(self.game.get_movable())
        for i, p in enumerate(self.game.pieces):
            self._draw_piece(c, i, p,
                             selected=(i == self.game.selected),
                             movable=(i in movable_set),
                             hinted=(i in self._hint_list))

    def _draw_piece(self, c, idx, p, selected=False, movable=False, hinted=False):
        col, row, w, h, name = p
        x1 = col * CELL_SIZE + PAD
        y1 = row * CELL_SIZE + PAD
        x2 = (col + w) * CELL_SIZE - PAD
        y2 = (row + h) * CELL_SIZE - PAD

        fill, text_color = PIECE_COLORS.get(name, ("#78909C", "#FFFFFF"))

        # 边框颜色
        if selected:
            outline = SELECT_COLOR
            ow = 4
        elif hinted:
            outline = HINT_COLOR
            ow = 3
        elif movable:
            outline = "#8D6E63"
            ow = 2
        else:
            outline = "#4E342E"
            ow = 1

        # 棋子主体（圆角矩形效果用普通矩形近似）
        c.create_rectangle(x1, y1, x2, y2, fill=fill,
                           outline=outline, width=ow)

        # 内部高光
        c.create_rectangle(x1 + 3, y1 + 3, x2 - 3, y2 - 3,
                           fill="", outline="#FFFFFF", width=1, dash="")
        c.itemconfigure(c.find_all()[-1], stipple="gray25")

        # 名称文字
        font_size = 18 if w >= 2 and h >= 2 else 14 if w >= 2 or h >= 2 else 11
        font_weight = "bold" if name == "曹操" else "normal"
        c.create_text((x1 + x2) // 2, (y1 + y2) // 2,
                      text=name, fill=text_color,
                      font=("Arial", font_size, font_weight))


if __name__ == "__main__":
    root = tk.Tk()
    app = HuarongDaoUI(root)
    if root.winfo_exists():
        root.mainloop()
