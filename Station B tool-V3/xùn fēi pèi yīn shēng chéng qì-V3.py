# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

"""
讯飞配音自动生成工具
自动化调用 https://www.xfzhizuo.cn/make 在线制作页面：
输入文本 -> 选择发音人/格式 -> 生成音频 -> 下载音频到本地。

登录策略：使用一个工具专用的 Edge 配置目录（非默认目录）。
因为 Edge/Chrome 出于安全策略禁止对“默认用户数据目录”开启 Selenium 远程调试，
无法直接复用本机日常 Edge 的登录，改用专用目录：首次运行在弹出的浏览器里登录一次
（扫码/手机验证码），登录态长期保存在该目录，下次直接复用；若登录失效，
工具会自动提示你重新登录并等待你完成。

站点为 Next.js SPA，且内置极验(Geetest)验证码：若生成/合成时弹出验证码，
脚本会暂停并在日志中提示你在浏览器窗口里手动滑过，识别通过后自动继续。
"""

import os
import time
import importlib.util
import threading
from pathlib import Path


def _resolve_base_class_path():
    """解析公共基类文件路径，打包后自动使用 .pyc 字节码"""
    base_py = Path(__file__).resolve().parent.parent / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog

# 导入公共基类
_base_spec = importlib.util.spec_from_file_location(
    "public_base_class",
    _resolve_base_class_path()
)
_base_module = importlib.util.module_from_spec(_base_spec)
_base_spec.loader.exec_module(_base_module)
PDFToolBase = _base_module.PDFToolBase
del _base_spec, _base_module

# 可选依赖：Selenium / pyperclip（缺失时给出明确提示，不做静默回退）
try:
    from selenium import webdriver
    from selenium.webdriver.edge.service import Service as EdgeService
    from selenium.webdriver.edge.options import Options as EdgeOptions
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False

try:
    import pyperclip
    PYPERCLIP_AVAILABLE = True
except ImportError:
    PYPERCLIP_AVAILABLE = False


# ============================================================================
# 站点与选择器配置（页面改版时优先在此处调整）
# ============================================================================
MAKE_URL = "https://www.xfzhizuo.cn/make"
USER_URL = "https://www.xfzhizuo.cn/user"

# Microsoft Edge 浏览器可执行文件路径（不存在时交由 Selenium 自动定位）
EDGE_BINARY = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

SEL_EDITOR = (By.CSS_SELECTOR, "div.ssml-editor[contenteditable='true']")
SEL_LOGIN_BTN = (By.XPATH, "//button[normalize-space()='登录']")
SEL_GEN_BTN = (By.XPATH, "//button[normalize-space()='生成音频']")
SEL_CONFIRM_SYNTH = (By.XPATH, "//button[normalize-space()='确认合成']")
SEL_FMT_WAV = (By.XPATH, "//label[contains(.,'WAV')] | //span[normalize-space()='WAV']/ancestor::label[1]")
SEL_FMT_MP3 = (By.XPATH, "//label[contains(.,'MP3')] | //span[normalize-space()='MP3']/ancestor::label[1]")
SEL_DOWNLOAD_BTN = (By.XPATH, "//button[contains(.,'下载')]")
SEL_FIRST_ROW_CHECK = (By.CSS_SELECTOR, "table tbody tr input[type='checkbox'], .ant-table-row input[type='checkbox']")

# 极验验证码容器（出现即等待人工介入）
GEETEST_SELECTORS = (
    ".geetest_captcha", ".geetest_panel", "#geetest_box", ".geetest_holder",
)

AUDIO_EXTS = (".wav", ".mp3")


def get_base_dir():
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def default_profile_dir():
    """返回工具专用的 Edge 配置目录（非默认目录，避开 Edge 对默认 profile 禁用远程调试的安全限制）。

    首次使用需在此目录对应的浏览器窗口中登录一次；登录态长期保存于该目录，
    下次直接复用；若失效，工具会自动提示重新登录。
    """
    d = get_base_dir() / ".xf_edge_profile"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return str(d)


def default_download_dir():
    home = Path.home()
    dl = home / "Downloads"
    return str(dl if dl.exists() else home)


