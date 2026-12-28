"""桌面界面（tkinter，标准库）—— 今日事 · 待办板（纯黑亮金镶嵌版）。

个人日常待办：昨日 / 今日 / 明日三栏竖排，勾选完成、双击修改、
昨日未完成可一键顺延到今日；底部保留生活小角落（今日小菜 + 今天吃什么 + 放松一下 + 睡眠互动）。
全程本地运行，不联网、不自动发送、不操作任何平台账号。

视觉风格：
- 纯净黑底（不夹杂黄/棕浊色），清晰亮金边框（对齐主栏顶部亮金横线 #FFD97A）；
- 顶栏采用双层 Canvas 叠加：底层将新中式缠枝宝相花与四角星芒以低饱和暗金「镶嵌/印记」方式印在纯黑底上，
  顶层直接绘制徽标、标题与副标题文字（无矩形底块遮挡花纹）。
"""
from __future__ import annotations

import calendar
import math
import os
import tkinter as tk
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import font as tkfont, simpledialog, ttk

from .crashlog import log_exception, setup_crash_logging
from .focus import FocusTimer, encouragement
from .holidays import festival_of
from .life import (dish_of_day, meal_label, relax_of_day, suggest_meal,
                   suggest_relax)
from .todos import (SLEEP_TIERS, TodoStore, evening_review,
                    sleep_label, sleep_reply, three_days)

# ---- 主题调色板：深色（纯黑亮金）/ 浅色（白底深金），顶栏按钮切换 ----
DARK = {
    "CREAM": "#050505", "CARD": "#0A0A0A", "CARD_TODAY": "#0D0D0D",
    "SURFACE": "#060606", "SURFACE_ALT": "#141414", "HEADER_BG": "#050505",
    "BORDER": "#785B20", "BORDER_STRONG": "#D4A842",
    "INK": "#F2F2F2", "MUTED": "#8A8A8A",
    "GOLD": "#E6B84C", "GOLD_RED": "#C89830", "GOLD_LIGHT": "#FFD97A",
    "GOLD_SPECULAR": "#FFF0BA", "GOLD_DARK": "#5E4515",
    "SELECT_BG": "#1C1C1C", "RED": "#F26B5E", "ON_GOLD": "#0A0A0A",
    "ROW_BG": "#080808", "STATUS_FLASH": "#141414",
    "SCROLL_BG": "#1E1E1E", "SCROLL_LIGHT": "#333333", "SCROLL_DARK": "#0E0E0E",
    # 顶栏镶嵌花纹
    "FIL_SHADOW": "#161108", "FIL_VINE_A": "#4F3B18", "FIL_VINE_B": "#3D2E13",
    "FIL_CURL": "#453415", "FIL_HI_A": "#7D6027", "FIL_HI_B": "#664E1F",
    "FIL_BUD_FILL": "#141007", "FIL_BUD_LINE": "#6E5422",
    "FIL_STAR": "#7A5D25", "FIL_STAR_LINE": "#614A1E", "FIL_DUST": "#5C461C",
    "FIL_BLOSSOM_RING": "#1E170B", "FIL_PETAL_FILL": "#120E06",
    "FIL_PETAL_LINE": "#4A3817", "FIL_INNER_FILL": "#1C1508",
    "FIL_INNER_LINE": "#695021", "FIL_CORE_FILL": "#0C0A05",
    "FIL_CORE_DOT": "#8C6B2C",
}
LIGHT = {
    "CREAM": "#FAF7F0", "CARD": "#FFFFFF", "CARD_TODAY": "#FFFBEB",
    "SURFACE": "#FFFFFF", "SURFACE_ALT": "#F3EDE0", "HEADER_BG": "#FFFFFF",
    "BORDER": "#D8C49A", "BORDER_STRONG": "#B8860B",
    "INK": "#26221A", "MUTED": "#6E675A",
    "GOLD": "#A67C00", "GOLD_RED": "#8A6408", "GOLD_LIGHT": "#966F00",
    "GOLD_SPECULAR": "#7A5A00", "GOLD_DARK": "#C9A44C",
    "SELECT_BG": "#F0E6CF", "RED": "#C0392B", "ON_GOLD": "#FFFFFF",
    "ROW_BG": "#FDFBF6", "STATUS_FLASH": "#F0E6CF",
    "SCROLL_BG": "#E8DFC9", "SCROLL_LIGHT": "#F7F1DF", "SCROLL_DARK": "#D8C49A",
    # 顶栏花纹：白底上用可见的金色印记
    "FIL_SHADOW": "#EFE5CC", "FIL_VINE_A": "#C9A44C", "FIL_VINE_B": "#B8860B",
    "FIL_CURL": "#BE9435", "FIL_HI_A": "#8A6408", "FIL_HI_B": "#A67C00",
    "FIL_BUD_FILL": "#FBF3DF", "FIL_BUD_LINE": "#B8860B",
    "FIL_STAR": "#C9971C", "FIL_STAR_LINE": "#A67C00", "FIL_DUST": "#D8C49A",
    "FIL_BLOSSOM_RING": "#E3D2A8", "FIL_PETAL_FILL": "#FBF3DF",
    "FIL_PETAL_LINE": "#B8860B", "FIL_INNER_FILL": "#F5E7C3",
    "FIL_INNER_LINE": "#A67C00", "FIL_CORE_FILL": "#FFFDF6",
    "FIL_CORE_DOT": "#B8860B",
}
THEMES = {"dark": DARK, "light": LIGHT}

# 未来计划快捷按钮：只留相对天数
FUTURE_CHIPS = (("+1天", 1), ("+3天", 3), ("+7天", 7), ("+30天", 30))


def apply_palette(name: str) -> str:
    """把主题颜色写入模块全局（界面代码直接引用这些名字）。返回实际主题。"""
    name = name if name in THEMES else "dark"
    globals().update(THEMES[name])
    return name


apply_palette("dark")  # 默认深色；App 启动时按保存的选择再应用
WEEKDAYS = "一二三四五六日"


def wheel_units(delta, num=None) -> int:
    """滚轮事件换算成滚动行数（正数向下）。

    Windows 一格 delta=±120，精密触控板会发更小的 delta 多次；
    Linux/X11 用 Button-4（上）/ Button-5（下），delta 为 0。
    """
    if num == 4:
        return -3
    if num == 5:
        return 3
    if not delta:
        return 0
    units = -round(delta / 40)  # 一格 120 → 3 行；小 delta 至少 1 行
    return units if units else (-1 if delta > 0 else 1)


def data_dir() -> Path:
    base = os.environ.get("ORDER_HELPER_DATA")
    if base:
        return Path(base)
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "OrderHelper"
    return Path.home() / ".order-helper"


def pick_font_family() -> str:
    try:
        families = set(tkfont.families())
    except tk.TclError:
        return "TkDefaultFont"
    for name in ("Microsoft YaHei UI", "Microsoft YaHei",
                 "Noto Sans CJK SC", "PingFang SC", "WenQuanYi Micro Hei"):
        if name in families:
            return name
    return "TkDefaultFont"


def apply_windows_dark_titlebar(win: tk.Misc, dark: bool = True) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# ---------- 零依赖矢量绘制：三次贝塞尔与左上角赤金缠枝花纹 ----------
def _cubic_points(p0, p1, p2, p3, steps=22):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.extend((x, y))
    return pts


def _star4_points(cx, cy, r, inner=0.19):
    pts = []
    for i in range(8):
        angle = i * math.pi / 4.0 - math.pi / 2.0
        rad = r if i % 2 == 0 else r * inner
        pts.extend((cx + math.cos(angle) * rad, cy + math.sin(angle) * rad))
    return pts


