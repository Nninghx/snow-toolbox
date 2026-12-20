from __future__ import annotations

# 禁止生成 Python 字节码缓存文件 (.pyc)，避免运行时在目录中生成额外编译产物
import sys
sys.dont_write_bytecode = True

import os
import subprocess
import importlib.util
from pathlib import Path

class PathUtils:
    """统一管理项目根目录和各工具文件路径。"""
    @staticmethod
    def get_base_dir():
        """返回当前运行环境对应的基础目录。"""
        if getattr(sys, 'frozen', False):
            # 与基类 get_project_root_path() 保持一致，兼容 one-file 及旧版 PyInstaller 布局
            return sys._MEIPASS
        return os.path.dirname(__file__)
    @staticmethod
    def get_tool_path(category, file_name):
        """根据工具分类返回对应的文件路径。
        打包后模式下自动解析为 __pycache__ 中的 .pyc 字节码路径。
        """
        base_dir = PathUtils.get_base_dir()
        category_map = {
            'PDF工具': 'PDF tool-V4',
            '图片工具': 'Picture tool-V4',
            '音频工具': 'Audio tool-V3',
            '视频工具': 'Video tool-V4',
            '文件工具': 'File tool-V3',
            '其他工具': 'Other tool-V3',
            'B站辅助工具': 'Station B tool-V3',
            '计算器工具': 'Calculator tool-V3',
            '数学工具': 'Math-V4',
            '下载工具': 'Download tool-V3',
            '小游戏': 'Mini-games-V3',
            '生活辅助工具': 'Life Assistance-V3',
            '报废淘汰': 'scrap-V0',
            '归档版本': 'Archive version-V0',
        }
        sub_dir = category_map.get(category)
        if category == 'PDF工具' and file_name in (
            'PDF chāi fēn-V4P.py',
            'PDF hé bìng-V4P.py',
            'PDF fǎn zhuǎn yè miàn-V4P.py',
        ):
            py_path = os.path.join(base_dir, 'Official Version - V4 GUI', 'PDF tool-V4', file_name)
        elif sub_dir:
            py_path = os.path.join(base_dir, sub_dir, file_name)
        else:
            py_path = os.path.join(base_dir, file_name)

        # 打包后使用编译后的 .pyc 字节码文件（源码已在打包后被删除）
        if getattr(sys, 'frozen', False):
            return importlib.util.cache_from_source(py_path)
        return py_path

def run_startup_flow():
    """复用 Core 公共基类执行启动前置检查：授权验证、窗口初始化和字体加载。"""
    import tkinter as tk

    base_dir = PathUtils.get_base_dir()
    license_exe = os.path.join(base_dir, 'Core', 'LICENSE.exe')
    prewarm = None
    if os.environ.get('MAIN_APP_AUTHORIZED') != '1' and os.path.exists(license_exe):
        try:
            prewarm = subprocess.Popen(
                [license_exe, '--quiet'],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            prewarm = None

    import flet as ft
    if prewarm is not None:
        try:
            if prewarm.wait(timeout=6) == 0:
                # 授权验证通过后，通知当前进程跳过重复检查；不会写入子工具环境变量
                os.environ['MAIN_APP_AUTHORIZED'] = '1'
        except subprocess.TimeoutExpired:
            # 超时后终止残留的授权预检进程，避免与后续授权检查并发运行
            prewarm.kill()
        except Exception:
            pass

    # 基类文件加载：打包后使用编译后的 .pyc 字节码
    if getattr(sys, 'frozen', False):
        base_py = os.path.join(base_dir, 'Core', 'Public base class.py')
        base_file = importlib.util.cache_from_source(base_py)
    else:
        base_file = Path(__file__).resolve().parent / 'Core' / 'Public base class.py'
    spec = importlib.util.spec_from_file_location('public_base_class', str(base_file))
    base_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base_module)

    root = tk.Tk()
    root.withdraw()
    base = base_module.PDFToolBase(root)

    # 若授权失败或窗口初始化失败，基类会弹出提示并销毁窗口，此处直接中止启动
    if not root.winfo_exists():
        raise RuntimeError("启动前置检查失败：授权或窗口初始化失败")

    # 基类已显式暴露字体族名，直接读取公开属性而非探测内部字段
    font_family = base.font_family
    if not font_family:
        raise RuntimeError("启动前置检查失败：项目自带字体不可用")

    icon_path = base.icon_path
    root.destroy()
    return font_family, icon_path

