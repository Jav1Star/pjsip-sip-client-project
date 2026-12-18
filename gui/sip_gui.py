# -*- coding: utf-8 -*-
"""
sip_gui.py —— SIP 软电话图形界面（PJSUA 图形控制台）
====================================================

基于 Python 标准库 Tkinter 实现的桌面图形界面，通过 sip_backend.PjsuaClient
以子进程管道方式驱动 bin/pjsua.exe，实现「可点击操作」的 SIP 客户端：

    左侧：账号与客户端配置（启动/停止） + 拨号（目标 + 拨号键盘）
    右侧：通话状态（状态灯 / 计时 / 接听 / 拒接 / 挂断 / 保持） + 实时日志

运行方式：
    python gui/sip_gui.py                              # 默认 1000 呼叫方
    python gui/sip_gui.py --preset callee --autostart  # 1001 被叫方并自动启动
    python gui/sip_gui.py --help
或直接双击项目根目录下的批处理脚本。
"""

from __future__ import annotations

import argparse
import queue
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Optional

try:                                    # 作为脚本运行（python gui/sip_gui.py）
    from sip_backend import (
        ACTIVE_STATES, K_ERR, K_EVENT, K_INFO, K_LOCAL, K_OK,
        K_SIP, K_WARN, RUNNING_STATES, ST_CALLING, ST_CONNECTED,
        ST_CONNECTING, ST_IDLE, ST_INCOMING, ST_STARTING, ST_STOPPED,
        ST_STOPPING, ClientConfig, LogLine, PjsuaClient, Snapshot,
    )
except ImportError:                     # 作为包导入（python -m gui.sip_gui）
    from .sip_backend import (
        ACTIVE_STATES, K_ERR, K_EVENT, K_INFO, K_LOCAL, K_OK,
        K_SIP, K_WARN, RUNNING_STATES, ST_CALLING, ST_CONNECTED,
        ST_CONNECTING, ST_IDLE, ST_INCOMING, ST_STARTING, ST_STOPPED,
        ST_STOPPING, ClientConfig, LogLine, PjsuaClient, Snapshot,
    )

APP_TITLE = "SIP 软电话 · PJSUA 图形控制台"

# --------------------------------------------------------------------------- #
# 配色（深色主题）
# --------------------------------------------------------------------------- #
C_BG = "#0b1120"            # 窗口底色
C_PANEL = "#111a2c"         # 卡片底色
C_INPUT = "#0c1526"         # 输入框底色
C_INPUT_OFF = "#0a1220"     # 输入框禁用底色
C_BORDER = "#22304b"        # 卡片描边
C_TEXT = "#e8eefb"          # 主文字
C_MUTED = "#8fa2c0"         # 次要文字
C_DIM = "#5d6f90"           # 弱化文字
C_ACCENT = "#3b82f6"        # 主题蓝
C_GREEN = "#22c55e"
C_RED = "#ef4444"
C_AMBER = "#f5a524"
C_CYAN = "#22d3ee"

C_OFF_BG = "#1a2338"        # 按钮禁用底色
C_OFF_FG = "#4d5d7c"        # 按钮禁用文字
C_PILL_BG = "#16233b"       # 顶部状态胶囊底色
C_SEL_BG = "#24406e"        # 日志级别选中底色
C_SEL_FG = "#cfe3ff"

# 字体
FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

# 按钮样式：style -> (底色, 悬停底色, 文字色)
BTN_STYLES = {
    "primary":     ("#2563eb", "#3b82f6", "#ffffff"),
    "success":     ("#16a34a", "#22c55e", "#ffffff"),
    "danger":      ("#dc2626", "#ef4444", "#ffffff"),
    "soft_danger": ("#3a1f28", "#552b36", "#f9a8a8"),
    "slate":       ("#26344f", "#33466a", "#d6e2f7"),
    "amber":       ("#3f2f12", "#57410f", "#fcd34d"),
    "ghost":       ("#17233a", "#223252", "#c3d2ea"),
    "chip":        ("#1a2942", "#274069", "#a9c1e6"),
    "key":         ("#17233a", "#28406b", "#e2ebfa"),
}

# 状态 -> (大状态文字, 文字色, 指示点颜色, 光晕色)
STATE_META = {
    ST_STOPPED:    ("未启动",     "#8a9cbb", "#44567a", "#1a2338"),
    ST_STARTING:   ("启动中…",    "#f5b942", "#f5a524", "#3a2d12"),
    ST_IDLE:       ("空闲",       "#e2ebfa", "#7f93b5", "#1c2a44"),
    ST_CALLING:    ("呼叫中…",    "#7db1ff", "#4b8ff7", "#16305c"),
    ST_INCOMING:   ("来电响铃…",  "#f7b955", "#f5a524", "#3e2c0e"),
    ST_CONNECTING: ("接通中…",    "#5fe0f0", "#22d3ee", "#0f3a42"),
    ST_CONNECTED:  ("通话中",     "#5ee08e", "#22c55e", "#123f26"),
    ST_STOPPING:   ("正在关闭…",  "#8a9cbb", "#44567a", "#1a2338"),
}

# 日志等级 -> 文本标签样式
TAG_BY_KIND = {
    K_INFO: "info", K_EVENT: "event", K_OK: "ok", K_WARN: "warn",
    K_ERR: "err", K_SIP: "sip", K_LOCAL: "local",
}

# 一键预设
PRESETS = {
    "caller": {"account": "1000", "port": "5060", "dial_num": "1001", "dial_port": "5062"},
    "callee": {"account": "1001", "port": "5062", "dial_num": "1000", "dial_port": "5060"},
}