def _hex_blend(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{b:02x}"


def _draw_baoxiang_blossom(canvas: tk.Canvas, cx: float, cy: float, r: float):
    """底层镶嵌版宝相花：低对比暗金印记感，印在纯黑底色里不抢前景文字。"""
    canvas.create_oval(cx - r * 1.18, cy - r * 1.18, cx + r * 1.18, cy + r * 1.18,
                       fill="", outline=FIL_BLOSSOM_RING, width=0.8)
    for i in range(8):
        a = i * math.pi / 4.0
        px = cx + math.cos(a) * r * 0.72
        py = cy + math.sin(a) * r * 0.72
        nx = -math.sin(a) * r * 0.28
        ny = math.cos(a) * r * 0.28
        tip_x = cx + math.cos(a) * r * 1.08
        tip_y = cy + math.sin(a) * r * 1.08
        base_x = cx + math.cos(a) * r * 0.22
        base_y = cy + math.sin(a) * r * 0.22
        poly = [
            base_x, base_y,
            px + nx, py + ny,
            tip_x, tip_y,
            px - nx, py - ny,
        ]
        canvas.create_polygon(poly, fill=FIL_PETAL_FILL, outline=FIL_PETAL_LINE, width=0.9, smooth=True)
        inner_poly = [
            base_x * 0.8 + cx * 0.2, base_y * 0.8 + cy * 0.2,
            px + nx * 0.48, py + ny * 0.48,
            cx + math.cos(a) * r * 0.84, cy + math.sin(a) * r * 0.84,
            px - nx * 0.48, py - ny * 0.48,
        ]
        canvas.create_polygon(inner_poly, fill=FIL_INNER_FILL, outline=FIL_INNER_LINE, width=0.5, smooth=True)
    canvas.create_oval(cx - r * 0.29, cy - r * 0.29, cx + r * 0.29, cy + r * 0.29,
                       fill=FIL_CORE_FILL, outline=FIL_INNER_LINE, width=0.9)
    canvas.create_oval(cx - r * 0.14, cy - r * 0.14, cx + r * 0.14, cy + r * 0.14,
                       fill=FIL_CORE_DOT, outline="")


def draw_header_obsidian_filigree(canvas: tk.Canvas, w: int, h: int,
                                  f_small=None, f_title=None, f_sub=None):
    """双层绘制顶栏：
    - 底层：纯黑底色 + 镶嵌式暗金缠枝花纹印记（无黄色光晕/无矩形遮挡）；
    - 顶层：直接在 Canvas 上绘制徽标、标题与副标题，确保花纹从文字下方自然穿透。
    """
    canvas.delete("all")
    if w < 10 or h < 10:
        return

    # ---------- 底层：纯黑底 + 镶嵌暗金花纹印记 ----------
    vines = [
        ((0, h * 0.90), (48, h * 0.62), (86, h * 0.14), (186, h * 0.10)),
        ((18, h * 0.98), (96, h * 0.72), (160, h * 0.26), (268, h * 0.34)),
        ((88, h * 0.18), (124, h * 0.04), (170, h * 0.46), (218, h * 0.72)),
        ((164, h * 0.32), (218, h * 0.14), (290, h * 0.10), (362, h * 0.24)),
        ((0, h * 0.42), (34, h * 0.20), (68, h * 0.56), (108, h * 0.78)),
        ((264, h * 0.36), (316, h * 0.56), (368, h * 0.22), (430, h * 0.34)),
    ]
    curls = [
        ((180, h * 0.12), (206, h * 0.06), (224, h * 0.28), (202, h * 0.32)),
        ((262, h * 0.35), (288, h * 0.39), (298, h * 0.64), (274, h * 0.60)),
        ((104, h * 0.76), (128, h * 0.90), (150, h * 0.68), (136, h * 0.62)),
        ((356, h * 0.24), (382, h * 0.16), (398, h * 0.42), (376, h * 0.46)),
    ]

    # 极淡刻槽底影（营造压印/镶嵌进黑底的凹槽感）
    for seg in vines:
        pts = _cubic_points(*seg, steps=20)
        off = [pts[i] + (1.1 if i % 2 == 0 else 1.4) for i in range(len(pts))]
        canvas.create_line(off, fill=FIL_SHADOW, width=3.8, capstyle="round", smooth=True)
    for seg in curls:
        pts = _cubic_points(*seg, steps=16)
        off = [pts[i] + (0.9 if i % 2 == 0 else 1.1) for i in range(len(pts))]
        canvas.create_line(off, fill=FIL_SHADOW, width=2.4, capstyle="round", smooth=True)

    # 低饱和暗金镶嵌主枝
    for idx, seg in enumerate(vines):
        pts = _cubic_points(*seg, steps=22)
        canvas.create_line(pts, fill=FIL_VINE_B if idx % 2 else FIL_VINE_A,
                           width=2.0 if idx < 2 else 1.4,
                           capstyle="round", smooth=True)
    for seg in curls:
        pts = _cubic_points(*seg, steps=16)
        canvas.create_line(pts, fill=FIL_CURL, width=1.3, capstyle="round", smooth=True)

    # 极克制的金属边缘反光丝（若隐若现，像金丝嵌在黑石里）
    for idx, seg in enumerate(vines[:3]):
        pts = _cubic_points(*seg, steps=22)
        hi = [pts[i] - (0.2 if i % 2 == 0 else 0.5) for i in range(len(pts))]
        canvas.create_line(hi, fill=FIL_HI_A if idx < 2 else FIL_HI_B,
                           width=0.65, capstyle="round", smooth=True)

    # 左上角镶嵌宝相花 + 侧花苞
    _draw_baoxiang_blossom(canvas, 44, h * 0.36, 17)
    bx, by = 224, h * 0.24
    canvas.create_polygon([bx - 5, by + 3, bx, by - 7, bx + 5, by + 3, bx, by + 6],
                          fill=FIL_BUD_FILL, outline=FIL_BUD_LINE, width=0.8, smooth=True)

    # 实心 / 镂空四角星芒与微弱金尘（压低明度，像底纹印记）
    solid_stars = [
        (132, h * 0.20, 5.8),
        (308, h * 0.20, 5.0),
        (182, h * 0.74, 4.2),
        (398, h * 0.28, 3.8),
    ]
    for sx, sy, sr in solid_stars:
        canvas.create_polygon(_star4_points(sx, sy, sr), fill=FIL_STAR, outline="")

    hollow_stars = [
        (252, h * 0.16, 6.8),
        (92, h * 0.78, 5.5),
        (348, h * 0.58, 4.8),
    ]
    for sx, sy, sr in hollow_stars:
        canvas.create_polygon(_star4_points(sx, sy, sr),
                              fill="", outline=FIL_STAR_LINE, width=0.75)

    dust = [
        (14, 10, 1.1), (82, 12, 1.0), (118, 42, 1.1), (160, 15, 1.2),
        (206, 46, 0.9), (262, 24, 1.1), (288, 50, 1.0), (332, 16, 1.1),
        (366, 40, 0.9), (416, 22, 1.0), (446, 44, 0.9),
    ]
    for dx, dy, dr in dust:
        canvas.create_oval(dx - dr, dy - dr, dx + dr, dy + dr,
                           fill=FIL_DUST, outline="")

    # ---------- 顶层：纯净界面文字与徽标（直接叠加，无不透明矩形遮挡）----------
    cy = h * 0.5
    if f_small and f_title and f_sub:
        bx0, by0, bx1, by1 = 18, cy - 13, 56, cy + 13
        canvas.create_rectangle(bx0, by0, bx1, by1,
                                fill="", outline=GOLD_LIGHT, width=1)
        canvas.create_text((bx0 + bx1) / 2, cy, text="CW",
                           fill=GOLD_LIGHT, font=f_small, anchor="center")

        title_id = canvas.create_text(70, cy, text="今日事 · 待办板",
                                      fill=INK, font=f_title, anchor="w")
        bbox = canvas.bbox(title_id)
        sub_x = (bbox[2] + 18) if bbox else 260
        canvas.create_text(sub_x, cy + 1,
                           text="昨日复盘 · 今日推进 · 明日预备　本地运行 · 不联网",
                           fill=MUTED, font=f_sub, anchor="w")

    # 底部 1px 清晰亮金横线（全宽对齐主栏顶部亮金横线）
    canvas.create_line(0, h - 1, w, h - 1, fill=GOLD_LIGHT, width=1)


class Tooltip:
    def __init__(self, widget, text: str):
        self.widget, self.text, self.tip = widget, text, None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    def _show(self, _event=None):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 8
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        self.tip.configure(bg=BORDER_STRONG)
        tk.Label(self.tip, text=self.text, bg=HEADER_BG, fg=GOLD_LIGHT,
                 font=self.widget.cget("font"), padx=9, pady=4).pack(padx=1, pady=1)

    def _hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self._init_body()

    def _init_body(self):
        self.geometry("1180x960")
        self.minsize(940, 620)
        self.data_path = data_dir()
        self.store = TodoStore(self.data_path / "todos.json")
        self.theme = apply_palette(self.store.theme())
        self.title(self._theme_title())
        self.configure(bg=CREAM)
        self._today = date.today()
        # 长期任务：补齐昨日/今日/明日该出现的实例（幂等）
        self.store.materialize(three_days(self._today))
        # 跨主题重建界面时要保留的状态
        self.focus = FocusTimer(25)
        self._focus_after = None
        self._focus_counted = False
        self._meal_text = ""
        self._relax_title = relax_of_day()[0]
        self._scroll_areas = []  # [{wrap, canvas, body, scrollbar, shown}]
        # 滚轮全局监听，按鼠标所在栏滚动（条目盖住画布时也能滚）
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.bind_all("<Button-4>", self._on_mousewheel)
        self.bind_all("<Button-5>", self._on_mousewheel)
        self._setup_fonts_and_styles()
        self._build()
        self._refresh_all()
        apply_windows_dark_titlebar(self, dark=self.theme == "dark")
        self.after(20_000, self._check_date_rollover)

    def _theme_title(self) -> str:
        return ("今日事 · 待办板（纯黑亮金版）" if self.theme == "dark"
                else "今日事 · 待办板（浅色白金版）")

    def toggle_theme(self):
        """深色/浅色切换：保存选择，重建界面（专注计时与输入内容保留）。"""
        self.theme = apply_palette(
            "light" if self.theme == "dark" else "dark")
        self.store.set_theme(self.theme)
        entry_texts = [(self._entry_text(c) if c.get("entry") else "")
                       for c in self._columns]
        scroll_fracs = [c["canvas"].yview()[0] for c in self._columns]
        focus_text = self.focus_entry.get()
        for w in self.winfo_children():
            w.destroy()
        self.title(self._theme_title())
        self.configure(bg=CREAM)
        self._setup_fonts_and_styles()
        self._build()
        self._refresh_all()
        for col, text in zip(self._columns, entry_texts):
            if col.get("entry") and text:
                self._entry_set(col, text)
        for col, frac in zip(self._columns, scroll_fracs):
            if frac:
                self._scroll_column_to(col, frac)
        if focus_text:
            self.focus_entry.insert(0, focus_text)
        self._focus_refresh()
        apply_windows_dark_titlebar(self, dark=self.theme == "dark")
        self.set_status("已切换到浅色主题，黑色都变白啦"
                        if self.theme == "light" else "已切换回深色主题")

    def report_callback_exception(self, exc, val, tb):
        log_exception("界面回调异常", val)
        try:
            self.set_status("刚才的操作出了点问题，已记入 crash.log，程序还能继续用")
        except Exception:
            pass

    def _setup_fonts_and_styles(self):
        fam = pick_font_family()
        self.f_title = (fam, 17, "bold")
        self.f_sub = (fam, 10)
        self.f_col = (fam, 15, "bold")
        self.f_body = (fam, 11)
        self.f_small = (fam, 9)
        self.f_btn = (fam, 11)
        self.f_btn_big = (fam, 11, "bold")
        self.f_done = (fam, 11, "overstrike")
        self.f_detail = (fam, 10)
        self.f_detail_done = (fam, 10, "overstrike")
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        # 细金滚动条：滑块金色、轨道沉底，溢出时一眼能看见
        style.configure("Vertical.TScrollbar",
                        background=GOLD_RED, troughcolor=SURFACE,
                        bordercolor=SURFACE, arrowcolor=GOLD,
                        lightcolor=GOLD, darkcolor=GOLD_DARK,
                        width=10, arrowsize=10)
        style.map("Vertical.TScrollbar",
                  background=[("active", GOLD), ("pressed", GOLD_LIGHT)])

    def _gold_line(self, parent, height=1, color=BORDER_STRONG):
        tk.Frame(parent, bg=color, height=height).pack(fill="x")

    # ---- 栏内滚动：画布 + 内容框 + 细金滚动条（溢出才显示）----
    def _scroll_area(self, parent, bg):
        """建一个可滚动区，返回 (wrap, canvas, body)。wrap 由调用方 pack。

        用 grid 而不是 pack：先 pack 的画布会吃掉全部宽度，
        后 pack 的滚动条会被挤成 1px 不显示（旧版 bug）。
        """
        wrap = tk.Frame(parent, bg=bg)
        wrap.rowconfigure(0, weight=1)
        wrap.columnconfigure(0, weight=1)
        canvas = tk.Canvas(wrap, bg=bg, highlightthickness=0,
                           yscrollincrement=20)
        scrollbar = ttk.Scrollbar(wrap, orient="vertical",
                                  command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        body = tk.Frame(canvas, bg=bg)
        win_id = canvas.create_window((0, 0), window=body, anchor="nw")
        area = {"wrap": wrap, "canvas": canvas, "body": body,
                "scrollbar": scrollbar, "shown": True, "pending": False}
        body.bind("<Configure>",
                  lambda _e, a=area: self._schedule_scroll_update(a))
        canvas.bind("<Configure>", lambda e, a=area, w=win_id: (
            canvas.itemconfigure(w, width=e.width),
            self._schedule_scroll_update(a)))
        self._scroll_areas = [a for a in self._scroll_areas
                              if a["wrap"].winfo_exists()]
        self._scroll_areas.append(area)
        return wrap, canvas, body, area

    def _schedule_scroll_update(self, area):
        if area["pending"]:
            return
        area["pending"] = True

        def run():
            area["pending"] = False
            self._update_scroll_area(area)
        self.after_idle(run)

    def _update_scroll_area(self, area):
        """按内容高度更新滚动范围；没溢出就藏滚动条并回到顶部。"""
        canvas, body, scrollbar = (area["canvas"], area["body"],
                                   area["scrollbar"])
        if not canvas.winfo_exists():
            return
        view_h = canvas.winfo_height()
        if view_h <= 1:
            return  # 还没布局，等画布的 <Configure> 再来（不能 after_idle 自我重排，会死循环）
        # 内容高按子控件求和：重绘中间态 body 的 reqheight 还没长全，
        # 用它会误判「不溢出」而藏滚动条、把滚动位置重置到顶
        content_h = 0
        for child in body.winfo_children():
            pady = child.pack_info().get("pady", 0)
            content_h += child.winfo_reqheight() + (
                sum(pady) if isinstance(pady, tuple) else 2 * int(pady))
        if not content_h:
            content_h = body.winfo_reqheight()
        canvas.configure(scrollregion=(
            0, 0, canvas.winfo_width(), max(content_h, view_h)))
        overflow = content_h > view_h + 2
        if overflow and not area["shown"]:
            scrollbar.grid(row=0, column=1, sticky="ns")
            area["shown"] = True
        elif not overflow and area["shown"]:
            scrollbar.grid_remove()
            area["shown"] = False
            canvas.yview_moveto(0)

    @staticmethod
    def _is_within(widget, ancestor) -> bool:
        while widget is not None:
            if widget is ancestor:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _on_mousewheel(self, event):
        """滚轮滚动鼠标所在的那一栏（历史窗口同理）；栏外不拦截。"""
        units = wheel_units(getattr(event, "delta", 0),
                            getattr(event, "num", None))
        if not units:
            return None
        # 优先用事件自带的目标控件（DPI 缩放下坐标换算可能找错控件），
        # 找不到再按鼠标坐标查
        candidates = [getattr(event, "widget", None)]
        try:
            candidates.append(
                self.winfo_containing(event.x_root, event.y_root))
        except tk.TclError:
            pass
        alive = []
        for area in self._scroll_areas:
            if not area["wrap"].winfo_exists():
                continue
            alive.append(area)
            if any(c is not None and self._is_within(c, area["wrap"])
                   for c in candidates):
                if area["shown"]:
                    area["canvas"].yview_scroll(units, "units")
                return "break"
        self._scroll_areas = alive
        return None

    def _scroll_column_to(self, col, where):
        """布局落定后滚到指定位置：'top' / 'bottom' / 0~1 比例。

        同一栏多次请求只执行最新目标：主题重建时先有 keep(0) 再有恢复
        位置，两个 after_idle 排队时前者的 update_idletasks 会把后者
        嵌套跑掉、再被前者的 moveto 覆盖。
        """
        col["_scroll_target"] = where
        if col.get("_scroll_pending"):
            return
        col["_scroll_pending"] = True

        def run():
            if not col["canvas"].winfo_exists():
                col["_scroll_pending"] = False
                return
            # 先让布局落定再滚：重绘中间态内容高还没长全，
            # 这时 moveto(1) 滚到的「底」随后会被撑高的内容甩开
            self.update_idletasks()
            where = col["_scroll_target"]
            col["_scroll_pending"] = False
            self._update_scroll_area(col["scroll_area"])
            frac = {"top": 0.0, "bottom": 1.0}.get(where, where)
            col["canvas"].yview_moveto(frac)
        self.after_idle(run)

    def _button(self, parent, text, command, kind="secondary", tip=""):
        if kind in ("primary", "amber"):
            bg, fg, font, padx, pady = GOLD, ON_GOLD, self.f_btn_big, 18, 7
            active, border_c = GOLD_LIGHT, GOLD_SPECULAR
        else:
            bg, fg, font, padx, pady = SURFACE_ALT, INK, self.f_btn, 12, 5
            active, border_c = SELECT_BG, BORDER
        btn = tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                        activebackground=active, activeforeground=fg,
                        font=font, padx=padx, pady=pady, relief="flat",
                        borderwidth=0, highlightthickness=1,
                        highlightbackground=border_c, highlightcolor=GOLD_LIGHT,
                        cursor="hand2")
        btn._base_bg = bg
        btn._base_fg = fg
        btn._base_border = border_c
        btn._hover_bg = active
        if tip:
            Tooltip(btn, tip)

        def _on_enter(_e):
            if getattr(btn, "_selected", False):
                btn.configure(bg=GOLD_LIGHT, fg=ON_GOLD, highlightbackground=GOLD_SPECULAR)
            else:
                btn.configure(bg=btn._hover_bg, highlightbackground=GOLD)

        def _on_leave(_e):
            if getattr(btn, "_selected", False):
                btn.configure(bg=GOLD, fg=ON_GOLD, highlightbackground=GOLD_SPECULAR)
            else:
                btn.configure(bg=btn._base_bg, fg=btn._base_fg,
                              highlightbackground=btn._base_border)

        btn.bind("<Enter>", _on_enter)
        btn.bind("<Leave>", _on_leave)
        return btn

    def _build(self):
        self._columns = []
        # 顶部纯黑亮金标题栏（双层叠加：底层镶嵌花纹印记 + 顶层无遮挡文字）
        header_h = 68
        header = tk.Frame(self, bg=HEADER_BG, height=header_h)
        header.pack(fill="x")
        header.pack_propagate(False)

        self.header_canvas = tk.Canvas(header, bg=HEADER_BG, height=header_h,
                                       highlightthickness=0, bd=0)
        self.header_canvas.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        self.header_canvas.bind(
            "<Configure>",
            lambda e: draw_header_obsidian_filigree(
                self.header_canvas, e.width, e.height,
                f_small=self.f_small, f_title=self.f_title, f_sub=self.f_sub))

        hist_btn = self._button(header, "历史记录", self.open_history, "secondary",
                                "按日期倒序看所有过去的待办，可搜索；长期任务规则也在里面管理")
        hist_btn.place(relx=1.0, x=-18, rely=0.5, anchor="e")
        theme_btn = self._button(
            header, "☀️ 浅色" if self.theme == "dark" else "🌙 深色",
            self.toggle_theme, "secondary", "切换深色 / 浅色主题，选择会记住")
        theme_btn.place(relx=1.0, x=-132, rely=0.5, anchor="e")
        future_btn = self._button(
            header, "📅 未来计划", self.open_future, "secondary",
            "把指定的事放到指定的日期，到那天自动出现在今日栏")
        future_btn.place(relx=1.0, x=-246, rely=0.5, anchor="e")

        # 底部状态栏
        self._gold_line(self, color=GOLD_LIGHT)
        status_bar = tk.Frame(self, bg=HEADER_BG)
        status_bar.pack(fill="x", side="bottom")
        tk.Label(status_bar, text=f"数据保存在 {self.data_path / 'todos.json'}",
                 bg=HEADER_BG, fg=MUTED, font=self.f_small).pack(side="right", padx=16)
        self.status = tk.Label(status_bar, text="", bg=HEADER_BG, fg=GOLD_LIGHT,
                               font=self.f_body, anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=16, pady=7)

        # 生活小角落：今日小菜 + 今天吃什么
        self._gold_line(self, color=BORDER)
        life_bar = tk.Frame(self, bg=CARD)
        life_bar.pack(fill="x", side="bottom")
        name, tip, nutrition, scene = dish_of_day()
        tk.Label(life_bar, text="🍳 今日小菜", bg=CARD, fg=GOLD,
                 font=self.f_body).pack(side="left", padx=(16, 6), pady=7)
        self.dish_label_widget = tk.Label(
            life_bar, text=f"{name}｜{tip}（{nutrition}；{scene}）",
            bg=CARD, fg=INK, font=self.f_small, anchor="w",
            wraplength=560, justify="left")
        self.dish_label_widget.pack(side="left", pady=7)
        self.meal_btn = self._button(
            life_bar,
            f"换一个{meal_label()}" if self._meal_text
            else f"今天{meal_label()}吃什么？", self.on_suggest_meal,
            "amber", "随机一份均衡搭配：主食＋优质蛋白＋蔬菜＋汤/水果，再点换一个")
        self.meal_btn.pack(side="right", padx=(8, 16), pady=6)
        self.meal_label_widget = tk.Label(
            life_bar,
            text=self._meal_text or "依据膳食指南 · 点右边看看",
            bg=CARD, fg=GOLD_LIGHT if self._meal_text else MUTED,
            font=self.f_small, anchor="e", wraplength=300, justify="right")
        self.meal_label_widget.pack(side="right", pady=7)

        # 放松一下
        relax_bar = tk.Frame(self, bg=CARD)
        relax_bar.pack(fill="x", side="bottom", before=life_bar)
        tk.Frame(relax_bar, bg=BORDER, height=1).pack(fill="x")
        tk.Label(relax_bar, text="🌿 放松一下", bg=CARD, fg=GOLD,
                 font=self.f_body).pack(side="left", padx=(16, 6), pady=7)
        r_title, r_tip = relax_of_day()
        if self._relax_title != r_title:
            r_title = self._relax_title
            r_tip = "点右边换一个"
        self.relax_label_widget = tk.Label(
            relax_bar, text=f"{r_title}｜{r_tip}", bg=CARD, fg=INK,
            font=self.f_small, anchor="w", wraplength=760, justify="left")
        self.relax_label_widget.pack(side="left", pady=7)
        self._button(relax_bar, "换一个", self.on_suggest_relax,
                     "secondary", "随机换一条休息建议").pack(
                         side="right", padx=(8, 16), pady=6)

        # 睡眠互动（修复选中档位高亮保持为亮金底黑字）
        sleep_bar = tk.Frame(self, bg=CARD)
        sleep_bar.pack(fill="x", side="bottom", before=relax_bar)
        tk.Frame(sleep_bar, bg=BORDER, height=1).pack(fill="x")
        tk.Label(sleep_bar, text="🌙 你昨晚几点睡的？", bg=CARD, fg=GOLD,
                 font=self.f_body).pack(side="left", padx=(16, 6), pady=7)
        self._sleep_btns = {}
        for key, label, _reply in SLEEP_TIERS:
            btn = self._button(sleep_bar, label,
                               lambda k=key: self._pick_sleep(k),
                               "secondary", "点一下，记下昨晚的入睡时间")
            btn.pack(side="left", padx=2, pady=6)
            self._sleep_btns[key] = btn
        self.sleep_reply_lbl = tk.Label(
            sleep_bar, text="", bg=CARD, fg=GOLD_LIGHT, font=self.f_small,
            anchor="w", wraplength=420, justify="left")
        self.sleep_reply_lbl.pack(side="left", padx=(10, 16), pady=7)
        self._refresh_sleep()

        # 专注时间（番茄钟）：三栏上方居中一条
        focus_outer = tk.Frame(self, bg=BORDER_STRONG)
        focus_outer.pack(fill="x", padx=16, pady=(12, 0))
        focus_bar = tk.Frame(focus_outer, bg=CARD)
        focus_bar.pack(fill="x", padx=1, pady=1)
        tk.Frame(focus_bar, bg=GOLD_LIGHT, height=1).pack(fill="x")
        inner = tk.Frame(focus_bar, bg=CARD)
        inner.pack(anchor="center", pady=6)
        tk.Label(inner, text="⏳ 专注", bg=CARD, fg=GOLD_LIGHT,
                 font=self.f_body).pack(side="left", padx=(0, 10))
        for mins in (15, 25, 45, 60):
            self._button(inner, f"{mins}分",
                         lambda m=mins: self._focus_set(m),
                         "secondary", f"设定专注 {mins} 分钟").pack(
                             side="left", padx=2)
        self.focus_entry = tk.Entry(inner, width=5, font=self.f_body,
                                    bg=SURFACE, fg=INK,
                                    insertbackground=GOLD_LIGHT, relief="flat",
                                    highlightthickness=1,
                                    highlightbackground=BORDER,
                                    highlightcolor=GOLD_LIGHT, justify="center")
        self.focus_entry.pack(side="left", padx=(10, 2), ipady=4)
        tk.Label(inner, text="分钟", bg=CARD, fg=MUTED,
                 font=self.f_small).pack(side="left", padx=(0, 12))
        self.focus_entry.bind("<Return>", lambda _e: self._focus_custom())
        self.focus_clock = tk.Label(inner, text=self.focus.mmss, bg=CARD,
                                    fg=GOLD_SPECULAR,
                                    font=(self.f_body[0], 20, "bold"))
        self.focus_clock.pack(side="left", padx=(0, 12))
        self.focus_btn = self._button(inner, "开始专注", self._focus_toggle,
                                      "amber", "开始 / 暂停 / 继续")
        self.focus_btn.pack(side="left", padx=2)
        self._button(inner, "取消", self._focus_cancel,
                     "secondary", "停下并重置；已专注的整分钟计入今日累计").pack(
                         side="left", padx=2)
        self.focus_record_lbl = tk.Label(focus_bar, text="", bg=CARD,
                                         fg=MUTED, font=self.f_small)
        self.focus_record_lbl.pack(anchor="center", pady=(0, 6))
        self._refresh_focus_record()

        main = tk.Frame(self, bg=CREAM)
        main.pack(fill="both", expand=True, padx=10, pady=12)
        for i in range(3):
            main.columnconfigure(i, weight=1, uniform="cols")
        main.rowconfigure(0, weight=1)
        for i, (title, hint) in enumerate(zip(
                ["昨日", "今日", "明日"],
                ["昨日已过，把今天做好就好", "今日之事，尽力而为", "明日之事，心中有数"])):
            self._columns.append(self._build_column(main, i, title, hint))

    def _build_column(self, parent, idx, title, hint):
        # 今日栏使用高亮金边，增强三栏对比度与照射焦点感
        outer_border = BORDER_STRONG if idx == 1 else BORDER
        card_bg = CARD_TODAY if idx == 1 else CARD
        outer = tk.Frame(parent, bg=outer_border)
        outer.grid(row=0, column=idx, sticky="nsew", padx=6)
        card = tk.Frame(outer, bg=card_bg)
        card.pack(fill="both", expand=True, padx=1, pady=1)

        # 亮金顶部边框线：今日栏使用主亮金 #FFD97A，两侧栏使用克制亮金
        tk.Frame(card, bg=GOLD_LIGHT if idx == 1 else BORDER_STRONG, height=1).pack(fill="x")

        head = tk.Frame(card, bg=card_bg)
        head.pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(head, text=title, bg=card_bg,
                 fg=GOLD_SPECULAR if idx == 1 else INK,
                 font=self.f_col).pack(side="left")
        count_lbl = tk.Label(head, text="", bg=card_bg, fg=GOLD, font=self.f_body)
        count_lbl.pack(side="right")
        date_lbl = tk.Label(card, text="", bg=card_bg, fg=MUTED,
                            font=self.f_small, anchor="w")
        date_lbl.pack(fill="x", padx=14)
        tk.Label(card, text=hint, bg=card_bg, fg=MUTED, font=self.f_small,
                 anchor="w").pack(fill="x", padx=14, pady=(0, 6))
        festival_lbl = tk.Label(card, text="", bg=card_bg, fg=GOLD_LIGHT,
                                font=self.f_small, anchor="w",
                                wraplength=340, justify="left")
        divider = tk.Frame(card, bg=BORDER_STRONG if idx == 1 else BORDER, height=1)
        divider.pack(fill="x", padx=14)

        # 只有条目列表滚动：栏头固定在上，输入框固定在下
        wrap, canvas, list_frame, scroll_area = self._scroll_area(card, card_bg)
        wrap.pack(fill="both", expand=True, padx=(8, 4), pady=6)

        col = {"idx": idx, "title": title, "date_lbl": date_lbl,
               "count_lbl": count_lbl, "list_frame": list_frame,
               "canvas": canvas, "scroll_area": scroll_area,
               "entry": None, "day": None,
               "card_bg": card_bg,
               "festival_lbl": festival_lbl, "divider": divider}
        if idx != 0:
            add_bar = tk.Frame(card, bg=card_bg)
            add_bar.pack(fill="x", padx=12, pady=(2, 12))
            row1 = tk.Frame(add_bar, bg=card_bg)
            row1.pack(fill="x")
            entry = tk.Text(row1, font=self.f_body, bg=SURFACE, fg=INK,
                            insertbackground=GOLD_LIGHT, relief="flat",
                            highlightthickness=1, highlightbackground=BORDER,
                            highlightcolor=GOLD_LIGHT, height=1, width=10, wrap="word",
                            padx=6, pady=5, undo=True)
            entry.pack(side="left", fill="x", expand=True, padx=(0, 6),
                       anchor="n")
            col["entry"] = entry
            col["longterm_on"] = False
            col["longterm_days"] = 7
            lt_btn = tk.Label(row1, text="设为长期", bg=SURFACE_ALT,
                              fg=MUTED, font=self.f_small, cursor="hand2",
                              padx=8, pady=7, highlightthickness=1,
                              highlightbackground=BORDER)
            lt_btn.pack(side="left", padx=(0, 6), anchor="n")
            col["longterm_btn"] = lt_btn
            lt_btn.bind("<Button-1>",
                        lambda _e, c=col: self._toggle_longterm(c))
            Tooltip(lt_btn, "设为长期任务：选持续天数，每天都会出现，到期自动结束")
            self._button(row1, "＋ 添加", lambda c=col: self._add(c), "amber",
                         "把输入框里的事加到这一栏（回车也可以）").pack(
                             side="right", anchor="n")
            # 回车添加，Shift+回车换行写细节（须单独绑定，否则 <Return> 会连 Shift 一起匹配）
            entry.bind("<Shift-Return>", lambda _e, c=col: self._newline(c))
            entry.bind("<Return>", lambda _e, c=col: self._add(c) or "break")
            entry.bind("<KeyRelease>", lambda _e, c=col: self._autogrow(c))
            Tooltip(entry, "回车添加 · Shift+回车换行，在标题下面写具体步骤")
            tk.Label(add_bar, text="回车添加 · Shift+回车换行写细节",
                     bg=card_bg, fg=MUTED, font=self.f_small,
                     anchor="w").pack(fill="x", pady=(3, 0))
            dur_bar = tk.Frame(add_bar, bg=card_bg)
            col["dur_bar"] = dur_bar
            tk.Label(dur_bar, text="持续", bg=card_bg, fg=MUTED,
                     font=self.f_small).pack(side="left", padx=(2, 6), pady=6)
            col["dur_btns"] = {}
            for n, label in ((1, "1天"), (3, "3天"), (7, "一周")):
                b = tk.Label(dur_bar, text=label, bg=SURFACE_ALT, fg=MUTED,
                             font=self.f_small, cursor="hand2", padx=9, pady=5,
                             highlightthickness=1, highlightbackground=BORDER)
                b.pack(side="left", padx=2, pady=4)
                b.bind("<Button-1>",
                       lambda _e, c=col, d=n: self._pick_longterm_days(c, d))
                col["dur_btns"][n] = b
            dur_entry = tk.Entry(dur_bar, width=4, font=self.f_body,
                                 bg=SURFACE, fg=INK,
                                 insertbackground=GOLD_LIGHT, relief="flat",
                                 highlightthickness=1,
                                 highlightbackground=BORDER,
                                 highlightcolor=GOLD_LIGHT, justify="center")
            dur_entry.pack(side="left", padx=(8, 2), ipady=3)
            col["dur_entry"] = dur_entry
            tk.Label(dur_bar, text="天（自己填 1-365）", bg=card_bg, fg=MUTED,
                     font=self.f_small).pack(side="left")
            dur_entry.bind("<Return>", lambda _e, c=col: self._add(c))
            self._refresh_longterm_ui(col)
        if idx == 1:
            review = tk.Frame(card, bg=SURFACE, highlightthickness=1,
                              highlightbackground=BORDER_STRONG)
            col["review_frame"] = review
            col["review_lbl"] = tk.Label(
                review, text="", bg=SURFACE, fg=GOLD_LIGHT,
                font=self.f_small, anchor="w", justify="left",
                wraplength=330)
            col["review_lbl"].pack(fill="x", padx=10, pady=8)
        return col

    def _refresh_all(self, scroll="keep"):
        for col, day in zip(self._columns, three_days(self._today)):
            col["day"] = day
            col["date_lbl"].config(
                text=f"{day.month}月{day.day}日 · 星期{WEEKDAYS[day.weekday()]}")
            fest = festival_of(day)
            if fest:
                icon, name, tip = fest
                col["festival_lbl"].config(text=f"{icon} {name} · {tip}")
                col["festival_lbl"].pack(fill="x", padx=14, pady=(0, 6),
                                         before=col["divider"])
            else:
                col["festival_lbl"].pack_forget()
            self._refresh_column(col, scroll=scroll)

    def _refresh_column(self, col, scroll="keep"):
        """重绘一栏。scroll: keep 保持位置 / top / bottom（新增后看新条目）。"""
        if col["idx"] == 1 and "review_frame" in col:
            self._refresh_review(col)
        frac = col["canvas"].yview()[0]
        items = self.store.list_day(col["day"])
        done, total = self.store.counts(col["day"])
        col["count_lbl"].config(text=f"{done}/{total}" if total else "")
        for w in col["list_frame"].winfo_children():
            w.destroy()
        if not items:
            tk.Label(col["list_frame"],
                     text=("昨日没有留下待办，干干净净"
                           if col["idx"] == 0 else
                           "这一栏还空着，在下面输入框里加第一件事吧"),
                     bg=col["card_bg"], fg=MUTED, font=self.f_small,
                     wraplength=300,
                     justify="left").pack(anchor="w", padx=8, pady=10)
        else:
            for item in items:
                self._item_row(col, item)
        self._scroll_column_to(col, frac if scroll == "keep" else scroll)

    def _item_row(self, col, item):
        done = bool(item.get("done"))
        bg = SURFACE if col["idx"] == 1 else ROW_BG
        border_c = BORDER_STRONG if (col["idx"] == 1 and not done) else BORDER
        row = tk.Frame(col["list_frame"], bg=bg, highlightthickness=1,
                       highlightbackground=border_c)
        row.pack(fill="x", padx=4, pady=3)
        check = tk.Label(row, text="☑" if done else "☐", bg=bg,
                         fg=GOLD_LIGHT if done else MUTED,
                         font=(self.f_body[0], 14), cursor="hand2", padx=4)
        check.pack(side="left", pady=4, anchor="n")
        check.bind("<Button-1>", lambda _e: self._toggle(col, item))
        starred = bool(item.get("star"))
        star_lbl = tk.Label(row, text="★" if starred else "☆", bg=bg,
                            fg=GOLD_LIGHT if starred else MUTED,
                            font=(self.f_body[0], 14), cursor="hand2")
        star_lbl.pack(side="left", pady=4, anchor="n")
        star_lbl.bind("<Button-1>", lambda _e: self._toggle_star(col, item))
        Tooltip(star_lbl, "取消标星" if starred else "标星置顶，重要的事先做")
        lines = item["text"].split("\n")
        text_box = tk.Frame(row, bg=bg)
        text_box.pack(side="left", fill="x", expand=True, pady=6, anchor="nw")
        title_lbl = tk.Label(text_box, text=lines[0], bg=bg,
                             fg=MUTED if done else INK,
                             font=self.f_done if done else self.f_body,
                             anchor="w", justify="left", wraplength=250, padx=0, pady=0,
                             borderwidth=0)
        title_lbl.pack(anchor="w")
        detail_lbl = None
        if len(lines) > 1:
            detail_lbl = tk.Label(
                text_box, text="\n".join(lines[1:]), bg=bg, fg=MUTED,
                font=self.f_detail_done if done else self.f_detail,
                anchor="w", justify="left", wraplength=250, padx=0, pady=0,
                borderwidth=0)
            detail_lbl.pack(anchor="w", pady=(2, 0))
        for w in (text_box, title_lbl, detail_lbl):
            if w is not None:
                w.bind("<Double-1>", lambda _e: self._edit(col, item))
        Tooltip(title_lbl, "双击修改这件事（Shift+回车换行）")
        right = tk.Frame(row, bg=bg)
        right.pack(side="right", padx=(2, 6), pady=4, anchor="n")
        if item.get("future"):
            tk.Label(right, text="📅 计划", bg=bg, fg=GOLD_LIGHT,
                     font=self.f_small).pack(anchor="e")
        if item.get("repeat_id"):
            if item.get("longterm_day"):
                tag = (f"长期 · 第{item['longterm_day']}/"
                       f"{item.get('longterm_total', '?')}天")
            else:
                tag = "🔁每天" if item.get("repeat_freq") == "daily" else "🔁每周"
            tk.Label(right, text=tag, bg=bg, fg=GOLD_LIGHT,
                     font=self.f_small).pack(anchor="e")
        if not done:
            if col["idx"] == 0:
                tk.Label(right, text="未完成", bg=bg, fg=RED,
                         font=self.f_small).pack(anchor="e")
            move = {0: ("顺延到今日 →", 1), 1: ("顺延到明日 →", 2),
                    2: ("← 提前到今日", 1)}[col["idx"]]
            carry_btn = tk.Label(right, text=move[0], bg=bg,
                                 fg=GOLD, font=self.f_small, cursor="hand2")
            carry_btn.pack(anchor="e")
            carry_btn.bind("<Button-1>",
                           lambda _e, t=move[1]: self._carry(col, item, t))
        if item.get("carried_from"):
            src = item["carried_from"]
            label = ("提前自明日" if src > col["day"].isoformat()
                     else "顺延自昨日" if col["idx"] == 1 else "顺延自今日")
            tk.Label(right, text=label, bg=bg, fg=MUTED,
                     font=self.f_small).pack(anchor="e")
        del_lbl = tk.Label(right, text="×", bg=bg, fg=MUTED,
                           font=(self.f_body[0], 13), cursor="hand2")
        del_lbl.pack(anchor="e")
        del_lbl.bind("<Button-1>", lambda _e: self._delete(col, item))
        Tooltip(del_lbl, "删除这件事")

    def _now(self) -> datetime:
        fake = os.environ.get("JINRISH_FAKE_NOW") or os.environ.get(
            "ORDER_HELPER_FAKE_NOW")
        if fake:
            try:
                return datetime.fromisoformat(fake)
            except ValueError:
                pass
        return datetime.now()

    def _refresh_review(self, col):
        done, total = self.store.counts(col["day"])
        info = evening_review(self._now(), done, total)
        if info is None:
            col["review_frame"].pack_forget()
        else:
            col["review_lbl"].config(text=info["text"])
            col["review_frame"].pack(fill="x", padx=12, pady=(0, 12))

    def _toggle_longterm(self, col):
        col["longterm_on"] = not col.get("longterm_on", False)
        self._refresh_longterm_ui(col)

    def _pick_longterm_days(self, col, days):
        col["longterm_days"] = days
        col["dur_entry"].delete(0, "end")
        self._refresh_longterm_ui(col)

    def _refresh_longterm_ui(self, col):
        on = col.get("longterm_on", False)
        col["longterm_btn"].config(
            text="✓ 设为长期" if on else "设为长期",
            fg=GOLD_LIGHT if on else MUTED,
            highlightbackground=GOLD if on else BORDER)
        if on:
            col["dur_bar"].pack(fill="x")
        else:
            col["dur_bar"].pack_forget()
        custom = col["dur_entry"].get().strip()
        for n, b in col["dur_btns"].items():
            active = on and not custom and col.get("longterm_days") == n
            b.config(fg=GOLD_LIGHT if active else MUTED,
                     highlightbackground=GOLD if active else BORDER)

    def _longterm_days_of(self, col):
        custom = col["dur_entry"].get().strip()
        if custom:
            return self.store.clamp_days(custom)
        return col.get("longterm_days", 7)

    @staticmethod
    def _short(text):
        """状态栏只显示首行，多行细节不撑爆状态栏。"""
        first = str(text).split("\n")[0]
        return first + (" …" if "\n" in str(text) else "")

    def _entry_text(self, col):
        return col["entry"].get("1.0", "end-1c")

    def _entry_set(self, col, text):
        col["entry"].delete("1.0", "end")
        col["entry"].insert("1.0", text)
        self._autogrow(col)

    def _entry_clear(self, col):
        col["entry"].delete("1.0", "end")
        col["entry"].config(height=1)

    def _newline(self, col):
        col["entry"].insert("insert", "\n")
        col["entry"].see("insert")
        self._autogrow(col)
        return "break"

    def _autogrow(self, col):
        """输入框随内容长高（1-4 行，超出内部滚动）。"""
        entry = col["entry"]
        text = self._entry_text(col)
        width_px = max(80, entry.winfo_width() - 16)
        font = tkfont.Font(font=self.f_body)
        n = sum(max(1, math.ceil(font.measure(ln) / width_px))
                for ln in text.split("\n"))
        entry.config(height=max(1, min(4, n)))

    def _add(self, col):
        text = self._entry_text(col).strip()
        if not text:
            return
        if col.get("longterm_on"):
            days = self._longterm_days_of(col)
            if days is None:
                self.set_status("长期天数填个数字吧，1 到 365 天都可以")
                col["dur_entry"].focus_set()
                return
            rule = self.store.add_longterm(text, col["day"], days)
            if rule:
                self.store.materialize(three_days(self._today))
                self._entry_clear(col)
                col["dur_entry"].delete(0, "end")
                col["longterm_on"] = False
                self._refresh_longterm_ui(col)
                self._refresh_all()
                self._scroll_column_to(col, "bottom")
                end = date.fromisoformat(rule["end"])
                self.set_status(
                    f"已设为长期{days}天：{self._short(text)}"
                    f"（{col['day'].month}月{col['day'].day}日 至 "
                    f"{end.month}月{end.day}日，每天出现；历史记录里可删）")
                col["entry"].focus_set()
            return
        if self.store.add(col["day"], text):
            self._entry_clear(col)
            self._refresh_column(col, scroll="bottom")
            self.set_status(f"已加到{col['title']}：{self._short(text)}")
            col["entry"].focus_set()

    def _toggle_star(self, col, item):
        if self.store.toggle_star(col["day"], item["id"]):
            # 标星后条目去栏首，滚到顶才看得见；取消标星保持位置
            self._refresh_column(col, scroll="keep" if item.get("star") else "top")
            self.set_status(
                f"{'取消标星' if item.get('star') else '★ 已标星置顶'}：{self._short(item['text'])}")

    def _toggle(self, col, item):
        self.store.toggle(col["day"], item["id"])
        self._refresh_column(col)
        self.set_status(f"{'取消完成' if item.get('done') else '完成'}：{self._short(item['text'])}")

    def _edit(self, col, item):
        """双击修改：多行编辑框，回车保存，Shift+回车换行，Esc 取消。"""
        win = tk.Toplevel(self)
        win.title("修改待办")
        win.configure(bg=CARD)
        win.transient(self)
        apply_windows_dark_titlebar(win, dark=self.theme == "dark")
        tk.Label(win, text="改成：（回车保存 · Shift+回车换行 · Esc 取消）",
                 bg=CARD, fg=MUTED, font=self.f_small).pack(
                     anchor="w", padx=14, pady=(12, 6))
        box = tk.Text(win, font=self.f_body, bg=SURFACE, fg=INK,
                      insertbackground=GOLD_LIGHT, relief="flat",
                      highlightthickness=1, highlightbackground=BORDER,
                      highlightcolor=GOLD_LIGHT, wrap="word", width=44,
                      height=max(2, min(8, item["text"].count("\n") + 2)),
                      padx=8, pady=6, undo=True)
        box.pack(fill="both", expand=True, padx=14)
        box.insert("1.0", item["text"])
        box.mark_set("insert", "end")
        btns = tk.Frame(win, bg=CARD)
        btns.pack(fill="x", padx=14, pady=12)

        def save():
            new = box.get("1.0", "end-1c")
            win.destroy()
            if new.strip() and self.store.edit(col["day"], item["id"], new):
                self._refresh_column(col)
                self.set_status(f"已修改：{self._short(new.strip())}")

        self._button(btns, "保存", save, "amber").pack(side="right")
        self._button(btns, "取消", win.destroy).pack(side="right", padx=(0, 8))
        box.bind("<Shift-Return>",
                 lambda _e: box.insert("insert", "\n") or "break")
        box.bind("<Return>", lambda _e: save() or "break")
        box.bind("<Escape>", lambda _e: win.destroy())
        win.bind("<Escape>", lambda _e: win.destroy())
        win.grab_set()
        box.focus_set()

    def _delete(self, col, item):
        if self.store.delete(col["day"], item["id"]):
            self._refresh_column(col)
            note = ("（只删这一天，长期任务还在）"
                    if item.get("longterm_day") else
                    "（只删这一天，重复规则还在）"
                    if item.get("repeat_id") else "")
            self.set_status(f"已删除：{self._short(item['text'])}{note}")

    def _carry(self, col, item, target_idx=1):
        target = self._columns[target_idx]
        if self.store.carry(col["day"], item["id"], target["day"]):
            self._refresh_column(col)
            self._refresh_column(target)
            verb = "提前" if target_idx < col["idx"] else "顺延"
            self.set_status(f"已{verb}到{target['title']}：{self._short(item['text'])}")

    def _check_date_rollover(self):
        if len(self._columns) == 3:
            self._refresh_review(self._columns[1])
        self._refresh_focus_record()
        if date.today() != self._today:
            self._today = date.today()
            self.store.materialize(three_days(self._today))
            self._refresh_all(scroll="top")
            name, tip, nutrition, scene = dish_of_day()
            self.dish_label_widget.config(
                text=f"{name}｜{tip}（{nutrition}；{scene}）")
            self._meal_text = ""
            self.meal_label_widget.config(text="依据膳食指南 · 点右边看看",
                                          fg=MUTED)
            self.meal_btn.config(text=f"今天{meal_label()}吃什么？")
            self._refresh_sleep()
            r_title, r_tip = relax_of_day()
            self._relax_title = r_title
            self.relax_label_widget.config(text=f"{r_title}｜{r_tip}")
            self.set_status("新的一天，昨日/今日/明日已自动滚动")
        self.after(20_000, self._check_date_rollover)

    # ---- 未来计划（指定日期，到那天自然显示）----
    def open_future(self):
        """未来计划窗口：选日期加计划 + 列表（倒计时/过期提醒/改期/删除）。"""
        win = tk.Toplevel(self)
        win.title("未来计划 · 今日事")
        win.geometry("780x700")
        win.minsize(620, 520)
        win.configure(bg=CREAM)
        apply_windows_dark_titlebar(win, dark=self.theme == "dark")
        top = tk.Frame(win, bg=HEADER_BG)
        top.pack(fill="x")
        tk.Label(top, text="📅 未来计划", bg=HEADER_BG, fg=GOLD_SPECULAR,
                 font=self.f_col).pack(side="left", padx=16, pady=10)
        tk.Label(top, text="指定事情放指定日期，到那天自动出现在今日栏",
                 bg=HEADER_BG, fg=MUTED, font=self.f_small).pack(
                     side="left", pady=10)
        self._gold_line(win)

        state = {"selected": self._today + timedelta(days=3),
                 "view": None, "reschedule": None}
        state["view"] = (state["selected"].year, state["selected"].month)

        form = tk.Frame(win, bg=CARD)
        form.pack(fill="x", padx=12, pady=(12, 6))
        left = tk.Frame(form, bg=CARD)
        left.pack(side="left", padx=(12, 8), pady=10, anchor="n")
        nav = tk.Frame(left, bg=CARD)
        nav.pack(fill="x")
        prev_btn = tk.Label(nav, text="‹", bg=CARD, fg=GOLD,
                            font=(self.f_body[0], 16, "bold"), cursor="hand2")
        prev_btn.pack(side="left", padx=4)
        month_lbl = tk.Label(nav, text="", bg=CARD, fg=INK, font=self.f_body)
        month_lbl.pack(side="left", expand=True)
        next_btn = tk.Label(nav, text="›", bg=CARD, fg=GOLD,
                            font=(self.f_body[0], 16, "bold"), cursor="hand2")
        next_btn.pack(side="right", padx=4)
        grid = tk.Frame(left, bg=CARD)
        grid.pack(pady=(4, 2))
        for i, wd in enumerate("一二三四五六日"):
            tk.Label(grid, text=wd, bg=CARD, fg=MUTED,
                     font=self.f_small, width=4).grid(row=0, column=i, pady=2)
        day_cells = []
        for r in range(6):
            for c in range(7):
                cell = tk.Label(grid, text="", bg=CARD, fg=INK,
                                font=self.f_body, width=4, pady=3,
                                cursor="hand2")
                cell.grid(row=r + 1, column=c, padx=1, pady=1)
                day_cells.append(cell)
        sel_lbl = tk.Label(left, text="", bg=CARD, fg=GOLD_LIGHT,
                           font=self.f_small)
        sel_lbl.pack(pady=(4, 0))

        right = tk.Frame(form, bg=CARD)
        right.pack(side="left", fill="both", expand=True, padx=(4, 12), pady=10)
        tk.Label(right, text="计划内容（回车添加 · Shift+回车换行写细节）",
                 bg=CARD, fg=MUTED, font=self.f_small, anchor="w").pack(fill="x")
        box = tk.Text(right, font=self.f_body, bg=SURFACE, fg=INK,
                      insertbackground=GOLD_LIGHT, relief="flat",
                      highlightthickness=1, highlightbackground=BORDER,
                      highlightcolor=GOLD_LIGHT, wrap="word", height=4,
                      padx=8, pady=6, undo=True)
        box.pack(fill="x", pady=(4, 8))
        chips = tk.Frame(right, bg=CARD)
        chips.pack(fill="x")
        hint_lbl = tk.Label(right, text="", bg=CARD, fg=GOLD_LIGHT,
                            font=self.f_small, anchor="w", wraplength=380,
                            justify="left")
        hint_lbl.pack(fill="x", pady=(6, 0))

        wrap, _canvas, body, _area = self._scroll_area(win, CARD)
        wrap.pack(fill="both", expand=True, padx=12, pady=(6, 12))

        def fmt_day(d):
            return f"{d.year}年{d.month}月{d.day}日 · 星期{WEEKDAYS[d.weekday()]}"

        def countdown(d):
            n = TodoStore.days_until(d, self._today)
            if n < 0:
                return f"已过期{-n}天", True
            if n == 0:
                return "就是今天", False
            if n == 1:
                return "明天", False
            return f"还有{n}天", False

        def render_calendar():
            y, m = state["view"]
            month_lbl.config(text=f"{y}年{m}月")
            weeks = calendar.monthcalendar(y, m)
            flat = [d for wk in weeks for d in wk]
            flat += [0] * (42 - len(flat))
            for cell, dnum in zip(day_cells, flat):
                if not dnum:
                    cell.config(text="", bg=CARD, fg=MUTED, cursor="arrow",
                                highlightthickness=0)
                    cell.unbind("<Button-1>")
                    continue
                d = date(y, m, dnum)
                past = d <= self._today
                selected = d == state["selected"]
                cell.config(
                    text=str(dnum),
                    bg=GOLD if selected else SURFACE_ALT if d == self._today else CARD,
                    fg=ON_GOLD if selected else MUTED if past else INK,
                    cursor="arrow" if past else "hand2",
                    highlightthickness=1 if d == self._today else 0,
                    highlightbackground=GOLD_LIGHT)
                if past:
                    cell.unbind("<Button-1>")
                else:
                    cell.bind("<Button-1>", lambda _e, dd=d: pick(dd))
            n_txt, _ = countdown(state["selected"])
            sel_lbl.config(text=f"已选 {fmt_day(state['selected'])}（{n_txt}）")

        def pick(d):
            state["selected"] = d
            state["view"] = (d.year, d.month)
            render_calendar()

        def shift_month(delta):
            y, m = state["view"]
            m += delta
            y += (m - 1) // 12
            m = (m - 1) % 12 + 1
            state["view"] = (y, m)
            render_calendar()

        prev_btn.bind("<Button-1>", lambda _e: shift_month(-1))
        next_btn.bind("<Button-1>", lambda _e: shift_month(1))

        for label, days in FUTURE_CHIPS:
            target = lambda days=days: self._today + timedelta(days=days)
            chip = tk.Label(chips, text=label, bg=SURFACE_ALT, fg=INK,
                            font=self.f_small, cursor="hand2", padx=9, pady=5,
                            highlightthickness=1, highlightbackground=BORDER)
            chip.pack(side="left", padx=(0, 6))
            chip.bind("<Button-1>", lambda _e, t=target: pick(t()))

        def render_list():
            for w in body.winfo_children():
                w.destroy()
            plans = self.store.future_plans(self._today)
            if not plans:
                tk.Label(body, text="还没有未来计划。在上面选个日期，写下那天要做的事吧，"
                                    "比如元旦的小计划。",
                         bg=CARD, fg=MUTED, font=self.f_body,
                         wraplength=560, justify="left").pack(
                             padx=14, pady=16, anchor="w")
                return
            last_day = None
            for day, item in plans:
                if day != last_day:
                    last_day = day
                    n_txt, overdue = countdown(day)
                    head = tk.Frame(body, bg=CARD)
                    head.pack(fill="x", padx=10, pady=(12, 4))
                    tk.Label(head, text=fmt_day(day), bg=CARD,
                             fg=RED if overdue else GOLD_LIGHT,
                             font=self.f_body).pack(side="left")
                    tk.Label(head, text=("⚠ " if overdue else "") + n_txt,
                             bg=CARD, fg=RED if overdue else GOLD,
                             font=self.f_small).pack(side="right")
                    tk.Frame(body, bg=RED if overdue else BORDER,
                             height=1).pack(fill="x", padx=10)
                done = bool(item.get("done"))
                _n, overdue = countdown(day)
                row = tk.Frame(body, bg=SURFACE if overdue and not done else CARD,
                               highlightthickness=1 if overdue and not done else 0,
                               highlightbackground=RED)
                row.pack(fill="x", padx=14, pady=2)
                check = tk.Label(row, text="☑" if done else "☐",
                                 bg=row["bg"],
                                 fg=GOLD_LIGHT if done else RED if overdue else MUTED,
                                 font=(self.f_body[0], 14), cursor="hand2")
                check.pack(side="left", pady=4, anchor="n")
                check.bind("<Button-1>", lambda _e, d=day, it=item: toggle(d, it))
                star = tk.Label(row, text="★" if item.get("star") else "☆",
                                bg=row["bg"],
                                fg=GOLD_LIGHT if item.get("star") else MUTED,
                                font=(self.f_body[0], 14), cursor="hand2")
                star.pack(side="left", pady=4, anchor="n")
                star.bind("<Button-1>", lambda _e, d=day, it=item: toggle_star(d, it))
                lines = item["text"].split("\n")
                text_box = tk.Frame(row, bg=row["bg"])
                text_box.pack(side="left", fill="x", expand=True,
                              pady=6, anchor="nw")
                title = tk.Label(text_box, text=lines[0], bg=row["bg"],
                                 fg=MUTED if done else INK,
                                 font=self.f_done if done else self.f_body,
                                 anchor="w", justify="left", wraplength=430)
                title.pack(anchor="w")
                detail = None
                if len(lines) > 1:
                    detail = tk.Label(text_box, text="\n".join(lines[1:]),
                                      bg=row["bg"], fg=MUTED,
                                      font=self.f_detail_done if done else self.f_detail,
                                      anchor="w", justify="left", wraplength=430)
                    detail.pack(anchor="w", pady=(2, 0))
                for w in (text_box, title, detail):
                    if w is not None:
                        w.bind("<Double-1>",
                               lambda _e, d=day, it=item: edit(d, it))
                Tooltip(title, "双击修改这条计划")
                ops = tk.Frame(row, bg=row["bg"])
                ops.pack(side="right", padx=(4, 8), pady=4, anchor="n")
                move_btn = tk.Label(ops, text="改期", bg=row["bg"], fg=GOLD,
                                    font=self.f_small, cursor="hand2")
                move_btn.pack(side="left", padx=(0, 8))
                move_btn.bind("<Button-1>",
                              lambda _e, d=day, it=item: start_reschedule(d, it))
                del_btn = tk.Label(ops, text="×", bg=row["bg"], fg=MUTED,
                                   font=(self.f_body[0], 13), cursor="hand2")
                del_btn.pack(side="left")
                del_btn.bind("<Button-1>",
                             lambda _e, d=day, it=item: delete(d, it))
                Tooltip(del_btn, "删除这条计划")

        def after_change(msg):
            self._refresh_all()
            render_list()
            hint_lbl.config(text=msg)
            self.set_status(msg)

        def toggle(day, item):
            self.store.toggle(day, item["id"])
            after_change(f"{'取消完成' if item.get('done') else '完成'}："
                         f"{self._short(item['text'])}")

        def toggle_star(day, item):
            self.store.toggle_star(day, item["id"])
            after_change(f"{'取消标星' if item.get('star') else '★ 已标星'}："
                         f"{self._short(item['text'])}")

        def delete(day, item):
            if self.store.delete(day, item["id"]):
                after_change(f"已删除计划：{self._short(item['text'])}")

        def edit(day, item):
            dlg = tk.Toplevel(win)
            dlg.title("修改计划")
            dlg.configure(bg=CARD)
            dlg.transient(win)
            apply_windows_dark_titlebar(dlg, dark=self.theme == "dark")
            tk.Label(dlg, text="改成：（回车保存 · Shift+回车换行 · Esc 取消）",
                     bg=CARD, fg=MUTED, font=self.f_small).pack(
                         anchor="w", padx=14, pady=(12, 6))
            ebox = tk.Text(dlg, font=self.f_body, bg=SURFACE, fg=INK,
                           insertbackground=GOLD_LIGHT, relief="flat",
                           highlightthickness=1, highlightbackground=BORDER,
                           highlightcolor=GOLD_LIGHT, wrap="word", width=44,
                           height=max(2, min(8, item["text"].count("\n") + 2)),
                           padx=8, pady=6, undo=True)
            ebox.pack(fill="both", expand=True, padx=14)
            ebox.insert("1.0", item["text"])
            ebox.mark_set("insert", "end")
            btns = tk.Frame(dlg, bg=CARD)
            btns.pack(fill="x", padx=14, pady=12)

            def save():
                new = ebox.get("1.0", "end-1c")
                dlg.destroy()
                if new.strip() and self.store.edit(day, item["id"], new):
                    after_change(f"已修改计划：{self._short(new.strip())}")

            self._button(btns, "保存", save, "amber").pack(side="right")
            self._button(btns, "取消", dlg.destroy).pack(side="right", padx=(0, 8))
            ebox.bind("<Shift-Return>",
                      lambda _e: ebox.insert("insert", "\n") or "break")
            ebox.bind("<Return>", lambda _e: save() or "break")
            ebox.bind("<Escape>", lambda _e: dlg.destroy())
            dlg.grab_set()
            ebox.focus_set()

        def start_reschedule(day, item):
            state["reschedule"] = (day, item)
            hint_lbl.config(
                text=f"改期中：{self._short(item['text'])}（原 {fmt_day(day)}）"
                     "——在左边日历选新日期，再点「确认改期」")
            add_btn.config(text="确认改期")

        def add_or_confirm():
            if state["reschedule"]:
                day, item = state["reschedule"]
                target = state["selected"]
                state["reschedule"] = None
                add_btn.config(text="＋ 添加计划")
                if self.store.reschedule(day, item["id"], target):
                    after_change(f"已改期到{fmt_day(target)}："
                                 f"{self._short(item['text'])}")
                return
            text = box.get("1.0", "end-1c").strip()
            if not text:
                hint_lbl.config(text="先写下计划内容吧")
                box.focus_set()
                return
            item = self.store.add_future(state["selected"], text,
                                         today=self._today)
            if item is None:
                hint_lbl.config(text="日期要选在今天之后哦")
                return
            box.delete("1.0", "end")
            after_change(f"已安排到{fmt_day(state['selected'])}："
                         f"{self._short(text)}，到那天会自动显示")
            box.focus_set()

        add_btn = self._button(chips, "＋ 添加计划", add_or_confirm, "amber",
                               "把计划放到选中的日期")
        add_btn.pack(side="right")
        box.bind("<Shift-Return>",
                 lambda _e: box.insert("insert", "\n") or "break")
        box.bind("<Return>", lambda _e: add_or_confirm() or "break")
        render_calendar()
        render_list()
        box.focus_set()

    def open_history(self):
        """历史窗口：按日期倒序、完成率、搜索、旧未完成顺延到今日。"""
        win = tk.Toplevel(self)
        win.title("历史记录 · 今日事")
        win.geometry("760x640")
        win.minsize(560, 420)
        win.configure(bg=CREAM)
        apply_windows_dark_titlebar(win, dark=self.theme == "dark")
        top = tk.Frame(win, bg=HEADER_BG)
        top.pack(fill="x")
        tk.Label(top, text="历史记录", bg=HEADER_BG, fg=GOLD_SPECULAR,
                 font=self.f_col).pack(side="left", padx=16, pady=10)
        query = tk.StringVar()
        entry = tk.Entry(top, textvariable=query, font=self.f_body,
                         bg=SURFACE, fg=INK, insertbackground=GOLD_LIGHT,
                         relief="flat", highlightthickness=1,
                         highlightbackground=BORDER, highlightcolor=GOLD_LIGHT)
        entry.pack(side="right", padx=(6, 16), pady=10, ipady=5)
        tk.Label(top, text="搜索：", bg=HEADER_BG, fg=MUTED,
                 font=self.f_body).pack(side="right", pady=10)
        self._gold_line(win)
        wrap, canvas, body, _area = self._scroll_area(win, CARD)
        wrap.pack(fill="both", expand=True, padx=12, pady=12)

        def render(*_a):
            for w in body.winfo_children():
                w.destroy()
            q = query.get().strip()
            shown = 0
            rules = self.store.repeats()
            if rules and not q:
                head = tk.Frame(body, bg=CARD)
                head.pack(fill="x", padx=10, pady=(12, 4))
                tk.Label(head, text="📌 长期任务规则", bg=CARD,
                         fg=GOLD_LIGHT, font=self.f_body).pack(side="left")
                tk.Label(head, text="删规则后不再生成，已生成的保留",
                         bg=CARD, fg=MUTED, font=self.f_small).pack(side="right")
                tk.Frame(body, bg=BORDER_STRONG, height=1).pack(fill="x", padx=10)
                for rule in rules:
                    row = tk.Frame(body, bg=CARD)
                    row.pack(fill="x", padx=14, pady=2)
                    if rule.get("kind") == "longterm" or rule.get("end"):
                        desc = (f"📌 {rule['text']}（长期{rule.get('days', '?')}天，"
                                f"{rule.get('start', '')} 至 {rule.get('end', '')}）")
                    else:
                        freq_txt = ("每天" if rule.get("freq") == "daily" else
                                    f"每周{WEEKDAYS[rule.get('weekday', 0)]}")
                        desc = f"🔁 {rule['text']}（{freq_txt}，自 {rule.get('start', '')}）"
                    tk.Label(row, text=desc,
                             bg=CARD, fg=INK, font=self.f_body, anchor="w",
                             justify="left", wraplength=560).pack(
                                 side="left", fill="x", expand=True)
                    del_btn = tk.Label(row, text="删除规则 ×", bg=CARD,
                                       fg=RED, font=self.f_small,
                                       cursor="hand2")
                    del_btn.pack(side="right")
                    del_btn.bind("<Button-1>", lambda _e, r=rule:
                                 self._delete_repeat(r, render))
            for day in sorted(set(self.store.all_days()) | set(self.store.focus_days()) | set(self.store.sleep_days()), reverse=True):
                items = [x for x in self.store.list_day(day)
                         if not q or q.lower() in x.get("text", "").lower()]
                focus_rec = self.store.focus_of(day)
                sleep_tier = self.store.sleep_of(day)
                if not items and (q or (not focus_rec["minutes"]
                                        and not sleep_tier)):
                    continue
                shown += len(items) or 1
                done, total = self.store.counts(day)
                rate = f"{done}/{total} · {round(done * 100 / total)}%" if total else ""
                rel = {self._today: "今日",
                       self._today.fromordinal(self._today.toordinal() - 1): "昨日",
                       self._today.fromordinal(self._today.toordinal() + 1): "明日"}.get(day, "")
                head = tk.Frame(body, bg=CARD)
                head.pack(fill="x", padx=10, pady=(12, 4))
                tk.Label(head, text=f"{day.year}年{day.month}月{day.day}日 · "
                                    f"星期{WEEKDAYS[day.weekday()]}"
                                    + (f"（{rel}）" if rel else ""),
                         bg=CARD, fg=GOLD_LIGHT, font=self.f_body).pack(side="left")
                focus_txt = (f" · 专注 {focus_rec['minutes']} 分钟"
                             f"（{focus_rec['sessions']} 次）"
                             if focus_rec["minutes"] else "")
                sleep_txt = (f" · 昨晚{sleep_label(sleep_tier)}睡"
                             if sleep_tier else "")
                tk.Label(head, text=(f"完成 {rate}" if rate else "无待办")
                         + focus_txt + sleep_txt, bg=CARD, fg=GOLD,
                         font=self.f_small).pack(side="right")
                tk.Frame(body, bg=BORDER, height=1).pack(fill="x", padx=10)
                for item in items:
                    is_done = bool(item.get("done"))
                    row = tk.Frame(body, bg=CARD)
                    row.pack(fill="x", padx=14, pady=2)
                    tk.Label(row, text="☑" if is_done else "☐", bg=CARD,
                             fg=GOLD_LIGHT if is_done else RED,
                             font=(self.f_body[0], 13)).pack(side="left")
                    tk.Label(row, text=item["text"] + ("" if is_done else "（未完成）"),
                             bg=CARD, fg=MUTED if is_done else INK,
                             font=self.f_done if is_done else self.f_body,
                             anchor="w", justify="left",
                             wraplength=480).pack(side="left", fill="x",
                                                  expand=True, padx=6)
                    if not is_done and day < self._today:
                        btn = tk.Label(row, text="顺延到今日 →", bg=CARD,
                                       fg=GOLD_LIGHT, font=self.f_small,
                                       cursor="hand2")
                        btn.pack(side="right")
                        btn.bind("<Button-1>", lambda _e, d=day, it=item:
                                 self._carry_from_history(d, it, render))
            if not shown:
                tk.Label(body, text="没有找到记录" if q else "还没有历史记录，先在三栏里加几件事吧",
                         bg=CARD, fg=MUTED, font=self.f_body).pack(padx=14, pady=16, anchor="w")

        query.trace_add("write", render)
        render()
        entry.focus_set()

    def _delete_repeat(self, rule, render):
        if self.store.delete_repeat(rule["id"]):
            render()
            self.set_status(f"已删除长期规则：{self._short(rule['text'])}（已生成的实例保留）")

    def _carry_from_history(self, day, item, render):
        if self.store.carry(day, item["id"], self._today):
            self._refresh_all()
            render()
            self.set_status(f"已从历史顺延到今日：{item['text']}")

    # ---- 专注时间（番茄钟）----
    def _refresh_focus_record(self):
        rec = self.store.focus_of(date.today())
        self.focus_record_lbl.config(
            text=f"今日累计专注 {rec['minutes']} 分钟 · {rec['sessions']} 次"
                 f"　{encouragement(rec['minutes'])}")

    def _record_focus_elapsed(self) -> int:
        minutes = self.focus.elapsed_minutes
        if self._focus_counted or minutes < 1:
            return 0
        self.store.record_focus(date.today(), minutes)
        self._focus_counted = True
        self._refresh_focus_record()
        return minutes

    def _focus_refresh(self):
        self.focus_clock.config(text=self.focus.mmss)
        if self.focus.running:
            self.focus_btn.config(text="暂停")
        elif self.focus.finished:
            self.focus_btn.config(text="再来一次")
        elif self.focus.remaining < self.focus.duration:
            self.focus_btn.config(text="继续")
        else:
            self.focus_btn.config(text="开始专注")

    def _focus_set(self, minutes):
        self._record_focus_elapsed()
        self.focus.set_minutes(minutes)
        self._focus_counted = False
        self.focus_entry.delete(0, "end")
        self._focus_refresh()
        self.set_status(f"专注时长已设定 {minutes} 分钟，点开始专注")

    def _focus_custom(self):
        text = self.focus_entry.get().strip()
        if text.isdigit() and int(text) > 0:
            self._focus_set(int(text))
            self.focus_entry.insert(0, text)
        else:
            self.set_status("自定义时长请输入分钟数，比如 30")

    def _focus_toggle(self):
        text = self.focus_entry.get().strip()
        if (not self.focus.running and text.isdigit()
                and int(text) * 60 != self.focus.duration):
            self._record_focus_elapsed()
            self.focus.set_minutes(int(text))
            self._focus_counted = False
        starting_new = (not self.focus.running
                        and (self.focus.finished
                             or self.focus.remaining == self.focus.duration))
        self.focus.toggle()
        if self.focus.running and starting_new:
            self._focus_counted = False
        self._focus_refresh()
        if self.focus.running:
            self.set_status("专注开始，这段时间只做一件事")
            self._focus_schedule()
        else:
            self.set_status(f"已暂停，剩余 {self.focus.mmss}")

    def _focus_cancel(self):
        counted = self._record_focus_elapsed()
        self.focus.cancel()
        self._focus_counted = False
        self._focus_refresh()
        self.set_status(
            f"专注已取消，已专注的 {counted} 分钟计入今日累计"
            if counted else "专注已取消，时长已重置")

    def _focus_schedule(self):
        if self._focus_after is None:
            self._focus_after = self.after(1000, self._focus_tick)

    def _focus_tick(self):
        self._focus_after = None
        if not self.focus.running:
            return
        if self.focus.tick():
            self._record_focus_elapsed()
            self._focus_refresh()
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                self.bell()
            rec = self.store.focus_of(date.today())
            self.set_status(
                f"专注完成，休息一下 🌿 今日累计 {rec['minutes']} 分钟")
            return
        self._focus_refresh()
        self._focus_schedule()

    def _refresh_sleep(self):
        """显示今日已选的睡眠档位与回复；修复鼠标移开后高亮被重置的问题。"""
        tier = self.store.sleep_of(date.today())
        for key, btn in self._sleep_btns.items():
            selected = (key == tier)
            btn._selected = selected
            if selected:
                btn.config(bg=GOLD, fg=ON_GOLD,
                           highlightbackground=GOLD_SPECULAR)
            else:
                btn.config(bg=SURFACE_ALT, fg=INK,
                           highlightbackground=BORDER)
        self.sleep_reply_lbl.config(
            text=sleep_reply(tier) if tier else "点一下告诉我，不责备，只陪跑")

    def _pick_sleep(self, tier):
        if self.store.record_sleep(date.today(), tier):
            self._refresh_sleep()
            self.set_status(f"记下了：昨晚{sleep_label(tier)}睡 · "
                            f"{sleep_reply(tier)}")

    def on_suggest_relax(self):
        title, tip = suggest_relax(avoid=self._relax_title)
        self._relax_title = title
        self.relax_label_widget.config(text=f"{title}｜{tip}")

    def on_suggest_meal(self):
        self._meal_text = suggest_meal(avoid=self._meal_text or None)
        self.meal_label_widget.config(text=self._meal_text, fg=GOLD_LIGHT)
        self.meal_btn.config(text=f"换一个{meal_label()}")

    def set_status(self, msg: str):
        now = datetime.now().strftime("%H:%M:%S")
        self.status.config(text=f"✦ {msg}　·　{now}", bg=STATUS_FLASH, fg=GOLD_SPECULAR)
        self.after(450, lambda: self.status.config(bg=HEADER_BG, fg=GOLD_LIGHT))


def main():
    setup_crash_logging(data_dir())
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()