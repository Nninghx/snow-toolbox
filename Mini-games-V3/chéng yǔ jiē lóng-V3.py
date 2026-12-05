# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

import tkinter as tk
from tkinter import ttk, messagebox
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


# ════════════════════════════════════════════════════════════════
# 成语库（约 500 个常见四字成语）
# ════════════════════════════════════════════════════════════════

_IDIOMS_RAW = """
一心一意 一帆风顺 一鸣惊人 一马当先 一举两得
一言九鼎 一诺千金 一劳永逸 一见如故 一丝不苟
一尘不染 一落千丈 一目了然 一针见血 一触即发
一箭双雕 一字千金 一步登天 一网打尽 一视同仁
一窍不通 一毛不拔 一筹莫展 一览无余 一言难尽
二龙戏珠 三心二意 三令五申 三顾茅庐 三思而行
三言两语 三长两短 三番五次 三番四复 三头六臂
四面八方 四海为家 四通八达 四平八稳 五光十色
五湖四海 五花八门 五体投地 五颜六色 六神无主
七上八下 七嘴八舌 七零八落 八面玲珑 九牛一毛
九死一生 十全十美 十拿九稳 十万火急 百发百中
百折不挠 百感交集 百战百胜 千方百计 千军万马
千言万语 千变万化 千钧一发 千辛万苦 千奇百怪
千丝万缕 千真万确 千锤百炼 千山万水 千呼万唤
万众一心 万象更新 万紫千红 万水千山 万无一失
人山人海 人才济济 人杰地灵 人心叵测 人云亦云
大公无私 大功告成 大同小异 大器晚成 大快人心
大显身手 大材小用 大摇大摆 大相径庭 大义凛然
大智若愚 大言不惭 大笔如椽 大处着眼 大动干戈
天长地久 天翻地覆 天经地义 天南地北 天衣无缝
天经地义 天真烂漫 天荒地老 天罗地网 天马行空
天伦之乐 天壤之别 天诛地灭 天造地设 天高地厚
地大物博 地动山摇 地老天荒 地久天长 地广人稀
心花怒放 心血来潮 心旷神怡 心灵手巧 心直口快
心满意足 心惊胆战 心乱如麻 心平气和 心不在焉
心有余悸 心领神会 心照不宣 心驰神往 心猿意马
手不释卷 手忙脚乱 手到擒来 手足无措 手舞足蹈
目不转睛 目瞪口呆 目不暇接 目光如炬 目空一切
口是心非 口若悬河 口蜜腹剑 口出狂言 口耳相传
风调雨顺 风平浪静 风起云涌 风雨同舟 风华正茂
风马牛不相及 风餐露宿 风度翩翩 风烛残年 风驰电掣
雨过天晴 雨后春笋 雨丝风片 雨打风吹 雨沐春风
花好月圆 花言巧语 花天酒地 花枝招展 花团锦簇
山清水秀 山穷水尽 山盟海誓 山崩地裂 山高水长
水落石出 水到渠成 水深火热 水泄不通 水滴石穿
龙飞凤舞 龙马精神 龙腾虎跃 龙争虎斗 龙潭虎穴
虎头蛇尾 虎背熊腰 虎视眈眈 虎口拔牙 虎落平阳
马到成功 马不停蹄 马首是瞻 马马虎虎 马革裹尸
鸡犬不宁 鸡飞蛋打 鸡鸣狗盗 鸡毛蒜皮 鸡犬升天
狗急跳墙 狗仗人势 狗血喷头 狗尾续貂 狗咬吕洞宾
画蛇添足 画龙点睛 画饼充饥 画地为牢 画中有诗
守株待兔 守口如瓶 守望相助 守经达权 守身如玉
亡羊补牢 亡命之徒 亡国之音 亡魂丧胆 亡恩负义
杯弓蛇影 杯盘狼藉 杯水车薪 杯中蛇影 杯觥交错
叶公好龙 叶落归根 叶瘦花残 叶公之好 叶落知秋
井底之蛙 井然有序 井井有条 井底虾蟆 井渫不食
刻舟求剑 刻骨铭心 刻不容缓 刻意求工 刻木为吏
掩耳盗铃 掩人耳目 掩旗息鼓 掩过饰非 掩瑕藏疾
拔苗助长 拔山盖世 拔刀相助 拔萃出类 拔宅飞升
对牛弹琴 对症下药 对答如流 对酒当歌 对比鲜明
胸有成竹 胸怀大志 胸无城府 胸罗万卷 胸中甲兵
老马识途 老当益壮 老生常谈 老态龙钟 老奸巨猾
自相矛盾 自强不息 自食其力 自告奋勇 自以为是
自作自受 自不量力 自命不凡 自惭形秽 自吹自擂
鹤立鸡群 鹤发童颜 鹤鸣九皋 鹤立鸡群 鹤归华表
鱼目混珠 鱼龙混杂 鱼贯而入 鱼米之乡 鱼死网破
鹏程万里 鹏霄万里 鹏抟九天 鹏游蝶梦 鹏路翱翔
掌上明珠 掌舵领航 掌声雷动 掌中握珠 掌纹纵横
金碧辉煌 金榜题名 金枝玉叶 金蝉脱壳 金戈铁马
银装素裹 银河倒泻 银钩铁画 银花火树 银山铁壁
铁面无私 铁杵成针 铁石心肠 铁证如山 铁画银钩
玉洁冰清 玉石俱焚 玉润珠圆 玉树临风 玉液琼浆
光明磊落 光天化日 光彩夺目 光怪陆离 光风霁月
明察秋毫 明辨是非 明目张胆 明珠暗投 明知故犯
火中取栗 火树银花 火烧眉毛 火眼金睛 火冒三丈
日新月异 日积月累 日理万机 日暮途穷 日薄西山
星罗棋布 星火燎原 星月交辉 星星之火 星驰电掣
云开雾散 云蒸霞蔚 云淡风轻 云谲波诡 云消雾散
雷厉风行 雷打不动 雷霆万钧 雷声大雨点小 雷动风行
电闪雷鸣 电光石火 电掣风驰 电照风行 电卷风驰
水清无鱼 水涨船高 水乳交融 水到鱼行 水远山长
山明水秀 山重水复 山珍海味 山南海北 山穷水断
春暖花开 春风化雨 春回大地 春色满园 春意盎然
夏日炎炎 夏虫语冰 夏炉冬扇 夏雨雨人 夏五游龙
秋高气爽 秋风扫叶 秋毫无犯 秋色宜人 秋水伊人
冬暖夏凉 冬寒抱冰 冬日可爱 冬温夏清 冬裘夏葛
生龙活虎 生机勃勃 生死存亡 生花妙笔 生吞活剥
死里逃生 死心塌地 死灰复燃 死而后已 死气沉沉
前功尽弃 前赴后继 前所未有 前车之鉴 前仆后继
后来居上 后生可畏 后顾之忧 后会有期 后起之秀
左思右想 左右逢源 左顾右盼 左邻右舍 左膀右臂
右军习气 右传之助 右翊之臣 右文左武 右贤左戚
上行下效 上善若水 上下一心 上窜下跳 上下一致
下笔成章 下不为例 下里巴人 下车泣罪 下学上达
东奔西走 东张西望 东山再起 东施效颦 东窗事发
南辕北辙 南腔北调 南征北战 南来北往 南柯一梦
西装素裹 西窗剪烛 西风残照 西子捧心 西邻责言
开天辟地 开门见山 开诚布公 开卷有益 开宗明义
闭月羞花 闭门造车 闭目养神 闭关锁国 闭阁思过
来龙去脉 来日方长 来者不善 来去分明 来踪去迹
去伪存真 去粗取精 去住两难 去本就末 去暗投明
高瞻远瞩 高枕无忧 高谈阔论 高风亮节 高不可攀
深入浅出 深思熟虑 深谋远虑 深不可测 深情厚谊
学而不厌 学富五车 学以致用 学贯中西 学海无涯
温故知新 温文尔雅 温良恭俭 温香软玉 温情脉脉
博古通今 博学多才 博闻强记 博大精深 博览群书
厚积薄发 厚此薄彼 厚德载物 厚颜无耻 厚味腊毒
见多识广 见义勇为 见利忘义 见异思迁 见微知著
闻鸡起舞 闻风丧胆 闻过则喜 闻名遐迩 闻所未闻
百尺竿头 百年好合 百鸟朝凤 百花齐放 百读不厌
成竹在胸 成人之美 成家立业 成群结队 成仁取义
仁者见仁 仁至义尽 仁心仁术 仁民爱物 仁义道德
义不容辞 义正词严 义愤填膺 义薄云天 义结金兰
礼尚往来 礼贤下士 礼义廉耻 礼崩乐坏 礼为情貌
智勇双全 智取威虎 智周万物 智小谋大 智尽能索
信口开河 信誓旦旦 信口雌黄 信以为真 信笔涂鸦
忠言逆耳 忠心耿耿 忠贞不渝 忠肝义胆 忠孝两全
孝感动天 孝子贤孙 孝悌忠信 孝思不匮 孝经起予
廉潔奉公 廉而不刿 廉明公正 廉可寄财 廉泉让水
耻居人下 耻与哙伍 耻言人过 耻居王后 耻食周粟
意气风发 意气用事 意味深长 意犹未尽 意乱情迷
发愤图强 发人深省 发扬光大 发号施令 发家致富
先发制人 先人后己 先见之明 先礼后兵 先声夺人
先入为主 先苦后甜 先斩后奏 先公后私 先忧后乐
顺水推舟 顺理成章 顺其自然 顺风而行 顺风而呼
强词夺理 强弩之末 强人所难 强将手下 强龙不压
省吃俭用 省方观民 省愆寡过 省欲去奢 省用足财
令行禁止 令人发指 令人神往 令人捧腹 令人齿冷
难能可贵 难以置信 难兄难弟 难舍难分 难言之隐
舟车劳顿 舟中敌国 舟水之喻 舟车之利 舟楫之便
章台杨柳 章决句断 章句小儒 章句之徒 章父荐屦
然糠自照 然荻读书 然糠照薪 然诺千金 然疑不定
大处落墨 大行大市 大吆大喝 大吹大擂 大仁大义
"""