KEYPAD = (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("*", "0", "#"))


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
def enable_dpi_awareness() -> None:
    """Windows 高分屏下声明 DPI 感知，避免界面被系统位图拉伸而发虚。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # PROCESS_SYSTEM_DPI_AWARE
        except Exception:                                    # noqa: BLE001
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:                                        # noqa: BLE001
        pass


def fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


class Tooltip:
    """鼠标悬停提示：延迟显示在控件下方，移出即销毁。"""

    def __init__(self, widget: tk.Widget, text: str, app: "SipPhoneApp"):
        self.widget, self.text, self.app = widget, text, app
        self._after: Optional[str] = None
        self._tip: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._after = self.widget.after(480, self._show)

    def _cancel(self) -> None:
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _show(self) -> None:
        self._after = None
        if self._tip is not None or not self.widget.winfo_ismapped():
            return
        app = self.app
        x = self.widget.winfo_rootx() + app.px(10)
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + app.px(6)
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.configure(bg=C_BORDER)
        tk.Label(
            tip, text=self.text, bg="#1c2a45", fg="#d8e4f8", font=app.f_ui(9),
            padx=app.px(9), pady=app.px(6), wraplength=app.px(300), justify="left",
        ).pack(padx=app.px(1), pady=app.px(1))
        tip.update_idletasks()
        sw = tip.winfo_screenwidth()
        if x + tip.winfo_reqwidth() > sw - app.px(10):
            x = sw - tip.winfo_reqwidth() - app.px(10)
        tip.wm_geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


# --------------------------------------------------------------------------- #
# 主界面
# --------------------------------------------------------------------------- #
class SipPhoneApp:
    def __init__(self, root: tk.Tk, client: PjsuaClient, opts: argparse.Namespace):
        self.root = root
        self.client = client
        self.opts = opts

        # 高分屏适配：dpi 96 为设计基准，所有像素尺寸经 px() 换算，字体按点自动缩放
        dpi = root.winfo_fpixels("1i")
        self.scale = max(1.0, dpi / 96.0)
        root.tk.call("tk", "scaling", dpi / 72.0)

        self.snap = Snapshot()
        self.log_entries: list = []
        self._closing = False
        self._destroyed = False
        self._tip_refs: list = []          # 保持 Tooltip 引用，避免被垃圾回收

        # ---- 界面变量 ----
        self.var_account = tk.StringVar(value="1000")
        self.var_domain = tk.StringVar(value="127.0.0.1")
        self.var_port = tk.StringVar(value="5060")
        self.var_registrar = tk.StringVar(value="")
        self.var_password = tk.StringVar(value="")
        self.var_null_audio = tk.BooleanVar(value=True)
        self.var_no_tcp = tk.BooleanVar(value=True)
        self.var_auto_answer = tk.BooleanVar(value=False)
        self.var_dial_num = tk.StringVar(value="1001")
        self.var_dial_host = tk.StringVar(value="127.0.0.1")
        self.var_dial_port = tk.StringVar(value="5062")
        self.var_log_filter = tk.StringVar(value="std")

        self._init_ttk_style()
        self._build_ui()
        self._apply_options()
        self._refresh(self.client.snapshot())
        self._setup_window()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Escape>", self._on_escape)
        self.root.after(40, self._poll)
        self.root.after(250, self._tick)

        if self.opts.autostart:
            self.root.after(600, self._on_start)

    # ------------------------------------------------------------------ #
    # 基础：缩放、字体、样式
    # ------------------------------------------------------------------ #
    def px(self, value: float) -> int:
        return int(round(value * self.scale))

    def f_ui(self, size: int = 10, bold: bool = False):
        return (FONT_UI, size, "bold") if bold else (FONT_UI, size)

    def f_mono(self, size: int = 9, bold: bool = False):
        return (FONT_MONO, size, "bold") if bold else (FONT_MONO, size)

    def _init_ttk_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Dark.Vertical.TScrollbar",
            gripcount=0, background="#24324d", darkcolor="#24324d",
            lightcolor="#24324d", troughcolor="#0a1120", bordercolor="#0a1120",
            arrowcolor="#7d92b3", relief="flat", arrowsize=self.px(11),
            width=self.px(10),
        )
        style.map(
            "Dark.Vertical.TScrollbar",
            background=[("active", "#35507d"), ("pressed", "#3f5f94")],
        )

    # ------------------------------------------------------------------ #
    # 通用控件工厂
    # ------------------------------------------------------------------ #
    def _card(self, parent: tk.Misc) -> tk.Frame:
        return tk.Frame(parent, bg=C_PANEL, highlightthickness=1,
                        highlightbackground=C_BORDER, bd=0)

    def _label(self, parent: tk.Misc, text: str, size: int = 9, bold: bool = False,
               fg: str = C_MUTED, bg: str = C_PANEL, **kw) -> tk.Label:
        return tk.Label(parent, text=text, font=self.f_ui(size, bold),
                        fg=fg, bg=bg, **kw)

    def _entry(self, parent: tk.Misc, var: tk.Variable, width: int = 8,
               show: Optional[str] = None) -> tk.Entry:
        entry = tk.Entry(
            parent, textvariable=var, width=width, font=self.f_ui(10),
            bg=C_INPUT, fg=C_TEXT, insertbackground=C_TEXT,
            disabledbackground=C_INPUT_OFF, disabledforeground="#55688a",
            relief="flat", bd=0, highlightthickness=1,
            highlightbackground=C_BORDER, highlightcolor=C_ACCENT,
            readonlybackground=C_INPUT, selectbackground="#2b4a7d",
            selectforeground="#ffffff",
        )
        if show:
            entry.configure(show=show)
        return entry

    def _check(self, parent: tk.Misc, text: str, var: tk.BooleanVar) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent, text=text, variable=var, font=self.f_ui(9),
            bg=C_PANEL, fg="#b9c8e2", activebackground=C_PANEL,
            activeforeground=C_TEXT, selectcolor=C_INPUT, disabledforeground=C_DIM,
            bd=0, highlightthickness=0, cursor="hand2", padx=0, pady=0,
            takefocus=0,
        )

    def _button(self, parent: tk.Misc, text: str, command, style: str = "ghost",
                size: int = 10, padx: Optional[int] = None,
                pady: Optional[int] = None) -> tk.Button:
        bg, hover, fg = BTN_STYLES[style]
        if padx is None:
            padx = {"chip": 8, "key": 4, "segment": 11}.get(style, 12)
        if pady is None:
            pady = {"chip": 3, "key": 4, "segment": 4}.get(style, 7)
        btn = tk.Button(
            parent, text=text, command=command, font=self.f_ui(size, True),
            bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
            disabledforeground=C_OFF_FG, relief="flat", bd=0,
            highlightthickness=0, padx=self.px(padx), pady=self.px(pady),
            cursor="hand2", takefocus=0,
        )
        btn._style = style          # type: ignore[attr-defined]
        btn._enabled = True         # type: ignore[attr-defined]
        return btn

    def _style_button(self, btn: tk.Button, enabled: bool, text: Optional[str] = None,
                      style: Optional[str] = None) -> None:
        """按可用状态刷新按钮外观（实心或置灰），可选同时修改文案与样式。"""
        if style is not None and style != getattr(btn, "_style", None):
            btn._style = style      # type: ignore[attr-defined]
            if enabled:
                bg, hover, fg = BTN_STYLES[style]
                btn.configure(bg=bg, fg=fg, activebackground=hover)
        if text is not None:
            btn.configure(text=text)
        btn._enabled = enabled      # type: ignore[attr-defined]
        if enabled:
            bg, hover, fg = BTN_STYLES[btn._style]      # type: ignore[attr-defined]
            btn.configure(state="normal", bg=bg, fg=fg, activebackground=hover,
                          activeforeground=fg, cursor="hand2")
        else:
            btn.configure(state="disabled", bg=C_OFF_BG, fg=C_OFF_FG,
                          disabledforeground=C_OFF_FG, activebackground=C_OFF_BG,
                          cursor="arrow")

    def _tip(self, widget: tk.Misc, text: str) -> None:
        self._tip_refs.append(Tooltip(widget, text, self))

    @staticmethod
    def _round_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return canvas.create_polygon(pts, smooth=True, **kw)

    # ------------------------------------------------------------------ #
    # 界面搭建
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self._build_header()
        body = tk.Frame(self.root, bg=C_BG)
        body.pack(fill="both", expand=True, padx=self.px(16), pady=(self.px(12), self.px(14)))
        body.grid_columnconfigure(0, weight=0, minsize=self.px(352))
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=C_BG, width=self.px(352))
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_propagate(False)
        self._build_account_card(left)
        self._build_dial_card(left)

        right = tk.Frame(body, bg=C_BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(self.px(12), 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        self._build_status_card(right)
        self._build_log_card(right)

    def _build_header(self) -> None:
        head = tk.Frame(self.root, bg=C_BG)
        head.pack(fill="x", padx=self.px(16), pady=(self.px(12), 0))

        logo = tk.Canvas(head, width=self.px(38), height=self.px(38), bg=C_BG,
                         highlightthickness=0)
        logo.pack(side="left")
        self._round_rect(logo, 0, 0, self.px(38), self.px(38), self.px(10), fill=C_ACCENT)
        logo.create_text(self.px(19), self.px(19), text="SIP", fill="#ffffff",
                         font=self.f_ui(10, True))

        title_box = tk.Frame(head, bg=C_BG)
        title_box.pack(side="left", padx=(self.px(10), 0))
        self._label(title_box, "SIP 软电话", 15, True, C_TEXT, C_BG).pack(anchor="w")
        self._label(title_box, "PJSUA 图形控制台  ·  计算机网络实践",
                    9, False, C_MUTED, C_BG).pack(anchor="w")

        self.pill = tk.Label(head, text="●  未启动", font=self.f_ui(9, True),
                             fg="#8b9bb4", bg=C_PILL_BG, padx=self.px(12),
                             pady=self.px(5))
        self.pill.pack(side="right")
        self.btn_help = self._button(head, "使用说明", self._show_help, "ghost", 9)
        self.btn_help.pack(side="right", padx=(0, self.px(10)))

    # ---------------------------- 账号卡片 ---------------------------- #
    def _build_account_card(self, parent: tk.Frame) -> None:
        card = self._card(parent)
        card.pack(fill="x")
        body = tk.Frame(card, bg=C_PANEL)
        body.pack(fill="x", padx=self.px(14), pady=self.px(10))

        head = tk.Frame(body, bg=C_PANEL)
        head.pack(fill="x")
        self._label(head, "账号与客户端", 11, True, C_TEXT).pack(side="left")
        self.chip_callee = self._button(head, "被叫方 1001", lambda: self._apply_preset("callee"),
                                        "chip", 8)
        self.chip_callee.pack(side="right")
        self.chip_caller = self._button(head, "呼叫方 1000", lambda: self._apply_preset("caller"),
                                        "chip", 8)
        self.chip_caller.pack(side="right", padx=(0, self.px(6)))
        self._tip(self.chip_caller, "一键预设：账号 1000 · 端口 5060 · 拨号 1001@127.0.0.1:5062")
        self._tip(self.chip_callee, "一键预设：账号 1001 · 端口 5062 · 拨号 1000@127.0.0.1:5060")
        tk.Frame(head, bg=C_PANEL).pack(side="right", expand=True)

        grid = tk.Frame(body, bg=C_PANEL)
        grid.pack(fill="x", pady=(self.px(8), 0))
        grid.grid_columnconfigure(0, weight=3, uniform="f")
        grid.grid_columnconfigure(1, weight=2, uniform="f")

        self.ent_account = self._field(grid, 0, 0, "账号（本机号码）", self.var_account, padx=(0, self.px(8)))
        self.ent_port = self._field(grid, 0, 1, "本地 SIP 端口", self.var_port)
        self.ent_domain = self._field(grid, 1, 0, "服务器 / 域名", self.var_domain, padx=(0, self.px(8)))
        self.ent_registrar = self._field(grid, 1, 1, "注册服务器（可选）", self.var_registrar)
        self.ent_password = self._field(grid, 2, 0, "认证密码（可选）", self.var_password,
                                        columnspan=2, show="•")

        opts = tk.Frame(body, bg=C_PANEL)
        opts.pack(fill="x", pady=(self.px(0), self.px(8)))
        self.chk_null = self._check(opts, "空音频设备", self.var_null_audio)
        self.chk_null.pack(side="left")
        self.chk_tcp = self._check(opts, "仅 UDP", self.var_no_tcp)
        self.chk_tcp.pack(side="left", padx=(self.px(12), 0))
        self.chk_auto = self._check(opts, "自动接听", self.var_auto_answer)
        self.chk_auto.pack(side="left", padx=(self.px(12), 0))
        self._tip(self.chk_null, "空音频设备（--null-audio）：不占用声卡，适合信令测试。\n取消勾选则使用系统默认声卡/麦克风进行真实语音通话。")
        self._tip(self.chk_tcp, "禁用 TCP 传输（--no-tcp），与原批处理脚本保持一致。")
        self._tip(self.chk_auto, "自动以 200 OK 接听来电（--auto-answer=200）。")

        row = tk.Frame(body, bg=C_PANEL)
        row.pack(fill="x", pady=(0, self.px(7)))
        self.btn_start = self._button(row, "▶  启动客户端", self._on_start, "primary", pady=6)
        self.btn_start.pack(side="left", fill="x", expand=True)
        self.btn_stop = self._button(row, "■  停止", self._on_stop, "ghost", padx=14, pady=6)
        self.btn_stop.pack(side="left", padx=(self.px(8), 0))
        self._tip(self.btn_start, "以当前账号 / 端口启动 bin/pjsua.exe（等价于原批处理命令）")
        self._tip(self.btn_stop, "向 pjsua 发送 q 命令，正常关闭协议栈")

        self.lbl_local = self._label(body, "客户端未启动", 9, False, C_DIM)
        self.lbl_local.pack(fill="x")

        self.cfg_entries = [self.ent_account, self.ent_port, self.ent_domain,
                            self.ent_registrar, self.ent_password]
        self.cfg_checks = [self.chk_null, self.chk_tcp, self.chk_auto]

    def _field(self, parent: tk.Misc, row: int, col: int, label: str,
               var: tk.Variable, columnspan: int = 1, padx=(0, 0),
               show: Optional[str] = None) -> tk.Entry:
        box = tk.Frame(parent, bg=C_PANEL)
        box.grid(row=row, column=col, columnspan=columnspan, sticky="ew",
                 padx=padx, pady=(0, self.px(6)))
        self._label(box, label, 9, False, C_MUTED).pack(anchor="w")
        entry = self._entry(box, var, width=6, show=show)
        entry.pack(fill="x", pady=(self.px(2), 0), ipady=self.px(3))
        return entry

    # ---------------------------- 拨号卡片 ---------------------------- #
    def _build_dial_card(self, parent: tk.Frame) -> None:
        card = self._card(parent)
        card.pack(fill="both", expand=True, pady=(self.px(12), 0))
        outer = tk.Frame(card, bg=C_PANEL)
        outer.pack(fill="both", expand=True, padx=self.px(14), pady=self.px(12))

        head = tk.Frame(outer, bg=C_PANEL)
        head.pack(fill="x")
        self._label(head, "拨号", 11, True, C_TEXT).pack(side="left")
        self._label(head, "通话中点击按键发送 DTMF", 8, False, C_DIM).pack(side="right")

        grid = tk.Frame(outer, bg=C_PANEL)
        grid.pack(fill="x", pady=(self.px(8), 0))
        grid.grid_columnconfigure(0, weight=4, uniform="d")
        grid.grid_columnconfigure(1, weight=5, uniform="d")
        grid.grid_columnconfigure(2, weight=3, uniform="d")
        self.ent_dial_num = self._field(grid, 0, 0, "被叫号码 / 用户", self.var_dial_num,
                                        padx=(0, self.px(6)))
        self.ent_dial_host = self._field(grid, 0, 1, "地址 / 域名", self.var_dial_host,
                                         padx=(0, self.px(6)))
        self.ent_dial_port = self._field(grid, 0, 2, "端口", self.var_dial_port)

        self.btn_call = self._button(outer, "发起呼叫", self._on_call, "primary", 11)
        self.btn_call.pack(fill="x", pady=(self.px(0), self.px(9)), ipady=self.px(2))
        self._tip(self.btn_call, "向 sip:被叫号码@地址:端口 发起 INVITE（控制台命令 m）")

        pad = tk.Frame(outer, bg=C_PANEL)
        pad.pack(fill="both", expand=True)
        self.key_btns: dict = {}
        for r, row_keys in enumerate(KEYPAD):
            pad.grid_rowconfigure(r, weight=1, uniform="k")
            for c, key in enumerate(row_keys):
                pad.grid_columnconfigure(c, weight=1, uniform="k")
                btn = self._button(pad, key, lambda k=key: self._on_key(k), "key", 12,
                                   padx=4, pady=4)
                btn.grid(row=r, column=c, sticky="nsew",
                         padx=(0 if c == 0 else self.px(5), 0),
                         pady=(0 if r == 0 else self.px(5), 0))
                self.key_btns[key] = btn
        self._tip(self.key_btns["#"], "空闲时：把字符输入「被叫号码」\n通话中：发送 RFC 2833 DTMF 信号")

        for entry in (self.ent_dial_num, self.ent_dial_host, self.ent_dial_port):
            entry.bind("<Return>", lambda _e: self._on_call() if self.snap.state == ST_IDLE else None)

    # ---------------------------- 状态卡片 ---------------------------- #
    def _build_status_card(self, parent: tk.Frame) -> None:
        card = self._card(parent)
        card.grid(row=0, column=0, sticky="ew")
        inner = tk.Frame(card, bg=C_PANEL)
        inner.pack(fill="x", padx=self.px(18), pady=self.px(13))

        top = tk.Frame(inner, bg=C_PANEL)
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=self.px(20), height=self.px(20), bg=C_PANEL,
                             highlightthickness=0)
        self.dot.pack(side="left")
        self.dot_outer = self.dot.create_oval(0, 0, self.px(20), self.px(20),
                                              fill="#1a2338", outline="")
        self.dot_inner = self.dot.create_oval(self.px(4), self.px(4), self.px(16), self.px(16),
                                              fill="#44567a", outline="")
        self.lbl_state = tk.Label(top, text="未启动", font=self.f_ui(21, True),
                                  fg="#8a9cbb", bg=C_PANEL)
        self.lbl_state.pack(side="left", padx=(self.px(10), 0))
        self.lbl_timer = tk.Label(top, text="00:00:00", font=self.f_mono(23, True),
                                  fg="#3f4f6d", bg=C_PANEL)
        self.lbl_timer.pack(side="right")

        self.lbl_sub = tk.Label(inner, text="", font=self.f_ui(10), fg=C_MUTED,
                                bg=C_PANEL, anchor="w")
        self.lbl_sub.pack(fill="x", pady=(self.px(7), self.px(11)))

        tk.Frame(inner, bg=C_BORDER, height=1).pack(fill="x")

        row = tk.Frame(inner, bg=C_PANEL)
        row.pack(fill="x", pady=(self.px(11), 0))
        for i in range(4):
            row.grid_columnconfigure(i, weight=1, uniform="act")

        self.btn_answer = self._button(row, "接听", self._on_answer, "success")
        self.btn_answer.grid(row=0, column=0, sticky="ew", padx=(0, self.px(8)))
        self.btn_reject = self._button(row, "拒接", self._on_reject, "soft_danger")
        self.btn_reject.grid(row=0, column=1, sticky="ew", padx=(0, self.px(8)))
        self.btn_hangup = self._button(row, "挂断", self._on_hangup, "danger")
        self.btn_hangup.grid(row=0, column=2, sticky="ew", padx=(0, self.px(8)))
        self.btn_hold = self._button(row, "保持", self._on_hold, "slate")
        self.btn_hold.grid(row=0, column=3, sticky="ew")
        self._tip(self.btn_answer, "接听来电：回复 200 OK（控制台命令 a → 200）")
        self._tip(self.btn_reject, "拒接来电：回复 603 Decline（控制台命令 h）")
        self._tip(self.btn_hangup, "挂断当前通话（控制台命令 h）")
        self._tip(self.btn_hold, "保持：发送 re-INVITE（a=sendonly）；恢复：v 重新协商为收发")

    # ---------------------------- 日志卡片 ---------------------------- #
    def _build_log_card(self, parent: tk.Frame) -> None:
        card = self._card(parent)
        card.grid(row=1, column=0, sticky="nsew", pady=(self.px(12), 0))
        inner = tk.Frame(card, bg=C_PANEL)
        inner.pack(fill="both", expand=True, padx=self.px(14), pady=self.px(12))

        head = tk.Frame(inner, bg=C_PANEL)
        head.pack(fill="x")
        self._label(head, "实时日志", 11, True, C_TEXT).pack(side="left")

        self.btn_save = self._button(head, "保存", self._on_save_log, "ghost", 8, padx=10)
        self.btn_save.pack(side="right", padx=(self.px(6), 0))
        self.btn_clear = self._button(head, "清空", self._on_clear_log, "ghost", 8, padx=10)
        self.btn_clear.pack(side="right")
        self._tip(self.btn_save, "把完整日志（不受当前过滤级别影响）保存为 .log 文本")
        self._tip(self.btn_clear, "清空日志窗口")

        seg = tk.Frame(head, bg=C_PANEL)
        seg.pack(side="right", padx=(0, self.px(12)))
        self.seg_btns: dict = {}
        for key, text, tip in (
            ("std", "标准", "标准：显示运行过程日志，隐藏逐条 SIP 报文"),
            ("key", "关键", "关键事件：只显示呼叫状态变化、来电、挂断原因等"),
            ("all", "全部", "全部：连同 TX/RX 的完整 SIP 报文一并显示（含 INVITE/100/180/200/ACK/BYE）"),
        ):
            btn = self._button(seg, text, lambda k=key: self._set_log_filter(k),
                               "key", 8, padx=11, pady=4)
            btn.pack(side="left", padx=(self.px(4) if self.seg_btns else 0, 0))
            self.seg_btns[key] = btn
            self._tip(btn, tip)

        wrap = tk.Frame(inner, bg=C_PANEL)
        wrap.pack(fill="both", expand=True, pady=(self.px(10), 0))
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)

        self.txt = tk.Text(
            wrap, height=8, bg="#0a1120", fg="#c6d3e8", font=self.f_mono(9),
            relief="flat", bd=0, highlightthickness=1, highlightbackground=C_BORDER,
            highlightcolor=C_BORDER, padx=self.px(10), pady=self.px(8),
            wrap="word", state="disabled", cursor="arrow", insertwidth=0,
            selectbackground="#274a7a", selectforeground="#ffffff",
            spacing1=self.px(1), spacing3=self.px(1),
        )
        self.txt.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.txt.yview,
                               style="Dark.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.txt.configure(yscrollcommand=scroll.set)

        self.txt.tag_configure("ts", foreground="#4f6183")
        self.txt.tag_configure("info", foreground="#aebfd9")
        self.txt.tag_configure("event", foreground="#8ab4ff", font=self.f_mono(9, True))
        self.txt.tag_configure("ok", foreground="#5fd68a", font=self.f_mono(9, True))
        self.txt.tag_configure("warn", foreground="#f5b942", font=self.f_mono(9, True))
        self.txt.tag_configure("err", foreground="#ff8080", font=self.f_mono(9, True))
        self.txt.tag_configure("local", foreground="#c4a7ff")
        self.txt.tag_configure("sip", foreground="#5d7196")
        self._update_seg_style()

    def _update_seg_style(self) -> None:
        for key, btn in self.seg_btns.items():
            if key == self.var_log_filter.get():
                btn.configure(bg=C_SEL_BG, fg=C_SEL_FG, activebackground="#2d4d82",
                              activeforeground=C_SEL_FG)
            else:
                btn.configure(bg=BTN_STYLES["key"][0], fg="#8fa5c8",
                              activebackground=BTN_STYLES["key"][1], activeforeground=C_TEXT)

    # ------------------------------------------------------------------ #
    # 窗口尺寸与命令行参数
    # ------------------------------------------------------------------ #
    def _setup_window(self) -> None:
        self.root.update_idletasks()
        req_w, req_h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width = min(max(self.px(1100), req_w), sw - self.px(24))
        height = min(max(self.px(760), req_h), sh - self.px(64))
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2 - self.px(12))
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.minsize(min(req_w, width), min(req_h, height))

    def _apply_options(self) -> None:
        o = self.opts
        if o.preset:
            self._apply_preset(o.preset, fill_dial=not (o.dial_number or o.dial_host or o.dial_port))
        if o.account:
            self.var_account.set(o.account)
        if o.domain:
            self.var_domain.set(o.domain)
        if o.port:
            self.var_port.set(str(o.port))
        if o.registrar is not None:
            self.var_registrar.set(o.registrar)
        if o.password is not None:
            self.var_password.set(o.password)
        if o.dial_number:
            self.var_dial_num.set(o.dial_number)
        if o.dial_host:
            self.var_dial_host.set(o.dial_host)
        if o.dial_port:
            self.var_dial_port.set(str(o.dial_port))
        if o.real_audio:
            self.var_null_audio.set(False)
        if o.auto_answer:
            self.var_auto_answer.set(True)

    def _apply_preset(self, name: str, fill_dial: bool = True) -> None:
        if self.snap.state != ST_STOPPED:
            return
        preset = PRESETS[name]
        self.var_account.set(preset["account"])
        self.var_port.set(preset["port"])
        if fill_dial:
            self.var_dial_num.set(preset["dial_num"])
            self.var_dial_port.set(preset["dial_port"])
            self.var_dial_host.set(self.var_domain.get().strip() or "127.0.0.1")

    # ------------------------------------------------------------------ #
    # 后台事件循环
    # ------------------------------------------------------------------ #
    def _poll(self) -> None:
        if self._destroyed:
            return
        handled = 0
        while handled < 160:
            try:
                event = self.client.events.get_nowait()
            except queue.Empty:
                break
            handled += 1
            kind = event[0]
            if kind == "log":
                self._append_log(event[1])
            elif kind == "state":
                self._refresh(event[1])
            elif kind == "exit":
                self._on_process_exit(event[1], event[2])
                if self._destroyed:
                    return
        if not self._destroyed:
            self.root.after(40, self._poll)

    def _tick(self) -> None:
        if self._destroyed:
            return
        snap = self.snap
        if snap.state == ST_CONNECTED and snap.connected_at:
            self.lbl_timer.configure(
                text=fmt_duration(time.time() - snap.connected_at),
                fg=("#f5b942" if snap.held else "#5ee08e"),
            )
        self.root.after(250, self._tick)

    def _on_process_exit(self, code: int, intentional: bool) -> None:
        if self._closing:
            self._destroy()
            return
        if not intentional:
            self._append_log(LogLine(
                time.strftime("%H:%M:%S"), "console",
                f"pjsua 进程已退出（退出码 {code}）", K_WARN, True, False, "",
            ))

    # ------------------------------------------------------------------ #
    # 状态渲染
    # ------------------------------------------------------------------ #
    def _refresh(self, snap: Snapshot) -> None:
        self.snap = snap
        st = snap.state
        text, tcolor, dot_color, glow = STATE_META.get(st, STATE_META[ST_STOPPED])
        self.lbl_state.configure(text=text, fg=tcolor)
        self.dot.itemconfigure(self.dot_outer, fill=glow)
        self.dot.itemconfigure(self.dot_inner, fill=dot_color)

        # 顶部运行状态胶囊
        if st == ST_STOPPED:
            pill = ("●  未启动", "#8b9bb4")
        elif st == ST_STARTING:
            pill = ("●  启动中", "#f5b942")
        elif st == ST_STOPPING:
            pill = ("●  正在关闭", "#f5b942")
        else:
            pill = ("●  运行中", "#5ee08e")
        self.pill.configure(text=pill[0], fg=pill[1])

        # 账号卡片底部：本地地址 / 运行状态
        if st == ST_STOPPED:
            local, lfg = "客户端未启动", C_DIM
        elif st == ST_STARTING:
            local, lfg = "正在启动 PJSUA 协议栈…", "#f5b942"
        elif st == ST_STOPPING:
            local, lfg = "正在关闭客户端…", C_DIM
        else:
            local = f"运行中 · 本地 {snap.local_addr or '—'} · 账号 {snap.account}"
            lfg = "#86acdf"
        self.lbl_local.configure(text=local, fg=lfg)

        # 状态说明文字
        peer = snap.peer or "—"
        if st == ST_STOPPED:
            sub, sfg = "客户端未启动，请先在左侧配置并启动客户端", C_MUTED
        elif st == ST_STARTING:
            sub, sfg = "正在启动 PJSUA 协议栈，请稍候…", C_MUTED
        elif st == ST_STOPPING:
            sub, sfg = "正在关闭 PJSUA 客户端…", C_MUTED
        elif st == ST_IDLE:
            sub, sfg = "就绪，可发起呼叫或等待来电", C_MUTED
        elif st == ST_CALLING:
            sub, sfg = f"正在呼叫 {peer}，等待对方应答…", "#a9c3e8"
        elif st == ST_INCOMING:
            sub, sfg = f"来电自 {peer}，请点击「接听」或「拒接」", "#f0c674"
        elif st == ST_CONNECTING:
            sub, sfg = f"正在与 {peer} 建立通话…", "#a9dbe8"
        else:
            sub = f"正在与 {peer} 通话" + ("（已保持）" if snap.held else "")
            sfg = "#9fd9b4"
        self.lbl_sub.configure(text=sub, fg=sfg)

        # 计时器
        if st == ST_CONNECTED and snap.connected_at:
            self.lbl_timer.configure(text=fmt_duration(time.time() - snap.connected_at),
                                     fg=("#f5b942" if snap.held else "#5ee08e"))
        else:
            self.lbl_timer.configure(text="00:00:00", fg="#3f4f6d")

        # 控件可用性
        editable = st == ST_STOPPED
        for widget in self.cfg_entries:
            widget.configure(state="normal" if editable else "disabled")
        for widget in self.cfg_checks:
            widget.configure(state="normal" if editable else "disabled")
        self._style_button(self.chip_caller, editable)
        self._style_button(self.chip_callee, editable)
        self._style_button(self.btn_start, editable)
        self._style_button(self.btn_stop, st in RUNNING_STATES)
        self._style_button(self.btn_call, st == ST_IDLE)
        self._style_button(self.btn_answer, st == ST_INCOMING)
        self._style_button(self.btn_reject, st == ST_INCOMING)
        self._style_button(self.btn_hangup, st in ACTIVE_STATES)
        self._style_button(self.btn_hold, st == ST_CONNECTED,
                           text=("恢复" if snap.held else "保持"),
                           style=("amber" if snap.held else "slate"))
        key_on = st in (ST_STOPPED, ST_IDLE, ST_CONNECTED)
        for btn in self.key_btns.values():
            self._style_button(btn, key_on)

    # ------------------------------------------------------------------ #
    # 账号与客户端操作
    # ------------------------------------------------------------------ #
    def _local_log(self, text: str, kind: str = K_LOCAL) -> None:
        self._append_log(LogLine(time.strftime("%H:%M:%S"), "界面", text,
                                 kind, True, False, text))

    def _on_start(self) -> None:
        if self.snap.state != ST_STOPPED:
            return
        account = self.var_account.get().strip()
        domain = self.var_domain.get().strip()
        port_text = self.var_port.get().strip()
        if not account:
            self._warn("配置有误：请填写账号（本机号码）", self.ent_account)
            return
        if not domain:
            self._warn("配置有误：请填写服务器 / 域名（本机测试用 127.0.0.1）", self.ent_domain)
            return
        if not port_text.isdigit() or not (1 <= int(port_text) <= 65535):
            self._warn("配置有误：本地 SIP 端口应为 1 ~ 65535 的整数", self.ent_port)
            return
        cfg = ClientConfig(
            account=account, domain=domain, port=int(port_text),
            registrar=self.var_registrar.get().strip(),
            password=self.var_password.get(),
            null_audio=self.var_null_audio.get(),
            no_tcp=self.var_no_tcp.get(),
            auto_answer=self.var_auto_answer.get(),
        )
        self.client.start(cfg)

    def _on_stop(self) -> None:
        if self.snap.state in RUNNING_STATES:
            self.client.stop()

    def _warn(self, message: str, focus_widget: Optional[tk.Widget] = None) -> None:
        self.root.bell()
        self._local_log(message, K_ERR)
        if focus_widget is not None:
            try:
                focus_widget.focus_set()
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ #
    # 拨号与通话操作
    # ------------------------------------------------------------------ #
    def _on_call(self) -> None:
        if self.snap.state != ST_IDLE:
            return
        number = self.var_dial_num.get().strip()
        host = self.var_dial_host.get().strip() or "127.0.0.1"
        port_text = self.var_dial_port.get().strip()
        if not number:
            self._warn("请填写被叫号码", self.ent_dial_num)
            return
        if port_text and (not port_text.isdigit() or not (1 <= int(port_text) <= 65535)):
            self._warn("拨号端口的格式有误：应为 1 ~ 65535 的整数，或留空", self.ent_dial_port)
            return
        if number.lower().startswith(("sip:", "sips:")):
            uri = number
        else:
            uri = f"sip:{number}@{host}" + (f":{port_text}" if port_text else "")
        self.client.call(uri)

    def _on_answer(self) -> None:
        self.client.answer()

    def _on_reject(self) -> None:
        self.client.reject()

    def _on_hangup(self) -> None:
        self.client.hangup()

    def _on_hold(self) -> None:
        self.client.toggle_hold()

    def _on_key(self, key: str) -> None:
        st = self.snap.state
        if st == ST_CONNECTED:
            self.client.send_dtmf(key)
        elif st in (ST_STOPPED, ST_IDLE):
            self.var_dial_num.set(self.var_dial_num.get() + key)
        else:
            self.root.bell()

    def _on_escape(self, _event=None) -> None:
        # Esc：来电时拒接，通话中挂断
        if self.snap.state == ST_INCOMING:
            self.client.reject()
        elif self.snap.state in ACTIVE_STATES:
            self.client.hangup()

    # ------------------------------------------------------------------ #
    # 日志
    # ------------------------------------------------------------------ #
    def _visible(self, line: LogLine) -> bool:
        mode = self.var_log_filter.get()
        if mode == "all":
            return True
        if mode == "key":
            return bool(line.key)
        return not line.is_sip

    def _append_log(self, line: LogLine) -> None:
        self.log_entries.append(line)
        if len(self.log_entries) > 4000:
            del self.log_entries[:1500]
            self._render_log()
            return
        if not self._visible(line):
            return
        at_bottom = self.txt.yview()[1] >= 0.999
        self._insert_line(line)
        if at_bottom:
            self.txt.see("end")

    def _insert_line(self, line: LogLine) -> None:
        tag = TAG_BY_KIND.get(line.kind, "info")
        self.txt.configure(state="normal")
        if line.clock:
            self.txt.insert("end", line.clock + "  ", ("ts",))
        self.txt.insert("end", line.text + "\n", (tag,))
        self.txt.configure(state="disabled")

    def _render_log(self) -> None:
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.configure(state="disabled")
        for line in self.log_entries:
            if self._visible(line):
                self._insert_line(line)
        self.txt.see("end")

    def _set_log_filter(self, key: str) -> None:
        if key == self.var_log_filter.get():
            return
        self.var_log_filter.set(key)
        self._update_seg_style()
        self._render_log()

    def _on_clear_log(self) -> None:
        self.log_entries.clear()
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.configure(state="disabled")

    def _on_save_log(self) -> None:
        if not self.log_entries:
            self._local_log("暂无可保存的日志", K_WARN)
            return
        path = filedialog.asksaveasfilename(
            parent=self.root, title="保存日志",
            defaultextension=".log",
            initialfile=f"sip-log-{time.strftime('%Y%m%d-%H%M%S')}.log",
            filetypes=[("日志文件", "*.log"), ("文本文件", "*.txt"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8-sig") as fp:
                for line in self.log_entries:
                    prefix = f"{line.clock} " if line.clock else ""
                    fp.write(f"{prefix}{line.text}\n")
        except OSError as exc:
            self._local_log(f"保存日志失败：{exc}", K_ERR)
            return
        self._local_log(f"日志已保存：{path}")

    # ------------------------------------------------------------------ #
    # 使用说明
    # ------------------------------------------------------------------ #
    def _show_help(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("使用说明")
        win.configure(bg=C_PANEL)
        win.transient(self.root)
        win.resizable(False, False)

        body = tk.Frame(win, bg=C_PANEL)
        body.pack(fill="both", expand=True, padx=self.px(16), pady=self.px(14))
        text = tk.Text(
            body, width=58, height=21, bg=C_INPUT, fg="#c6d3e8", font=self.f_ui(10),
            relief="flat", bd=0, highlightthickness=1, highlightbackground=C_BORDER,
            padx=self.px(14), pady=self.px(12), wrap="char", cursor="arrow",
            spacing1=self.px(2), spacing3=self.px(2), insertwidth=0,
            selectbackground="#274a7a",
        )
        text.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(body, orient="vertical", command=text.yview,
                               style="Dark.Vertical.TScrollbar")
        scroll.place(relx=1.0, rely=0, relheight=1.0, x=-self.px(11))
        text.configure(yscrollcommand=scroll.set)

        text.tag_configure("h", font=self.f_ui(13, True), foreground="#e8eefb",
                           spacing1=self.px(8), spacing3=self.px(4))
        text.tag_configure("k", font=self.f_ui(10, True), foreground="#8ab4ff",
                           spacing1=self.px(8), spacing3=self.px(2))
        text.tag_configure("n", font=self.f_ui(10), foreground="#c6d3e8")
        text.tag_configure("m", font=self.f_mono(9), foreground="#7d93b8")

        lines = [
            ("h", "使用说明\n"),
            ("k", "一、快速上手（本机自环演示）\n"),
            ("n", "1. 打开两个客户端窗口：双击「启动-图形界面-主叫1000.bat」与"
                  "「启动-图形界面-被叫1001.bat」，它们会分别以 1000（端口 5060）和 "
                  "1001（端口 5062）自动启动客户端。\n"),
            ("n", "2. 主叫窗口点击「发起呼叫」，状态变为「呼叫中…」；被叫窗口变为"
                  "「来电响铃…」，点击「接听」。\n"),
            ("n", "3. 两端都显示「通话中」并开始计时，即呼叫成功（日志出现 "
                  "Call 0 state changed to CONFIRMED）。\n"),
            ("n", "4. 通话中可点击「保持 / 恢复」，或用拨号键盘发送 DTMF；点击「挂断」结束通话。\n"),
            ("k", "二、按钮对应关系\n"),
            ("n", "· 启动客户端：按左侧配置启动 bin/pjsua.exe（与批处理命令等价）\n"),
            ("m", "    pjsua --local-port=5060 --id=sip:1000@127.0.0.1\n"
                  "          --null-audio --no-tcp --max-calls=1\n"),
            ("n", "· 停止：向 pjsua 发送 q 命令，正常关闭协议栈\n"),
            ("n", "· 发起呼叫：INVITE 到 sip:被叫号码@地址:端口（控制台命令 m + URI）\n"),
            ("n", "· 接听 / 拒接：来电时分别回复 200 OK（a → 200）或 603 Decline（h）\n"),
            ("n", "· 挂断：结束当前通话（h）；保持：H；恢复：v（发送 re-INVITE）\n"),
            ("n", "· 拨号键盘：空闲时用于输入号码；通话中发送 RFC 2833 DTMF（# → 按键）\n"),
            ("k", "三、实时日志\n"),
            ("n", "「标准」隐藏逐条 SIP 报文，只看运行过程；「关键」只显示状态变化、来电、"
                  "挂断原因等关键事件；「全部」显示完整 SIP 报文（INVITE / 100 / 180 / 200 / "
                  "ACK / BYE …），便于对照协议分析。日志可「保存」为 .log 文件写入实验报告。\n"),
            ("k", "四、其他说明\n"),
            ("n", "· 「空音频设备」不占用声卡，适合信令测试；取消勾选则用系统默认"
                  "麦克风 / 扬声器进行真实语音通话。\n"),
            ("n", "· 填写「注册服务器」后，客户端启动时会自动向该服务器发起 REGISTER 注册"
                  "（可同时填写认证密码）。\n"),
            ("n", "· 快捷键：Esc = 来电拒接 / 通话挂断；在拨号输入框按 Enter = 发起呼叫。\n"),
            ("n", "· 命令行：python gui/sip_gui.py --preset caller|callee --autostart\n"),
            ("n", "· 技术实现：Python 3 标准库 Tkinter 图形界面；通过子进程管道驱动 PJSIP 的 "
                  "pjsua.exe，发送控制台命令并解析其日志，界面不依赖任何第三方库。\n"),
        ]
        for tag, content in lines:
            text.insert("end", content, (tag,))
        text.configure(state="disabled")

        foot = tk.Frame(win, bg=C_PANEL)
        foot.pack(fill="x", padx=self.px(16), pady=(0, self.px(14)))
        btn_close = self._button(foot, "关闭", win.destroy, "primary", 10, padx=26)
        btn_close.pack(side="right")
        win.bind("<Escape>", lambda _e: win.destroy())

        win.update_idletasks()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 2
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        win.focus_set()

    # ------------------------------------------------------------------ #
    # 关闭
    # ------------------------------------------------------------------ #
    def on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self.client.is_running:
            self.client.stop()
            # 兜底：1.6 秒内 pjsua 仍未退出则强制结束子进程并销毁窗口
            self.root.after(1600, self._force_close)
        else:
            self._destroy()

    def _force_close(self) -> None:
        try:
            self.client.kill()
        except Exception:       # noqa: BLE001
            pass
        self._destroy()

    def _destroy(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass


# --------------------------------------------------------------------------- #
# 命令行入口
# --------------------------------------------------------------------------- #
def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SIP 软电话图形客户端（基于 PJSIP / pjsua.exe）",
    )
    parser.add_argument("--preset", choices=["caller", "callee"], default=None,
                        help="一键预设：caller=1000/5060 呼叫 1001；callee=1001/5062 呼叫 1000")
    parser.add_argument("--account", help="本机账号（如 1000）")
    parser.add_argument("--domain", help="服务器 / 域名（如 127.0.0.1）")
    parser.add_argument("--port", type=int, help="本地 SIP 端口（如 5060）")
    parser.add_argument("--registrar", default=None, help="注册服务器（可选）")
    parser.add_argument("--password", default=None, help="认证密码（可选）")
    parser.add_argument("--dial-number", dest="dial_number", help="被叫号码")
    parser.add_argument("--dial-host", dest="dial_host", help="被叫地址 / 域名")
    parser.add_argument("--dial-port", dest="dial_port", type=int, help="被叫端口")
    parser.add_argument("--real-audio", action="store_true",
                        help="使用系统声卡（默认使用空音频设备）")
    parser.add_argument("--auto-answer", action="store_true", help="自动接听来电")
    parser.add_argument("--autostart", action="store_true", help="打开后自动启动客户端")
    parser.add_argument("--pjsua", default=None, help="pjsua.exe 路径（默认 bin/pjsua.exe）")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    opts = parse_args(argv)
    enable_dpi_awareness()
    root = tk.Tk()
    root.title(APP_TITLE)
    root.configure(bg=C_BG)
    icon = Path(__file__).resolve().parent / "icon.ico"
    if icon.exists():
        try:
            root.iconbitmap(default=str(icon))
        except tk.TclError:
            pass
    client = PjsuaClient(opts.pjsua)
    app = SipPhoneApp(root, client, opts)
    try:
        root.mainloop()
    finally:
        client.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
