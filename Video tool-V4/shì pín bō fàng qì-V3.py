
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

# ── 必须在 import cv2 之前设置，禁用 FFmpeg 多线程解码 ──
# 修复: Assertion fctx->async_lock failed at libavcodec/pthread_frame.c:173
os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS'] = 'threads;1'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

import cv2
import numpy as np
from PIL import Image, ImageTk

cv2.setNumThreads(1)


def get_project_root() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    if getattr(sys, '_MEIPASS', None):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_base_class_path() -> Path:
    root = get_project_root()
    candidates = [root / "Core" / "Public base class.py", root / "Core" / "Public base class.pyc"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"未找到 Public base class.py: {candidates}")


def run_startup_preflight() -> str:
    """执行启动前置检查：加载公共基类并验证字体可用性。"""
    base_file = _resolve_base_class_path()

    spec = importlib.util.spec_from_file_location('public_base_class', str(base_file))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载公共基类：{base_file}")

    module = importlib.util.module_from_spec(spec)
    sys.modules['public_base_class'] = module
    spec.loader.exec_module(module)

    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    try:
        base = module.PDFToolBase(root)
        if not root.winfo_exists():
            raise RuntimeError("授权或窗口初始化失败")

        current_font = getattr(base, 'current_font', None)
        if not current_font:
            raise RuntimeError("公共基类未成功加载字体")

        return current_font[0]
    except Exception as exc:
        if root.winfo_exists():
            root.destroy()
        raise RuntimeError(f"启动前置检查失败：无法使用项目自带字体。{exc}") from exc
    finally:
        if root.winfo_exists():
            root.destroy()


APP_FONT_FAMILY = run_startup_preflight()

# ── pygame.mixer 初始化 ──
try:
    import pygame
    pygame.mixer.init()
    PYGAME_AVAILABLE = True
except Exception:
    PYGAME_AVAILABLE = False


SUPPORTED_EXTS = {'.mp4', '.avi', '.mkv', '.mov', '.flv', '.wmv', '.webm', '.ts', '.m4v', '.mpg', '.mpeg', '.3gp'}

# 倍速选项
SPEED_OPTIONS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]

# 颜色主题（浅色播放器）
BG_DARK = "#f5f5f5"
BG_PANEL = "#ffffff"
BG_CONTROL = "#e3f2fd"
FG_MAIN = "#212121"
FG_DIM = "#757575"
ACCENT = "#1976d2"
ACCENT_HOVER = "#1565c0"