class ChengYuJieLongLogic:
    """成语接龙游戏逻辑（纯状态与算法，不涉及界面）

    规则：玩家与电脑轮流接龙，每个成语的首字必须等于上一个成语的尾字。
    不能重复使用已用过的成语，接不上的一方输。
    AI 优先选择尾字出现频率低的成语以增加玩家难度。
    """

    def __init__(self):
        # 构建成语库
        self.all_idioms = set()
        self.first_char_index = {}  # 首字 → 成语列表
        self.tail_char_count = {}   # 尾字 → 出现次数（用于 AI 策略）
        self._build_database()
        self.reset()

    def _build_database(self):
        """从原始文本构建索引（自动去重）"""
        for idiom in _IDIOMS_RAW.split():
            if len(idiom) != 4:
                continue
            if idiom in self.all_idioms:
                continue  # 跳过重复成语
            self.all_idioms.add(idiom)
            fc = idiom[0]
            tc = idiom[-1]
            self.first_char_index.setdefault(fc, []).append(idiom)
            self.tail_char_count[tc] = self.tail_char_count.get(tc, 0) + 1

    def reset(self):
        """重置游戏状态"""
        self.used = set()
        self.chain = []         # 已接龙的成语序列
        self.current_char = None  # 当前需要接的首字
        self.game_over = False
        self.winner = None      # "player" / "computer"
        self.score = 0          # 玩家连续接龙得分

    @property
    def turn_count(self):
        """当前回合数（已接龙成语数）"""
        return len(self.chain)

    def start_game(self, idiom):
        """玩家输入第一个成语开始游戏

        返回: ("ok", None) 或 ("error", 错误信息)
        """
        if len(idiom) != 4:
            return ("error", "请输入四个字的成语")
        if idiom not in self.all_idioms:
            return ("error", "该词不在成语库中")
        self.chain.append(idiom)
        self.used.add(idiom)
        self.current_char = idiom[-1]
        self.score = 1
        return ("ok", None)

    def player_input(self, idiom):
        """玩家输入一个成语

        返回: ("ok", None) 或 ("error", 错误信息) 或 ("lose", None)
        """
        if self.game_over:
            return ("error", "游戏已结束")
        if len(idiom) != 4:
            return ("error", "请输入四个字的成语")
        if idiom[0] != self.current_char:
            return ("error", f"成语必须以「{self.current_char}」开头")
        if idiom in self.used:
            return ("error", "该成语已经用过了")
        if idiom not in self.all_idioms:
            return ("error", "该词不在成语库中")
        # 合法输入
        self.chain.append(idiom)
        self.used.add(idiom)
        self.current_char = idiom[-1]
        self.score += 1
        return ("ok", None)

    def computer_turn(self):
        """电脑回合：从成语库中找匹配的成语

        AI 策略：优先选尾字出现频率低的成语（限制玩家选择）
        返回: ("ok", idiom) 或 ("lose", None)
        """
        if self.game_over:
            return ("lose", None)
        candidates = self.first_char_index.get(self.current_char, [])
        # 排除已用过的
        available = [w for w in candidates if w not in self.used]
        if not available:
            self.game_over = True
            self.winner = "player"
            return ("lose", None)
        # 按尾字出现频率排序（频率低的优先，增加玩家难度）
        available.sort(key=lambda w: self.tail_char_count.get(w[-1], 0))
        chosen = available[0]
        self.chain.append(chosen)
        self.used.add(chosen)
        self.current_char = chosen[-1]
        return ("ok", chosen)

    def player_give_up(self):
        """玩家认输"""
        self.game_over = True
        self.winner = "computer"


