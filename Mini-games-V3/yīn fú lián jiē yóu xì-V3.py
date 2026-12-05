# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
import random
import threading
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


# ============================= 游戏常量 =============================
BOARD_SIZE = 9                         # 9×9 棋盘
CELL_SIZE = 58                         # 每格像素
MARGIN = 30                            # 棋盘边距
BOARD_PX = MARGIN * 2 + CELL_SIZE * BOARD_SIZE  # 棋盘总像素

NOTES = ['1', '2', '3', '4', '5', '6', '7', '高音DO']
NOTE_COLORS = {
    '1':    '#FF6B6B',   # 红 (DO)
    '2':    '#FF9F43',   # 橙 (RE)
    '3':    '#FECA57',   # 黄 (MI)
    '4':    '#48DBFB',   # 蓝 (FA)
    '5':    '#FF9FF3',   # 粉 (SOL)
    '6':    '#54A0FF',   # 浅蓝 (LA)
    '7':    '#5F27CD',   # 紫 (SI)
    '高音DO': '#E74C3C', # 深红 (高音DO)
}
# 浅色背景需要用深色文字的音符
DARK_TEXT_NOTES = {'3'}
CONNECTED_COLOR = '#2ECC71'            # 已连接格子高亮绿
DIRECTIONS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


class NoteConnectLogic:
    """音符连接游戏逻辑部分（纯状态与算法，不涉及界面）

    9×9 棋盘，每格随机填入 1/2/3/4/5/6/7/高音DO 八个音符之一。
    玩家从任意 1（DO）出发，点击上下左右相邻格子连接音符。
    可连接当前目标音符（相同）或下一个音阶音符，音阶循环：
    1→2→3→4→5→6→7→高音DO→1→2→…，相同音符可反复连接。
    直到无路可走时游戏结束。得分 = 成功连接的音符总数。
    """

    def __init__(self):
        self.reset()

    def reset(self):
        """重置游戏状态，重新生成棋盘"""
        self.board = [[random.choice(NOTES) for _ in range(BOARD_SIZE)]
                      for _ in range(BOARD_SIZE)]
        self.started = False
        self.current_pos = None
        self.target_idx = 0        # 当前目标音符索引
        self.path = []
        self.score = 0
        self.game_over = False

    @property
    def target_note(self):
        """当前目标音符名称"""
        return NOTES[self.target_idx]

    @property
    def next_note(self):
        """下一个音阶音符名称（用于提示）"""
        return NOTES[(self.target_idx + 1) % len(NOTES)]

    def start_at(self, r, c):
        """从指定 1（DO）格子开始游戏

        返回 True 如果成功开始（格子确实是 1），False 否则
        """
        if self.board[r][c] != '1':
            return False
        self.started = True
        self.current_pos = (r, c)
        self.target_idx = 0
        self.path = [(r, c)]
        self.score = 1
        self.game_over = False
        return True

    def try_connect(self, r, c):
        """尝试连接 (r, c) 位置的音符

        规则：相邻格子可以是当前目标音符（相同连接）或下一个音阶音符。
        相同连接不推进目标，音阶连接推进到下一个音符。

        返回 (状态, 消息)：
        - ("ok", ""): 连接成功
        - ("invalid", msg): 非法操作
        - ("over", msg): 连接成功但游戏结束（无路可走）
        """
        if not self.started:
            return "invalid", "请先点击一个 1（DO）开始游戏"

        if self.game_over:
            return "invalid", "游戏已结束"

        # 检查是否相邻（上下左右）
        pr, pc = self.current_pos
        if abs(r - pr) + abs(c - pc) != 1:
            return "invalid", "只能连接上下左右相邻的格子"

        note = self.board[r][c]
        target = NOTES[self.target_idx]
        next_n = NOTES[(self.target_idx + 1) % len(NOTES)]

        if note == target:
            # 相同音符连接：目标不推进
            pass
        elif note == next_n:
            # 下一个音阶音符：目标推进
            self.target_idx = (self.target_idx + 1) % len(NOTES)
        else:
            return "invalid", f"需要 {target} 或 {next_n}，这里是 {note}"

        # 连接成功
        self.current_pos = (r, c)
        self.path.append((r, c))
        self.score += 1

        # 检查是否还有可连接的相邻格子
        if not self.get_valid_moves():
            self.game_over = True
            return "over", f"无路可走！最终得分: {self.score}"

        return "ok", ""

    def get_valid_moves(self):
        """获取从当前位置可连接的所有有效位置（相同音符 + 下一个音阶）"""
        if not self.started or self.game_over:
            return []
        pr, pc = self.current_pos
        target = NOTES[self.target_idx]
        next_n = NOTES[(self.target_idx + 1) % len(NOTES)]
        moves = []
        for dr, dc in DIRECTIONS:
            nr, nc = pr + dr, pc + dc
            if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                if self.board[nr][nc] in (target, next_n):
                    moves.append((nr, nc))
        return moves

    def get_all_do_positions(self):
        """获取棋盘上所有 1（DO）的位置"""
        return [(r, c) for r in range(BOARD_SIZE)
                for c in range(BOARD_SIZE) if self.board[r][c] == '1']

    def find_optimal_path(self, time_limit=2.0):
        """DFS 回溯搜索最长连接路径（从任意 1 出发）

        返回最长路径坐标列表 [(r,c), ...]，搜索受 time_limit 秒限制。
        """
        board = self.board
        n = len(NOTES)
        best_path = []
        deadline = time.time() + time_limit

        def dfs(r, c, tidx, path, visited):
            nonlocal best_path
            if time.time() > deadline:
                return
            if len(path) > len(best_path):
                best_path = list(path)
            target = NOTES[tidx]
            next_n = NOTES[(tidx + 1) % n]
            for dr, dc in DIRECTIONS:
                if time.time() > deadline:
                    return
                nr, nc = r + dr, c + dc
                if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE \
                        and (nr, nc) not in visited:
                    note = board[nr][nc]
                    if note == target:
                        visited.add((nr, nc))
                        path.append((nr, nc))
                        dfs(nr, nc, tidx, path, visited)
                        path.pop()
                        visited.remove((nr, nc))
                    elif note == next_n:
                        nt = (tidx + 1) % n
                        visited.add((nr, nc))
                        path.append((nr, nc))
                        dfs(nr, nc, nt, path, visited)
                        path.pop()
                        visited.remove((nr, nc))

        starts = self.get_all_do_positions()
        for sr, sc in starts:
            if time.time() > deadline:
                break
            dfs(sr, sc, 0, [(sr, sc)], {(sr, sc)})

        return best_path