class ToolLauncher:
    """主启动器界面。

    注意：本类仅在 __main__ 完成 ``import flet as ft`` 之后实例化，构造函数中对
    模块级 ``ft`` 的引用为启动性能的有意取舍（--run-tool 路径不加载 Flet），
    作为模块导入复用时需先自行绑定模块级 ``ft``。
    """
    def __init__(self, font_family, icon_path):
        if not font_family:
            raise RuntimeError("启动器初始化失败：项目自带字体不可用")
        self.icon_path = icon_path
        self.tools = {
            'PDF工具': {
                'PDF拆分（已测试）': 'PDF chāi fēn-V4P.py',
                'PDF合并（已测试）': 'PDF hé bìng-V4P.py',
                'PDF压缩': 'PDF yā suō-V4.py',
                'PDF转Word': 'PDF zhuǎn Word-V4.py',
                'PDF加水印': 'PDF jiā shuǐ yìn-V4.py',
                'PDF转图片': 'PDF zhuǎn tú piàn-V4.py',
                '图片转PDF': 'tú piàn zhuǎn PDF-V4.py',
                'PDF合并为单页': 'PDF hé bìng wéi dān yè-V4.py',
                'PDF删除页面': 'PDF shān chú yè miàn-V4.py',
                'PDF旋转': 'PDF xuán zhuǎn-V4.py',
                'PDF反转页面（已测试）': 'PDF fǎn zhuǎn yè miàn-V4P.py',
                'OCR PDF': 'OCR PDF-V4.py',
                'PDF目录': 'PDF mù lù-V4.py',
                'PDF元数据': 'PDF yuán shù jù-V4.py',
                'PDF自动改文件名': 'PDF zì dòng gǎi wén jiàn míng-V4.py',
                'PDF损坏检测': 'PDF sǔn huài jiǎn cè-V4.py',
                'PDF提取文本': 'PDF tí qǔ wén běn-V4.py',
                'PDF页面提取': 'PDF yè miàn tí qǔ-V4.py',
                'PDF添加页码': 'PDF tiān jiā yè mǎ-V4.py',
                'PDF页面排序': 'PDF yè miàn pái xù-V4.py',
            },
            '图片工具': {
                '九宫格分割': 'tú piàn jiǔ gōng gé fēn gē-V3.py',
                '格式转换': 'tú piàn gé shì zhuǎn huàn-V3.py',
                'ICO转换': 'tú piàn zhuǎn tú biāo-V3.py',
                '图片合成': 'tú piàn hé chéng-V3.py',
                '批量裁剪': 'tú piàn pī liàng cái jiǎn-V3.py',
                '长图滚动视频': 'cháng tú gǔn dòng shì pín-V3.py',
                '图片卡点视频': 'tú piàn kǎ diǎn shì pín-V4.py',
                '图片压缩': 'tú piàn yā suō-V3.py',
                '图片调整大小': 'tú piàn tiáo zhěng dà xiǎo-V3.py',
                '图片加水印': 'tú piàn jiā shuǐ yìn-V3.py',
                '图片旋转翻转': 'tú piàn xuán zhuǎn fān zhuǎn-V3.py',
                '图片颜色调整': 'tú piàn yán sè tiáo zhěng-V3.py',
                '图片添加文字': 'tú piàn tiān jiā wén zì-V3.py',
                '图片批量重命名': 'tú piàn pī liàng chóng mìng míng-V3.py',
                '图片拼接长图': 'tú piàn pīn jiē cháng tú-V3.py',
                '图片马赛克': 'tú piàn mǎ sài kè-V3.py',
                '图片灰度化': 'tú piàn huī dù huà-V3.py',
            },
            '音频工具': {
                '音频提取': 'shì pín yīn pín tí qǔ-V3.py',
                '音频剪辑': 'yīn pín jiǎn jí-V3.py',
                '音频裁剪': 'yīn pín cái jiǎn-V3.py',
                '音频合并': 'yīn pín hé bìng-V3.py',
                '音频格式转换': 'yīn pín gé shì zhuǎn huàn-V3.py',
                '音频倒放': 'yīn pín dào fàng-V3.py',
                '音频分割器': 'yīn pín fēn gē-V3.py',
                '音频变速变调': 'yīn pín biàn sù biàn diào-V3.py',
                '音频降噪': 'yīn pín jiàng zào-V3.py',
                '音频淡入淡出': 'yīn pín dàn rù dàn chū-V3.py',
                '音频归一化': 'yīn pín guī yī huà-V3.py',
                '音频添加静音': 'yīn pín tiān jiā jìng yīn-V3.py',
                '音频音量调节': 'yīn pín yīn liàng tiáo jié-V3.py',
                '音频信息查看': 'yīn pín xìn xī chá kàn-V3.py',
            },
            '视频工具': {
                '视频格式转换': 'shì pín gé shì zhuǎn huàn-V3.py',
                '视频压缩': 'shì pín yā suō-V3.py',
                '视频剪辑': 'shì pín cái jiǎn-V3.py',
                '视频合并': 'shì pín hé bìng-V3.py',
                '视频倒放': 'shì pín dào fàng-V3.py',
                '视频倍速': 'shì pín bèi sù-V3.py',
                '视频播放器': 'shì pín bō fàng qì-V3.py',
                '文字动画视频(测试中)': 'wén zì dòng huà shì pín-V4.py',
                '视频提取帧': 'shì pín tí qǔ zhèng-V3.py',
                '视频转GIF': 'shì pín zhuǎn GIF-V3.py',
                'GIF转视频': 'GIF zhuǎn shì pín-V3.py',
                '视频添加水印': 'shì pín tiān jiā shuǐ yìn-V3.py',
                '视频提取音频': 'shì pín tí qǔ yīn pín-V3.py',
                '视频截图': 'shì pín jié tú-V3.py',
            },
            '文件工具': {
                '目录树生成器': 'wén jiàn mù lù shù shēng chéng qì-V3.py',
                '文件时间修改器': 'wén jiàn shí jiān xiū gǎi qì-V3.py',
                '空文件夹清理': 'kōng wén jiàn jiā qīng lǐ-V3.py',
                '文件批量分类': 'wén jiàn pī liàng fēn lèi-V3.py',
                '文件批量重命名': 'wén jiàn pī liàng chóng mìng míng-V3.py',
                '文件查找重复': 'wén jiàn chá zhǎo chóng fù-V3.py',
                '文件搜索': 'wén jiàn sōu suǒ-V3.py',
                '文件编码检测': 'wén jiàn biān mǎ jiǎn cè-V3.py',
                '文件编码转换': 'wén jiàn biān mǎ zhuǎn huàn-V3.py',
                '文件MD5校验': 'wén jiàn MD5 jiào yàn-V3.py',
                '文件夹加密': 'wén jiàn jiā jiā mì-V3.py',
                '文件空间分析': 'wén jiàn kōng jiān fēn xī-V3.py',
            },
            '其他工具': {
                '数字小写转大写': 'shù zì xiǎo xiě zhuǎn dà xiě-V3.py',
                '长度单位换算': 'cháng dù dān wèi huàn suàn-V3.py',
                '英文大小写转换': 'yīng wén dà xiǎo xiě zhuǎn huàn-V3.py',
                '字符频率分析器': 'zìfú pín lǜ fēn xī-V3.py',
                '内存压缩管理工具': 'nèi cún yā suō guǎn lǐ-V3.py',
                'VX群聊消息发送': 'VX qúnliáo xiāoxi fāsòng.py',
                '密码生成器': 'mì mǎ shēng chéng qì-V3.py',
                'Base64编码解码': 'Base64 biān mǎ jiě mǎ-V3.py',
                'URL编码解码': 'URL biān mǎ jiě mǎ-V3.py',
                'JSON格式化': 'JSON gé shì huà-V3.py',
                '正则表达式测试': 'zhèng zé biǎo dá shì cè shì-V3.py',
                '颜色转换器': 'yán sè zhuǎn huàn qì-V3.py',
                '时间戳转换': 'shí jiān chuō zhuǎn huàn-V3.py',
                '二维码生成器': 'èr wéi mǎ shēng chéng qì-V3.py',
                '二维码识别器': 'èr wéi mǎ shí bié qì-V3.py',
                '文本哈希计算': 'wén běn hā xī jì suàn-V3.py',
                '字数统计器': 'zì shù tǒng jì qì-V3.py',
                '文本对比器': 'wén běn duì bǐ qì-V3.py',
                'HTML实体转换': 'HTML shí tǐ zhuǎn huàn-V3.py',
                '随机数生成器': 'suí jī shù shēng chéng qì-V3.py',
                '文本替换工具': 'wén běn tì huàn gōng jù-V3.py',
                '进制转换器': 'jìn zhì zhuǎn huàn qì-V3.py',
            },
            'B站辅助工具': {
                '封面与表情包图片批量压缩': 'fēng miàn yǔ biǎo qíng bāo tú piàn yā suō-V3.py',
                '带货链接分批处理工具': 'dài huò liàn jiē fēn pī chù lǐ-V3.py',
                '商品链接ID提取': 'shāngpǐn liànjiē ID tíqǔ-V3.py',
                '本地商品图重命名': 'rename_local_product_images.py',
                '讯飞配音自动生成': 'xùn fēi pèi yīn shēng chéng qì-V3.py',
                '视频封面提取': 'shì pín fēng miàn tí qǔ-V3.py',
                '弹幕下载工具': 'dàn mù xià zǎi gōng jù-V3.py',
                '视频信息提取': 'shì pín xìn xī tí qǔ-V3.py',
            },
            '计算器工具': {
                '数学和统计计算器': 'shù xué hé tǒng jì jì suàn qì-V3.py',
                '分数计算器': 'fēn shù jì suàn qì-V3.py',
                '代数计算器': 'dài shù jì suàn qì-V3.py',
                '三角函数计算器': 'sān jiǎo hán shù jì suàn qì-V3.py',
                '二进制计算器': 'èr jìn zhì jì suàn qì-V3.py',
                '体积计算器': 'tǐ jī jì suàn qì-V3.py',
                '多边形面积计算器': 'Duōbiānxíng miànjī.py',
                '表面积计算器': 'biǎo miàn jī  jì suàn qì-V3.py',
                '多边形周长计算器': 'Duobian xing zhouchang.py',
                '圆周率计算器': 'yuán zhōu lǜ jì suàn qì-V3.py',
                '日期计算器': 'rì qī jì suàn qì-V3.py',
                '年龄计算器': 'nián líng jì suàn qì-V3.py',
                'BMI计算器': 'BMI jì suàn qì-V3.py',
                '汇率换算器': 'huì lǜ huàn suàn qì-V3.py',
                '税率计算器': 'shuì lǜ jì suàn qì-V3.py',
                '科学计算器': 'kē xué jì suàn qì-V3.py',
            },
            '数学工具': {
                '九头蛇博弈模拟器': 'jiǔ tóu shé bó yì-V4.py',
                '质数检测器': 'zhì shù jiǎn cè qì-V4.py',
                '斐波那契计算器': 'Fěibōnàqì jì suàn qì-V4.py',
                '方程求解器': 'fāng chéng qiú jiě qì-V4.py',
                '排列组合计算器': 'pái liè zǔ hé jì suàn qì-V4.py',
                '矩阵运算器': 'jǔ zhèn yùn suàn qì-V4.py',
                '最大公约数计算器': 'zuì dà gōng yuē shù jì suàn qì-V4.py',
                '半球切线距离计算器': 'bàn qiú qiē xiàn jù lí jì suàn qì-V4.py',
            },
            '小游戏': {
                '24点小游戏': '24diǎn yóu xì-V3.py',
                '数独小游戏': 'shù dú yóu xì-V3.py',
                '猜数字小游戏': 'cāishùzì yóuxì-V3.py',
                '2048': '2048-V3.py',
                '凹凸拼图游戏': 'āo tū pīn tú yóu xì-V3.py',
                '扫雷': 'sǎo léi yóu xì-V3.py',
                '贪吃蛇小游戏': 'tān chī shé yóu xì-V3.py',
                '黑白棋小游戏': 'hēi bái qí yóu xì-V3.py',
                '象棋小游戏': 'xiàng qí yóu xì-V3.py',
                '国际象棋小游戏': 'guó jì xiàng qí yóu xì-V3.py',
                '跳棋小游戏': 'tiào qí yóu xì-V3.py',
                '五子棋小游戏': 'wǔ zǐ qí yóu xì-V3.py',
                '围棋小游戏': 'wéi qí yóu xì-V3.py',
                '六贯棋小游戏': 'liù guàn qí yóu xì-V3.py',
                '俄罗斯方块小游戏': 'é luó sī fāng kuài yóu xì-V3.py',
                '五彩小泡泡小游戏': 'wǔ cǎi xiǎo pào pào yóu xì-V3.py',
                '九头蛇小游戏': 'jiǔ tóu shé yóu xì-V3.py',
                '连连看小游戏': 'lián lián kàn yóu xì-V3.py',
                '开心消乐小游戏': 'kāi xīn xiāo lè yóu xì-V3.py',
                '井字棋小游戏': 'jǐng zì qí yóu xì-V3.py',
                '斗兽棋小游戏': 'dòu shòu qí yóu xì-V3.py',
                '飞行棋小游戏': 'fēi xíng qí yóu xì-V3.py',
                '打地鼠小游戏': 'dǎ dì shǔ yóu xì-V3.py',
                '跑酷小游戏': 'pǎo kù yóu xì-V3.py',
                '下落跑酷小游戏': 'pà luò pǎo kù yóu xì-V3.py',
                '飞机大战小游戏': 'fēi jī dà zhàn-V3.py',
                '华容道小游戏': 'huá róng dào-V3.py',
                '翻牌记忆小游戏': 'fān pái jì yì-V3.py',
                '修仙小游戏': 'xiū xiān yóu xì-V3.py',
                '数织小游戏': 'shù zhī yóu xì-V3.py',
                '别踩白块小游戏': 'bié cǎi bái kuài-V3.py',
                '迷宫小游戏': 'mí gōng yóu xì-V3.py',
                '军棋小游戏': 'jūn qí yóu xì-V3.py',
                '成语接龙小游戏': 'chéng yǔ jiē lóng-V3.py',
                '推箱子游戏': 'tuī xiāng zi yóu xì-V3.py',
                '蜘蛛纸牌游戏': 'zhī zhū zhǐ pái yóu xì-V3.py',
                '弹球游戏': 'tán qiú yóu xì-V3.py',
                '打字练习游戏': 'dǎ zì liàn xí yóu xì-V3.py',
                '记忆数字游戏': 'jì yì shù zì yóu xì-V3.py',
                '猜拳游戏': 'cāi quán yóu xì-V3.py',
                '接水果游戏': 'jiē shuǐ guǒ yóu xì-V3.py',
                '颜色匹配游戏': 'yán sè pǐ pèi yóu xì-V3.py',
                '数字华容道游戏': 'shù zì huá róng dào yóu xì-V3.py',
                '21点游戏': '21 diǎn yóu xì-V3.py',
                '太空入侵游戏': 'tài kōng rù qīn yóu xì-V3.py',
                '吃豆人游戏': 'chī dòu rén yóu xì-V3.py',
                '拼图游戏': 'pīn tú yóu xì-V3.py',
                '泡泡龙游戏': 'pào pào lóng yóu xì-V3.py',
                '赛车游戏': 'sài chē yóu xì-V3.py',
                '音符连接游戏': 'yīn fú lián jiē yóu xì-V3.py',
                '打砖块游戏': 'dǎ zhuān kuài yóu xì-V3.py',
                '扫雷进阶版游戏': 'sǎo léi jìn jiē bǎn yóu xì-V3.py',
                '猜歌名游戏': 'cāi gē míng yóu xì-V3.py',
                '数独生成器游戏': 'shù dú shēng chéng qì yóu xì-V3.py',
                '反应力测试游戏': 'fǎn yìng lì cè shì yóu xì-V3.py',
                '记忆翻牌进阶游戏': 'jì yì fān pái jìn jiē yóu xì-V3.py',
                '弹珠台游戏': 'tán zhū tái yóu xì-V3.py',
            },
            '下载工具': {
                'huggingface模型下载器': 'Hugging Face mó xíng xià zǎi qì-V3.py',
                'ModelScope 模型下载器': 'ModelScope mó xíng xià zǎi qì-V3.py',
                '图片下载': 'tú piàn xià zǎi-V3.py',
                'Hpoi图片批量下载': 'Hpoi 图片批量下载-V3.py',
                '视频封面下载': 'shì pín fēng miàn xià zǎi-V3.py',
                '批量URL下载': 'pī liàng URL xià zǎi-V3.py',
                '网页图片提取': 'wǎng yè tú piàn tí qǔ-V3.py',
            },
            '生活辅助工具': {
                '路线换乘工具': 'lù xiàn huàn chéng-V3.py',
                '看池监控工具': 'Kan chizi.py',
                '池子表格编辑': 'chí zi biǎo gé biān jí.py',
                '番茄钟工具': 'fān qié zhōng gōng jù-V3.py',
                '倒计时工具': 'dào jì shí gōng jù-V3.py',
                '日历工具': 'rì lì gōng jù-V3.py',
                '记账本工具': 'jì zhàng běn gōng jù-V3.py',
                '待办清单工具': 'dài bàn qīng dān gōng jù-V3.py',
                '喝水提醒工具': 'hē shuǐ tí xǐng gōng jù-V3.py',
            },
            '报废淘汰': {
                '报废-面积计算器': 'miàn jī jì suàn qì-V3.py',
                '报废-周长计算器': 'zhōu cháng jì suàn qì-V3.py',
            },
            '归档版本': {
                'PDF拆分': 'PDF chāi fēn-V3.py',
                'PDF合并': 'PDF hé bìng-V3.py',
                'PDF转图片': 'PDF zhuǎn tú piàn-V3.py',
            }
        }

        # 分类图标映射，用于页面顶部的标签页和工具卡片展示
        self.category_icons = {
            'PDF工具': ft.Icons.PICTURE_AS_PDF,
            '图片工具': ft.Icons.IMAGE,
            '音频工具': ft.Icons.AUDIO_FILE,
            '视频工具': ft.Icons.VIDEOCAM,
            '文件工具': ft.Icons.FOLDER,
            '其他工具': ft.Icons.BUILD,
            'B站辅助工具': ft.Icons.VIDEO_LIBRARY,
            '计算器工具': ft.Icons.CALCULATE,
            '数学工具': ft.Icons.FUNCTIONS,
            '小游戏': ft.Icons.SPORTS_ESPORTS,
            '生活辅助工具': ft.Icons.HEALTH_AND_SAFETY,
            '下载工具': ft.Icons.DOWNLOAD,
            '报废淘汰': ft.Icons.DELETE_OUTLINE,
            '归档版本': ft.Icons.ARCHIVE,
        }

        self.tool_cache = {}
        self.page = None
        self.tools_tabs = None
        self.tools_column = None
        self.search_field = None
        self.status_text = None
        self.stats_text = None
        self.font_family = font_family

    def build(self, page: ft.Page):
        self.page = page
        page.title = "宁宝工具启动器V4"
        page.window.width = 1080
        page.window.height = 720
        page.window.center()
        page.padding = 16
        page.theme_mode = ft.ThemeMode.LIGHT
        page.theme = ft.Theme(font_family=self.font_family)

        # 设置主窗口图标
        page.window.icon = self.icon_path

        # 搜索输入框，用于按工具名或分类名快速筛选
        self.search_field = ft.TextField(
            hint_text="搜索工具...",
            prefix_icon=ft.Icons.SEARCH,
            suffix=ft.IconButton(
                icon=ft.Icons.CLOSE,
                on_click=self.on_search_clear,
                icon_size=18,
            ),
            border_radius=12,
            content_padding=ft.padding.all(10),
            on_change=self.on_search_change,
            expand=True,
            text_size=14,
        )

        # 工具分类标签页，按类别分组显示各类工具
        self.tools_tabs = ft.Tabs(expand=True, on_change=self.on_tab_change)

        # 搜索结果列表，仅在搜索状态下可见，用于展示筛选后的工具卡片
        self.tools_column = ft.Column(spacing=10, scroll=ft.ScrollMode.AUTO, expand=True, visible=False)

        # 状态栏：用于展示当前提示和工具可用状态统计
        self.status_text = ft.Text("就绪", size=13, color=ft.Colors.BLUE_GREY_700)
        self.stats_text = ft.Text(size=13, color=ft.Colors.BLUE_GREY_700)

        page.add(
            ft.Column(
                [
                    # 顶部：软件名称/版本号 + 搜索框 + 操作按钮，全部同一行
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Column(
                                    [
                                        ft.Text(
                                            "宁宝工具集",
                                            size=16,
                                            weight=ft.FontWeight.BOLD,
                                            color=ft.Colors.BLUE_GREY_800,
                                        ),
                                        ft.Text(
                                            "V4.0",
                                            size=11,
                                            color=ft.Colors.BLUE_GREY_500,
                                        ),
                                    ],
                                    spacing=0,
                                    horizontal_alignment=ft.CrossAxisAlignment.START,
                                ),
                                margin=ft.margin.only(right=12),
                            ),
                            ft.Container(
                                content=self.search_field,
                                expand=True,
                            ),
                            ft.Column(
                                [
                                    ft.ElevatedButton("开源协议", on_click=self.on_license_click, icon=ft.Icons.DESCRIPTION),
                                    ft.ElevatedButton("刷新", on_click=self.on_refresh_click, icon=ft.Icons.REFRESH),
                                ],
                                spacing=4,
                            ),
                        ],
                        spacing=8,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                    ft.Divider(thickness=1, opacity=0.3),
                    # 工具标签页：分类菜单固定，卡片区独立滚动
                    self.tools_tabs,
                    # 搜索结果列：固定在页面中部，内容滚动展示匹配结果
                    self.tools_column,
                    # 底部状态栏：显示提示信息和工具统计
                    ft.Container(
                        content=ft.Row(
                            [self.status_text, self.stats_text],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        padding=ft.padding.symmetric(vertical=8, horizontal=12),
                        bgcolor=ft.Colors.BLUE_GREY_50,
                        border_radius=8,
                        border=ft.border.all(1, ft.Colors.GREY_300),
                    ),
                ],
                expand=True,
                spacing=10,
            )
        )

        self.refresh_tools()
        missing_tools = self.check_tools()
        if missing_tools:
            self.show_warning("以下工具未找到：\n\n" + "\n".join(missing_tools))

    def build_tool_tabs(self):
        """构建工具标签页"""
        tabs = []
        for category, tools in self.tools.items():
            controls = []
            for tool_name, file_name in tools.items():
                exists = self.check_tool_exists(category, file_name)
                tool_card = self._create_tool_card(category, tool_name, file_name, exists)
                controls.append(tool_card)

            if not controls:
                controls.append(
                    ft.Text("此分类暂时没有可用工具。", color=ft.Colors.BLUE_GREY_500)
                )

            icon = self.category_icons.get(category, ft.Icons.EXTENSION)
            tabs.append(
                ft.Tab(
                    text=category,
                    icon=icon,
                    content=ft.Column(controls, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                )
            )
        self.tools_tabs.tabs = tabs

    def _create_tool_card(self, category, tool_name, file_name, exists):
        """创建工具卡片"""
        status_chip = ft.Text(
            "可用" if exists else "缺失",
            color=ft.Colors.GREEN if exists else ft.Colors.RED,
            weight=ft.FontWeight.BOLD,
            size=12,
        )
        tool_button = ft.ElevatedButton(
            tool_name,
            on_click=lambda e, c=category, f=file_name: self.run_tool(c, f),
            disabled=not exists,
            expand=True,
            height=40,
        )
        return ft.Container(
            content=ft.Row(
                [tool_button, status_chip],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            padding=ft.padding.all(10),
            border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def filter_tools(self, search_text):
        """过滤工具并显示搜索结果"""
        self.tools_column.controls.clear()

        if not search_text:
            self.tools_column.visible = False
            self.tools_tabs.visible = True
            self.page.update()
            return

        search_lower = search_text.lower()
        found_count = 0

        for category, tools in self.tools.items():
            for tool_name, file_name in tools.items():
                if search_lower in tool_name.lower() or search_lower in category.lower():
                    exists = self.check_tool_exists(category, file_name)
                    card = self._create_tool_card(category, tool_name, file_name, exists)
                    self.tools_column.controls.append(card)
                    found_count += 1

        if found_count == 0:
            self.tools_column.controls.append(
                ft.Text(
                    f"未找到匹配 '{search_text}' 的工具",
                    color=ft.Colors.BLUE_GREY_500,
                    size=14,
                    text_align=ft.TextAlign.CENTER,
                )
            )

        self.tools_column.visible = True
        self.tools_tabs.visible = False
        self.page.update()

    def refresh_tools(self):
        """刷新工具列表"""
        self.build_tool_tabs()
        self.update_stats()
        self.page.update()

    def update_stats(self):
        """更新统计信息"""
        total_tools = sum(len(tools) for tools in self.tools.values())
        available_tools = sum(
            1
            for category, tools in self.tools.items()
            for file_name in tools.values()
            if self.check_tool_exists(category, file_name)
        )
        self.stats_text.value = f"可用: {available_tools}/{total_tools}"

    def show_status(self, message: str, success: bool = True):
        """显示状态消息（Flet 0.28+ 需通过 page.open 展示 SnackBar）"""
        self.status_text.value = message
        self.page.open(ft.SnackBar(
            ft.Text(message),
            bgcolor=ft.Colors.GREEN if success else ft.Colors.RED,
        ))
        self.page.update()

    def on_search_change(self, e):
        """搜索框内容变化事件"""
        self.filter_tools(self.search_field.value)

    def on_search_clear(self, e):
        """清除搜索"""
        self.search_field.value = ""
        self.filter_tools("")

    def on_tab_change(self, e):
        """标签页切换事件"""
        if self.search_field.value:
            self.search_field.value = ""
            self.filter_tools("")

    def on_refresh_click(self, event=None):
        """刷新按钮点击事件"""
        self.tool_cache.clear()
        self.build_tool_tabs()
        if self.search_field.value:
            self.filter_tools(self.search_field.value)
        self.update_stats()
        self.show_status(f"刷新完成 - {self.stats_text.value}")

    def on_license_click(self, event=None):
        """打开软件开源协议文件"""
        try:
            license_path = os.path.join(PathUtils.get_base_dir(), 'Core', 'LICENSE.txt')
            if not os.path.exists(license_path):
                self.show_status("未找到开源协议文件：Core/LICENSE.txt", success=False)
                return

            if sys.platform == 'win32':
                os.startfile(license_path)
                self.show_status("已打开软件开源协议")
            else:
                self.show_status("当前平台不支持自动打开协议文件", success=False)
        except Exception as e:
            self.show_status(f"打开协议失败：{e}", success=False)

    def check_tools(self):
        """检查缺失的工具"""
        missing_tools = []
        for category, tools in self.tools.items():
            for tool_name, file_name in tools.items():
                if not self.check_tool_exists(category, file_name):
                    missing_tools.append(f"{category} - {tool_name} ({file_name})")
        return missing_tools

    def show_warning(self, message: str):
        """显示警告对话框（Flet 0.28+ 需通过 page.open 展示并持有引用以便关闭）"""
        self._warning_dialog = ft.AlertDialog(
            title=ft.Text("工具缺失"),
            content=ft.Text(message),
            actions=[ft.TextButton("关闭", on_click=lambda e: self.close_dialog())],
        )
        self.page.open(self._warning_dialog)

    def close_dialog(self, event=None):
        """关闭对话框"""
        if getattr(self, '_warning_dialog', None):
            self.page.close(self._warning_dialog)

    def check_tool_exists(self, category, file_name):
        """检查工具文件是否可用。打包后检查 .pyc 字节码文件。"""
        cache_key = (category, file_name)
        if cache_key in self.tool_cache:
            return self.tool_cache[cache_key]

        tool_path = PathUtils.get_tool_path(category, file_name)
        exists = os.path.exists(tool_path)

        self.tool_cache[cache_key] = exists
        return exists

    def run_tool(self, category, file_name):
        """启动指定工具，并在当前进程中标记已授权状态。"""
        try:
            tool_path = PathUtils.get_tool_path(category, file_name)
            if not os.path.exists(tool_path):
                raise FileNotFoundError(f"找不到工具文件：{file_name}")

            # 显示名称始终基于原始 .py 文件名，去掉扩展名
            tool_display = file_name.rsplit('.', 1)[0]

            env = os.environ.copy()
            env['MAIN_APP_AUTHORIZED'] = '1'

            if getattr(sys, 'frozen', False):
                subprocess.Popen(
                    [sys.executable, '--run-tool', category, file_name],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                subprocess.Popen([sys.executable, tool_path], env=env)

            self.show_status(f"已启动：{tool_display}")
        except Exception as e:
            self.show_status(f"启动失败：{e}", success=False)


if __name__ == "__main__":
    # 处理 --run-tool 参数：由主程序在新实例中启动子工具，避免重复初始化启动器界面
    if len(sys.argv) >= 4 and sys.argv[1] == '--run-tool':
        category = sys.argv[2]
        file_name = sys.argv[3]
        tool_path = PathUtils.get_tool_path(category, file_name)
        if os.path.exists(tool_path):
            import runpy
            # 未继承主程序授权标记时先执行授权预检，防止绕过 LICENSE 验证直接运行工具
            if os.environ.get('MAIN_APP_AUTHORIZED') != '1':
                license_exe = os.path.join(PathUtils.get_base_dir(), 'Core', 'LICENSE.exe')
                try:
                    result = subprocess.run(
                        [license_exe, '--quiet'],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                    )
                    authorized = result.returncode == 0
                except Exception:
                    authorized = False
                if not authorized:
                    print("授权验证失败，拒绝启动工具")
                    sys.exit(1)
            os.environ['MAIN_APP_AUTHORIZED'] = '1'
            try:
                runpy.run_path(tool_path, run_name='__main__')
            except Exception as e:
                try:
                    import tkinter as tk
                    from tkinter import messagebox
                    root = tk.Tk()
                    root.withdraw()
                    messagebox.showerror("启动失败", f"工具启动失败：{e}")
                    root.destroy()
                except Exception as tk_err:
                    print(f"工具启动失败：{e}，显示错误对话框失败：{tk_err}")
        else:
            print(f"找不到工具文件：{tool_path}")
        sys.exit(0)

    try:
        font_family, icon_path = run_startup_flow()
    except (RuntimeError, FileNotFoundError, OSError) as e:
        print(f"启动失败：{e}")
        sys.exit(1)

    import flet as ft
    launcher = ToolLauncher(font_family, icon_path)
    ft.app(target=launcher.build)
