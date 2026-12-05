# 禁止生成 .pyc 文件，避免输出目录被污染
import sys
sys.dont_write_bytecode = True

import math
import threading
import time
import importlib.util
from pathlib import Path

import flet as ft
from flet.canvas import Canvas, Line, Circle, Arc, Path as CanvasPath, Text as CanvasText


def get_project_root():
    """返回项目根目录。"""
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_base_class_path():
    """解析公共基类文件路径，打包后自动使用 .pyc 字节码"""
    base_py = get_project_root() / 'Core' / 'Public base class.py'
    if getattr(sys, 'frozen', False):
        return Path(importlib.util.cache_from_source(str(base_py)))
    return base_py


def run_startup_preflight():
    """执行启动前置检查：加载公共基类并验证字体可用性。"""
    base_file = _resolve_base_class_path()
    spec = importlib.util.spec_from_file_location('public_base_class', str(base_file))
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载公共基类：{base_file}")
    module = importlib.util.module_from_spec(spec)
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
        font_family = current_font[0]
        icon_path = str(base._get_project_root() / 'Image' / 'icon.ico')
        return font_family, icon_path
    finally:
        try:
            if root.winfo_exists():
                root.destroy()
        except Exception:
            pass


def compute_distance(radius: float, wrap_deg: float) -> tuple[float, float]:
    """核心几何模型（过球心的竖直截面侧视图）：

    线从半球顶点贴住球面滑行，经过贴附角 wrap_deg（φ，自顶点量起）
    后在切点 T 脱离表面，沿 T 点切线直线飞出，落到平面上 P 点。
    出射切线与平面的俯角数值上等于 φ，半径 OT 垂直切线，
    △OTP 为直角三角形（直角在 T），故 sin φ = R / d，即 d = R / sin φ。

    返回 (落点距离 d, 切点高度角 α = 90° − φ)。
    """
    if radius <= 0:
        raise ValueError("半径必须大于 0")
    if not (0 < wrap_deg <= 90):
        raise ValueError("贴附角必须满足 0° < φ ≤ 90°")
    phi = math.radians(wrap_deg)
    d = radius / math.sin(phi)
    alpha = 90.0 - wrap_deg
    return d, alpha


def run_selftest():
    """解析值自检：φ=90° → d=R；φ=30°,R=1 → d=2；非法输入抛 ValueError。"""
    d, alpha = compute_distance(1.0, 90.0)
    assert abs(d - 1.0) < 1e-9 and abs(alpha - 0.0) < 1e-9, (d, alpha)
    d, alpha = compute_distance(1.0, 30.0)
    assert abs(d - 2.0) < 1e-9 and abs(alpha - 60.0) < 1e-9, (d, alpha)
    d, _ = compute_distance(5.0, 45.0)
    assert abs(d - 5.0 / math.sqrt(0.5)) < 1e-9, d
    for bad in ((1.0, 0.0), (1.0, 91.0), (0.0, 30.0), (-2.0, 45.0)):
        try:
            compute_distance(*bad)
            raise AssertionError(f"非法输入未报错: {bad}")
        except ValueError:
            pass
    print("自检通过：3 组解析值与 4 组非法输入校验全部正确")


# 自检模式不需要 GUI，跳过授权/字体预检
if "--selftest" in sys.argv:
    APP_FONT_FAMILY, APP_ICON_PATH = None, None
else:
    APP_FONT_FAMILY, APP_ICON_PATH = run_startup_preflight()

# 画布世界坐标 → 屏幕坐标的绘图常量
CANVAS_W, CANVAS_H = 680, 380
MARGIN_L, MARGIN_R, MARGIN_T, GROUND_Y = 40, 40, 24, CANVAS_H - 48


