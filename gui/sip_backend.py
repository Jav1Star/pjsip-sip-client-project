# -*- coding: utf-8 -*-
"""
sip_backend.py —— PJSUA 子进程后端封装
=======================================

本模块是图形界面（sip_gui.py）与 SIP 协议栈（bin/pjsua.exe）之间唯一的桥梁，
界面本身不直接接触任何 SIP 协议细节。主要职责：

1. 按界面配置拼装 ``pjsua`` 命令行参数并启动子进程（stdin / stdout 管道通信）；
2. 通过 stdin 向 pjsua 控制台发送命令：
       m  + URI   发起呼叫          a + 200   接听来电
       h          挂断 / 拒接       H / v     保持 / 恢复通话
       # + 数字   发送 DTMF         q         退出客户端
3. 后台线程逐行读取 pjsua 输出：清洗 ANSI 转义与提示符、识别 SIP 报文块、
   按关键字给日志着色分级，并驱动一个轻量的通话状态机；
4. 通过线程安全的事件队列把 ``("log", LogLine)``、``("state", Snapshot)``、
   ``("exit", code, intentional)`` 三类事件交给界面线程消费。

设计要点：pjsua 的控制台是「行缓冲 + 交互提示」模型，因此启动、呼叫、接听等
命令都按「命令 + 参数」两行一次写入（例如 ``m\\nsip:1001@127.0.0.1:5062\\n``），
与手工在终端里逐行输入完全等价。
"""

from __future__ import annotations

import atexit
import os
import queue
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

# --------------------------------------------------------------------------- #
# 路径常量
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PJSUA = PROJECT_ROOT / "bin" / "pjsua.exe"

# --------------------------------------------------------------------------- #
# 状态常量（客户端 / 通话状态机）
# --------------------------------------------------------------------------- #
ST_STOPPED = "stopped"        # 未启动
ST_STARTING = "starting"      # 正在启动 PJSUA
ST_IDLE = "idle"              # 就绪，无通话
ST_CALLING = "calling"        # 呼出中（已发 INVITE，等待应答）
ST_INCOMING = "incoming"      # 来电响铃中
ST_CONNECTING = "connecting"  # 接通中（200 OK / ACK 交互阶段）
ST_CONNECTED = "connected"    # 通话中（CONFIRMED）
ST_STOPPING = "stopping"      # 正在关闭

ACTIVE_STATES = (ST_CALLING, ST_CONNECTING, ST_CONNECTED)   # 可挂断的状态
RUNNING_STATES = (ST_STARTING, ST_IDLE, ST_CALLING, ST_INCOMING,
                  ST_CONNECTING, ST_CONNECTED)              # 进程存活的状态
CALL_STATES = (ST_CALLING, ST_INCOMING, ST_CONNECTING, ST_CONNECTED)

# --------------------------------------------------------------------------- #
# 日志分级常量
# --------------------------------------------------------------------------- #
K_INFO = "info"      # 普通运行日志
K_EVENT = "event"    # 通话流程关键事件（呼叫/来电/接通中…）
K_OK = "ok"          # 成功事件（CONFIRMED、注册成功）
K_WARN = "warn"      # 断开/警告
K_ERR = "err"        # 错误
K_SIP = "sip"        # SIP 原始报文（TX/RX 及报文正文）
K_LOCAL = "local"    # 界面本地提示（由 GUI 动作产生，如「发起呼叫 → …」）

SRC_GUI = "界面"

# 刷新心跳间隔（秒）：见 PjsuaClient._flush_ticker 的说明
_FLUSH_INTERVAL = 0.08

# --------------------------------------------------------------------------- #
# 正则：解析 pjsua 输出
# --------------------------------------------------------------------------- #
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
# 标准日志行：  21:39:06.088            pjsua_app.c  .....Call 0 state changed to CONFIRMED
# 前面可能粘着控制台提示符（如 "Make call: " / "Answer with code ...: " / ">>> "）
_TS_RE = re.compile(r"(\d{2}:\d{2}:\d{2})\.\d{3}\s+(\S+)\s+[.!]*(.*)$")

