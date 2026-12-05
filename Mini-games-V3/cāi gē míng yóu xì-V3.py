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


# ── 歌曲数据库 ──
SONG_DB = [
    {"title": "晴天", "artist": "周杰伦", "lyrics": "故事的小黄花，从出生那年就飘着，童年的荡秋千，随记忆一直晃到现在"},
    {"title": "七里香", "artist": "周杰伦", "lyrics": "窗外的麻雀在电线杆上多嘴，你说这一句很有夏天的感觉"},
    {"title": "稻香", "artist": "周杰伦", "lyrics": "对这个世界如果你有太多的抱怨，跌倒了就不敢继续往前走"},
    {"title": "夜曲", "artist": "周杰伦", "lyrics": "一群嗜血的蚂蚁被腐肉所吸引，我面无表情看孤独的风景"},
    {"title": "简单爱", "artist": "周杰伦", "lyrics": "说不上为什么我变得很主动，若爱上一个人什么都会值得去做"},
    {"title": "告白气球", "artist": "周杰伦", "lyrics": "塞纳河畔左岸的咖啡，我手一杯品尝你的美"},
    {"title": "青花瓷", "artist": "周杰伦", "lyrics": "素胚勾勒出青花笔锋浓转淡，瓶身描绘的牡丹一如你初妆"},
    {"title": "光年之外", "artist": "邓紫棋", "lyrics": "感受停在我发端的指尖，如何瞬间冻结时间"},
    {"title": "泡沫", "artist": "邓紫棋", "lyrics": "阳光下的泡沫是彩色的，就像被骗我是幸福的"},
    {"title": "小幸运", "artist": "田馥甄", "lyrics": "我听见雨滴落在青青草地，我听见远方下课钟声响起"},
    {"title": "后来", "artist": "刘若英", "lyrics": "后来我总算学会了如何去爱，可惜你早已远去消失在人海"},
    {"title": "匆匆那年", "artist": "王菲", "lyrics": "匆匆那年我们究竟说了几遍，再见之后再拖延"},
    {"title": "红豆", "artist": "王菲", "lyrics": "还没好好的感受，雪花绽放的气候，我们一起颤抖会更明白什么是温柔"},
    {"title": "平凡之路", "artist": "朴树", "lyrics": "徘徊着的在路上的，你要走吗，易碎的骄傲着"},
    {"title": "那些年", "artist": "胡夏", "lyrics": "又回到最初的起点，记忆中你清澈的脸"},
    {"title": "演员", "artist": "薛之谦", "lyrics": "简单点说话的方式简单点，递进的情绪请省略"},
    {"title": "丑八怪", "artist": "薛之谦", "lyrics": "如果世界漆黑其实我很美，在爱情里面进退被收放来回"},
    {"title": "体面", "artist": "于文文", "lyrics": "别堆砌怀念让剧情变得狗血，深爱了多年又何必毁了经典"},
    {"title": "起风了", "artist": "买辣椒也用券", "lyrics": "这一路上走走停停，顺着少年漂流的痕迹"},
    {"title": "夜空中最亮的星", "artist": "逃跑计划", "lyrics": "夜空中最亮的星能否听清，那仰望的人心底的孤独和叹息"},
    {"title": "漂洋过海来看你", "artist": "李宗盛", "lyrics": "为你我用了半年的积蓄，漂洋过海的来看你"},
    {"title": "海阔天空", "artist": "Beyond", "lyrics": "今天我寒夜里看雪飘过，怀着冷却了的心窝漂远方"},
    {"title": "光辉岁月", "artist": "Beyond", "lyrics": "钟声响起归家的讯号，在他生命里仿佛带点唏嘘"},
    {"title": "甜蜜蜜", "artist": "邓丽君", "lyrics": "甜蜜蜜你笑得甜蜜蜜，好像花儿开在春风里"},
    {"title": "月亮代表我的心", "artist": "邓丽君", "lyrics": "你问我爱你有多深，我爱你有几分，我的情也真我的爱也真"},
]


