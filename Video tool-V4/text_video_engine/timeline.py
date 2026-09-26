"""
时间轴数据模型 — 文字动画视频生成器核心数据结构。

定义 WordTiming / SegmentTiming / TimelineSegment / Timeline 四个数据类，
提供时间轴查询方法与 JSON 序列化/反序列化接口。

目标运行环境：Python 3.10+（`list[X]`、`X | None` 运行时原生支持）。
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class WordTiming:
    """单个词的时间信息（来自 ASR 识别结果）。"""
    word: str
    start: float
    end: float
    confidence: float = 1.0

    def to_dict(self) -> dict:
        return {
            "word": self.word,
            "start": self.start,
            "end": self.end,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "WordTiming":
        return cls(
            word=d["word"],
            start=float(d["start"]),
            end=float(d["end"]),
            confidence=float(d.get("confidence", 1.0)),
        )


@dataclass
class SegmentTiming:
    """单个语音段的时间信息（来自 ASR）。"""
    text: str
    words: list[WordTiming]
    start: float
    end: float

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "words": [w.to_dict() for w in self.words],
            "start": self.start,
            "end": self.end,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "SegmentTiming":
        return cls(
            text=d["text"],
            words=[WordTiming.from_dict(w) for w in d.get("words", [])],
            start=float(d["start"]),
            end=float(d["end"]),
        )


@dataclass
class TimelineSegment:
    """时间轴中的一个显示片段，携带动画与布局配置。"""
    index: int
    text: str
    words: list[WordTiming] = field(default_factory=list)
    start: float = 0.0
    end: float = 0.0
    locked: bool = False
    layout: str = "auto"
    enter: str = "auto"
    hold: str = "auto"
    exit: str = "auto"
    emphasis_words: list[int] = field(default_factory=list)
    transition: str = "auto"
    decoration: str = "auto"
    background: str = "auto"

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "text": self.text,
            "words": [w.to_dict() for w in self.words],
            "start": self.start,
            "end": self.end,
            "locked": self.locked,
            "layout": self.layout,
            "enter": self.enter,
            "hold": self.hold,
            "exit": self.exit,
            "emphasis_words": list(self.emphasis_words),
            "transition": self.transition,
            "decoration": self.decoration,
            "background": self.background,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TimelineSegment":
        return cls(
            index=int(d["index"]),
            text=d["text"],
            words=[WordTiming.from_dict(w) for w in d.get("words", [])],
            start=float(d.get("start", 0.0)),
            end=float(d.get("end", 0.0)),
            locked=bool(d.get("locked", False)),
            layout=d.get("layout", "auto"),
            enter=d.get("enter", "auto"),
            hold=d.get("hold", "auto"),
            exit=d.get("exit", "auto"),
            emphasis_words=list(d.get("emphasis_words", [])),
            transition=d.get("transition", "auto"),
            decoration=d.get("decoration", "auto"),
            background=d.get("background", "auto"),
        )


@dataclass
class Timeline:
    """完整时间轴，包含所有片段及全局视频配置。"""
    segments: list[TimelineSegment] = field(default_factory=list)
    total_duration: float = 0.0
    fps: int = 30
    aspect_ratio: str = "16:9"
    resolution: str = "1080p"
    seed: int = 42
    style_name: str = "极简白"
    mood: str = "专业"

    # ------------------------------------------------------------------
    # 查询方法
    # ------------------------------------------------------------------

    def get_segment_at(self, t: float) -> Optional[TimelineSegment]:
        """返回 t 时刻所在的片段（seg.start <= t < seg.end），未找到返回 None。"""
        for seg in self.segments:
            if seg.start <= t < seg.end:
                return seg
        return None

    def get_visible_words(self, t: float) -> list[WordTiming]:
        """返回 t 时刻应显示的词列表（当前片段中 word.start <= t 的所有词）。"""
        seg = self.get_segment_at(t)
        if seg is None:
            return []
        return [w for w in seg.words if w.start <= t]

    def get_word_progress(self, t: float) -> dict:
        """
        返回 t 时刻的播放进度信息。

        返回字典键值：
        - current_segment  : TimelineSegment | None
        - segment_progress : float  (0~1，当前片段进度)
        - word_index       : int    (当前正在朗读的词索引，-1 表示无)
        - word_progress    : float  (0~1，当前词内部进度)

        边界情况处理：
        - t 早于第一个片段或晚于最后一个片段 → current_segment=None
        - 当前片段无词 → word_index=-1, word_progress=0.0
        - 片段时长为零 → segment_progress=0.0（防止除零）
        """
        seg = self.get_segment_at(t)
        if seg is None:
            return {
                "current_segment": None,
                "segment_progress": 0.0,
                "word_index": -1,
                "word_progress": 0.0,
            }

        # 片段进度
        seg_duration = seg.end - seg.start
        segment_progress = 0.0 if seg_duration <= 0.0 else (t - seg.start) / seg_duration

        # 无词片段
        if not seg.words:
            return {
                "current_segment": seg,
                "segment_progress": segment_progress,
                "word_index": -1,
                "word_progress": 0.0,
            }

        # 查找最后一个 start <= t 的词
        word_index = -1
        for i, w in enumerate(seg.words):
            if w.start <= t:
                word_index = i

        word_progress = 0.0
        if word_index >= 0:
            w = seg.words[word_index]
            w_duration = w.end - w.start
            word_progress = 0.0 if w_duration <= 0.0 else min((t - w.start) / w_duration, 1.0)

        return {
            "current_segment": seg,
            "segment_progress": segment_progress,
            "word_index": word_index,
            "word_progress": word_progress,
        }

    # ------------------------------------------------------------------
    # 序列化 / 反序列化
    # ------------------------------------------------------------------

    def to_dict(self) -> dict:
        """手动序列化为 JSON 兼容字典（不使用 dataclasses.asdict）。"""
        return {
            "segments": [s.to_dict() for s in self.segments],
            "total_duration": self.total_duration,
            "fps": self.fps,
            "aspect_ratio": self.aspect_ratio,
            "resolution": self.resolution,
            "seed": self.seed,
            "style_name": self.style_name,
            "mood": self.mood,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Timeline":
        """从字典反序列化，与 to_dict() 完美往返。"""
        return cls(
            segments=[TimelineSegment.from_dict(s) for s in d.get("segments", [])],
            total_duration=float(d.get("total_duration", 0.0)),
            fps=int(d.get("fps", 30)),
            aspect_ratio=d.get("aspect_ratio", "16:9"),
            resolution=d.get("resolution", "1080p"),
            seed=int(d.get("seed", 42)),
            style_name=d.get("style_name", "极简白"),
            mood=d.get("mood", "专业"),
        )
