"""
动画部品系统 — 文字动画视频生成器。

提供 30 个动画部品（7 大类），以及全局注册表、名称查找、随机组合函数。
渲染器通过 get_animation(name) 获取部品实例并调用 render()。

目标运行环境：Python 3.10+。
"""

import os
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'threads;1'

import random
import math
import numpy as np
import cv2
from abc import ABC, abstractmethod
from typing import Optional

from .styles import Style
from .timeline import TimelineSegment, Timeline


# ======================================================================
# 注册表 & 基类
# ======================================================================

ANIMATION_REGISTRY: dict[str, list[type]] = {}
_NAME_LOOKUP: dict[str, type] = {}


def register_animation(category: str):
    """装饰器：注册动画部品到全局表"""
    def decorator(cls):
        cls.category = category
        ANIMATION_REGISTRY.setdefault(category, []).append(cls)
        _NAME_LOOKUP[cls.name] = cls
        return cls
    return decorator


def get_animation(name: str) -> Optional[type]:
    """按名称查找已注册的动画部品类"""
    return _NAME_LOOKUP.get(name)


class AnimationBase(ABC):
    name: str = ""
    category: str = ""
    tags: list[str] = []

    @abstractmethod
    def render(self, frame: np.ndarray, text: str, progress: float,
               params: dict, style: Style) -> np.ndarray:
        """渲染一帧，返回修改后的 frame。"""
        pass


# ======================================================================
# 辅助函数
# ======================================================================

def _ease_out(t: float) -> float:
    """缓出 cubic"""
    return 1.0 - (1.0 - t) ** 3


def _scale_frame(frame: np.ndarray, scale: float) -> np.ndarray:
    """以中心为锚点缩放 BGRA/BGR frame"""
    if abs(scale - 1.0) < 0.001:
        return frame
    h, w = frame.shape[:2]
    new_w, new_h = int(w * scale), int(h * scale)
    if new_w < 1 or new_h < 1:
        return np.zeros_like(frame)
    scaled = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    # 居中裁切/粘贴回原尺寸
    result = np.zeros_like(frame)
    y_off = (h - new_h) // 2
    x_off = (w - new_w) // 2
    if scale <= 1.0:
        result[max(0, y_off):max(0, y_off) + new_h,
               max(0, x_off):max(0, x_off) + new_w] = scaled
    else:
        sy = max(0, -y_off)
        sx = max(0, -x_off)
        ey = min(new_h, h + sy)
        ex = min(new_w, w + sx)
        result[max(0, y_off):max(0, y_off) + (ey - sy),
               max(0, x_off):max(0, x_off) + (ex - sx)] = scaled[sy:ey, sx:ex]
    return result


def _translate_frame(frame: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """平移 frame，超出区域填充透明/黑色"""
    h, w = frame.shape[:2]
    if dx == 0 and dy == 0:
        return frame
    M = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(frame, M, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))


# ======================================================================
# 1. Layout (5)
# ======================================================================

