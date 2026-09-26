"""ASR 对齐引擎 — faster-whisper 语音识别 + 文本模糊对齐"""

import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

from .timeline import WordTiming, SegmentTiming, TimelineSegment


def check_whisper_available() -> bool:
    """检查 faster-whisper 是否已安装"""
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def install_whisper() -> bool:
    """调用 pip install faster-whisper，返回是否成功"""
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "faster-whisper"],
        capture_output=True, text=True
    )
    return result.returncode == 0


class ASREngine:
    """faster-whisper 语音识别引擎"""

    def __init__(self, model_size: str = "small"):
        self.model_size = model_size
        self._model = None

    def _load_model(self):
        """懒加载模型（首次调用时下载/加载）"""
        from faster_whisper import WhisperModel
        self._model = WhisperModel(
            self.model_size,
            device="cpu",
            compute_type="int8"
        )

    def transcribe(self, audio_path: str) -> list[SegmentTiming]:
        """转录音频，返回带词级时间戳的 SegmentTiming 列表"""
        if not self._model:
            self._load_model()
        segments_iter, info = self._model.transcribe(
            audio_path,
            word_timestamps=True,
            language="zh"
        )
        result = []
        for seg in segments_iter:
            words = []
            if seg.words:
                for w in seg.words:
                    words.append(WordTiming(
                        word=w.word.strip(),
                        start=w.start,
                        end=w.end,
                        confidence=getattr(w, 'probability', 1.0)
                    ))
            result.append(SegmentTiming(
                text=seg.text.strip(),
                words=words,
                start=seg.start,
                end=seg.end
            ))
        return result

    def align_text(self, audio_path: str, user_text: str) -> list[TimelineSegment]:
        """将用户文字稿与音频对齐，返回 TimelineSegment 列表。

        流程：
        1. ASR 转录音频获取词级时间戳
        2. 用户文字按行/句分段
        3. 用编辑距离将 ASR 词逐字对齐到用户文字
        4. 将时间戳映射到用户原始文字
        """
        # Step 1: ASR
        asr_segments = self.transcribe(audio_path)
        if not asr_segments:
            return self._fallback_split(user_text)

        # Flatten all ASR words
        asr_words = []
        for seg in asr_segments:
            asr_words.extend(seg.words)

        if not asr_words:
            return self._fallback_split(user_text)

        # Step 2: Split user text into segments (by newline or sentence-ending punctuation)
        user_segments = self._split_user_text(user_text)

        # Step 3: Fuzzy align each user segment to ASR words
        result = []
        word_cursor = 0  # Current position in asr_words

        for idx, seg_text in enumerate(user_segments):
            seg_chars = [c for c in seg_text if c.strip()]  # Non-whitespace chars
            if not seg_chars:
                continue

            # Find how many ASR words correspond to this segment
            aligned_words = self._align_segment_chars(
                seg_chars, asr_words, word_cursor
            )

            if aligned_words:
                start = aligned_words[0].start
                end = aligned_words[-1].end
                word_cursor += len(aligned_words)
            else:
                # Fallback: estimate based on character ratio
                start = asr_words[min(word_cursor, len(asr_words)-1)].start
                end = start + len(seg_chars) * 0.3
                word_cursor = min(word_cursor + len(seg_chars), len(asr_words))

            result.append(TimelineSegment(
                index=idx,
                text=seg_text,
                words=aligned_words,
                start=start,
                end=end
            ))

        return result

    def _split_user_text(self, text: str) -> list[str]:
        """按换行符或句末标点分段"""
        # First try splitting by newlines
        lines = [l.strip() for l in text.strip().split('\n') if l.strip()]
        if len(lines) > 1:
            return lines
        # Single line — split by sentence-ending punctuation
        sentences = re.split(r'([。！？.!?\n])', text)
        result = []
        current = ""
        for part in sentences:
            current += part
            if part in '。！？.!?\n':
                if current.strip():
                    result.append(current.strip())
                current = ""
        if current.strip():
            result.append(current.strip())
        return result if result else [text.strip()]

    def _align_segment_chars(self, seg_chars: list[str],
                              asr_words: list[WordTiming],
                              start_cursor: int) -> list[WordTiming]:
        """将一段用户文字的字符与 ASR 词序列对齐。

        使用简单的贪心匹配：逐字符比较，允许跳过不匹配的 ASR 词。
        返回对齐后的 WordTiming 列表（word 字段用用户原始字符）。
        """
        aligned = []
        cursor = start_cursor

        for char in seg_chars:
            best_match = None
            # Look ahead up to 5 words for a match
            for lookahead in range(min(5, len(asr_words) - cursor)):
                w = asr_words[cursor + lookahead]
                # Chinese: single char match; English: word start match
                if char in w.word or w.word in char or w.word.strip() == char:
                    best_match = (cursor + lookahead, w)
                    break

            if best_match:
                idx, w = best_match
                # Skip unmatched words between cursor and match
                cursor = idx + 1
                aligned.append(WordTiming(
                    word=char,
                    start=w.start,
                    end=w.end,
                    confidence=w.confidence
                ))
            elif cursor < len(asr_words):
                # No match found — use next available word's timing
                w = asr_words[cursor]
                aligned.append(WordTiming(
                    word=char,
                    start=w.start,
                    end=w.end,
                    confidence=0.3  # Low confidence for unmatched
                ))
                cursor += 1

        return aligned

    def _fallback_split(self, user_text: str) -> list[TimelineSegment]:
        """ASR 失败时的降级方案：均匀分配时间"""
        segments_text = self._split_user_text(user_text)
        # Estimate 0.3s per character
        result = []
        current_time = 0.0
        for idx, text in enumerate(segments_text):
            duration = max(len(text) * 0.3, 1.0)
            result.append(TimelineSegment(
                index=idx,
                text=text,
                words=[],
                start=current_time,
                end=current_time + duration
            ))
            current_time += duration
        return result


def parse_srt(srt_path: str) -> list[TimelineSegment]:
    """解析 SRT 字幕文件为 TimelineSegment 列表。

    SRT format:
    1
    00:00:01,000 --> 00:00:04,000
    第一行字幕文字

    2
    00:00:05,000 --> 00:00:08,000
    第二行字幕文字
    """
    content = Path(srt_path).read_text(encoding='utf-8-sig')
    # Remove BOM if present
    content = content.strip()

    # Split by double newline (entry separator)
    entries = re.split(r'\n\s*\n', content)

    result = []
    for idx, entry in enumerate(entries):
        lines = entry.strip().split('\n')
        if len(lines) < 3:
            continue

        # Parse timestamp line
        time_line = lines[1]
        match = re.match(
            r'(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})',
            time_line
        )
        if not match:
            continue

        g = match.groups()
        start = int(g[0])*3600 + int(g[1])*60 + int(g[2]) + int(g[3])/1000
        end = int(g[4])*3600 + int(g[5])*60 + int(g[6]) + int(g[7])/1000

        # Text is everything after the timestamp line
        text = '\n'.join(lines[2:]).strip()

        # Create word timings (evenly distributed within segment)
        chars = [c for c in text if c.strip()]
        words = []
        if chars and end > start:
            char_duration = (end - start) / len(chars)
            for i, c in enumerate(chars):
                words.append(WordTiming(
                    word=c,
                    start=start + i * char_duration,
                    end=start + (i + 1) * char_duration,
                    confidence=1.0
                ))

        result.append(TimelineSegment(
            index=idx,
            text=text,
            words=words,
            start=start,
            end=end
        ))

    return result