_SIP_START_RE = re.compile(r"^(TX|RX)\s+\d+\s+bytes\s+(?:Request|Response)\s+msg\b")
_CALL_CHANGE_RE = re.compile(r"Call\s+(\d+)\s+state changed to\s+(\w+)")
_CALL_DISC_RE = re.compile(r"Call\s+(\d+)\s+is\s+DISCONNECTED\s+\[reason=(\d+)\s+\(([^)]*)\)\]")
_SOCKET_RE = re.compile(r"SIP\s+(UDP|TCP)\s+socket reachable at\s+(\S+)")
_READY_RE = re.compile(r"PJSUA state changed:\s*STARTING\s*-->\s*RUNNING")
_FROM_RE = re.compile(r"^From:\s*<([^>]+)>")
_INCOMING_RE = re.compile(r"Incoming call for account\s+\d+")
_ERR_WORD_RE = re.compile(r"(?i)\b(error|invalid|failed|cannot|unable|unknown option|no such)\b")
_REPORT_RE = re.compile(r"(?i)registration (success|failed)")


# --------------------------------------------------------------------------- #
# 数据结构
# --------------------------------------------------------------------------- #
@dataclass
class ClientConfig:
    """界面上的「账号与客户端」配置，用于拼装 pjsua 启动参数。"""
    account: str = "1000"
    domain: str = "127.0.0.1"
    port: int = 5060
    registrar: str = ""
    password: str = ""
    null_audio: bool = True
    no_tcp: bool = True
    auto_answer: bool = False


@dataclass
class LogLine:
    """一条清洗后的日志，供界面按级别过滤与着色。"""
    clock: str      # HH:MM:SS（无则空串）
    source: str     # 来源：pjsua 模块名 / "console" / "界面"
    text: str       # 用于显示的正文（已去掉时间戳、模块名和缩进点）
    kind: str       # K_INFO / K_EVENT / K_OK / K_WARN / K_ERR / K_SIP / K_LOCAL
    key: bool       # 是否属于「关键事件」（供日志过滤：关键事件 / 标准 / 全部）
    is_sip: bool    # 是否为 SIP 报文块中的行
    raw: str        # 原始行（保存日志时使用）


@dataclass
class Snapshot:
    """某一时刻客户端与通话状态的只读快照，界面据此刷新控件。"""
    state: str = ST_STOPPED
    peer: str = ""                    # 对端 SIP URI
    call_id: Optional[int] = None     # pjsua 中的通话序号
    held: bool = False                # 是否处于保持状态
    connected_at: Optional[float] = None   # 进入 CONFIRMED 的时刻（用于计时）
    local_addr: str = ""              # 本地实际绑定的地址，如 10.29.3.32:5060
    account: str = ""                 # 当前账号（本机号码）
    port: int = 0                     # 当前本地端口
    last_reason: str = ""             # 上一通电话的挂断原因，如 "200 OK"


# --------------------------------------------------------------------------- #
# 参数拼装
# --------------------------------------------------------------------------- #
def normalize_registrar(value: str) -> str:
    """把用户填写的注册服务器规范化为 sip:host[:port] 形式。"""
    v = (value or "").strip()
    if v and not re.match(r"^sips?:", v, re.I):
        v = "sip:" + v
    return v


def build_args(exe_path: Path, cfg: ClientConfig) -> list:
    """根据界面配置生成 pjsua 命令行参数列表（不含日志级别以外的调试选项）。"""
    args = [
        str(exe_path),
        "--no-color",                       # 关闭 ANSI 颜色，方便按行解析
        "--log-level=4",                    # 4 级：包含呼叫流程与 SIP 报文收发
        f"--local-port={int(cfg.port)}",    # 本地 SIP 端口（UDP/TCP 共用，可用 --no-tcp 关闭 TCP）
        f"--id=sip:{cfg.account}@{cfg.domain}",
        "--max-calls=1",                    # 单路通话：占线时自动回 486 Busy
    ]
    registrar = normalize_registrar(cfg.registrar)
    if registrar:
        args.append(f"--registrar={registrar}")
        if cfg.password:
            args += [f"--username={cfg.account}", f"--password={cfg.password}"]
    if cfg.null_audio:
        args.append("--null-audio")         # 空音频设备：不占用声卡，适合信令测试
    if cfg.no_tcp:
        args.append("--no-tcp")
    if cfg.auto_answer:
        args.append("--auto-answer=200")
    return args