@register_animation("layout")
class CenterLayout(AnimationBase):
    name = "居中布局"
    tags = ["简洁", "专业", "活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (w - tw) // 2
        y = (h - th) // 2
        color = (*style.text_color, int(255 * progress))
        draw.text((x, y), text, font=font, fill=color)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@register_animation("layout")
class BottomSubtitleLayout(AnimationBase):
    name = "底部字幕"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (w - tw) // 2
        y = int(h * 0.85) - th
        color = (*style.text_color, int(255 * progress))
        draw.text((x, y), text, font=font, fill=color)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@register_animation("layout")
class TopTitleLayout(AnimationBase):
    name = "顶部标题"
    tags = ["专业", "活泼"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (w - tw) // 2
        y = int(h * 0.10)
        color = (*style.text_color, int(255 * progress))
        draw.text((x, y), text, font=font, fill=color)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@register_animation("layout")
class LeftAlignLayout(AnimationBase):
    name = "左侧对齐"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        bbox = draw.textbbox((0, 0), text, font=font)
        th = bbox[3] - bbox[1]
        x = int(w * 0.10)
        y = (h - th) // 2
        color = (*style.text_color, int(255 * progress))
        draw.text((x, y), text, font=font, fill=color)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@register_animation("layout")
class StackLinesLayout(AnimationBase):
    name = "逐行堆叠"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw, ImageFont
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        lines = text.split('\n') if '\n' in text else [text]
        # 计算行高
        bbox = draw.textbbox((0, 0), "测", font=font)
        line_h = int((bbox[3] - bbox[1]) * 1.4)
        total_h = line_h * len(lines)
        y_start = (h - total_h) // 2
        color = (*style.text_color, int(255 * progress))
        for i, line in enumerate(lines):
            bbox = draw.textbbox((0, 0), line, font=font)
            tw = bbox[2] - bbox[0]
            x = (w - tw) // 2
            draw.text((x, y_start + i * line_h), line, font=font, fill=color)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


# ======================================================================
# 2. Enter (5)
# ======================================================================

@register_animation("enter")
class FadeIn(AnimationBase):
    name = "淡入"
    tags = ["简洁", "专业", "活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        result = frame.copy()
        alpha = int(255 * progress)
        if frame.shape[2] == 4:
            result[:, :, 3] = np.minimum(frame[:, :, 3], alpha)
        return result


@register_animation("enter")
class SlideFromLeft(AnimationBase):
    name = "从左滑入"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        w = frame.shape[1]
        ease = _ease_out(progress)
        dx = int(-w * (1.0 - ease))
        return _translate_frame(frame, dx, 0)


@register_animation("enter")
class Typewriter(AnimationBase):
    name = "打字机"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        if not text:
            return frame
        char_count = int(len(text) * progress)
        if char_count >= len(text):
            return frame
        # 遮罩右侧未显示部分
        h, w = frame.shape[:2]
        result = frame.copy()
        if char_count == 0:
            result[:, :, 3] = 0
        else:
            ratio = char_count / len(text)
            reveal_x = int(w * ratio)
            result[:, reveal_x:, 3] = 0
        return result


@register_animation("enter")
class ScaleIn(AnimationBase):
    name = "缩放出现"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        ease = _ease_out(progress)
        scale = 0.3 + 0.7 * ease
        result = _scale_frame(frame, scale)
        # alpha 淡入
        if result.shape[2] == 4:
            alpha_factor = progress
            result[:, :, 3] = (result[:, :, 3] * alpha_factor).astype(np.uint8)
        return result


@register_animation("enter")
class RiseFromBottom(AnimationBase):
    name = "从下方升起"
    tags = ["专业", "活泼"]

    def render(self, frame, text, progress, params, style):
        h = frame.shape[0]
        ease = _ease_out(progress)
        dy = int((h // 3) * (1.0 - ease))
        return _translate_frame(frame, 0, dy)


# ======================================================================
# 3. Exit (5)
# ======================================================================

@register_animation("exit")
class FadeOut(AnimationBase):
    name = "淡出"
    tags = ["简洁", "专业", "活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        result = frame.copy()
        alpha = int(255 * (1.0 - progress))
        if frame.shape[2] == 4:
            result[:, :, 3] = np.minimum(frame[:, :, 3], alpha)
        return result


@register_animation("exit")
class SlideToRight(AnimationBase):
    name = "向右滑出"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        w = frame.shape[1]
        ease = _ease_out(progress)
        dx = int(w * ease)
        return _translate_frame(frame, dx, 0)


@register_animation("exit")
class ScaleOut(AnimationBase):
    name = "缩小消失"
    tags = ["简洁", "活泼"]

    def render(self, frame, text, progress, params, style):
        scale = 1.0 - 0.8 * progress  # 1.0 → 0.2
        result = _scale_frame(frame, max(scale, 0.05))
        if result.shape[2] == 4:
            alpha_factor = 1.0 - progress
            result[:, :, 3] = (result[:, :, 3] * alpha_factor).astype(np.uint8)
        return result


@register_animation("exit")
class FloatUp(AnimationBase):
    name = "向上飘散"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        h = frame.shape[0]
        ease = _ease_out(progress)
        dy = int(-(h // 4) * ease)
        scale = 1.0 - 0.2 * progress
        result = _scale_frame(frame, max(scale, 0.1))
        result = _translate_frame(result, 0, dy)
        if result.shape[2] == 4:
            alpha_factor = 1.0 - progress
            result[:, :, 3] = (result[:, :, 3] * alpha_factor).astype(np.uint8)
        return result


@register_animation("exit")
class BlurDissolve(AnimationBase):
    name = "模糊消散"
    tags = ["炫技"]

    def render(self, frame, text, progress, params, style):
        ksize = int(progress * 21) | 1  # 确保奇数
        if ksize >= 3:
            result = cv2.GaussianBlur(frame, (ksize, ksize), 0)
        else:
            result = frame.copy()
        if result.shape[2] == 4:
            alpha_factor = 1.0 - progress
            result[:, :, 3] = (result[:, :, 3] * alpha_factor).astype(np.uint8)
        return result


# ======================================================================
# 4. Hold (3)
# ======================================================================

@register_animation("hold")
class StaticHold(AnimationBase):
    name = "静止"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        return frame


@register_animation("hold")
class BreathingHold(AnimationBase):
    name = "轻微呼吸"
    tags = ["专业", "活泼"]

    def render(self, frame, text, progress, params, style):
        scale = 1.0 + 0.02 * math.sin(progress * 2 * math.pi)
        return _scale_frame(frame, scale)


@register_animation("hold")
class CursorBlink(AnimationBase):
    name = "光标闪烁"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        if math.sin(progress * 2 * math.pi) <= 0:
            return frame
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        if font and text:
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            x = (w - tw) // 2 + tw + 4
            y = (h - (bbox[3] - bbox[1])) // 2
            cursor_h = bbox[3] - bbox[1]
            color = (*style.text_color, 255)
            draw.line([(x, y), (x, y + cursor_h)], fill=color, width=2)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


# ======================================================================
# 5. Emphasis (3)
# ======================================================================

@register_animation("emphasis")
class ScaleColorEmphasis(AnimationBase):
    name = "放大变色"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        scale = 1.0 + 0.3 * progress
        result = _scale_frame(frame, scale)
        # 向 accent_color 偏移
        if result.shape[2] == 4 and progress > 0:
            accent_bgr = style.accent_color[::-1]  # RGB→BGR
            blend = progress * 0.6
            for c in range(3):
                result[:, :, c] = np.clip(
                    result[:, :, c] * (1 - blend) + accent_bgr[c] * blend,
                    0, 255
                ).astype(np.uint8)
        return result


@register_animation("emphasis")
class UnderlineEmphasis(AnimationBase):
    name = "下划线划过"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        from PIL import Image, ImageDraw
        h, w = frame.shape[:2]
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        font = params.get("font")
        if font and text:
            bbox = draw.textbbox((0, 0), text, font=font)
            tw = bbox[2] - bbox[0]
            line_len = int(tw * progress)
            x_start = (w - tw) // 2
            y_bottom = (h + bbox[3] - bbox[1]) // 2 + 4
            color = (*style.accent_color, 255)
            draw.line([(x_start, y_bottom), (x_start + line_len, y_bottom)],
                      fill=color, width=3)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)


@register_animation("emphasis")
class GlowEmphasis(AnimationBase):
    name = "发光效果"
    tags = ["炫技"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        # 创建发光层
        glow = np.zeros_like(frame)
        accent_bgr = (*style.accent_color[::-1], 255)
        glow[:, :] = accent_bgr
        # 使用原帧 alpha 作为蒙版
        mask = frame[:, :, 3:4].astype(np.float32) / 255.0
        glow = (glow * mask).astype(np.uint8)
        # 模糊发光层
        ksize = max(3, int(21 * progress) | 1)
        glow_blur = cv2.GaussianBlur(glow, (ksize, ksize), 0)
        glow_alpha = cv2.GaussianBlur(frame[:, :, 3], (ksize, ksize), 0)
        # 合成：发光层 + 原帧
        result = frame.copy()
        glow_intensity = progress * 0.7
        for c in range(3):
            result[:, :, c] = np.clip(
                frame[:, :, c] * (1 - glow_intensity * mask[:, :, 0]) +
                glow_blur[:, :, c] * glow_intensity,
                0, 255
            ).astype(np.uint8)
        result[:, :, 3] = np.maximum(frame[:, :, 3], glow_alpha)
        return result


# ======================================================================
# 6. Background (5)
# ======================================================================

@register_animation("background")
class SolidBackground(AnimationBase):
    name = "纯色"
    tags = ["简洁", "专业"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        bg_bgr = style.bg_color[::-1]  # RGB→BGR
        frame[:] = (*bg_bgr,)
        return frame


@register_animation("background")
class LinearGradientBackground(AnimationBase):
    name = "线性渐变"
    tags = ["专业", "活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        top = np.array(style.bg_color[::-1], dtype=np.float32)
        bottom = np.array(style.secondary_color[::-1], dtype=np.float32)
        gradient = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        for c in range(3):
            frame[:, :, c] = (top[c] * (1 - gradient) + bottom[c] * gradient).astype(np.uint8)
        return frame


@register_animation("background")
class RadialGradientBackground(AnimationBase):
    name = "径向渐变"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        center_bgr = np.array(style.accent_color[::-1], dtype=np.float32)
        edge_bgr = np.array(style.bg_color[::-1], dtype=np.float32)
        Y, X = np.mgrid[0:h, 0:w]
        cx, cy = w / 2.0, h / 2.0
        dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
        max_dist = math.sqrt(cx ** 2 + cy ** 2)
        t = np.clip(dist / max_dist, 0, 1).astype(np.float32)
        for c in range(3):
            frame[:, :, c] = (center_bgr[c] * (1 - t) + edge_bgr[c] * t).astype(np.uint8)
        return frame


@register_animation("background")
class VignetteBackground(AnimationBase):
    name = "暗角"
    tags = ["专业", "炫技"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        bg_bgr = style.bg_color[::-1]
        frame[:] = (*bg_bgr,)
        # 暗角
        vig_strength = style.vignette * progress
        if vig_strength > 0:
            Y, X = np.mgrid[0:h, 0:w]
            cx, cy = w / 2.0, h / 2.0
            dist = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
            max_dist = math.sqrt(cx ** 2 + cy ** 2)
            vignette_mask = 1.0 - vig_strength * (dist / max_dist) ** 2
            vignette_mask = np.clip(vignette_mask, 0, 1)[:, :, None]
            frame = (frame.astype(np.float32) * vignette_mask).astype(np.uint8)
        return frame


@register_animation("background")
class ParticleBackground(AnimationBase):
    name = "微粒子"
    tags = ["炫技"]

    def render(self, frame, text, progress, params, style):
        h, w = frame.shape[:2]
        bg_bgr = style.bg_color[::-1]
        frame[:] = (*bg_bgr,)
        # 使用 progress 作为时间种子生成粒子
        rng = np.random.RandomState(int(progress * 1000))
        n_particles = 40
        accent_bgr = style.accent_color[::-1]
        for _ in range(n_particles):
            px = rng.randint(0, w)
            py = rng.randint(0, h)
            radius = rng.randint(1, 4)
            alpha_p = rng.uniform(0.3, 0.8)
            color = tuple(int(c * alpha_p + b * (1 - alpha_p))
                          for c, b in zip(accent_bgr, bg_bgr))
            cv2.circle(frame, (px, py), radius, color, -1, cv2.LINE_AA)
        return frame


# ======================================================================
# 7. Transition (4)
# ======================================================================

@register_animation("transition")
class CutTransition(AnimationBase):
    name = "直切"
    tags = ["简洁", "专业", "活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        next_frame = params.get("next_frame")
        if next_frame is None:
            return frame
        if progress < 0.5:
            return frame
        return next_frame


@register_animation("transition")
class BlackFadeTransition(AnimationBase):
    name = "黑场过渡"
    tags = ["专业"]

    def render(self, frame, text, progress, params, style):
        next_frame = params.get("next_frame")
        if next_frame is None:
            return frame
        if progress < 0.5:
            # 淡入黑
            alpha = 1.0 - progress * 2.0
            return (frame.astype(np.float32) * alpha).astype(np.uint8)
        else:
            # 从黑淡出
            alpha = (progress - 0.5) * 2.0
            return (next_frame.astype(np.float32) * alpha).astype(np.uint8)


@register_animation("transition")
class WhiteFlashTransition(AnimationBase):
    name = "白闪"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        next_frame = params.get("next_frame")
        if next_frame is None:
            return frame
        if progress < 0.5:
            alpha = progress * 2.0
            white = np.full_like(frame, 255)
            return (frame.astype(np.float32) * (1 - alpha) +
                    white.astype(np.float32) * alpha).astype(np.uint8)
        else:
            alpha = (progress - 0.5) * 2.0
            white = np.full_like(next_frame, 255)
            return (white.astype(np.float32) * (1 - alpha) +
                    next_frame.astype(np.float32) * alpha).astype(np.uint8)


@register_animation("transition")
class WipeTransition(AnimationBase):
    name = "滑动擦除"
    tags = ["活泼", "炫技"]

    def render(self, frame, text, progress, params, style):
        next_frame = params.get("next_frame")
        if next_frame is None:
            return frame
        h, w = frame.shape[:2]
        split_x = int(w * progress)
        result = frame.copy()
        if split_x > 0:
            result[:, :split_x] = next_frame[:, :split_x]
        return result


# ======================================================================
# 随机组合函数
# ======================================================================

def randomize_segment(segment: TimelineSegment, mood: str,
                      rng: random.Random) -> TimelineSegment:
    """为单段随机选择部品组合，不修改 locked 段"""
    if segment.locked:
        return segment
    category_field_map = {
        "layout": "layout",
        "enter": "enter",
        "hold": "hold",
        "exit": "exit",
        "emphasis": "decoration",
        "background": "background",
        "transition": "transition",
    }
    for category, field_name in category_field_map.items():
        pool = [cls for cls in ANIMATION_REGISTRY.get(category, [])
                if mood == "全部" or mood in cls.tags]
        if pool:
            setattr(segment, field_name, rng.choice(pool).name)
    return segment


def randomize_all(timeline, mood: str) -> Timeline:
    """全部段随机（跳过 locked）"""
    rng = random.Random(timeline.seed)
    for seg in timeline.segments:
        if not seg.locked:
            randomize_segment(seg, mood, rng)
    return timeline
