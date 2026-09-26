"""帧渲染引擎 — Pillow 文字绘制 + OpenCV 帧合成"""

import os
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'threads;1'

import numpy as np
import cv2
from pathlib import Path
from typing import Generator, Optional, Callable
from PIL import Image, ImageDraw, ImageFont

from .timeline import Timeline, TimelineSegment, WordTiming
from .styles import Style, get_resolution
from .animations import get_animation, ANIMATION_REGISTRY


class FrameRenderer:
    """逐帧渲染引擎"""

    def __init__(self, timeline: Timeline, style: Style,
                 width: int, height: int, fps: int = None,
                 project_root: str = None):
        self.timeline = timeline
        self.style = style
        self.width = width
        self.height = height
        self.fps = fps or timeline.fps
        self.project_root = Path(project_root) if project_root else Path.cwd()
        self._font_cache: dict[tuple, ImageFont.FreeTypeFont] = {}
        self._bg_cache: Optional[np.ndarray] = None
        self._bg_cache_key: Optional[str] = None
        # Pre-instantiate animation objects
        self._anim_cache: dict[str, object] = {}

    @property
    def total_frames(self) -> int:
        return int(self.timeline.total_duration * self.fps)

    def _get_anim(self, name: str):
        """获取或创建动画部品实例"""
        if name not in self._anim_cache:
            cls = get_animation(name)
            if cls:
                self._anim_cache[name] = cls()
            else:
                return None
        return self._anim_cache.get(name)

    def _get_font(self, size: int = None, bold: bool = False) -> ImageFont.FreeTypeFont:
        """获取缓存的字体对象"""
        size = size or self.style.font_size_base
        font_path = self.style.font_bold_path if bold and self.style.font_bold_path else self.style.font_path
        # Resolve relative path
        if not os.path.isabs(font_path):
            font_path = str(self.project_root / font_path)
        key = (font_path, size)
        if key not in self._font_cache:
            self._font_cache[key] = ImageFont.truetype(font_path, size)
        return self._font_cache[key]

    # ------------------------------------------------------------------
    # Core render_frame
    # ------------------------------------------------------------------

    def render_frame(self, t: float) -> np.ndarray:
        """渲染指定时间的单帧，返回 BGR numpy array (height, width, 3)"""
        # 1. Background layer
        bg = self._render_background(t)

        # 2. Text layer (BGRA transparent)
        text_layer = self._render_text_layer(t)

        # 3. Composite text onto background
        frame = self._composite_layers(bg, text_layer)

        # 4. Apply transition effects
        frame = self._apply_transition(frame, t)

        return frame

    def render_frame_rgba(self, t: float) -> np.ndarray:
        """渲染透明背景版本 (BGRA)，用于 PNG 序列导出"""
        text_layer = self._render_text_layer(t)
        return text_layer

    def render_all(self, progress_cb: Optional[Callable[[int, int], None]] = None) -> Generator[np.ndarray, None, None]:
        """逐帧生成器，用于导出。每帧 yield BGR numpy array。"""
        for i in range(self.total_frames):
            t = i / self.fps
            frame = self.render_frame(t)
            yield frame
            if progress_cb:
                progress_cb(i, self.total_frames)

    # ------------------------------------------------------------------
    # Background Rendering
    # ------------------------------------------------------------------

    def _render_background(self, t: float) -> np.ndarray:
        """渲染背景层 (BGR)"""
        segment = self.timeline.get_segment_at(t)
        bg_name = segment.background if segment else "纯色"

        # Check cache for static backgrounds
        cache_key = f"{bg_name}_{self.style.name}"
        if bg_name in ("纯色",) and self._bg_cache_key == cache_key:
            return self._bg_cache.copy()

        frame = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        anim = self._get_anim(bg_name)
        if anim:
            # progress for animated backgrounds = normalized time
            progress = (t % 10.0) / 10.0  # 10-second cycle
            params = {"width": self.width, "height": self.height}
            frame = anim.render(frame, "", progress, params, self.style)
        else:
            # Fallback: solid color
            frame[:] = self.style.bg_color[::-1]  # RGB→BGR

        # Cache static backgrounds
        if bg_name in ("纯色",):
            self._bg_cache = frame.copy()
            self._bg_cache_key = cache_key

        return frame

    # ------------------------------------------------------------------
    # Text Layer Rendering
    # ------------------------------------------------------------------

    def _render_text_layer(self, t: float) -> np.ndarray:
        """渲染文字层 (BGRA transparent)"""
        text_layer = np.zeros((self.height, self.width, 4), dtype=np.uint8)

        segment = self.timeline.get_segment_at(t)
        if not segment:
            return text_layer

        # Calculate animation phase and progress
        seg_duration = segment.end - segment.start
        if seg_duration <= 0:
            return text_layer

        rel_t = t - segment.start
        # Timing: enter=15%, hold=70%, exit=15% of segment duration
        enter_duration = seg_duration * 0.15
        exit_duration = seg_duration * 0.15
        hold_duration = seg_duration - enter_duration - exit_duration

        if rel_t < enter_duration:
            phase = "enter"
            progress = rel_t / enter_duration if enter_duration > 0 else 1.0
        elif rel_t < enter_duration + hold_duration:
            phase = "hold"
            progress = ((rel_t - enter_duration) / hold_duration) if hold_duration > 0 else 0.0
        else:
            phase = "exit"
            exit_t = rel_t - enter_duration - hold_duration
            progress = exit_t / exit_duration if exit_duration > 0 else 1.0

        # Determine visible text (for typewriter effect, use word-level timing)
        visible_text = self._get_visible_text(segment, t)
        if not visible_text:
            return text_layer

        # Step 1: Draw text using layout animation
        font = self._get_font()
        layout_anim = self._get_anim(segment.layout)
        params = {
            "font": font,
            "width": self.width,
            "height": self.height,
            "font_size": self.style.font_size_base,
        }

        if layout_anim:
            # Layout draws text with full alpha; enter/exit will modify it
            layout_progress = 1.0 if phase != "enter" else progress
            text_layer = layout_anim.render(text_layer, visible_text,
                                            layout_progress, params, self.style)
        else:
            # Fallback: simple centered text
            text_layer = self._draw_text_fallback(text_layer, visible_text, font)

        # Step 2: Apply enter/hold/exit animation
        if phase == "enter":
            anim = self._get_anim(segment.enter)
            if anim:
                text_layer = anim.render(text_layer, visible_text, progress,
                                         params, self.style)
        elif phase == "hold":
            anim = self._get_anim(segment.hold)
            if anim:
                text_layer = anim.render(text_layer, visible_text, progress,
                                         params, self.style)
        elif phase == "exit":
            anim = self._get_anim(segment.exit)
            if anim:
                text_layer = anim.render(text_layer, visible_text, progress,
                                         params, self.style)

        # Step 3: Apply emphasis to highlighted words
        text_layer = self._apply_emphasis(text_layer, segment, t, params)

        return text_layer

    # ------------------------------------------------------------------
    # Helper Methods
    # ------------------------------------------------------------------

    def _get_visible_text(self, segment: TimelineSegment, t: float) -> str:
        """获取当前可见文字（支持打字机效果）"""
        enter_anim = self._get_anim(segment.enter)
        if enter_anim and hasattr(enter_anim, 'name') and enter_anim.name == "打字机":
            # Typewriter: show chars based on progress
            seg_duration = segment.end - segment.start
            enter_duration = seg_duration * 0.15
            rel_t = t - segment.start
            if rel_t < enter_duration and enter_duration > 0:
                progress = rel_t / enter_duration
                char_count = int(progress * len(segment.text))
                return segment.text[:char_count]
        return segment.text

    def _draw_text_fallback(self, layer: np.ndarray, text: str,
                            font: ImageFont.FreeTypeFont) -> np.ndarray:
        """简单居中绘制文字的降级方案"""
        img = Image.fromarray(cv2.cvtColor(layer, cv2.COLOR_BGRA2RGBA))
        draw = ImageDraw.Draw(img)
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (self.width - tw) // 2
        y = (self.height - th) // 2
        draw.text((x, y), text, font=font, fill=(*self.style.text_color, 255))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)

    def _apply_emphasis(self, layer: np.ndarray, segment: TimelineSegment,
                        t: float, params: dict) -> np.ndarray:
        """为强调词应用特殊效果"""
        if not segment.emphasis_words or not segment.words:
            return layer
        # Use decoration field as emphasis animation name
        anim = self._get_anim(segment.decoration)
        if not anim:
            return layer
        for word_idx in segment.emphasis_words:
            if word_idx < len(segment.words):
                word = segment.words[word_idx]
                if word.start <= t <= word.end:
                    word_duration = word.end - word.start
                    progress = ((t - word.start) / word_duration) if word_duration > 0 else 1.0
                    layer = anim.render(layer, word.word, progress, params, self.style)
        return layer

    def _composite_layers(self, bg: np.ndarray, text_layer: np.ndarray) -> np.ndarray:
        """Alpha 合成文字层到背景"""
        if not np.any(text_layer[:, :, 3]):
            return bg  # Nothing to composite

        # Convert BGRA text layer to floating point for blending
        alpha = text_layer[:, :, 3:4].astype(np.float32) / 255.0
        text_bgr = text_layer[:, :, :3].astype(np.float32)
        bg_float = bg.astype(np.float32)

        result = (text_bgr * alpha + bg_float * (1.0 - alpha)).astype(np.uint8)
        return result

    def _apply_transition(self, frame: np.ndarray, t: float) -> np.ndarray:
        """在段边界应用转场效果"""
        segment = self.timeline.get_segment_at(t)
        if not segment:
            return frame

        # Check if we're in a transition zone (last 0.3s of segment)
        transition_duration = 0.3
        time_to_end = segment.end - t

        if time_to_end > transition_duration or time_to_end <= 0:
            return frame

        # Find next segment
        next_seg_idx = segment.index + 1
        if next_seg_idx >= len(self.timeline.segments):
            return frame

        next_segment = self.timeline.segments[next_seg_idx]
        transition_name = segment.transition

        if transition_name == "直切" or transition_name == "auto":
            return frame

        anim = self._get_anim(transition_name)
        if not anim:
            return frame

        # Render next segment's first frame for blending
        progress = 1.0 - (time_to_end / transition_duration)
        next_frame = self._render_background(next_segment.start)
        # Also render next segment's text
        next_text = self._render_text_layer(next_segment.start + 0.01)
        next_frame = self._composite_layers(next_frame, next_text)

        params = {"next_frame": next_frame, "width": self.width, "height": self.height}
        return anim.render(frame, "", progress, params, self.style)
