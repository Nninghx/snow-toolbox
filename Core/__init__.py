# 禁止生成 .pyc 文件
import sys
sys.dont_write_bytecode = True

"""
Core 包初始化：统一收敛各子工具顶部重复的 PDFToolBase 动态加载样板。

背景：基类文件名为 'Public base class.py'（含空格），无法通过常规 import 导入；
且子目录直接运行时 sys.path[0] 不是项目根。因此由本包统一负责加载：

- 开发模式：spec_from_file_location 加载同目录 'Public base class.py' 源码；
- 打包(frozen)模式：按 importlib.util.cache_from_source 解析 __pycache__ 下的 .pyc 字节码。

导出符号：
- PDFToolBase            公共基类（授权/图标/字体）
- get_project_root_path  项目根目录解析（兼容 frozen）
- get_pdf_text_font_paths / PdfTextFontMixer / FONT_*  字体混排相关符号
- run_startup_preflight  启动前置流程（授权检查 -> 窗口图标 -> 字体加载）
- APP_FONT_FAMILY        启动前置流程产出的字体族名（模块级，import 即得）
- APP_ICON_PATH          启动前置流程产出的窗口图标路径（模块级，import 即得）
"""

import importlib.util
from pathlib import Path

_MODULE_NAME = 'public_base_class'


def _resolve_base_class_path():
    """解析公共基类文件路径：开发模式用源 .py，frozen 模式用 __pycache__ 下的 .pyc 字节码"""
    base_py = Path(__file__).resolve().parent / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


def _load_public_base_class_module():
    """动态加载文件名含空格的 'Public base class.py'（无法常规 import）。

    注意：必须先把模块注册进 sys.modules 再 exec_module——Python 3.10+ 的
    装饰器（如 @dataclass）解析类定义时会读取 sys.modules.get(cls.__module__),
    未注册会导致 AttributeError: 'NoneType' object has no attribute '__dict__'。
    """
    base_file = _resolve_base_class_path()
    spec = importlib.util.spec_from_file_location(_MODULE_NAME, str(base_file))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载公共基类：{base_file}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(_MODULE_NAME, None)
        raise
    return module


_base_module = _load_public_base_class_module()

# 等价导出公共基类模块的全部公共符号
PDFToolBase = _base_module.PDFToolBase
get_project_root_path = _base_module.get_project_root_path
get_pdf_text_font_paths = _base_module.get_pdf_text_font_paths
PdfTextFontMixer = _base_module.PdfTextFontMixer
FONT_REGULAR_NAME = _base_module.FONT_REGULAR_NAME
FONT_RARE_NAME = _base_module.FONT_RARE_NAME
FONT_ROLE_REGULAR = _base_module.FONT_ROLE_REGULAR
FONT_ROLE_RARE = _base_module.FONT_ROLE_RARE


def run_startup_preflight():
    """复用 Core 公共基类执行启动前置流程：授权检查 -> 窗口图标 -> 字体加载；失败时直接报错"""
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    try:
        base = PDFToolBase(root)
        if not root.winfo_exists():
            raise RuntimeError("授权或窗口初始化失败")

        current_font = getattr(base, 'current_font', None)
        if not current_font:
            raise RuntimeError("公共基类未成功加载字体")

        font_family = current_font[0]
        icon_path = getattr(base, 'icon_path', None)
        return font_family, icon_path
    except Exception as exc:
        if root.winfo_exists():
            root.destroy()
        raise RuntimeError(f"启动前置检查失败：无法使用项目自带字体。{exc}") from exc
    finally:
        if root.winfo_exists():
            root.destroy()


APP_FONT_FAMILY, APP_ICON_PATH = run_startup_preflight()