class NoteConnectUI(PDFToolBase):
    """音符连接游戏界面部分"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = NoteConnectLogic()
        self.hover_pos = None
        self.optimal_path = []
        self.anim_step = 0
        self.anim_id = None
        self.searching = False
        self.edit_mode = False
        self.edit_board = None
        self.selected_note = '1'
        self.palette_buttons = {}
        self.setup_ui()
        self.draw()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("音符连接游戏")
        self.root.resizable(False, False)

        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # 顶部信息区
        info_frame = ttk.Frame(main_frame)
        info_frame.pack(fill=tk.X, pady=(0, 6))

        self.score_var = tk.StringVar(value="得分: 0")
        ttk.Label(info_frame, textvariable=self.score_var,
                  font=(font_family, 14, "bold"),
                  foreground="#E53935").pack(side=tk.LEFT)

        self.note_var = tk.StringVar(value="点击任意 1（DO）开始")
        self.note_label = ttk.Label(info_frame, textvariable=self.note_var,
                                    font=(font_family, 13, "bold"),
                                    foreground="#1565C0")
        self.note_label.pack(side=tk.LEFT, padx=20)

        # 按钮区
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Button(btn_frame, text="重新开始", command=self.new_game,
                   style='Custom.TButton').pack(side=tk.LEFT)
        ttk.Button(btn_frame, text="显示最优", command=self.show_optimal,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(btn_frame, text="自定义关卡", command=self.enter_edit_mode,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))

        self.status_var = tk.StringVar(value="")
        ttk.Label(main_frame, textvariable=self.status_var,
                  font=(font_family, 9), foreground="#E65100").pack(anchor=tk.W, pady=(0, 2))

        ttk.Label(main_frame,
                  text="从 1(DO) 出发，相同音符或下一个音阶均可连接（1→2→3→…→高音DO→1）",
                  font=(font_family, 9), foreground="#606060").pack(anchor=tk.W, pady=(0, 4))

        # 编辑模式调色板（默认隐藏）
        self.palette_frame = ttk.Frame(main_frame)
        self.palette_frame.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(self.palette_frame, text="选择音符后点击棋盘放置：",
                  font=(font_family, 9)).pack(side=tk.LEFT)
        for note in NOTES:
            btn = tk.Button(
                self.palette_frame, text=note, width=3,
                bg=NOTE_COLORS[note], fg='white',
                font=(font_family, 9, "bold"), relief="raised",
                command=lambda n=note: self._select_note(n)
            )
            btn.pack(side=tk.LEFT, padx=1)
            self.palette_buttons[note] = btn
        erase_btn = tk.Button(
            self.palette_frame, text="擦", width=3,
            bg='#BDBDBD', fg='#333', font=(font_family, 9, "bold"),
            relief="raised", command=lambda: self._select_note('')
        )
        erase_btn.pack(side=tk.LEFT, padx=1)
        self.palette_buttons[''] = erase_btn
        ttk.Button(self.palette_frame, text="清空棋盘",
                   command=self._clear_edit_board,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(self.palette_frame, text="计算最优",
                   command=self._compute_custom_optimal,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(4, 0))
        ttk.Button(self.palette_frame, text="返回游戏",
                   command=self.exit_edit_mode,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=(4, 0))
        self.palette_frame.pack_forget()   # 初始隐藏

        # 棋盘画布
        self.canvas = tk.Canvas(self.root, width=BOARD_PX, height=BOARD_PX,
                                bg='#F5F0E1', highlightthickness=0)
        self.canvas.pack(padx=10, pady=(0, 10))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_hover)

        # 底部图例
        legend_frame = ttk.Frame(main_frame)
        legend_frame.pack(fill=tk.X, pady=(0, 4))
        for note in NOTES:
            color = NOTE_COLORS[note]
            lbl = tk.Label(legend_frame, text=f" {note} ", bg=color,
                           fg='white', font=(font_family, 9, "bold"),
                           padx=4, pady=1)
            lbl.pack(side=tk.LEFT, padx=2)

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

    def new_game(self):
        """重新开始"""
        self._cancel_animation()
        if self.edit_mode:
            self.exit_edit_mode()
        self.game.reset()
        self.optimal_path = []
        self.hover_pos = None
        self.status_var.set("")
        self.draw()
        self.update_info()

    # ---- 自定义关卡 ----

    def enter_edit_mode(self):
        """进入自定义关卡编辑模式"""
        self._cancel_animation()
        self.edit_mode = True
        self.edit_board = [[''] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.selected_note = '1'
        self._update_palette_selection()
        self.palette_frame.pack(fill=tk.X, pady=(0, 4),
                                before=self.canvas.master if hasattr(self.canvas, 'master') else None)
        # 重新排列：palette 显示在 canvas 之前
        self.palette_frame.pack(fill=tk.X, pady=(0, 4))
        self.palette_frame.tkraise()
        self.status_var.set("编辑模式：选择音符后点击棋盘放置，至少需要一个 1")
        self.draw()

    def exit_edit_mode(self):
        """退出编辑模式，返回游戏"""
        self.edit_mode = False
        self.edit_board = None
        self.palette_frame.pack_forget()
        self.status_var.set("")
        self.game.reset()
        self.optimal_path = []
        self.draw()
        self.update_info()

    def _select_note(self, note):
        """选择要放置的音符（空字符串=橡皮擦）"""
        self.selected_note = note
        self._update_palette_selection()

    def _update_palette_selection(self):
        """更新调色板按钮的选中状态"""
        for n, btn in self.palette_buttons.items():
            if n == self.selected_note:
                btn.config(relief="sunken", bd=3)
            else:
                btn.config(relief="raised", bd=1)

    def _clear_edit_board(self):
        """清空编辑棋盘"""
        if self.edit_board is not None:
            self.edit_board = [[''] * BOARD_SIZE for _ in range(BOARD_SIZE)]
            self.draw()

    def _compute_custom_optimal(self):
        """对自定义棋盘计算最优解"""
        if self.edit_board is None:
            return
        has_do = any(self.edit_board[r][c] == '1'
                     for r in range(BOARD_SIZE) for c in range(BOARD_SIZE))
        if not has_do:
            messagebox.showinfo("提示", "棋盘上至少需要一个 1（DO）才能开始搜索！")
            return
        self._cancel_animation()
        self.game.board = [row[:] for row in self.edit_board]
        self.game.started = False
        self.game.path = []
        self.game.current_pos = None
        self.game.target_idx = 0
        self.game.score = 0
        self.game.game_over = False
        self.searching = True
        self.status_var.set("正在搜索最优路径…")
        self.draw()

        def _search():
            path = self.game.find_optimal_path()
            self.root.after(0, lambda: self._on_search_done(path))

        threading.Thread(target=_search, daemon=True).start()

    # ---- 最优路径 ----

    def _cancel_animation(self):
        """取消正在进行的动画"""
        if self.anim_id is not None:
            self.root.after_cancel(self.anim_id)
            self.anim_id = None
        self.optimal_path = []
        self.anim_step = 0

    def show_optimal(self):
        """后台线程搜索最优路径，完成后逐步动画展示"""
        if self.searching:
            return
        self._cancel_animation()
        self.searching = True
        self.status_var.set("正在搜索最优路径…")
        self.game.reset()           # 重新生成棋盘再搜索
        self.draw()

        def _search():
            path = self.game.find_optimal_path()
            self.root.after(0, lambda: self._on_search_done(path))

        threading.Thread(target=_search, daemon=True).start()

    def _on_search_done(self, path):
        """搜索完成回调：启动逐步动画"""
        self.searching = False
        if not path:
            self.status_var.set("未找到可行路径")
            return
        self.optimal_path = path
        self.anim_step = 0
        self.game.started = True
        self.game.path = []
        self.game.current_pos = path[0]
        self.game.score = 1
        self.game.target_idx = 0
        self.game.game_over = False
        self.status_var.set(f"最优路径长度: {len(path)}")
        self._animate_step()

    def _animate_step(self):
        """逐步动画：依次添加路径中的下一个格子"""
        if self.anim_step >= len(self.optimal_path):
            self.anim_id = None
            self.game.game_over = True
            self.update_info()
            return
        r, c = self.optimal_path[self.anim_step]
        note = self.game.board[r][c]
        target = NOTES[self.game.target_idx]
        if note == NOTES[(self.game.target_idx + 1) % len(NOTES)]:
            self.game.target_idx = (self.game.target_idx + 1) % len(NOTES)
        self.game.current_pos = (r, c)
        if (r, c) not in set(self.game.path):
            self.game.path.append((r, c))
            self.game.score = len(self.game.path)
        self.anim_step += 1
        self.draw()
        self.update_info()
        self.anim_id = self.root.after(150, self._animate_step)

    def update_info(self):
        """更新信息栏"""
        self.score_var.set(f"得分: {self.game.score}")
        if not self.game.started:
            self.note_var.set("点击任意 1（DO）开始")
        elif self.game.game_over:
            self.note_var.set(f"游戏结束! 得分: {self.game.score}")
        else:
            self.note_var.set(f"目标: {self.game.target_note}  下一个: {self.game.next_note}")

    # ---- 坐标转换 ----

    def cell_rect(self, r, c):
        """返回格子矩形坐标 (x0, y0, x1, y1)"""
        x0 = MARGIN + c * CELL_SIZE
        y0 = MARGIN + r * CELL_SIZE
        return x0, y0, x0 + CELL_SIZE, y0 + CELL_SIZE

    def cell_center(self, r, c):
        """返回格子中心坐标 (x, y)"""
        return MARGIN + c * CELL_SIZE + CELL_SIZE // 2, \
               MARGIN + r * CELL_SIZE + CELL_SIZE // 2

    def px_to_cell(self, x, y):
        """像素坐标转格子坐标"""
        c = (x - MARGIN) // CELL_SIZE
        r = (y - MARGIN) // CELL_SIZE
        if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE:
            return (r, c)
        return None

    # ---- 事件处理 ----

    def on_click(self, event):
        """处理格子点击"""
        pos = self.px_to_cell(event.x, event.y)
        if pos is None:
            return
        r, c = pos

        # 编辑模式：放置/擦除音符
        if self.edit_mode:
            if self.edit_board is not None:
                self.edit_board[r][c] = self.selected_note
                self.draw()
            return

        if not self.game.started:
            # 未开始：需要点击 1（DO）
            if self.game.board[r][c] != '1':
                messagebox.showinfo("提示", "请点击一个 1（DO）格子开始游戏！")
                return
            self.game.start_at(r, c)
        else:
            status, msg = self.game.try_connect(r, c)
            if status == "invalid" and msg:
                messagebox.showinfo("提示", msg)
            elif status == "over":
                self.draw()
                self.update_info()
                messagebox.showinfo("游戏结束",
                                    f"无路可走！\n最终得分: {self.game.score}")
                return

        self.draw()
        self.update_info()

    def on_hover(self, event):
        """鼠标悬停高亮"""
        pos = self.px_to_cell(event.x, event.y)
        if pos != self.hover_pos:
            self.hover_pos = pos
            self.draw()

    # ---- 绘制 ----

    def draw(self):
        """重绘整个棋盘"""
        self.canvas.delete("all")
        if self.edit_mode:
            self._draw_edit_board()
            self.draw_hover()
            return
        self.draw_grid()
        self.draw_connected_path()
        self.draw_hints()
        self.draw_hover()

    def _draw_edit_board(self):
        """绘制编辑模式的棋盘"""
        if self.edit_board is None:
            return
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                x0, y0, x1, y1 = self.cell_rect(r, c)
                note = self.edit_board[r][c]
                if note:
                    fill = NOTE_COLORS.get(note, '#FFFFFF')
                else:
                    fill = '#E8E8E8'     # 空格浅灰
                self.canvas.create_rectangle(x0, y0, x1, y1,
                                             fill=fill, outline='#C0B090', width=1)
                if note:
                    text_color = '#333333' if note in DARK_TEXT_NOTES else 'white'
                    cx, cy = self.cell_center(r, c)
                    self.canvas.create_text(cx, cy, text=note,
                                            font=(self.current_font[0], 11, "bold"),
                                            fill=text_color)

    def draw_grid(self):
        """绘制所有格子"""
        connected_set = set(self.game.path) if self.game.started else set()

        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                x0, y0, x1, y1 = self.cell_rect(r, c)
                note = self.game.board[r][c]

                # 背景色
                if (r, c) in connected_set:
                    fill = CONNECTED_COLOR
                else:
                    fill = NOTE_COLORS.get(note, '#FFFFFF')

                # 绘制格子
                self.canvas.create_rectangle(x0, y0, x1, y1,
                                             fill=fill, outline='#C0B090', width=1)

                # 音符文字
                text_color = 'white'
                if note in DARK_TEXT_NOTES:
                    text_color = '#333333'  # 浅色背景用深色文字
                cx, cy = self.cell_center(r, c)
                self.canvas.create_text(cx, cy, text=note,
                                        font=(self.current_font[0], 11, "bold"),
                                        fill=text_color)

        # 标记起点
        if self.game.started and self.game.path:
            sr, sc = self.game.path[0]
            cx, cy = self.cell_center(sr, sc)
            self.canvas.create_text(cx, cy - 18, text="▶",
                                    font=(self.current_font[0], 8),
                                    fill='white')

        # 标记终点
        if self.game.started and len(self.game.path) > 1:
            er, ec = self.game.current_pos
            cx, cy = self.cell_center(er, ec)
            self.canvas.create_rectangle(
                cx - CELL_SIZE // 2 + 2, cy - CELL_SIZE // 2 + 2,
                cx + CELL_SIZE // 2 - 2, cy + CELL_SIZE // 2 - 2,
                outline='#FFD700', width=3)

    def draw_connected_path(self):
        """绘制已连接路径的连线"""
        if not self.game.started or len(self.game.path) < 2:
            return
        for i in range(len(self.game.path) - 1):
            r1, c1 = self.game.path[i]
            r2, c2 = self.game.path[i + 1]
            x1, y1 = self.cell_center(r1, c1)
            x2, y2 = self.cell_center(r2, c2)
            self.canvas.create_line(x1, y1, x2, y2,
                                    fill='#FFFFFF', width=3, dash=(4, 3))

    def draw_hints(self):
        """绘制可连接位置的提示：金色=下一个音阶，白色=相同音符"""
        if not self.game.started or self.game.game_over:
            return
        pr, pc = self.game.current_pos
        target = self.game.target_note
        next_n = self.game.next_note
        for dr, dc in DIRECTIONS:
            nr, nc = pr + dr, pc + dc
            if 0 <= nr < BOARD_SIZE and 0 <= nc < BOARD_SIZE:
                note = self.game.board[nr][nc]
                if note == next_n or note == target:
                    x0, y0, x1, y1 = self.cell_rect(nr, nc)
                    pad = 3
                    if note == next_n:
                        self.canvas.create_rectangle(
                            x0 + pad, y0 + pad, x1 - pad, y1 - pad,
                            outline='#FFD700', width=2)
                    else:
                        self.canvas.create_rectangle(
                            x0 + pad, y0 + pad, x1 - pad, y1 - pad,
                            outline='#FFFFFF', width=2)

    def draw_hover(self):
        """绘制鼠标悬停效果"""
        if self.hover_pos is None:
            return
        r, c = self.hover_pos
        x0, y0, x1, y1 = self.cell_rect(r, c)
        self.canvas.create_rectangle(x0, y0, x1, y1,
                                     outline='#333333', width=2)


if __name__ == "__main__":
    root = tk.Tk()
    app = NoteConnectUI(root)
    if root.winfo_exists():
        root.mainloop()
