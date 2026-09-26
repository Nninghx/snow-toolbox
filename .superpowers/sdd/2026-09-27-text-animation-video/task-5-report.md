# Task 5 Report: ASR 对齐引擎 (asr.py)

## Status: COMPLETE

## Files Created
- `Video tool-V4/text_video_engine/asr.py` (278 lines)

## Interfaces Produced (供 Task 8 GUI 调用)
- `check_whisper_available() -> bool`
- `install_whisper() -> bool`
- `ASREngine(model_size="small")`
  - `.transcribe(audio_path) -> list[SegmentTiming]`
  - `.align_text(audio_path, user_text) -> list[TimelineSegment]`
- `parse_srt(srt_path) -> list[TimelineSegment]`

## Implementation Notes
- faster-whisper 全部为惰性导入（`_load_model` / `check_whisper_available` 内部），模块顶层无硬依赖，未安装时仍可正常 import。
- 模糊对齐 `_align_segment_chars`：贪心逐字符匹配 + 最多 5 词前瞻，未匹配词以 0.3 低置信度回填。
- `_split_user_text`：优先按换行分段，单行时按句末标点（。！？.!?）分段。
- `_fallback_split`：ASR 无结果时按 0.3s/字均匀分配时间。
- `parse_srt`：`utf-8-sig` 读取处理 BOM，正则同时支持 `,` 与 `.` 毫秒分隔符；词时间戳在片段内均匀分布。
- 所有函数对空输入优雅返回（空列表或单元素降级结果），不崩溃。
- 清理：移除了 brief 中 `_align_segment_chars` 未使用的 `chars_remaining` 死变量。

## Verification
1. AST 语法检查：`AST OK`
2. import 验证（faster-whisper 未安装）：`whisper available: False` / `engine created: small` — 无崩溃
3. 功能冒烟测试：
   - `_fallback_split('')` → 返回单元素降级 TimelineSegment，无异常
   - `_split_user_text('你好。\n第二行！')` → `['你好。', '第二行！']`
   - `_align_segment_chars(list('你好'), [], 0)` → `0`（空 ASR 词表不崩溃）

## Commit
`feat(text-video): add ASR alignment engine with fuzzy text matching and SRT fallback`

## Concerns
- `align_text` / `transcribe` 的真实运行需安装 faster-whisper 并首次下载模型，当前环境未安装，仅通过惰性与降级路径验证；真实音频对齐质量待 Task 8 集成后实测。