class ChengYuJieLongUI(PDFToolBase):
    """成语接龙游戏界面"""

    # 中国风配色
    COLORS = {
        'bg': '#FDF5E6',          # 旧纸色背景
        'accent': '#8B0000',       # 暗红主色
        'gold': '#DAA520',         # 金色
        'text': '#2C1810',         # 深棕文字
        'player': '#1F5FBF',       # 玩家蓝
        'computer': '#C0392B',     # 电脑红
        'highlight': '#FFE4B5',    # 高亮色
        'chain_bg': '#FFFAF0',     # 成语链背景
        'input_bg': '#FFFFFF',     # 输入框背景
    }

    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.game = ChengYuJieLongLogic()
        self.ai_pending_id = None
        self.setup_ui()

    def setup_ui(self):
        """设置界面布局"""
        self.root.title("成语接龙")
        self.root.resizable(False, False)
        font_family = self.current_font[0]

        # 主框架
        main_frame = ttk.Frame(self.root, padding="12")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # ── 顶部信息栏 ──
        info_frame = ttk.Frame(main_frame)
        info_frame.pack(fill=tk.X, pady=(0, 8))

        self.score_var = tk.StringVar(value="得分: 0")
        ttk.Label(info_frame, textvariable=self.score_var,
                  font=(font_family, 12, 'bold'),
                  foreground=self.COLORS['accent']).pack(side=tk.LEFT)

        self.turn_var = tk.StringVar(value="回合: 0")
        ttk.Label(info_frame, textvariable=self.turn_var,
                  font=(font_family, 10),
                  foreground=self.COLORS['text']).pack(side=tk.LEFT, padx=(20, 0))

        ttk.Button(info_frame, text="重新开始", command=self.new_game,
                   ).pack(side=tk.RIGHT)
        ttk.Button(info_frame, text="认输", command=self.on_give_up,
                   ).pack(side=tk.RIGHT, padx=(0, 6))

        # ── 当前提示字 ──
        hint_frame = ttk.Frame(main_frame)
        hint_frame.pack(fill=tk.X, pady=(0, 8))
        self.hint_var = tk.StringVar(value="请输入一个成语开始游戏")
        ttk.Label(hint_frame, textvariable=self.hint_var,
                  font=(font_family, 14, 'bold'),
                  foreground=self.COLORS['gold']).pack()

        # ── 成语链接龙（滚动列表） ──
        chain_frame = ttk.Frame(main_frame)
        chain_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        self.chain_listbox = tk.Listbox(
            chain_frame, font=(font_family, 12),
            bg=self.COLORS['chain_bg'], fg=self.COLORS['text'],
            selectbackground=self.COLORS['highlight'],
            selectforeground=self.COLORS['text'],
            relief=tk.FLAT, borderwidth=1,
            highlightthickness=1, highlightbackground=self.COLORS['gold'],
        )
        chain_scrollbar = ttk.Scrollbar(chain_frame, orient=tk.VERTICAL,
                                        command=self.chain_listbox.yview)
        self.chain_listbox.configure(yscrollcommand=chain_scrollbar.set)
        self.chain_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        chain_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # ── 输入区 ──
        input_frame = ttk.Frame(main_frame)
        input_frame.pack(fill=tk.X)

        ttk.Label(input_frame, text="输入成语:",
                  font=(font_family, 11)).pack(side=tk.LEFT)
        self.input_var = tk.StringVar()
        self.input_entry = ttk.Entry(
            input_frame, textvariable=self.input_var,
            font=(font_family, 14), width=16
        )
        self.input_entry.pack(side=tk.LEFT, padx=(6, 6), fill=tk.X, expand=True)
        self.input_entry.bind('<Return>', self.on_submit)

        ttk.Button(input_frame, text="提交", command=self.on_submit,
                   ).pack(side=tk.LEFT)

        # ── 状态栏 ──
        self.status_var = tk.StringVar(value="")
        ttk.Label(main_frame, textvariable=self.status_var,
                  font=(font_family, 9), foreground='#666666'
                  ).pack(fill=tk.X, pady=(6, 0))

        # 自定义样式
        style = ttk.Style()
        style.configure('Custom.TButton', font=(font_family, 10))

        # 聚焦输入框
        self.input_entry.focus_set()

    # ── 游戏流程 ──

    def new_game(self):
        """重置游戏"""
        self.cancel_ai_pending()
        self.game.reset()
        self.chain_listbox.delete(0, tk.END)
        self.input_var.set("")
        self.hint_var.set("请输入一个成语开始游戏")
        self.score_var.set("得分: 0")
        self.turn_var.set("回合: 0")
        self.status_var.set("")
        self.input_entry.config(state='normal')
        self.input_entry.focus_set()

    def on_submit(self, event=None):
        """处理玩家提交成语"""
        if self.game.game_over:
            return
        idiom = self.input_var.get().strip()
        if not idiom:
            return

        if self.game.turn_count == 0:
            # 第一个成语
            status, err = self.game.start_game(idiom)
            if status == "error":
                self.status_var.set(f"错误: {err}")
                return
            self._add_chain_item(idiom, "player")
            self._update_info()
            self.hint_var.set(f"请接「{self.game.current_char}」字开头的成语")
            self.input_var.set("")
            self.status_var.set("")
            # 电脑回合
            self.schedule_ai_turn()
        else:
            status, err = self.game.player_input(idiom)
            if status == "error":
                self.status_var.set(f"错误: {err}")
                return
            self._add_chain_item(idiom, "player")
            self._update_info()
            self.input_var.set("")
            self.status_var.set("")
            # 电脑回合
            self.schedule_ai_turn()

    def schedule_ai_turn(self):
        """延时执行电脑回合"""
        self.hint_var.set("电脑思考中…")
        self.input_entry.config(state='disabled')
        self.ai_pending_id = self.root.after(800, self.do_ai_turn)

    def do_ai_turn(self):
        """执行电脑接龙"""
        self.ai_pending_id = None
        if self.game.game_over:
            return
        status, idiom = self.game.computer_turn()
        if status == "lose":
            # 电脑接不上，玩家赢
            self._update_info()
            self.hint_var.set("电脑接不上来了！你赢了！")
            self.status_var.set(f"恭喜获胜！共接龙 {self.game.turn_count} 个成语")
            self.game.game_over = True
            self.input_entry.config(state='disabled')
            messagebox.showinfo("游戏结束",
                                f"恭喜！电脑接不上来了！\n共接龙 {self.game.turn_count} 个成语\n得分: {self.game.score}")
            return
        self._add_chain_item(idiom, "computer")
        self._update_info()
        self.hint_var.set(f"请接「{self.game.current_char}」字开头的成语")
        self.input_entry.config(state='normal')
        self.input_entry.focus_set()

    def on_give_up(self):
        """玩家认输"""
        if self.game.game_over or self.game.turn_count == 0:
            return
        self.cancel_ai_pending()
        self.game.player_give_up()
        self._update_info()
        self.hint_var.set("你认输了，游戏结束")
        self.input_entry.config(state='disabled')
        messagebox.showinfo("游戏结束",
                            f"你认输了\n共接龙 {self.game.turn_count} 个成语\n得分: {self.game.score}")

    def cancel_ai_pending(self):
        """取消尚未执行的 AI 延时"""
        if self.ai_pending_id is not None:
            self.root.after_cancel(self.ai_pending_id)
            self.ai_pending_id = None

    # ── 界面更新 ──

    def _add_chain_item(self, idiom, who):
        """向成语链列表添加一项"""
        prefix = "你: " if who == "player" else "电脑: "
        idx = self.game.turn_count
        display = f"{idx}. {prefix}{idiom}"
        self.chain_listbox.insert(tk.END, display)
        # 颜色标记
        color = self.COLORS['player'] if who == "player" else self.COLORS['computer']
        self.chain_listbox.itemconfig(tk.END, fg=color)
        # 自动滚到底部
        self.chain_listbox.see(tk.END)

    def _update_info(self):
        """刷新得分和回合数"""
        self.score_var.set(f"得分: {self.game.score}")
        self.turn_var.set(f"回合: {self.game.turn_count}")


if __name__ == "__main__":
    root = tk.Tk()
    app = ChengYuJieLongUI(root)
    if root.winfo_exists():
        root.mainloop()