class TangentDistanceApp:
    """半球切线距离计算器 Flet 应用"""

    def __init__(self, page: ft.Page):
        self.page = page
        self.font_family = APP_FONT_FAMILY

        page.title = "半球切线距离计算器"
        page.window.width = 760
        page.window.height = 1080
        page.window.min_width = 560
        page.window.min_height = 640
        page.padding = 0
        page.bgcolor = ft.Colors.GREY_100
        page.theme = ft.Theme(font_family=self.font_family)
        page.window.icon = APP_ICON_PATH

        self.radius_field = ft.TextField(
            label="半球半径 R", value="1", width=150, border_radius=8,
            content_padding=10, text_size=14, keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.radius_slider = ft.Slider(
            min=0.1, max=10, value=1, divisions=99, label="R", expand=True,
            active_color=ft.Colors.BLUE_600,
            on_change=self._on_radius_slider,
        )
        self.phi_field = ft.TextField(
            label="贴附角 φ（自顶点沿球面，度）", value="30", width=220,
            border_radius=8,
            content_padding=10, text_size=14, keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.phi_slider = ft.Slider(
            min=1, max=90, value=30, divisions=89, label="φ", expand=True,
            active_color=ft.Colors.ORANGE_700,
            on_change=self._on_phi_slider,
        )

        self.result_text = ft.Text("", size=18, weight=ft.FontWeight.BOLD,
                                    font_family=self.font_family)
        self.detail_text = ft.Text("", size=13, color=ft.Colors.BLUE_GREY_700,
                                    font_family=self.font_family)
        self.error_text = ft.Text("", size=13, color=ft.Colors.RED_700,
                                   visible=False, font_family=self.font_family)
        self.canvas = Canvas(width=CANVAS_W, height=CANVAS_H)
        self._anim_playing = False
        self.play_button = ft.IconButton(
            icon=ft.Icons.PLAY_ARROW, tooltip="线扫动动画：φ 自动来回扫描，半球保持不动",
            icon_color=ft.Colors.GREEN_700, on_click=self._toggle_anim,
        )

        self._build_ui()
        self._refresh()

    # ---------- 界面搭建 ----------

    def _make_card(self, title, content):
        return ft.Container(
            content=ft.Column([
                ft.Text(title, size=13, weight=ft.FontWeight.BOLD,
                        color=ft.Colors.BLUE_GREY_700, font_family=self.font_family),
                content,
            ], spacing=8),
            padding=12, border_radius=10,
            bgcolor=ft.Colors.WHITE,
            border=ft.border.all(1, ft.Colors.GREY_200),
        )

    def _build_ui(self):
        input_card = self._make_card("参数输入（文本框与滑块联动）", ft.Column([
            ft.Row([self.radius_field, self.radius_slider], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([self.phi_field, self.phi_slider], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ], spacing=10))

        result_card = self._make_card("计算结果 d = R / sin φ", ft.Column([
            self.result_text, self.detail_text, self.error_text,
        ], spacing=6))

        view_card = self._make_card("侧视图（绿弧 = 贴球段，红线 = 脱离后直线段，半球固定不动）", ft.Column([
            ft.Row([self.play_button,
                    ft.Text("播放后 φ 自动来回扫动，仅线在动；落点超出视野时红线截断画箭头",
                            size=12, color=ft.Colors.BLUE_GREY_600)],
                   spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.Row([ft.Container(self.canvas, border_radius=8, bgcolor=ft.Colors.WHITE,
                                 border=ft.border.all(1, ft.Colors.GREY_200))]),
        ], spacing=8))

        self.page.add(
            ft.Container(
                content=ft.Column([
                    ft.Row([
                        ft.Icon(ft.Icons.TOUCH_APP, size=32, color=ft.Colors.BLUE),
                        ft.Text("半球切线距离计算器", size=26, weight=ft.FontWeight.BOLD),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                    ft.Divider(thickness=1, opacity=0.3),
                    input_card, result_card, view_card,
                ], spacing=10, scroll=ft.ScrollMode.AUTO, expand=True),
                padding=12, expand=True,
            ),
        )

    # ---------- 事件处理 ----------

    def _on_radius_slider(self, e):
        self.radius_field.value = f"{float(e.control.value):g}"
        self._refresh()

    def _on_phi_slider(self, e):
        self.phi_field.value = f"{float(e.control.value):g}"
        self._refresh()

    def _toggle_anim(self, e):
        """播放/暂停线扫动动画：只有 φ 在变，半球与视角固定不动。"""
        self._anim_playing = not self._anim_playing
        self.play_button.icon = (ft.Icons.PAUSE if self._anim_playing
                                 else ft.Icons.PLAY_ARROW)
        if self._anim_playing:
            threading.Thread(target=self._anim_loop, daemon=True).start()
        self.page.update()

    def _anim_loop(self):
        """后台扫动循环：φ 在 1°↔90° 间往返，通过 run_thread 回主线程刷 UI。"""
        try:
            phi = float((self.phi_field.value or "30").strip())
        except ValueError:
            phi = 30.0
        phi = min(max(phi, 1.0), 90.0)
        direction = 1.0
        while self._anim_playing:
            time.sleep(0.03)
            phi += direction * 0.7
            if phi >= 90.0:
                phi, direction = 90.0, -1.0
            elif phi <= 1.0:
                phi, direction = 1.0, 1.0

            def apply(p=phi):
                self.phi_field.value = f"{p:g}"
                self.phi_slider.value = p
                self._refresh()
            self.page.run_thread(apply)

    def _refresh(self):
        """读取输入 → 校验 → 更新结果文本与画布；非法输入时画布保留上一次图形。"""
        try:
            radius = float((self.radius_field.value or "").strip())
            phi = float((self.phi_field.value or "").strip())
        except ValueError:
            self._show_error("请输入有效的数字")
            return
        try:
            d, alpha = compute_distance(radius, phi)
        except ValueError as exc:
            self._show_error(str(exc))
            return

        self.error_text.visible = False
        self.result_text.value = f"落点 P 到球心 O 的距离 d = {d:.4f}"
        self.result_text.color = ft.Colors.BLUE_700
        self.detail_text.value = (
            f"d = R / sin φ = {radius:g} / sin {phi:g}° = {d:.4f}　|　"
            f"切点高度角 α = 90° − φ = {alpha:.1f}°　|　出射俯角 = φ = {phi:g}°"
        )
        self._draw(radius, phi, d, alpha)
        self.page.update()

    def _show_error(self, message):
        self.error_text.value = message
        self.error_text.visible = True
        self.result_text.value = "输入无效，无法计算"
        self.result_text.color = ft.Colors.RED_700
        self.page.update()

    # ---------- 绘图 ----------

    def _draw(self, radius: float, phi_deg: float, d: float, alpha_deg: float):
        """按世界坐标（O 为原点、平面为 x 轴、向上为 y）绘制侧视图。"""
        phi = math.radians(phi_deg)
        # 关键点世界坐标：T = (R·sinφ, R·cosφ)，脱离后沿方向 (−cosφ, sinφ) 反向延长
        tx, ty = radius * math.sin(phi), radius * math.cos(phi)
        seg_pt = radius / math.tan(phi) if phi_deg < 90 else 0.0
        ext = seg_pt + 0.35 * radius + 0.15 * seg_pt
        sx_w, sy_w = d - ext * math.cos(phi), ext * math.sin(phi)

        # 固定视角：比例尺只随 R 变化，视野恒为 x∈[−R, 6R]，半球在画布上纹丝不动
        x_min = -radius
        scale = min((CANVAS_W - MARGIN_L - MARGIN_R) / (7.0 * radius),
                    (GROUND_Y - MARGIN_T) / (1.35 * radius))
        ox = MARGIN_L + radius * scale   # 球心 O 的屏幕 x

        def to_screen(wx, wy):
            return ox + wx * scale, GROUND_Y - wy * scale

        o_s = to_screen(0, 0)
        p_s = to_screen(d, 0)
        t_s = to_screen(tx, ty)
        s_s = to_screen(sx_w, sy_w)
        apex_s = to_screen(0, radius)
        left_s = to_screen(-radius, 0)
        right_s = to_screen(radius, 0)
        # 落点是否超出固定视野；出界时红线在右缘截断
        p_visible = p_s[0] <= CANVAS_W - 24
        if p_visible:
            line_end = p_s
        else:
            x_edge = CANVAS_W - 26
            tt = (x_edge - s_s[0]) / (p_s[0] - s_s[0])
            line_end = (x_edge, s_s[1] + tt * (p_s[1] - s_s[1]))

        shapes = []
        # 平面（地面线，横贯画布）
        shapes.append(Line(0, GROUND_Y, CANVAS_W, GROUND_Y, paint=ft.Paint(
            color=ft.Colors.BLUE_GREY_800, stroke_width=3, stroke_cap=ft.StrokeCap.ROUND)))
        # 半球体：先填充扇形域，再描边半圆弧（注意：本版 flet Arc 角度为视觉逆时针，
        # 上半圆需 start=π、sweep=−π，使弧经过屏幕上方）
        shapes.append(Arc(x=o_s[0], y=o_s[1], width=2 * radius * scale,
                          height=2 * radius * scale,
                          start_angle=math.pi, sweep_angle=-math.pi, use_center=True,
                          paint=ft.Paint(color="66B3E5FA", style=ft.PaintingStyle.FILL)))
        shapes.append(Arc(x=o_s[0], y=o_s[1], width=2 * radius * scale,
                          height=2 * radius * scale,
                          start_angle=math.pi, sweep_angle=-math.pi, use_center=False,
                          paint=ft.Paint(color=ft.Colors.BLUE_600, stroke_width=2.5,
                                         anti_alias=True)))
        # 贴球段：自顶点沿球面到切点 T 的加粗绿色高亮弧（顶点=π/2，向 π/2−φ 扫）
        shapes.append(Arc(x=o_s[0], y=o_s[1], width=2 * radius * scale,
                          height=2 * radius * scale,
                          start_angle=math.pi / 2, sweep_angle=-phi, use_center=False,
                          paint=ft.Paint(color=ft.Colors.GREEN_600, stroke_width=5,
                                         stroke_cap=ft.StrokeCap.ROUND, anti_alias=True)))
        # 切线 S → P（红色；P 出界时截断并画箭头）
        red_paint = ft.Paint(color=ft.Colors.RED_600, stroke_width=2.5,
                             stroke_cap=ft.StrokeCap.ROUND)
        shapes.append(Line(*s_s, *line_end, paint=red_paint))
        if not p_visible:
            ang = math.atan2(line_end[1] - s_s[1], line_end[0] - s_s[0])
            for sgn in (1, -1):
                shapes.append(Line(line_end[0], line_end[1],
                                   line_end[0] - 14 * math.cos(ang - sgn * 0.45),
                                   line_end[1] - 14 * math.sin(ang - sgn * 0.45),
                                   paint=red_paint))
            shapes.append(CanvasText(
                x=CANVAS_W - 206, y=line_end[1] - 26,
                text=f"P 在屏幕外，d = {d:.3f}",
                style=ft.TextStyle(size=13, color=ft.Colors.RED_700,
                                   weight=ft.FontWeight.BOLD)))
        # 半径 O → T（灰色虚线，切点处垂直）
        shapes.append(Line(*o_s, *t_s, paint=ft.Paint(
            color=ft.Colors.GREY_500, stroke_width=1.5, stroke_dash_pattern=[6, 4])))
        # 切点处直角标记（小方块）
        k = 9
        u1 = ((o_s[0] - t_s[0]), (o_s[1] - t_s[1]))
        n1 = math.hypot(*u1) or 1.0
        d1 = (u1[0] / n1 * k, u1[1] / n1 * k)
        u2 = ((p_s[0] - t_s[0]), (p_s[1] - t_s[1]))
        n2 = math.hypot(*u2) or 1.0
        d2 = (u2[0] / n2 * k, u2[1] / n2 * k)
        shapes.append(CanvasPath(elements=[
            CanvasPath.MoveTo(t_s[0] + d1[0], t_s[1] + d1[1]),
            CanvasPath.LineTo(t_s[0] + d1[0] + d2[0], t_s[1] + d1[1] + d2[1]),
            CanvasPath.LineTo(t_s[0] + d2[0], t_s[1] + d2[1]),
        ], paint=ft.Paint(color=ft.Colors.GREY_600, stroke_width=1.5)))
        # 贴附角 φ 展示：球心 O 处顶点方向与 OT 之间的角域（顶点=π/2，向 π/2−φ 扫）
        wedge_r = 30
        shapes.append(Arc(x=o_s[0], y=o_s[1], width=wedge_r * 2, height=wedge_r * 2,
                          start_angle=math.pi / 2, sweep_angle=-phi, use_center=True,
                          paint=ft.Paint(color=ft.Colors.GREEN_700, stroke_width=1.5)))
        mid_a = -math.pi / 2 + phi / 2
        shapes.append(CanvasText(
            x=o_s[0] + (wedge_r + 14) * math.cos(mid_a) - 6,
            y=o_s[1] + (wedge_r + 14) * math.sin(mid_a) - 8,
            text="φ", style=ft.TextStyle(size=14, color=ft.Colors.GREEN_800)))
        # 落点 P 处的出射俯角弧线（数值等于 φ，仅 P 在界内时绘制）
        if p_visible:
            arc_r = 26
            shapes.append(Arc(x=p_s[0], y=p_s[1], width=arc_r * 2, height=arc_r * 2,
                              start_angle=math.pi, sweep_angle=-phi, use_center=True,
                              paint=ft.Paint(color=ft.Colors.ORANGE_700, stroke_width=1.5)))
            bis = math.radians(phi_deg / 2)
            shapes.append(CanvasText(
                x=p_s[0] - (arc_r + 12) * math.cos(bis) - 4,
                y=p_s[1] - (arc_r + 12) * math.sin(bis) - 8,
                text="φ", style=ft.TextStyle(size=14, color=ft.Colors.ORANGE_800)))
        # O / T / P 三点与标签
        marked_pts = [(o_s, "O", ft.Colors.BLUE_700),
                      (t_s, "T", ft.Colors.GREEN_700)]
        if p_visible:
            marked_pts.append((p_s, "P", ft.Colors.RED_700))
        for pos, label, color in marked_pts:
            shapes.append(Circle(x=pos[0], y=pos[1], radius=4.5,
                                 paint=ft.Paint(color=color, style=ft.PaintingStyle.FILL)))
            offset_y = -18 if label == "T" else 8
            shapes.append(CanvasText(x=pos[0] - 5, y=pos[1] + offset_y,
                                     text=label, style=ft.TextStyle(
                                         size=15, color=color, weight=ft.FontWeight.BOLD)))
        # 距离 d 标注（平面下方居中，仅 P 在界内时绘制，出界时改用屏幕外提示）
        if p_visible:
            shapes.append(CanvasText(
                x=(o_s[0] + p_s[0]) / 2 - 40, y=GROUND_Y + 10,
                text=f"d = {d:.3f}",
                style=ft.TextStyle(size=14, color=ft.Colors.BLUE_GREY_800,
                                   weight=ft.FontWeight.BOLD)))
        # 顶点与半径参考标注
        shapes.append(Circle(x=apex_s[0], y=apex_s[1], radius=3.5,
                             paint=ft.Paint(color=ft.Colors.GREEN_700,
                                            style=ft.PaintingStyle.FILL)))
        shapes.append(CanvasText(x=apex_s[0] + 8, y=apex_s[1] - 6, text="顶点（贴附起点）",
                                 style=ft.TextStyle(size=12, color=ft.Colors.GREEN_800)))
        shapes.append(CanvasText(x=left_s[0] - 34, y=right_s[1] - 20, text=f"R={radius:g}",
                                 style=ft.TextStyle(size=12, color=ft.Colors.BLUE_600)))

        self.canvas.shapes = shapes
        self.canvas.update()


def main(page: ft.Page):
    TangentDistanceApp(page)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        run_selftest()
        sys.exit(0)
    ft.app(target=main)
