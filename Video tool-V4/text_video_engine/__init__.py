"""文字动画视频生成引擎 - 子模块包"""
__version__ = "0.1.0"

from .timeline import Timeline, TimelineSegment, WordTiming, SegmentTiming
from .styles import Style, STYLES_PRESET, get_style, get_resolution
from .animations import AnimationBase, ANIMATION_REGISTRY, register_animation, get_animation, randomize_all, randomize_segment
from .renderer import FrameRenderer
from .exporter import VideoExporter, find_ffmpeg
from .asr import ASREngine, check_whisper_available, install_whisper, parse_srt