class GuessSongGame:
    """猜歌名游戏逻辑"""

    def __init__(self):
        self.score = 0
        self.streak = 0
        self.max_streak = 0
        self.round = 0
        self.total_rounds = 10
        self.current_song = None
        self.options = []
        self.hint_level = 0
        self.used_indices = set()

    def new_round(self):
        """开始新一轮"""
        self.round += 1
        self.hint_level = 0
        # 选歌曲（不重复）
        available = [i for i in range(len(SONG_DB)) if i not in self.used_indices]
        if not available:
            self.used_indices.clear()
            available = list(range(len(SONG_DB)))
        idx = random.choice(available)
        self.used_indices.add(idx)
        self.current_song = SONG_DB[idx]
        # 生成选项
        wrong_pool = [s for i, s in enumerate(SONG_DB) if i != idx]
        wrong = random.sample(wrong_pool, 3)
        self.options = [self.current_song] + wrong
        random.shuffle(self.options)

    def check_answer(self, answer):
        """检查答案"""
        if answer == self.current_song["title"]:
            points = max(10, 30 - self.hint_level * 10)
            self.score += points
            self.streak += 1
            self.max_streak = max(self.max_streak, self.streak)
            return True
        else:
            self.streak = 0
            return False

    def get_hint(self):
        """获取提示（逐步显示歌词）"""
        self.hint_level += 1
        lyrics = self.current_song["lyrics"]
        show_len = min(len(lyrics), self.hint_level * 8)
        return lyrics[:show_len] + "..."


