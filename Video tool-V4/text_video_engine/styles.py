"""
视觉风格系统 — 文字动画视频生成器。

定义 Style 数据类、12 个预设风格（STYLES_PRESET）、
风格查询函数 get_style 与分辨率计算函数 get_resolution。

所有颜色均为 RGB 元组（渲染器负责转换 BGR）。
font_path 为相对项目根的路径字符串，渲染器在运行时解析为绝对路径。

目标运行环境：Python 3.10+。
"""

from dataclasses import dataclass
from typing import Optional

# 项目内置字体路径（相对项目根，渲染器运行时解析）
FONT_PATH = "Image/AlibabaPuHuiTi-3-55-RegularL3.ttf"

# 分辨率名称 → 短边像素数
RESOLUTIONS = {"720p": 720, "1080p": 1080, "1440p": 1440, "4K": 2160}

# 画面比例 → (宽比, 高比)
ASPECT_RATIOS = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "4:3": (4, 3),
    "3:4": (3, 4),
    "1:1": (1, 1),
    "4:5": (4, 5),
    "21:9": (21, 9),
}


@dataclass
class Style:
    """视觉风格预设。"""
    name: str
    bg_color: tuple[int, int, int]         # RGB
    text_color: tuple[int, int, int]       # RGB
    accent_color: tuple[int, int, int]     # RGB
    secondary_color: tuple[int, int, int]  # RGB
    font_path: str                         # 字体文件路径（绝对或相对项目根）
    font_size_base: int                    # 基准字号 px
    font_bold_path: Optional[str] = None   # 粗体字体路径
    bg_type: str = "solid"                 # solid / gradient / texture
    vignette: float = 0.0                  # 暗角强度 0~1


def get_resolution(ratio: str, res: str) -> tuple[int, int]:
    """根据画面比和分辨率名称计算实际像素宽高。

    分辨率名称指的是短边像素数。
    例如 "16:9" + "1080p" → (1920, 1080)
         "9:16" + "1080p" → (1080, 1920)
         "1:1" + "1080p" → (1080, 1080)
    """
    base = RESOLUTIONS.get(res, 1080)
    w_ratio, h_ratio = ASPECT_RATIOS.get(ratio, (16, 9))
    if w_ratio >= h_ratio:
        height = base
        width = int(base * w_ratio / h_ratio)
    else:
        width = base
        height = int(base * h_ratio / w_ratio)
    # 确保宽高为偶数（视频编码要求）
    width = width if width % 2 == 0 else width + 1
    height = height if height % 2 == 0 else height + 1
    return (width, height)


# 12 个预设风格
STYLES_PRESET: dict[str, Style] = {
    "极简白": Style(
        name="极简白",
        bg_color=(255, 255, 255),
        text_color=(30, 30, 30),
        accent_color=(0, 122, 255),
        secondary_color=(142, 142, 147),
        font_path=FONT_PATH,
        font_size_base=48,
        bg_type="solid",
        vignette=0.0,
    ),
    "深色专业": Style(
        name="深色专业",
        bg_color=(24, 24, 28),
        text_color=(240, 240, 240),
        accent_color=(10, 132, 255),
        secondary_color=(152, 152, 157),
        font_path=FONT_PATH,
        font_size_base=48,
        bg_type="solid",
        vignette=0.3,
    ),
    "暖色文艺": Style(
        name="暖色文艺",
        bg_color=(255, 248, 240),
        text_color=(60, 40, 20),
        accent_color=(210, 105, 30),
        secondary_color=(160, 120, 80),
        font_path=FONT_PATH,
        font_size_base=46,
        bg_type="gradient",
        vignette=0.2,
    ),
    "科技感蓝": Style(
        name="科技感蓝",
        bg_color=(10, 15, 30),
        text_color=(0, 220, 255),
        accent_color=(0, 255, 136),
        secondary_color=(80, 120, 200),
        font_path=FONT_PATH,
        font_size_base=44,
        bg_type="gradient",
        vignette=0.4,
    ),
    "渐变紫": Style(
        name="渐变紫",
        bg_color=(45, 20, 80),
        text_color=(240, 220, 255),
        accent_color=(180, 100, 255),
        secondary_color=(120, 80, 200),
        font_path=FONT_PATH,
        font_size_base=48,
        bg_type="gradient",
        vignette=0.3,
    ),
    "新闻播报": Style(
        name="新闻播报",
        bg_color=(20, 30, 60),
        text_color=(255, 255, 255),
        accent_color=(220, 50, 50),
        secondary_color=(200, 200, 200),
        font_path=FONT_PATH,
        font_size_base=52,
        bg_type="solid",
        vignette=0.1,
    ),
    "手写风": Style(
        name="手写风",
        bg_color=(255, 252, 245),
        text_color=(50, 50, 50),
        accent_color=(255, 100, 50),
        secondary_color=(150, 130, 100),
        font_path=FONT_PATH,
        font_size_base=44,
        bg_type="texture",
        vignette=0.15,
    ),
    "暗夜荧光": Style(
        name="暗夜荧光",
        bg_color=(5, 5, 15),
        text_color=(57, 255, 20),
        accent_color=(255, 0, 255),
        secondary_color=(0, 200, 200),
        font_path=FONT_PATH,
        font_size_base=46,
        bg_type="solid",
        vignette=0.5,
    ),
    "清新绿": Style(
        name="清新绿",
        bg_color=(240, 255, 240),
        text_color=(20, 60, 20),
        accent_color=(34, 139, 34),
        secondary_color=(100, 160, 100),
        font_path=FONT_PATH,
        font_size_base=48,
        bg_type="gradient",
        vignette=0.1,
    ),
    "商务灰": Style(
        name="商务灰",
        bg_color=(245, 245, 245),
        text_color=(40, 40, 40),
        accent_color=(0, 100, 180),
        secondary_color=(120, 120, 120),
        font_path=FONT_PATH,
        font_size_base=46,
        bg_type="solid",
        vignette=0.05,
    ),
    "学术风": Style(
        name="学术风",
        bg_color=(255, 255, 250),
        text_color=(25, 25, 50),
        accent_color=(139, 0, 0),
        secondary_color=(100, 100, 120),
        font_path=FONT_PATH,
        font_size_base=44,
        bg_type="solid",
        vignette=0.0,
    ),
    "赛博朋克": Style(
        name="赛博朋克",
        bg_color=(10, 0, 20),
        text_color=(255, 0, 100),
        accent_color=(0, 255, 255),
        secondary_color=(255, 200, 0),
        font_path=FONT_PATH,
        font_size_base=50,
        bg_type="gradient",
        vignette=0.6,
    ),
}


def get_style(name: str) -> Style:
    """按名称获取风格预设，未找到时返回'极简白'"""
    return STYLES_PRESET.get(name, STYLES_PRESET["极简白"])