class XFVoiceApp(PDFToolBase):
    def __init__(self, root):
        super().__init__(root)
        if not root.winfo_exists():
            return
        self.root = root
        self.root.title("讯飞配音自动生成")
        self.root.minsize(720, 620)

        self.driver = None
        self.worker = None
        self._cancel = threading.Event()

        self._build_ui()

        if not SELENIUM_AVAILABLE:
            self._log("未检测到 Selenium，请安装：pip install selenium webdriver-manager")
        if not PYPERCLIP_AVAILABLE:
            self._log("未检测到 pyperclip（文本粘贴更稳），建议安装：pip install pyperclip")

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)

        # 文本输入
        txt_frame = ttk.LabelFrame(main, text="配音文本（最多 10000 字，可直接粘贴）", padding=6)
        txt_frame.grid(row=0, column=0, sticky="nsew")
        txt_frame.columnconfigure(0, weight=1)
        txt_frame.rowconfigure(0, weight=1)
        main.rowconfigure(0, weight=3)

        self.text_input = scrolledtext.ScrolledText(txt_frame, height=10, wrap="word")
        self.text_input.grid(row=0, column=0, sticky="nsew")

        # 参数区
        opt = ttk.LabelFrame(main, text="生成参数", padding=8)
        opt.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        main.rowconfigure(1, weight=0)

        ttk.Label(opt, text="发音人名称：").grid(row=0, column=0, sticky="w")
        self.speaker_var = tk.StringVar(value="晓晗")
        ttk.Entry(opt, textvariable=self.speaker_var, width=18).grid(row=0, column=1, sticky="w")
        ttk.Label(opt, text="（留空则用页面当前默认发音人）").grid(row=0, column=2, columnspan=2, sticky="w", padx=6)

        ttk.Label(opt, text="导出格式：").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.format_var = tk.StringVar(value="WAV")
        ttk.Radiobutton(opt, text="WAV", value="WAV", variable=self.format_var).grid(row=1, column=1, sticky="w", pady=(6, 0))
        ttk.Radiobutton(opt, text="MP3", value="MP3", variable=self.format_var).grid(row=1, column=2, sticky="w", pady=(6, 0))

        ttk.Label(opt, text="保存目录：").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.save_dir_var = tk.StringVar(value=default_download_dir())
        ttk.Entry(opt, textvariable=self.save_dir_var, width=48).grid(row=2, column=1, columnspan=2, sticky="we", pady=(6, 0))
        ttk.Button(opt, text="浏览", command=self._choose_save_dir, width=6).grid(row=2, column=3, sticky="e", pady=(6, 0), padx=(4, 0))
        opt.columnconfigure(1, weight=1)

        # Edge 登录配置（专用目录）
        adv = ttk.LabelFrame(main, text="登录配置（专用 Edge 目录，首次需登录一次）", padding=8)
        adv.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        adv.columnconfigure(1, weight=1)
        main.rowconfigure(2, weight=0)

        ttk.Label(adv, text="专用配置目录：").grid(row=0, column=0, sticky="w")
        self.browser_dir_var = tk.StringVar(value=default_profile_dir())
        ttk.Entry(adv, textvariable=self.browser_dir_var, width=48).grid(row=0, column=1, sticky="we")
        ttk.Button(adv, text="浏览", command=self._choose_browser_dir, width=6).grid(row=0, column=2, sticky="e", padx=(4, 0))

        ttk.Label(adv, text="配置文件(Profile)：").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.profile_var = tk.StringVar(value="Default")
        ttk.Entry(adv, textvariable=self.profile_var, width=18).grid(row=1, column=1, sticky="w", pady=(6, 0))
        ttk.Label(adv, text="提示：首次运行会在弹出的浏览器中需登录一次；登录失效时工具会提醒你重新登录。", foreground="#b36b00").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # 操作按钮
        btns = ttk.Frame(main)
        btns.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        main.rowconfigure(3, weight=0)
        self.run_btn = ttk.Button(btns, text="开始生成并下载", command=self._start)
        self.run_btn.pack(side="left")
        self.cancel_btn = ttk.Button(btns, text="停止", command=self._cancel_run, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))

        # 日志区
        log_frame = ttk.LabelFrame(main, text="运行日志", padding=6)
        log_frame.grid(row=4, column=0, sticky="nsew", pady=(8, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        main.rowconfigure(4, weight=2)

        self.log_box = scrolledtext.ScrolledText(log_frame, height=8, state="disabled", wrap="word")
        self.log_box.grid(row=0, column=0, sticky="nsew")

        self.status_var = tk.StringVar(value="就绪")
        ttk.Label(main, textvariable=self.status_var, foreground="#333").grid(
            row=5, column=0, sticky="w", pady=(6, 0))

    def _choose_save_dir(self):
        d = filedialog.askdirectory(title="选择音频保存目录")
        if d:
            self.save_dir_var.set(d)

    def _choose_browser_dir(self):
        d = filedialog.askdirectory(title="选择 Edge 用户数据目录")
        if d:
            self.browser_dir_var.set(d)

    # ------------------------------------------------------------ 日志
    def _log(self, msg):
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        try:
            self.root.after(0, _append)
        except tk.TclError:
            pass

    def _set_status(self, text):
        try:
            self.root.after(0, lambda: self.status_var.set(text))
        except tk.TclError:
            pass

    # ------------------------------------------------------------ 控制
    def _start(self):
        if not SELENIUM_AVAILABLE:
            messagebox.showerror("错误", "未安装 Selenium，无法自动化浏览器。\n请运行: pip install selenium webdriver-manager")
            return
        text = self.text_input.get("1.0", "end").strip()
        if not text:
            messagebox.showinfo("提示", "请先输入需要配音的文本")
            return
        if len(text) > 10000:
            messagebox.showwarning("提示", f"文本长度 {len(text)} 超过 10000 字上限，请精简")
            return
        save_dir = self.save_dir_var.get().strip()
        if not save_dir or not os.path.isdir(save_dir):
            messagebox.showerror("错误", "保存目录不存在，请重新选择")
            return
        browser_dir = self.browser_dir_var.get().strip()
        if not browser_dir:
            messagebox.showerror("错误", "专用配置目录不能为空")
            return
        try:
            os.makedirs(browser_dir, exist_ok=True)
        except Exception:
            messagebox.showerror("错误", f"无法创建专用配置目录：{browser_dir}")
            return

        self.run_btn.configure(state="disabled", text="运行中...")
        self.cancel_btn.configure(state="normal")
        self._cancel.clear()

        params = dict(
            text=text,
            speaker=self.speaker_var.get().strip(),
            fmt=self.format_var.get(),
            save_dir=save_dir,
            browser_dir=browser_dir,
            profile=self.profile_var.get().strip() or "Default",
        )
        self.worker = threading.Thread(target=self._run_task, args=(params,), daemon=True)
        self.worker.start()

    def _cancel_run(self):
        self._cancel.set()
        self._log("已请求停止，正在清理...")

    def _finish_ui(self, success_msg=None):
        def _ui():
            self.run_btn.configure(state="normal", text="开始生成并下载")
            self.cancel_btn.configure(state="disabled")
            if success_msg:
                self.status_var.set(success_msg)
            else:
                self.status_var.set("就绪")
        try:
            self.root.after(0, _ui)
        except tk.TclError:
            pass

    # -------------------------------------------------------- 主任务
    def _run_task(self, p):
        try:
            self._set_status("正在启动浏览器...")
            self.driver = self._create_driver(p)
            self._log("浏览器已启动（复用登录配置）")
            self._navigate_and_fill(p)
            self._generate(p)
            self._download(p)
        except _Abort as e:
            self._log(f"已中止：{e}")
            self._set_status("已中止")
        except Exception as e:
            self._log(f"出错：{e}")
            self._set_status("失败")
        finally:
            self._cleanup()
            self._finish_ui()

    def _check_cancel(self):
        if self._cancel.is_set():
            raise _Abort("用户取消")

    # ------------------------------------------------------- WebDriver
    def _locate_driver(self):
        """优先查找项目自带的 msedgedriver.exe（Core 目录 → 工具目录）。"""
        candidates = []
        try:
            candidates.append(self._get_project_root() / "Core" / "msedgedriver.exe")
        except Exception:
            pass
        candidates.append(get_base_dir() / "msedgedriver.exe")
        for c in candidates:
            if c.exists():
                return str(c)
        return None

    def _count_browser_running(self):
        """统计正在运行的 msedge 进程数（用于判断目标 profile 是否被锁定）。"""
        try:
            import subprocess
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq msedge.exe"],
                capture_output=True, text=True, timeout=8,
            ).stdout or ""
            return sum(1 for line in out.splitlines() if "msedge.exe" in line.lower())
        except Exception:
            return 0

    def _create_driver(self, p):
        # 专用配置目录与日常 Edge 互不影响；仅在目录仍被上一个实例占用时提醒
        running = self._count_browser_running()
        if running:
            self._log(f"提示：当前有 {running} 个 msedge 进程（不影响专用配置目录），直接启动自动化窗口。")

        opts = EdgeOptions()
        if os.path.isfile(EDGE_BINARY):
            opts.binary_location = EDGE_BINARY
        opts.add_argument(f"--user-data-dir={p['browser_dir']}")
        opts.add_argument(f"--profile-directory={p['profile']}")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-first-run")
        opts.add_argument("--no-default-browser-check")
        opts.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
        opts.add_experimental_option("useAutomationExtension", False)
        prefs = {
            "download": {
                "prompt_for_download": False,
                "default_directory": p["save_dir"],
                "directory_upgrade": True,
            },
            "safebrowsing": {"enabled": False},
        }
        opts.add_experimental_option("prefs", prefs)

        errors = []

        # 1) 优先用本地驱动（版本可控，避免 Selenium Manager 下载不匹配驱动）
        drv = self._locate_driver()
        if drv:
            try:
                self._log(f"使用本地驱动：{drv}")
                return webdriver.Edge(service=EdgeService(drv), options=opts)
            except Exception as e:
                errors.append(f"本地驱动: {str(e)[:160]}")
                self._log(f"本地驱动启动失败：{str(e)[:160]}")

        # 2) Selenium Manager 自动解析
        try:
            return webdriver.Edge(options=opts)
        except Exception as e:
            errors.append(f"Selenium Manager: {str(e)[:160]}")
            self._log(f"Selenium Manager 启动失败：{str(e)[:160]}")

        # 3) webdriver-manager 兼底
        try:
            from webdriver_manager.microsoft import EdgeChromiumDriverManager
            svc = EdgeService(EdgeChromiumDriverManager().install())
            return webdriver.Edge(service=svc, options=opts)
        except Exception as e:
            errors.append(f"webdriver-manager: {str(e)[:160]}")

        raise _Abort(
            "无法启动 Edge 自动化。常见原因是目标 Edge 用户数据目录仍被后台进程占用，"
            "请彻底退出 Edge（含后台进程）后重试。详细：" + " | ".join(errors)
        )

    def _wait(self, timeout=25):
        return WebDriverWait(self.driver, timeout, poll_frequency=0.5)

    def _focus_make_tab(self):
        """登录可能在新标签/发生跳转，尽量切到 URL 含 /make 的标签。"""
        try:
            handles = self.driver.window_handles
            for h in handles:
                try:
                    self.driver.switch_to.window(h)
                    if '/make' in (self.driver.current_url or ''):
                        return True
                except Exception:
                    continue
            if handles:
                self.driver.switch_to.window(handles[-1])
            return False
        except Exception:
            return False

    def _is_logged_in(self):
        self._focus_make_tab()
        try:
            return self.driver.find_element(*SEL_GEN_BTN).is_displayed()
        except Exception:
            return False

    def _ensure_logged_in(self, timeout=300):
        """已登录则直接返回；否则提示用户在弹出的浏览器里登录（扫码/验证码），轮询等待完成。"""
        if self._is_logged_in():
            self._log("已检测到登录状态（生成音频按钮已就绪）")
            return
        self._log("⚠ 当前未登录。请在弹出的浏览器窗口中登录讯飞配音 VIP 账号（扫码/手机验证码），登录成功后会自动继续……")
        self._set_status("等待你在浏览器中登录...")
        end = time.time() + timeout
        last_nav = time.time()
        while time.time() < end:
            self._check_cancel()
            if self._is_logged_in():
                self._log("检测到登录成功，继续执行。")
                time.sleep(0.8)
                return
            # 每 20 秒刷新一次制作页，以纠正登录跳转/多标签导致的检测失效
            if time.time() - last_nav > 20:
                try:
                    self._focus_make_tab()
                    self.driver.get(MAKE_URL)
                    self._log("刷新制作页以确认登录状态...")
                except Exception:
                    pass
                last_nav = time.time()
            time.sleep(2.0)
        raise _Abort("等待登录超时（约 5 分钟）。请重新运行工具并在浏览器中完成登录。")

    # ------------------------------------------------------ 输入文本
    def _navigate_and_fill(self, p):
        self._check_cancel()
        self._set_status("打开制作页面...")
        self.driver.get(MAKE_URL)

        self._log("等待页面渲染...")
        self._wait(30).until(EC.presence_of_element_located(SEL_EDITOR))

        # 登录状态：未登录则提示用户在弹出的浏览器中登录，并等待其完成后自动继续
        self._ensure_logged_in()

        editor = self._wait().until(EC.presence_of_element_located(SEL_EDITOR))
        ActionChains(self.driver).move_to_element(editor).click().perform()
        time.sleep(0.3)

        # 清空原有内容
        try:
            ActionChains(self.driver).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
            editor.send_keys(Keys.DELETE)
        except Exception:
            pass

        # 优先剪贴板粘贴（ProseMirror 富文本对粘贴支持最稳）
        pasted = False
        if PYPERCLIP_AVAILABLE:
            pyperclip.copy(p["text"])
            ActionChains(self.driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
            time.sleep(0.6)
            pasted = len(editor.text.strip()) > 0

        if not pasted:
            self._log("剪贴板粘贴未生效，改用逐字输入...")
            ActionChains(self.driver).send_keys(p["text"]).perform()
            time.sleep(0.4)

        content_len = len(editor.text.strip())
        if content_len == 0:
            raise _Abort("文本未能输入到编辑区，请手动在浏览器粘贴后重试，或联系维护更新选择器。")
        self._log(f"文本已写入编辑区（约 {content_len} 字）")

        # 可选：选择发音人
        if p["speaker"]:
            self._select_speaker(p["speaker"])

    def _select_speaker(self, name):
        self._log(f"尝试选择发音人：{name}")
        try:
            btn = self._wait(10).until(
                EC.element_to_be_clickable((By.XPATH, f"//button[contains(.,'{name}')]"))
            )
            btn.click()
            time.sleep(0.5)
            self._log(f"已选择发音人：{name}")
        except Exception:
            self._log(f"未找到发音人『{name}』，将沿用页面当前默认发音人。")

    # ------------------------------------------------------ 生成音频
    def _generate(self, p):
        self._check_cancel()
        self._set_status("点击生成音频...")
        gen = self._wait().until(EC.element_to_be_clickable(SEL_GEN_BTN))
        gen.click()
        self._log("已点击『生成音频』，等待作品设置弹窗...")
        time.sleep(1.0)
        self._handle_captcha()

        # 选择格式
        try:
            fmt_sel = SEL_FMT_MP3 if p["fmt"] == "MP3" else SEL_FMT_WAV
            radio = self.driver.find_elements(*fmt_sel)
            if radio:
                radio[0].click()
                self._log(f"已选择格式：{p['fmt']}")
            else:
                self._log("未定位到格式单选框，沿用默认格式。")
        except Exception as e:
            self._log(f"选择格式失败（沿用默认）：{e}")

        # 确认合成
        self._check_cancel()
        try:
            confirm = self._wait(15).until(EC.element_to_be_clickable(SEL_CONFIRM_SYNTH))
            confirm.click()
            self._log("已点击『确认合成』。")
        except Exception:
            raise _Abort("未找到『确认合成』按钮，可能弹窗结构变化或被验证码拦截。")

        time.sleep(1.0)
        self._handle_captcha()
        # 处理可能出现的“AI 标识说明 / 订单支付”等后续弹窗
        self._dismiss_extra_dialogs()

    def _dismiss_extra_dialogs(self):
        # 依次尝试点击常见后续确认按钮；出现才点，不出现跳过
        for label in ("确认", "去下载", "下载"):
            self._check_cancel()
            try:
                els = self.driver.find_elements(By.XPATH, f"//button[normalize-space()='{label}']")
                for el in els:
                    try:
                        if el.is_displayed():
                            el.click()
                            self._log(f"已处理弹窗按钮：『{label}』")
                            time.sleep(1.0)
                            break
                    except Exception:
                        continue
            except Exception:
                pass
            # “去下载”会跳转到 /user，出现即结束
            try:
                if self.driver.find_elements(*SEL_DOWNLOAD_BTN):
                    return
            except Exception:
                pass

    # ------------------------------------------------------ 下载音频
    def _download(self, p):
        self._check_cancel()
        self._set_status("进入下载页...")

        # 若当前不在 /user，主动导航
        if USER_URL.split('/')[2] not in self.driver.current_url:
            try:
                self.driver.get(USER_URL)
            except Exception:
                pass
        try:
            self._wait(20).until(EC.presence_of_element_located(SEL_DOWNLOAD_BTN))
        except Exception:
            self._log("下载页未就绪，尝试直接导航到个人中心...")
            self.driver.get(USER_URL)

        before = self._snapshot_files(p["save_dir"])

        # 勾选第一条作品（最新）后点击下载
        try:
            checks = self.driver.find_elements(*SEL_FIRST_ROW_CHECK)
            if checks:
                checks[0].click()
                time.sleep(0.4)
                self._log("已勾选最新作品。")
            else:
                self._log("未找到作品复选框，可能列表首行即为默认选中或结构变化。")
        except Exception as e:
            self._log(f"勾选作品失败：{e}")

        self._check_cancel()
        clicked = False
        try:
            dl_btns = self.driver.find_elements(*SEL_DOWNLOAD_BTN)
            for b in dl_btns:
                if b.is_displayed() and "删除" not in (b.text or ""):
                    b.click()
                    clicked = True
                    self._log("已点击『下载』，等待浏览器保存文件...")
                    break
        except Exception as e:
            self._log(f"点击下载按钮失败：{e}")

        if not clicked:
            self._log("未能自动点击下载。请在浏览器中手动点击最新作品的『下载』，脚本会自动检测保存的文件。")

        self._handle_captcha()
        path = self._wait_for_download(p["save_dir"], before, timeout=180)
        if not path:
            raise _Abort("超时未在保存目录检测到音频文件。请确认已在浏览器完成下载。")

        # 重命名为更友好的名称
        final = self._rename_audio(path, p["text"])
        self._log(f"音频已保存：{final}")
        self._set_status(f"完成：{os.path.basename(final)}")
        try:
            os.startfile(os.path.dirname(final))
        except Exception:
            pass

    # ---------------------------------------------------- 辅助函数
    def _snapshot_files(self, d):
        out = {}
        try:
            for name in os.listdir(d):
                fp = os.path.join(d, name)
                if os.path.isfile(fp) and (name.endswith(AUDIO_EXTS) or name.endswith(".crdownload")):
                    out[name] = os.path.getsize(fp)
        except Exception:
            pass
        return out

    def _wait_for_download(self, d, before, timeout):
        end = time.time() + timeout
        self._log("等待下载文件出现...")
        while time.time() < end:
            self._check_cancel()
            now = self._snapshot_files(d)
            new_files = [n for n in now if n not in before and not n.endswith(".crdownload")]
            # 新增且大小稳定，视为下载完成
            for n in new_files:
                fp = os.path.join(d, n)
                s1 = os.path.getsize(fp)
                time.sleep(1.0)
                if not os.path.exists(fp):
                    continue
                s2 = os.path.getsize(fp)
                if s1 == s2 and s1 > 0:
                    return fp
            time.sleep(0.8)
        return None

    def _rename_audio(self, path, text):
        try:
            ext = os.path.splitext(path)[1]
            stem = "".join(ch for ch in text[:12] if ch not in '\\/:*?"<>|').strip()
            stem = stem or "配音"
            new_name = f"{stem}_{time.strftime('%H%M%S')}{ext}"
            new_path = os.path.join(os.path.dirname(path), new_name)
            if os.path.exists(new_path):
                return path
            os.rename(path, new_path)
            return new_path
        except Exception:
            return path

    def _handle_captcha(self, timeout=120):
        """检测到极验验证码时暂停，等待用户在浏览器窗口手动完成。"""
        found = False
        for sel in GEETEST_SELECTORS:
            try:
                for el in self.driver.find_elements(By.CSS_SELECTOR, sel):
                    try:
                        if el.is_displayed() and el.size.get("height", 0) > 30:
                            found = True
                            break
                    except Exception:
                        continue
            except Exception:
                pass
            if found:
                break
        if not found:
            return
        self._log("⚠ 检测到验证码，请在弹出的浏览器窗口中手动完成滑块/验证，脚本将自动继续...")
        self._set_status("等待人工完成验证码...")
        end = time.time() + timeout
        while time.time() < end:
            self._check_cancel()
            still = False
            for sel in GEETEST_SELECTORS:
                try:
                    for el in self.driver.find_elements(By.CSS_SELECTOR, sel):
                        try:
                            if el.is_displayed() and el.size.get("height", 0) > 30:
                                still = True
                                break
                        except Exception:
                            continue
                except Exception:
                    pass
                if still:
                    break
            if not still:
                self._log("验证码已完成，继续执行。")
                time.sleep(0.8)
                return
            time.sleep(1.0)
        self._log("验证码等待超时，后续步骤可能失败。")

    def _cleanup(self):
        try:
            if self.driver:
                self.driver.quit()
                self._log("浏览器已关闭。")
        except Exception:
            pass
        self.driver = None


class _Abort(Exception):
    """用户取消或可预期的中止原因"""


def main():
    root = tk.Tk()
    XFVoiceApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