class GuessSongUI(PDFToolBase):
    """猜歌名游戏界面"""

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = GuessSongGame()
        self._setup_ui()
        self._show_menu()

    def _setup_ui(self):
        self.root.title("猜歌名游戏")
        self.root.geometry("700x520")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 信息栏
        self.info_frame = ttk.Frame(self.root, padding="8")
        self.info_frame.pack(fill=tk.X, padx=10)
        self.score_var = tk.StringVar(value="分数: 0")
        self.round_var = tk.StringVar(value="第 0/10 轮")
        self.streak_var = tk.StringVar(value="连对: 0")
        ttk.Label(self.info_frame, textvariable=self.score_var,
                  font=(font_family, 12, "bold"), foreground="#E53935").pack(side=tk.LEFT)
        ttk.Label(self.info_frame, textvariable=self.streak_var,
                  font=(font_family, 11), foreground="#43A047").pack(side=tk.LEFT, padx=30)
        ttk.Label(self.info_frame, textvariable=self.round_var,
                  font=(font_family, 11), foreground="#1565C0").pack(side=tk.RIGHT)

        # 提示区域
        self.hint_frame = ttk.LabelFrame(self.root, text="歌词提示", padding="12")
        self.hint_frame.pack(fill=tk.X, padx=20, pady=8)
        self.hint_var = tk.StringVar(value="点击开始游戏")
        self.hint_label = ttk.Label(self.hint_frame, textvariable=self.hint_var,
                                    font=(font_family, 14), wraplength=600,
                                    justify=tk.CENTER, foreground="#5D4037")
        self.hint_label.pack()

        # 答案按钮区域
        self.answer_frame = ttk.Frame(self.root, padding="8")
        self.answer_frame.pack(fill=tk.X, padx=20, pady=8)
        self.answer_buttons = []
        for i in range(4):
            btn = ttk.Button(self.answer_frame, text="", command=lambda idx=i: self._answer(idx),
                             style='Answer.TButton')
            btn.pack(fill=tk.X, pady=4)
            self.answer_buttons.append(btn)

        # 底部按钮
        bottom = ttk.Frame(self.root)
        bottom.pack(fill=tk.X, padx=20, pady=4)
        ttk.Button(bottom, text="💡 提示", command=self._hint,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=4)
        ttk.Button(bottom, text="跳过", command=self._skip,
                   style='Custom.TButton').pack(side=tk.LEFT, padx=4)

        # 消息
        self.msg_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.msg_var,
                  font=(font_family, 11), foreground="#FF6F00").pack(pady=4)

        self.menu_frame = tk.Frame(self.root, bg="#000000CC")

        style = ttk.Style()
        style.configure('Answer.TButton', font=(font_family, 12))
        style.configure('Custom.TButton', font=(font_family, 10))

    def _show_menu(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        tk.Label(self.menu_frame, text="🎵 猜歌名游戏", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#E53935").pack(pady=(140, 10))
        tk.Label(self.menu_frame, text="根据歌词猜歌名\n每题30分，使用提示扣分\n共10轮",
                 font=(font_family, 12), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="开始游戏", font=(font_family, 14, "bold"),
                  bg="#E53935", fg="white", width=12,
                  command=self._start_game).pack(pady=6)

    def _start_game(self):
        self.menu_frame.place_forget()
        self.game = GuessSongGame()
        self._next_round()

    def _next_round(self):
        if self.game.round >= self.game.total_rounds:
            self._end_game()
            return
        self.game.new_round()
        self._update_info()
        self._update_options()
        lyrics = self.game.current_song["lyrics"]
        self.hint_var.set(lyrics[:6] + "..." + "（点击提示查看更多）")
        self.msg_var.set("")

    def _update_info(self):
        self.score_var.set(f"分数: {self.game.score}")
        self.round_var.set(f"第 {self.game.round}/{self.game.total_rounds} 轮")
        self.streak_var.set(f"连对: {self.game.streak}")

    def _update_options(self):
        for i, btn in enumerate(self.answer_buttons):
            btn.config(text=f"{'ABCD'[i]}. {self.game.options[i]['title']}")

    def _answer(self, idx):
        title = self.game.options[idx]["title"]
        correct = self.game.check_answer(title)
        if correct:
            self.msg_var.set(f"✅ 正确！答案是《{self.game.current_song['title']}》- {self.game.current_song['artist']}")
        else:
            self.msg_var.set(f"❌ 错误！正确答案是《{self.game.current_song['title']}》- {self.game.current_song['artist']}")
        self._update_info()
        self.root.after(1500, self._next_round)

    def _hint(self):
        hint = self.game.get_hint()
        self.hint_var.set(hint)

    def _skip(self):
        self.game.streak = 0
        self.msg_var.set(f"⏭ 跳过！答案是《{self.game.current_song['title']}》- {self.game.current_song['artist']}")
        self._update_info()
        self.root.after(1500, self._next_round)

    def _end_game(self):
        self.menu_frame.place(x=0, y=0, relwidth=1, relheight=1)
        for w in self.menu_frame.winfo_children():
            w.destroy()
        font_family = self.current_font[0]
        rating = "🏆 歌神！" if self.game.score >= 250 else \
                 "🎵 音乐达人！" if self.game.score >= 150 else \
                 "🎶 还不错！" if self.game.score >= 80 else "🎧 继续加油！"
        tk.Label(self.menu_frame, text="🎵 游戏结束", font=(font_family, 22, "bold"),
                 bg="#1A1A2E", fg="#E53935").pack(pady=(120, 10))
        tk.Label(self.menu_frame, text=f"最终分数: {self.game.score}\n最长连对: {self.game.max_streak}\n{rating}",
                 font=(font_family, 14), bg="#1A1A2E", fg="#E0E0E0",
                 justify=tk.CENTER).pack(pady=(0, 20))
        tk.Button(self.menu_frame, text="再来一局", font=(font_family, 14, "bold"),
                  bg="#E53935", fg="white", width=12,
                  command=self._start_game).pack(pady=6)


if __name__ == "__main__":
    root = tk.Tk()
    app = GuessSongUI(root)
    if root.winfo_exists():
        root.mainloop()