def describe_command(args: list) -> str:
    """把参数列表美化成一行便于在日志里展示的启动命令（省略 exe 路径）。"""
    return "pjsua " + " ".join(args[1:])


# --------------------------------------------------------------------------- #
# 客户端主体
# --------------------------------------------------------------------------- #
class PjsuaClient:
    """
    pjsua.exe 子进程的控制器。

    事件队列 ``self.events`` 中可能出现：
      * ``("state", Snapshot)``              —— 状态变化（含启动/停止）
      * ``("log",   LogLine)``               —— 新增一行日志
      * ``("exit",  code, intentional)``     —— 子进程退出（intentional=是否由 stop() 触发）
    """

    def __init__(self, exe_path: Optional[str] = None):
        self.exe_path = Path(exe_path) if exe_path else DEFAULT_PJSUA
        self.events: "queue.Queue" = queue.Queue()

        self._lock = threading.RLock()      # 保护进程句柄、管道写入与状态字段
        self._proc: Optional[subprocess.Popen] = None
        self._gen = 0                       # 会话代号：避免旧进程的收尾事件污染新会话

        # ---- 状态机字段（均在 _lock 保护下读写）----
        self._state = ST_STOPPED
        self._peer = ""
        self._call_id: Optional[int] = None
        self._held = False
        self._connected_at: Optional[float] = None
        self._local_addr = ""
        self._account = ""
        self._port = 0
        self._last_reason = ""
        self._pending_peer = ""             # 呼出时先记下目标 URI，等 CALLING 日志出现再确认
        self._in_msg = False                # 是否正处于 SIP 报文块（TX/RX … --end msg--）中
        self._sent_key: Optional[tuple] = None

        atexit.register(self.kill)

    # ------------------------------------------------------------------ #
    # 对外只读属性
    # ------------------------------------------------------------------ #
    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._state in RUNNING_STATES

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(
                state=self._state, peer=self._peer, call_id=self._call_id,
                held=self._held, connected_at=self._connected_at,
                local_addr=self._local_addr, account=self._account,
                port=self._port, last_reason=self._last_reason,
            )

    # ------------------------------------------------------------------ #
    # 生命周期：启动 / 停止 / 强杀
    # ------------------------------------------------------------------ #
    def start(self, cfg: ClientConfig) -> bool:
        """按配置启动 pjsua 子进程。成功返回 True。"""
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return False                    # 已有存活进程
            if not self.exe_path.exists():
                self.events.put(("log", self._local_line(
                    f"找不到 pjsua 可执行文件：{self.exe_path}", K_ERR)))
                return False

            args = build_args(self.exe_path, cfg)
            self._gen += 1
            gen = self._gen
            self._reset_locked(account=str(cfg.account), port=int(cfg.port))
            self._state = ST_STARTING
            self._emit_state_locked()
            self.events.put(("log", self._local_line("启动命令: " + describe_command(args))))

            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            try:
                proc = subprocess.Popen(
                    args,
                    cwd=str(self.exe_path.parent),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    bufsize=0,                       # 二进制无缓冲：日志逐行即时到达
                    creationflags=creationflags,
                )
            except OSError as exc:
                self._state = ST_STOPPED
                self._emit_state_locked()
                self.events.put(("log", self._local_line(f"启动 pjsua 失败：{exc}", K_ERR)))
                return False

            self._proc = proc
            threading.Thread(target=self._read_loop, args=(proc, gen),
                             name="pjsua-reader", daemon=True).start()
            threading.Thread(target=self._flush_ticker, args=(proc, gen),
                             name="pjsua-flush", daemon=True).start()
            return True

    def _flush_ticker(self, proc: subprocess.Popen, gen: int) -> None:
        """
        刷新心跳。

        pjsua 的日志/控制台输出在重定向到管道时采用全缓冲（约 4KB 才刷出），
        这会导致「来电响铃」等日志要等缓冲区满才被读到，界面反应迟钝甚至卡住。
        而 pjsua 每处理完一条控制台命令都会把 stdout 刷出，因此这里每隔
        _FLUSH_INTERVAL 秒发送一条无副作用的 ``sleep 5`` 命令（控制台自带的
        休眠命令，休眠 5ms、无任何输出），把挂起的输出及时推出来。
        """
        while True:
            with self._lock:
                if gen != self._gen or self._proc is not proc or proc.poll() is not None:
                    return
                try:
                    proc.stdin.write(b"sleep 5\n")
                    proc.stdin.flush()
                except (OSError, ValueError):
                    return
            time.sleep(_FLUSH_INTERVAL)

    def stop(self) -> None:
        """请求 pjsua 正常退出（发送控制台命令 q）；超时则强制结束。"""
        with self._lock:
            proc = self._proc
            if proc is None or proc.poll() is not None:
                return
            if self._state != ST_STOPPING:
                self._state = ST_STOPPING
                self._held = False
                self._emit_state_locked()
            try:
                proc.stdin.write(b"q\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                pass
        threading.Thread(target=self._reap, args=(proc,), daemon=True).start()

    def kill(self) -> None:
        """立即强制结束子进程（窗口被直接关闭时的兜底，atexit 也会调用）。"""
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass

    @staticmethod
    def _reap(proc: subprocess.Popen) -> None:
        """等待进程退出；若卡在交互提示未消费 q，则补发 q 并最终强杀。"""
        try:
            proc.wait(timeout=2.0)
            return
        except subprocess.TimeoutExpired:
            pass
        try:
            proc.stdin.write(b"q\n")
            proc.stdin.flush()
            proc.wait(timeout=1.0)
            return
        except Exception:       # noqa: BLE001 —— 兜底：任何异常都落到强杀
            pass
        try:
            proc.kill()
        except OSError:
            pass

    # ------------------------------------------------------------------ #
    # 控制命令（均由界面线程调用；内部先做状态校验，再写管道）
    # ------------------------------------------------------------------ #
    def call(self, uri: str) -> bool:
        """发起呼叫：等价于控制台依次输入 m 与目标 URI。"""
        uri = uri.strip()
        with self._lock:
            if self._state != ST_IDLE or not uri:
                return False
            self._state = ST_CALLING
            self._peer = uri
            self._pending_peer = uri
            self._last_reason = ""
            self._emit_state_locked()
            ok = self._write_locked("m\n" + uri)
            self._put_local_locked(f"发起呼叫 → {uri}")
            return ok

    def answer(self) -> bool:
        """接听来电：输入 a，再输入应答码 200。"""
        with self._lock:
            if self._state != ST_INCOMING:
                return False
            self._state = ST_CONNECTING
            self._emit_state_locked()
            ok = self._write_locked("a\n200")
            self._put_local_locked("接听来电（200 OK）")
            return ok

    def reject(self) -> bool:
        """拒接来电：对响铃中的通话按 h（pjsua 回 603 Decline）。"""
        with self._lock:
            if self._state != ST_INCOMING:
                return False
            ok = self._write_locked("h")
            self._put_local_locked("拒接来电")
            return ok

    def hangup(self) -> bool:
        """挂断当前通话。"""
        with self._lock:
            if self._state not in ACTIVE_STATES:
                return False
            ok = self._write_locked("h")
            self._put_local_locked("挂断通话")
            return ok

    def toggle_hold(self) -> bool:
        """保持 / 恢复通话：H 保持，v 发送 re-INVITE 释放保持。"""
        with self._lock:
            if self._state != ST_CONNECTED:
                return False
            self._held = not self._held
            held = self._held
            self._emit_state_locked()
            ok = self._write_locked("H" if held else "v")
            self._put_local_locked("保持通话（Hold）" if held else "恢复通话（re-INVITE）")
            return ok

    def send_dtmf(self, digits: str) -> bool:
        """通话中发送 DTMF：输入 # 后再输入按键串（RFC 2833）。"""
        digits = (digits or "").strip()
        with self._lock:
            if self._state != ST_CONNECTED or not digits:
                return False
            ok = self._write_locked("#\n" + digits)
            self._put_local_locked(f"发送 DTMF：{digits}")
            return ok

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    def _reset_locked(self, account: str = "", port: int = 0) -> None:
        self._peer = ""
        self._call_id = None
        self._held = False
        self._connected_at = None
        self._local_addr = ""
        self._last_reason = ""
        self._pending_peer = ""
        self._in_msg = False
        self._account = account
        self._port = port
        self._sent_key = None

    def _write_locked(self, text: str) -> bool:
        proc = self._proc
        if proc is None or proc.poll() is not None or proc.stdin is None:
            return False
        try:
            proc.stdin.write((text + "\n").encode("utf-8"))
            proc.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def _local_line(self, text: str, kind: str = K_LOCAL, key: bool = True) -> LogLine:
        return LogLine(time.strftime("%H:%M:%S"), SRC_GUI, text, kind, key, False, text)

    def _put_local_locked(self, text: str, kind: str = K_LOCAL) -> None:
        self.events.put(("log", self._local_line(text, kind)))

    def _emit_state_locked(self) -> None:
        """状态字段有变化时才投递快照，避免刷屏。"""
        snap = Snapshot(
            state=self._state, peer=self._peer, call_id=self._call_id,
            held=self._held, connected_at=self._connected_at,
            local_addr=self._local_addr, account=self._account,
            port=self._port, last_reason=self._last_reason,
        )
        key = (snap.state, snap.peer, snap.call_id, snap.held,
               snap.local_addr, snap.account, snap.port, snap.last_reason,
               snap.connected_at is not None)
        if key != self._sent_key:
            self._sent_key = key
            self.events.put(("state", snap))

    # ------------------------------------------------------------------ #
    # 子进程输出读取线程
    # ------------------------------------------------------------------ #
    def _read_loop(self, proc: subprocess.Popen, gen: int) -> None:
        buf = b""
        try:
            fd = proc.stdout.fileno()
            while True:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    self._handle_raw(raw, gen)
            if buf.strip():
                self._handle_raw(buf, gen)
        except (OSError, ValueError):
            pass
        finally:
            try:
                proc.stdout.close()
            except (OSError, ValueError):
                pass
            code = proc.wait()
            with self._lock:
                if gen != self._gen:
                    return                      # 过期会话，忽略
                intentional = self._state == ST_STOPPING
                self._proc = None
                self._state = ST_STOPPED
                self._peer = ""
                self._call_id = None
                self._held = False
                self._connected_at = None
                self._pending_peer = ""
                self._in_msg = False
                self._emit_state_locked()
                self.events.put(("exit", code, intentional))

    def _handle_raw(self, raw: bytes, gen: int) -> None:
        """把一行原始字节清洗、分类、送入状态机，并投递界面事件。"""
        if gen != self._gen:
            return
        line = _ANSI_RE.sub("", raw.decode("gbk", "replace")).strip("\r\n")
        if not line.strip():
            return

        m = _TS_RE.search(line)
        if m:
            clock, source, text = m.group(1), m.group(2), m.group(3).strip()
            timestamped = True
        else:
            clock, source, text = "", "", line.strip()
            timestamped = False

        with self._lock:
            if gen != self._gen:
                return

            # ---- 1. SIP 原始报文块（TX/RX … --end msg--）----
            if not self._in_msg and timestamped and _SIP_START_RE.match(text):
                self._in_msg = True
                self.events.put(("log", LogLine(clock, source, text, K_SIP, False, True, line)))
                return
            if self._in_msg:
                self.events.put(("log", LogLine(clock, source, text, K_SIP, False, True, line)))
                if text.strip() == "--end msg--":
                    self._in_msg = False
                return

            # ---- 2. 非时间戳行：控制台提示符、启动横幅、呼叫提示等 ----
            if not timestamped:
                self._parse_context_locked(text)
                return

            # ---- 3. 带时间戳的日志行：先过状态机，再分类显示 ----
            self._parse_state_locked(text)
            kind, key = self._classify(text)
            self.events.put(("log", LogLine(clock, source, text, kind, key, False, line)))

    # ------------------------------------------------------------------ #
    # 日志分类与上下文解析
    # ------------------------------------------------------------------ #
    @staticmethod
    def _classify(text: str) -> tuple:
        """返回 (kind, key)：kind 决定颜色，key 决定「关键事件」过滤时是否保留。"""
        low = text.lower()
        if "state changed to confirmed" in low:
            return K_OK, True
        if "is disconnected" in low:
            return K_WARN, True
        if "state changed to" in low or _INCOMING_RE.search(text):
            return K_EVENT, True
        if "pjsua state changed: starting --> running" in low or "ready: success" in low:
            return K_OK, True
        if _REPORT_RE.search(text):
            return (K_OK if "success" in low else K_ERR), True
        if "incoming dtmf" in low:
            return K_EVENT, True
        if "dtmf" in low:
            return K_EVENT, False
        if _ERR_WORD_RE.search(text):
            return K_ERR, False
        return K_INFO, False

    def _parse_context_locked(self, text: str) -> None:
        """
        处理非时间戳行（pjsua 控制台的原生 stdout 文本）：
        这些行大多是启动横幅 / 交互提示，不直接展示；但其中带有意义的内容要提取：
          * 来电信息块中的 ``From: <sip:...>`` —— 用来显示主叫号码；
          * 包含 error / failed 等字样的行 —— 失败原因（如端口被占用）需要展示。
        """
        if self._state == ST_INCOMING and not self._peer:
            m = _FROM_RE.match(text)
            if m:
                self._peer = m.group(1)
                self._emit_state_locked()
                return
        if _ERR_WORD_RE.search(text) and len(text) < 240:
            clock = time.strftime("%H:%M:%S")
            self.events.put(("log", LogLine(clock, "console", text, K_ERR, True, False, text)))

    def _parse_state_locked(self, text: str) -> None:
        """从带时间戳的日志行中识别状态迁移，更新状态机字段。"""
        if self._state == ST_STOPPING:
            return  # 正在关闭：pjsua 收尾时会挂断通话并打印 DISCONNECTED，不再改变界面状态

        # 本地地址（SIP UDP socket reachable at 10.29.3.32:5060）
        m = _SOCKET_RE.search(text)
        if m:
            self._local_addr = m.group(2)
            self._emit_state_locked()

        # PJSUA 启动完成：STARTING --> RUNNING
        if _READY_RE.search(text) and self._state == ST_STARTING:
            self._state = ST_IDLE
            self._emit_state_locked()

        # 来电通知
        if _INCOMING_RE.search(text):
            self._state = ST_INCOMING
            self._peer = ""
            self._pending_peer = ""
            self._emit_state_locked()
            return

        # 通话状态变化：Call N state changed to XXX
        m = _CALL_CHANGE_RE.search(text)
        if m:
            cid, st = int(m.group(1)), m.group(2).upper()
            self._call_id = cid
            if st == "CALLING":
                # 呼出：pjsua 确认进入呼叫流程
                if self._state in (ST_IDLE, ST_CALLING, ST_STARTING):
                    self._state = ST_CALLING
                    if self._pending_peer:
                        self._peer = self._pending_peer
            elif st in ("EARLY", "CONNECTING"):
                # 被叫应答 / 主叫侧收到 18x、200，进入接通阶段
                if self._state in (ST_CALLING, ST_INCOMING, ST_CONNECTING):
                    self._state = ST_CONNECTING
            elif st == "CONFIRMED":
                self._state = ST_CONNECTED
                self._held = False
                if self._connected_at is None:
                    self._connected_at = time.time()
            self._emit_state_locked()
            return

        # 通话结束：Call N is DISCONNECTED [reason=200 (OK)]
        m = _CALL_DISC_RE.search(text)
        if m:
            code, reason = m.group(2), m.group(3)
            self._last_reason = f"{code} {reason}"
            self._state = ST_IDLE if self._proc is not None and self._proc.poll() is None else ST_STOPPED
            self._peer = ""
            self._call_id = None
            self._held = False
            self._connected_at = None
            self._pending_peer = ""
            self._emit_state_locked()
