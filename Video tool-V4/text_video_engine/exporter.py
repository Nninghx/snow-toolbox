"""视频导出器 — FFmpeg 编码 MP4 / PNG 序列"""

import os
import subprocess
import shutil
import zipfile
import numpy as np
from pathlib import Path
from typing import Optional, Callable

import cv2


def find_ffmpeg() -> Optional[str]:
    """查找可用的 FFmpeg，跳过 .venv 中的古董版本。

    策略：
    1. 收集 PATH 中所有 ffmpeg 候选
    2. 跳过路径中包含 '.venv' 的候选
    3. 用 `候选 -hide_banner -version` 验证，古董版不支持 -hide_banner 会报错
    4. 返回第一个通过验证的路径
    """
    candidates = []

    # Collect all ffmpeg executables from PATH
    for dir_path in os.environ.get("PATH", "").split(os.pathsep):
        for name in ("ffmpeg.exe", "ffmpeg"):
            exe = os.path.join(dir_path, name)
            if os.path.isfile(exe):
                candidates.append(exe)

    # Also check shutil.which as fallback
    which_result = shutil.which("ffmpeg")
    if which_result and which_result not in candidates:
        candidates.append(which_result)

    # Filter and validate
    for cand in candidates:
        # Skip .venv versions (known antique)
        if '.venv' in cand.lower() or 'venv' in Path(cand).parent.name.lower():
            continue
        try:
            result = subprocess.run(
                [cand, "-hide_banner", "-version"],
                capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if result.returncode == 0:
                return cand
        except (subprocess.TimeoutExpired, OSError):
            continue

    # Last resort: try any candidate including venv ones
    for cand in candidates:
        try:
            result = subprocess.run(
                [cand, "-hide_banner", "-version"],
                capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            if result.returncode == 0:
                return cand
        except (subprocess.TimeoutExpired, OSError):
            continue

    return None


class VideoExporter:
    """视频导出器 — 将渲染帧编码为 MP4 或 PNG 序列"""

    def __init__(self, renderer, audio_path: Optional[str] = None):
        self.renderer = renderer
        self.audio_path = audio_path
        self._ffmpeg_path: Optional[str] = None

    @property
    def ffmpeg_path(self) -> Optional[str]:
        if self._ffmpeg_path is None:
            self._ffmpeg_path = find_ffmpeg()
        return self._ffmpeg_path

    def export_mp4(self, output_path: str,
                   progress_cb: Optional[Callable[[int, int], None]] = None,
                   cancel_flag: Optional[Callable[[], bool]] = None) -> bool:
        """导出 MP4 视频。

        Args:
            output_path: 输出文件路径
            progress_cb: 进度回调 (current_frame, total_frames)
            cancel_flag: 取消标志函数，返回 True 时中止导出

        Returns:
            True if export succeeded, False if cancelled or failed
        """
        ffmpeg = self.ffmpeg_path
        if not ffmpeg:
            raise RuntimeError("未找到可用的 FFmpeg。请安装：winget install Gyan.FFmpeg")

        r = self.renderer
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

        # Build FFmpeg command
        cmd = [
            ffmpeg, "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-s", f"{r.width}x{r.height}",
            "-pix_fmt", "bgr24",
            "-r", str(r.fps),
            "-i", "-",  # stdin for video frames
        ]

        # Add audio input if provided
        if self.audio_path and os.path.isfile(self.audio_path):
            cmd.extend(["-i", self.audio_path])

        # Video encoding
        cmd.extend([
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
        ])

        # Audio encoding
        if self.audio_path and os.path.isfile(self.audio_path):
            cmd.extend([
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
            ])
        else:
            cmd.extend(["-an"])  # No audio

        cmd.append(output_path)

        # Start FFmpeg process
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

        try:
            total = r.total_frames
            for i, frame in enumerate(r.render_all()):
                # Check cancel
                if cancel_flag and cancel_flag():
                    proc.stdin.close()
                    proc.terminate()
                    proc.wait(timeout=5)
                    # Remove partial file
                    if os.path.exists(output_path):
                        os.remove(output_path)
                    return False

                # Write frame to FFmpeg stdin
                proc.stdin.write(frame.tobytes())

                # Progress callback
                if progress_cb:
                    progress_cb(i, total)

            proc.stdin.close()
            proc.wait()

            if proc.returncode != 0:
                stderr = proc.stderr.read().decode(errors='replace')
                raise RuntimeError(f"FFmpeg 编码失败: {stderr[-500:]}")

            return True

        except BrokenPipeError:
            stderr = proc.stderr.read().decode(errors='replace')
            raise RuntimeError(f"FFmpeg pipe 中断: {stderr[-500:]}")
        finally:
            if proc.poll() is None:
                proc.terminate()

    def export_png_sequence(self, output_dir: str, transparent: bool = False,
                            progress_cb: Optional[Callable[[int, int], None]] = None,
                            cancel_flag: Optional[Callable[[], bool]] = None) -> bool:
        """导出 PNG 序列帧，打包为 ZIP。

        Args:
            output_dir: 输出目录（ZIP 文件将保存在此目录）
            transparent: True 则导出透明背景 BGRA PNG
            progress_cb: 进度回调
            cancel_flag: 取消标志函数

        Returns:
            True if export succeeded
        """
        r = self.renderer
        os.makedirs(output_dir, exist_ok=True)

        # Create temp directory for PNG frames
        frames_dir = Path(output_dir) / "_frames_temp"
        frames_dir.mkdir(exist_ok=True)

        try:
            total = r.total_frames

            for i in range(total):
                if cancel_flag and cancel_flag():
                    return False

                t = i / r.fps

                if transparent:
                    frame = r.render_frame_rgba(t)
                    # BGRA → RGBA for PIL, or use cv2 directly
                    # cv2.imwrite expects BGRA which it handles as RGBA PNG
                    filename = frames_dir / f"frame_{i:05d}.png"
                    cv2.imwrite(str(filename), frame)
                else:
                    frame = r.render_frame(t)
                    filename = frames_dir / f"frame_{i:05d}.png"
                    cv2.imwrite(str(filename), frame)

                if progress_cb:
                    progress_cb(i, total)

            # Pack into ZIP
            zip_name = "frames_transparent" if transparent else "frames"
            zip_path = Path(output_dir) / f"{zip_name}.zip"

            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
                for png_file in sorted(frames_dir.glob("*.png")):
                    zf.write(png_file, png_file.name)

            return True

        finally:
            # Cleanup temp frames
            import shutil
            if frames_dir.exists():
                shutil.rmtree(frames_dir, ignore_errors=True)