def _format_time(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class VideoPlayerApp:
    """轻量级视频播放器"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("视频播放器 - 宁宝工具集")
        self.root.configure(bg=BG_DARK)
        self.root.minsize(800, 550)

        # ── 播放器状态 ──
        self.video_path: Optional[str] = None
        self.cap: Optional[cv2.VideoCapture] = None
        self.is_playing = False
        self.is_paused = False
        self.play_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()
        self.cap_lock = threading.Lock()  # 保护 VideoCapture 的线程锁

        # 视频属性
        self.video_width = 0
        self.video_height = 0
        self.video_fps = 30.0
        self.video_frame_count = 0
        self.video_duration = 0.0
        self.current_frame_idx = 0

        # 播放控制
        self.speed = 1.0
        self.volume = 80  # 0-100
        self.seeking = False

        # 音频
        self.audio_file: Optional[str] = None
        self.has_audio = False

        # ── 构建 UI ──
        self._build_ui()
        self._bind_events()

        # 窗口关闭处理
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ══════════════════════════════════════════════
    #  UI 构建
    # ══════════════════════════════════════════════

    def _build_ui(self):
        """构建深色播放器界面"""
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Dark.TFrame', background=BG_DARK)
        style.configure('Panel.TFrame', background=BG_PANEL)
        style.configure('Dark.TLabel', background=BG_DARK, foreground=FG_MAIN,
                        font=(APP_FONT_FAMILY, 9))
        style.configure('Dim.TLabel', background=BG_DARK, foreground=FG_DIM,
                        font=(APP_FONT_FAMILY, 8))
        style.configure('Ctrl.TButton', background=BG_CONTROL, foreground=FG_MAIN,
                        font=(APP_FONT_FAMILY, 9), borderwidth=0)
        style.map('Ctrl.TButton',
                  background=[('active', ACCENT), ('pressed', BG_PANEL)])

        # ── 顶部工具栏 ──
        toolbar = ttk.Frame(self.root, style='Panel.TFrame')
        toolbar.pack(fill=tk.X, padx=4, pady=(4, 0))

        ttk.Button(toolbar, text="📂 打开文件", style='Ctrl.TButton',
                   command=self._open_file).pack(side=tk.LEFT, padx=4, pady=3)
        ttk.Button(toolbar, text="ℹ 视频信息", style='Ctrl.TButton',
                   command=self._show_info).pack(side=tk.LEFT, padx=4, pady=3)

        self.file_label = ttk.Label(toolbar, text="未加载视频", style='Dim.TLabel')
        self.file_label.pack(side=tk.LEFT, padx=12)

        # 音量
        ttk.Label(toolbar, text="🔊", style='Dark.TLabel').pack(side=tk.RIGHT, padx=(0, 2))
        self.volume_var = tk.IntVar(value=self.volume)
        self.volume_scale = ttk.Scale(toolbar, from_=0, to=100, orient=tk.HORIZONTAL,
                                      length=80, variable=self.volume_var,
                                      command=self._on_volume_change)
        self.volume_scale.pack(side=tk.RIGHT, padx=(0, 8))

        # ── 视频显示区域 ──
        self.canvas_frame = ttk.Frame(self.root, style='Dark.TFrame')
        self.canvas_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#000000", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 初始提示文字
        self.placeholder_text = self.canvas.create_text(
            400, 250, text="点击「打开文件」或拖放视频到窗口",
            fill=FG_DIM, font=(APP_FONT_FAMILY, 14), justify=tk.CENTER
        )

        # ── 进度条区域 ──
        progress_frame = ttk.Frame(self.root, style='Dark.TFrame')
        progress_frame.pack(fill=tk.X, padx=8, pady=(0, 2))

        self.current_time_label = ttk.Label(progress_frame, text="00:00", style='Dark.TLabel')
        self.current_time_label.pack(side=tk.LEFT)

        # 自定义进度条（Canvas 实现，支持拖拽）
        self.seek_canvas = tk.Canvas(progress_frame, height=20, bg=BG_DARK,
                                     highlightthickness=0, cursor="hand2")
        self.seek_canvas.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        self.seek_bar_bg = None
        self.seek_bar_fill = None
        self.seek_bar_handle = None
        self._draw_seek_bar(0.0)

        self.duration_label = ttk.Label(progress_frame, text="00:00", style='Dark.TLabel')
        self.duration_label.pack(side=tk.RIGHT)

        # ── 底部控制栏 ──
        control_frame = ttk.Frame(self.root, style='Panel.TFrame')
        control_frame.pack(fill=tk.X, padx=4, pady=(0, 4))

        # 左侧：帧控制
        left_ctrl = ttk.Frame(control_frame, style='Panel.TFrame')
        left_ctrl.pack(side=tk.LEFT, padx=8)

        ttk.Button(left_ctrl, text="⏮", style='Ctrl.TButton', width=3,
                   command=self._prev_frame).pack(side=tk.LEFT, padx=2)
        ttk.Button(left_ctrl, text="⏭", style='Ctrl.TButton', width=3,
                   command=self._next_frame).pack(side=tk.LEFT, padx=2)

        # 中间：播放控制
        center_ctrl = ttk.Frame(control_frame, style='Panel.TFrame')
        center_ctrl.pack(side=tk.LEFT, expand=True)

        self.play_btn = ttk.Button(center_ctrl, text="▶ 播放", style='Ctrl.TButton',
                                   width=8, command=self._toggle_play)
        self.play_btn.pack(side=tk.LEFT, padx=4)

        ttk.Button(center_ctrl, text="⏹ 停止", style='Ctrl.TButton',
                   width=8, command=self._stop).pack(side=tk.LEFT, padx=4)

        # 右侧：倍速
        right_ctrl = ttk.Frame(control_frame, style='Panel.TFrame')
        right_ctrl.pack(side=tk.RIGHT, padx=8)

        ttk.Label(right_ctrl, text="倍速:", style='Dark.TLabel').pack(side=tk.LEFT)
        self.speed_var = tk.StringVar(value="1.0x")
        self.speed_combo = ttk.Combobox(right_ctrl, textvariable=self.speed_var,
                                        values=[f"{s}x" for s in SPEED_OPTIONS],
                                        width=6, state='readonly')
        self.speed_combo.pack(side=tk.LEFT, padx=4)
        self.speed_combo.bind('<<ComboboxSelected>>', self._on_speed_change)

    def _bind_events(self):
        """绑定事件"""
        # 窗口大小变化 → 重新缩放画面
        self.canvas.bind('<Configure>', self._on_canvas_resize)
        # 进度条拖拽
        self.seek_canvas.bind('<Button-1>', self._on_seek_start)
        self.seek_canvas.bind('<B1-Motion>', self._on_seek_drag)
        self.seek_canvas.bind('<ButtonRelease-1>', self._on_seek_end)
        # 键盘快捷键
        self.root.bind('<space>', lambda e: self._toggle_play())
        self.root.bind('<Left>', lambda e: self._seek_relative(-5))
        self.root.bind('<Right>', lambda e: self._seek_relative(5))
        self.root.bind('<Up>', lambda e: self._seek_relative(30))
        self.root.bind('<Down>', lambda e: self._seek_relative(-30))
        # 拖放文件（Windows）
        self.root.bind('<Drop>', self._on_drop) if hasattr(self.root, '_dnd') else None

    # ══════════════════════════════════════════════
    #  文件操作
    # ══════════════════════════════════════════════

    def _open_file(self):
        """打开视频文件"""
        filetypes = [
            ("视频文件", "*.mp4 *.avi *.mkv *.mov *.flv *.wmv *.webm *.ts *.m4v *.mpg"),
            ("所有文件", "*.*"),
        ]
        path = filedialog.askopenfilename(title="选择视频文件", filetypes=filetypes)
        if path:
            self._load_video(path)

    def _on_drop(self, event):
        """拖放文件"""
        path = event.data
        if path and Path(path).suffix.lower() in SUPPORTED_EXTS:
            self._load_video(path)

    def _load_video(self, path: str):
        """加载视频文件"""
        # 停止当前播放
        self._stop()

        # 打开视频
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            messagebox.showerror("错误", f"无法打开视频文件:\n{path}")
            return

        self.video_path = path
        self.cap = cap

        # 读取视频属性
        self.video_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.video_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.video_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.video_frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.video_duration = self.video_frame_count / self.video_fps if self.video_fps > 0 else 0
        self.current_frame_idx = 0

        # 更新 UI
        self.file_label.config(text=Path(path).name)
        self.duration_label.config(text=_format_time(self.video_duration))
        self.current_time_label.config(text="00:00")
        self._draw_seek_bar(0.0)

        # 显示第一帧
        self._display_frame_at(0)

        # 提取音频（后台）
        threading.Thread(target=self._extract_audio, args=(path,), daemon=True).start()

    def _extract_audio(self, path: str):
        """提取音频为 WAV 文件（用于 pygame 播放）"""
        self.has_audio = False
        if self.audio_file and os.path.exists(self.audio_file):
            try:
                os.unlink(self.audio_file)
            except Exception:
                pass
            self.audio_file = None

        if not PYGAME_AVAILABLE:
            return

        try:
            tmp = tempfile.NamedTemporaryFile(suffix='.wav', delete=False)
            tmp.close()
            cmd = [
                "ffmpeg", "-y", "-i", path,
                "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
                tmp.name
            ]
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            result = subprocess.run(cmd, capture_output=True, timeout=120,
                                    creationflags=flags)
            if result.returncode == 0 and os.path.getsize(tmp.name) > 1000:
                self.audio_file = tmp.name
                self.has_audio = True
            else:
                try:
                    os.unlink(tmp.name)
                except Exception:
                    pass
        except Exception:
            pass

    # ══════════════════════════════════════════════
    #  播放控制
    # ══════════════════════════════════════════════

    def _toggle_play(self):
        """播放/暂停切换"""
        if not self.cap:
            self._open_file()
            return

        if self.is_playing and not self.is_paused:
            # 暂停
            self.is_paused = True
            self.play_btn.config(text="▶ 继续")
            if self.has_audio and PYGAME_AVAILABLE:
                try:
                    pygame.mixer.music.pause()
                except Exception:
                    pass
        elif self.is_playing and self.is_paused:
            # 继续
            self.is_paused = False
            self.play_btn.config(text="⏸ 暂停")
            if self.has_audio and PYGAME_AVAILABLE:
                try:
                    pygame.mixer.music.unpause()
                except Exception:
                    pass
        else:
            # 开始播放
            self._start_playback()

    def _start_playback(self):
        """开始播放"""
        if not self.cap:
            return

        self.is_playing = True
        self.is_paused = False
        self.stop_event.clear()
        self.play_btn.config(text="⏸ 暂停")

        # 播放音频
        self._start_audio()

        # 启动视频渲染线程
        self.play_thread = threading.Thread(target=self._play_loop, daemon=True)
        self.play_thread.start()

    def _start_audio(self):
        """启动音频播放"""
        if not self.has_audio or not PYGAME_AVAILABLE or not self.audio_file:
            return False
        try:
            pygame.mixer.music.load(self.audio_file)
            volume = self.volume / 100.0
            pygame.mixer.music.set_volume(volume)
            start_sec = self.current_frame_idx / self.video_fps if self.video_fps > 0 else 0
            pygame.mixer.music.play(start=start_sec)
            self._audio_start_sec = start_sec  # 记录音频起始位置
            return True
        except Exception:
            return False

    def _get_audio_position(self) -> float:
        """获取音频当前播放位置（秒），作为主时钟"""
        if not self.has_audio or not PYGAME_AVAILABLE:
            return -1.0
        try:
            return pygame.mixer.music.get_pos() / 1000.0  # 返回毫秒
        except Exception:
            return -1.0

    def _play_loop(self):
        """视频播放主循环（后台线程）—— 音视频同步版"""
        play_start_time = time.perf_counter()
        start_frame_idx = self.current_frame_idx
        audio_start_sec = self.current_frame_idx / self.video_fps if self.video_fps > 0 else 0
        frames_since_sync = 0
        audio_started = self.has_audio  # 音频是否已成功启动

        while not self.stop_event.is_set():
            if self.is_paused:
                time.sleep(0.05)
                play_start_time = time.perf_counter() - (self.current_frame_idx - start_frame_idx) / (self.video_fps * self.speed) if self.video_fps > 0 else time.perf_counter()
                continue

            # 延迟启动音频：如果开始播放时音频还未提取完成，完成后自动启动
            if not audio_started and self.has_audio and self.audio_file:
                if self._start_audio():
                    audio_started = True
                    audio_start_sec = self.current_frame_idx / self.video_fps if self.video_fps > 0 else 0
                    play_start_time = time.perf_counter()
                    start_frame_idx = self.current_frame_idx

            t0 = time.perf_counter()
            frame_interval = 1.0 / (self.video_fps * self.speed) if self.video_fps > 0 else 0.033

            # 计算当前应该播放到的帧号
            elapsed_total = t0 - play_start_time
            expected_frame_offset = elapsed_total * self.video_fps * self.speed
            expected_frame_idx = start_frame_idx + int(expected_frame_offset)

            # 视频落后时跳帧追赶
            frames_behind = expected_frame_idx - self.current_frame_idx
            if frames_behind > 3:
                with self.cap_lock:
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, expected_frame_idx)
                    self.current_frame_idx = expected_frame_idx
                    ret, frame = self.cap.read()
                    if not ret:
                        self.root.after(0, self._on_play_end)
                        break
                    self.current_frame_idx += 1
                    frame_copy = frame.copy()
            elif frames_behind > 1:
                skip_count = min(frames_behind - 1, 5)
                with self.cap_lock:
                    for _ in range(skip_count):
                        self.cap.read()
                        self.current_frame_idx += 1
                    ret, frame = self.cap.read()
                    if not ret:
                        self.root.after(0, self._on_play_end)
                        break
                    self.current_frame_idx += 1
                    frame_copy = frame.copy()
            else:
                with self.cap_lock:
                    ret, frame = self.cap.read()
                    if not ret:
                        self.root.after(0, self._on_play_end)
                        break
                    self.current_frame_idx += 1
                    frame_copy = frame.copy()

            # 渲染帧
            self.root.after(0, self._render_frame, frame_copy)

            # 更新进度条
            progress = self.current_frame_idx / self.video_frame_count if self.video_frame_count > 0 else 0
            self.root.after(0, self._update_progress, progress)

            # 定期检查音视频漂移（每 3 秒检查一次）
            frames_since_sync += 1
            if frames_since_sync >= int(self.video_fps * 3):
                frames_since_sync = 0
                new_audio_start = self._check_av_sync(audio_start_sec)
                if new_audio_start is not None:
                    audio_start_sec = new_audio_start

            # 帧率控制
            elapsed = time.perf_counter() - t0
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _check_av_sync(self, audio_start_sec: float) -> Optional[float]:
        """检查音视频漂移，超过阈值时重新同步音频。返回新的 audio_start_sec 或 None"""
        if not self.has_audio or not PYGAME_AVAILABLE:
            return None
        try:
            # 音频是否正在播放
            if not pygame.mixer.music.get_busy():
                return None

            video_sec = self.current_frame_idx / self.video_fps if self.video_fps > 0 else 0
            audio_elapsed_ms = pygame.mixer.music.get_pos()
            if audio_elapsed_ms < 0:
                return None
            audio_sec = audio_start_sec + audio_elapsed_ms / 1000.0

            drift = video_sec - audio_sec
            if abs(drift) > 0.5:  # 漂移超过 500ms 才重新同步
                pygame.mixer.music.play(start=video_sec)
                return video_sec  # 返回新的音频起始位置
        except Exception:
            pass
        return None

    def _on_play_end(self):
        """播放结束"""
        self.is_playing = False
        self.is_paused = False
        self.play_btn.config(text="▶ 播放")
        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def _stop(self):
        """停止播放"""
        self.stop_event.set()
        self.is_playing = False
        self.is_paused = False
        self.play_btn.config(text="▶ 播放")

        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

        if self.cap:
            time.sleep(0.03)  # 等待播放线程退出
            with self.cap_lock:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.current_frame_idx = 0
                ret, frame = self.cap.read()
                if ret:
                    self._render_frame(frame)
            self._draw_seek_bar(0.0)
            self.current_time_label.config(text="00:00")

    def _prev_frame(self):
        """上一帧"""
        if not self.cap:
            return
        if self.is_playing:
            self.is_paused = True
            time.sleep(0.02)

        with self.cap_lock:
            self.current_frame_idx = max(0, self.current_frame_idx - 1)
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
            ret, frame = self.cap.read()
            if ret:
                self._render_frame(frame)

        self._update_progress_display()

    def _next_frame(self):
        """下一帧"""
        if not self.cap:
            return
        if self.is_playing:
            self.is_paused = True
            time.sleep(0.02)

        if self.current_frame_idx < self.video_frame_count - 1:
            with self.cap_lock:
                self.current_frame_idx += 1
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
                ret, frame = self.cap.read()
                if ret:
                    self._render_frame(frame)

            self._update_progress_display()

    def _seek_relative(self, seconds: float):
        """相对跳转（快进/快退）"""
        if not self.cap:
            return
        new_time = (self.current_frame_idx / self.video_fps) + seconds
        new_time = max(0, min(new_time, self.video_duration))
        new_frame = int(new_time * self.video_fps)
        self._seek_to_frame(new_frame)

    def _seek_to_frame(self, frame_idx: int):
        """跳转到指定帧"""
        if not self.cap:
            return

        frame_idx = max(0, min(frame_idx, self.video_frame_count - 1))

        # 播放中跳转：先暂停播放循环，等待当前帧读取完成
        was_playing = self.is_playing and not self.is_paused
        if was_playing:
            self.is_paused = True
            time.sleep(0.02)  # 等待播放循环让出锁

        with self.cap_lock:
            self.current_frame_idx = frame_idx
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = self.cap.read()
            if ret:
                self.root.after(0, self._render_frame, frame.copy())

        self._update_progress_display()

        # 恢复播放
        if was_playing:
            self.is_paused = False

        # 同步音频
        if self.has_audio and PYGAME_AVAILABLE and self.is_playing:
            try:
                pos_sec = frame_idx / self.video_fps
                if self.speed == 1.0:
                    pygame.mixer.music.play(start=pos_sec)
                else:
                    pygame.mixer.music.stop()
            except Exception:
                pass

    # ══════════════════════════════════════════════
    #  进度条交互
    # ══════════════════════════════════════════════

    def _draw_seek_bar(self, progress: float):
        """绘制进度条"""
        c = self.seek_canvas
        c.delete("all")
        w = c.winfo_width() or 600
        h = 20
        bar_y = h // 2

        # 背景轨道
        c.create_rectangle(0, bar_y - 2, w, bar_y + 2, fill="#333", outline="")
        # 已播放部分
        fill_w = int(w * progress)
        c.create_rectangle(0, bar_y - 3, fill_w, bar_y + 3, fill=ACCENT, outline="")
        # 拖动手柄
        handle_x = fill_w
        c.create_oval(handle_x - 6, bar_y - 6, handle_x + 6, bar_y + 6,
                      fill=ACCENT, outline="white", width=1)

    def _on_seek_start(self, event):
        """进度条点击开始"""
        self.seeking = True
        self._do_seek(event)

    def _on_seek_drag(self, event):
        """进度条拖拽"""
        if self.seeking:
            self._do_seek(event)

    def _on_seek_end(self, event):
        """进度条释放"""
        self.seeking = False
        self._do_seek(event)

    def _do_seek(self, event):
        """执行跳转"""
        if not self.cap or self.video_frame_count == 0:
            return
        w = self.seek_canvas.winfo_width()
        if w <= 0:
            return
        ratio = max(0.0, min(1.0, event.x / w))
        target_frame = int(ratio * (self.video_frame_count - 1))
        self._seek_to_frame(target_frame)

    def _update_progress(self, progress: float):
        """更新进度条（由播放线程调用）"""
        self._draw_seek_bar(progress)
        current_sec = progress * self.video_duration
        self.current_time_label.config(text=_format_time(current_sec))

    def _update_progress_display(self):
        """手动更新进度显示"""
        if self.video_frame_count > 0:
            progress = self.current_frame_idx / self.video_frame_count
            self._draw_seek_bar(progress)
            current_sec = self.current_frame_idx / self.video_fps if self.video_fps > 0 else 0
            self.current_time_label.config(text=_format_time(current_sec))

    # ══════════════════════════════════════════════
    #  画面渲染
    # ══════════════════════════════════════════════

    def _render_frame(self, frame: np.ndarray):
        """渲染视频帧到 Canvas"""
        if not self.canvas.winfo_exists():
            return

        canvas_w = self.canvas.winfo_width()
        canvas_h = self.canvas.winfo_height()
        if canvas_w <= 1 or canvas_h <= 1:
            return

        # 删除提示文字
        if self.placeholder_text:
            self.canvas.delete(self.placeholder_text)
            self.placeholder_text = None

        # 计算缩放比例（保持宽高比）
        scale = min(canvas_w / self.video_width, canvas_h / self.video_height)
        new_w = int(self.video_width * scale)
        new_h = int(self.video_height * scale)

        # OpenCV BGR → RGB → PIL → PhotoImage
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb).resize((new_w, new_h), Image.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)

        # 居中显示
        self.canvas.delete("video")
        self.canvas.create_image(canvas_w // 2, canvas_h // 2,
                                 image=self._photo, tag="video")

    def _display_frame_at(self, frame_idx: int):
        """显示指定帧"""
        if not self.cap:
            return
        with self.cap_lock:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = self.cap.read()
            if ret:
                self._render_frame(frame)

    def _on_canvas_resize(self, event):
        """窗口大小变化时重新渲染当前帧"""
        if self.cap and not self.is_playing:
            self._display_frame_at(self.current_frame_idx)
        # 重绘进度条
        if self.video_frame_count > 0:
            progress = self.current_frame_idx / self.video_frame_count
            self._draw_seek_bar(progress)

    # ══════════════════════════════════════════════
    #  控制事件
    # ══════════════════════════════════════════════

    def _on_speed_change(self, event=None):
        """倍速变更"""
        speed_str = self.speed_var.get().replace('x', '')
        try:
            self.speed = float(speed_str)
        except ValueError:
            self.speed = 1.0

        # 如果正在播放，停止音频（倍速下不播放音频）
        if self.is_playing and PYGAME_AVAILABLE:
            try:
                if self.speed == 1.0 and self.has_audio:
                    pos_sec = self.current_frame_idx / self.video_fps
                    pygame.mixer.music.play(start=pos_sec)
                else:
                    pygame.mixer.music.stop()
            except Exception:
                pass

    def _on_volume_change(self, value):
        """音量变更"""
        self.volume = int(float(value))
        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.set_volume(self.volume / 100.0)
            except Exception:
                pass

    # ══════════════════════════════════════════════
    #  视频信息
    # ══════════════════════════════════════════════

    def _show_info(self):
        """显示视频信息面板"""
        if not self.video_path or not self.cap:
            messagebox.showinfo("视频信息", "请先打开一个视频文件。")
            return

        fourcc = int(self.cap.get(cv2.CAP_PROP_FOURCC))
        codec = "".join([chr((fourcc >> 8 * i) & 0xFF) for i in range(4)])

        file_size = os.path.getsize(self.video_path)
        if file_size > 1024 ** 3:
            size_str = f"{file_size / (1024**3):.2f} GB"
        elif file_size > 1024 ** 2:
            size_str = f"{file_size / (1024**2):.1f} MB"
        else:
            size_str = f"{file_size / 1024:.0f} KB"

        info = (
            f"文件名：{Path(self.video_path).name}\n"
            f"路径：{self.video_path}\n"
            f"大小：{size_str}\n"
            f"\n"
            f"分辨率：{self.video_width} x {self.video_height}\n"
            f"帧率：{self.video_fps:.2f} fps\n"
            f"总帧数：{self.video_frame_count}\n"
            f"时长：{_format_time(self.video_duration)}\n"
            f"编码：{codec}\n"
            f"\n"
            f"音频：{'有' if self.has_audio else '无/未检测到'}\n"
            f"pygame：{'可用' if PYGAME_AVAILABLE else '不可用'}"
        )

        # 创建信息窗口
        info_win = tk.Toplevel(self.root)
        info_win.title("视频信息")
        info_win.configure(bg=BG_DARK)
        info_win.geometry("450x350")
        info_win.resizable(False, False)

        tk.Label(info_win, text="视频信息", font=(APP_FONT_FAMILY, 14, "bold"),
                 bg=BG_DARK, fg=ACCENT).pack(pady=(16, 8))

        text_widget = tk.Text(info_win, width=50, height=16, bg=BG_PANEL, fg=FG_MAIN,
                              font=("Consolas", 9), relief=tk.FLAT, padx=12, pady=8)
        text_widget.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 8))
        text_widget.insert("1.0", info)
        text_widget.config(state=tk.DISABLED)

        ttk.Button(info_win, text="关闭", command=info_win.destroy).pack(pady=8)

    # ══════════════════════════════════════════════
    #  清理
    # ══════════════════════════════════════════════

    def _on_close(self):
        """窗口关闭"""
        self.stop_event.set()
        self.is_playing = False

        if PYGAME_AVAILABLE:
            try:
                pygame.mixer.music.stop()
                pygame.mixer.quit()
            except Exception:
                pass

        if self.cap:
            self.cap.release()

        # 清理临时音频文件
        if self.audio_file and os.path.exists(self.audio_file):
            try:
                os.unlink(self.audio_file)
            except Exception:
                pass

        self.root.destroy()


def main():
    """主入口"""
    root = tk.Tk()
    app = VideoPlayerApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
