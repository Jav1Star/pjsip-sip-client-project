# SIP 客户端项目（基于 PJSIP + Tkinter 图形界面）

本项目是《计算机网络实践》课程设计的 SIP 客户端部分。以开源 **PJSIP** 协议栈编译生成的 Windows SIP 软电话 `pjsua.exe` 为内核，在其上二次开发了一套 **图形化交互界面（GUI）**：账号配置、启动/停止客户端、拨号、来电接听/拒接、通话挂断、保持/恢复、DTMF 拨号键盘、实时通话状态与可过滤的协议日志，全部通过鼠标点击完成，无需记忆命令行按键。

> 定位：在官方 `pjsua` 可执行程序基础上自行实现图形化交互界面（对应评分标准 **B 档**：修改或自己实现图形化交互界面），同时保留原有命令行批处理脚本，便于对照与复现。

---

## 一、界面预览

| 空闲（已启动） | 来电响铃（被叫方） |
|---|---|
| ![空闲](docs/screenshots/gui-idle.png) | ![来电响铃](docs/screenshots/gui-incoming.png) |

| 通话中 | 日志「关键事件」视图 |
|---|---|
| ![通话中](docs/screenshots/gui-connected.png) | ![关键事件](docs/screenshots/gui-key-events.png) |

界面分为四个区域：

- **账号与客户端**（左上）：账号、端口、服务器/域名、注册服务器、认证密码、音频/传输/自动接听选项，以及「启动客户端 / 停止」；右上角两个小按钮可一键填入 **呼叫方 1000** / **被叫方 1001** 预设。
- **拨号**（左下）：被叫号码 / 地址 / 端口 + 「发起呼叫」+ 12 键拨号键盘（空闲时输入号码，通话中发送 DTMF）。
- **通话状态**（右上）：状态灯 + 大号状态文字 + 通话计时 + 状态说明，以及「接听 / 拒接 / 挂断 / 保持（恢复）」按钮；按钮随状态自动启用或置灰。
- **实时日志**（右下）：pjsua 实时输出，按类型着色；支持「标准 / 关键 / 全部」三级过滤（「全部」显示完整 SIP 报文）、清空、保存为 `.log`。

---

## 二、项目结构

```
pjsip-sip-client-project/
├── README.md                      # 本说明文档
├── bin/
│   └── pjsua.exe                  # 已编译好的 SIP 客户端内核（clone 即用，无需重新编译）
├── gui/
│   ├── sip_gui.py                 # 图形界面（Tkinter，主程序）
│   ├── sip_backend.py             # pjsua 子进程封装：命令发送、日志解析、通话状态机
│   └── icon.ico                   # 应用图标
├── docs/screenshots/              # 界面截图
├── pjlib/include/pj/
│   └── config_site.h              # 站点自定义配置（复现编译时使用）
├── sip-gui.bat                    # ★ 图形界面通用启动器（自动寻找带 tkinter 的 Python）
├── 启动-图形界面-主叫1000.bat      # ★ 主叫方：打开界面并自动启动 1000/5060
├── 启动-图形界面-被叫1001.bat      # ★ 被叫方：打开界面并自动启动 1001/5062
├── 启动-呼叫方1000.bat             # 原命令行版（保留，便于对照）
└── 启动-被叫方1001.bat             # 原命令行版（保留，便于对照）
```

> 本仓库已内置编译好的 `bin/pjsua.exe`，协作者 clone 后**无需重新编译**即可直接运行。
> 若需要**复现源码编译**（交付"源代码"要求），本仓库**不包含** PJSIP 完整源码（约 142MB），请按第八节步骤自行获取并用本仓库的 `config_site.h` 编译。

---

## 三、环境要求

| 依赖 | 要求 | 说明 |
|---|---|---|
| Windows | 10 / 11（x64） | — |
| Python | 3.8+，**需带 tkinter** | 图形界面只使用 Python 标准库；官方安装包默认勾选 "tcl/tk and IDLE" |
| PJSIP | 2.18-dev（已内置 `bin/pjsua.exe`） | 运行阶段无需安装/编译 PJSIP |

图形界面**不依赖任何第三方库**（无需 PyQt / pip 安装）。`sip-gui.bat` 会按以下顺序自动寻找可用的 Python：`py -3` → `python` → `%LOCALAPPDATA%\Programs\Python\Python3xx\python.exe`，并优先用 `pythonw.exe` 启动，不残留控制台窗口。

> 复现 PJSIP 源码编译时另需 MinGW-w64（GCC 8.1.0，位于 `D:\mingw64\bin`）与 Git，见第八节。

---

## 四、快速开始（图形界面版）

### 方式 A：两个批处理，一键演示（推荐）

1. 先双击 **`启动-图形界面-被叫1001.bat`**：打开被叫方窗口（账号 1001，端口 5062），并已自动启动客户端；
2. 再双击 **`启动-图形界面-主叫1000.bat`**：打开主叫方窗口（账号 1000，端口 5060），同样自动启动；
3. 在主叫方窗口点击 **「发起呼叫」**，窗口状态变为 `呼叫中…`；此时被叫方窗口状态变为 `来电响铃…`，说明 INVITE 已送达；
4. 在被叫方窗口点击 **「接听」**：两端状态变为 `通话中` 并开始计时（日志出现 `Call 0 state changed to CONFIRMED`），即呼叫成功；
5. 通话中可点击 **「保持」/「恢复」**，或点击拨号键盘发送 DTMF；点击 **「挂断」** 结束通话（日志出现 `Call 0 is DISCONNECTED [reason=200 (...)]`）。

### 方式 B：手动配置（通用入口）

双击 **`sip-gui.bat`** 打开空白界面，默认已填好主叫预设（1000 / 5060，拨号 1001@127.0.0.1:5062）。也可在「账号与客户端」标题右侧点击 **「被叫方 1001」** 切换预设，再点击 **「启动客户端」**。

### 方式 C：命令行启动

```bash
python gui\sip_gui.py                                  # 打开界面（主叫预设，不自动启动）
python gui\sip_gui.py --preset callee --autostart      # 被叫方并自动启动
python gui\sip_gui.py --preset caller --autostart --real-audio
python gui\sip_gui.py --help                           # 查看全部参数
```

| 参数 | 说明 |
|---|---|
| `--preset caller` / `--preset callee` | 一键预设：呼叫方 1000/5060 或 被叫方 1001/5062 |
| `--account` `--domain` `--port` | 指定本机账号、服务器/域名、本地 SIP 端口 |
| `--registrar` `--password` | 指定注册服务器与认证密码（启动时自动 REGISTER） |
| `--dial-number` `--dial-host` `--dial-port` | 指定拨号目标 |
| `--real-audio` | 使用系统声卡（默认空音频设备 `--null-audio`） |
| `--auto-answer` | 自动接听来电（`--auto-answer=200`） |
| `--autostart` | 打开界面后自动启动客户端 |
| `--pjsua PATH` | 指定 `pjsua.exe` 路径（默认 `bin/pjsua.exe`） |

### 界面按钮 ↔ pjsua 对照

| 界面操作 | 界面文本 | 等价的 pjsua 控制台操作 | 对应 SIP 行为 |
|---|---|---|---|
| 启动客户端 | `▶ 启动客户端` | `pjsua --local-port=5060 --id=sip:1000@127.0.0.1 --null-audio --no-tcp --max-calls=1` | 启动协议栈、绑定端口、创建账号 |
| 停止 | `■ 停止` | 输入 `q` | 正常关闭协议栈（挂断通话、注销） |
| 发起呼叫 | `发起呼叫` | `m` 回车，再输入 `sip:1001@127.0.0.1:5062` | 发送 **INVITE** |
| 接听 | `接听` | `a` 回车，再输入应答码 `200` | 回复 **200 OK** |
| 拒接 | `拒接` | 来电时按 `h` | 回复 **603 Decline** |
| 挂断 | `挂断` | `h` | 发送 **CANCEL / BYE** |
| 保持 / 恢复 | `保持` / `恢复` | `H` / `v` | re-INVITE（`a=sendonly` / `a=sendrecv`） |
| 拨号键盘 | `1`…`#` | 通话中输入 `#`，再输入按键串 | RFC 2833 DTMF（RTP telephone-event） |

---

## 五、界面功能说明

### 1. 账号与客户端

| 控件 | 默认值 | 作用（对应 pjsua 参数） |
|---|---|---|
| 账号（本机号码） | `1000` | 本机 SIP 身份，`--id=sip:账号@服务器` |
| 本地 SIP 端口 | `5060` | `--local-port`，同一台机器上两个客户端必须不同（如 5060 / 5062） |
| 服务器 / 域名 | `127.0.0.1` | 本机测试填 `127.0.0.1` 即可 |
| 注册服务器（可选） | 空 | 填写后追加 `--registrar=sip:...`，启动即发起 REGISTER |
| 认证密码（可选） | 空 | 与注册服务器配合，追加 `--username=<账号> --password=<密码>` |
| 空音频设备 | 勾选 | `--null-audio`：不占用声卡，适合信令测试；取消勾选则使用系统默认声卡/麦克风做真实语音通话 |
| 仅 UDP | 勾选 | `--no-tcp`，与原批处理脚本一致 |
| 自动接听 | 不勾选 | `--auto-answer=200`，来电自动接通（可用来做无人值守测试） |
| 启动客户端 / 停止 | — | 启动或正常关闭 `pjsua.exe`；客户端运行期间配置项自动锁定，避免误改 |

启动成功后卡片底部会显示 `运行中 · 本地 <实际 IP>:<端口> · 账号 <号码>`。

### 2. 拨号

- 目标 URI 由三个输入框拼成：`sip:<被叫号码>@<地址>:<端口>`；若在「被叫号码」中直接输入以 `sip:` 开头的完整 URI，则按完整 URI 呼叫。
- 拨号键盘：**空闲（或未启动）** 时点击按键会把字符追加到「被叫号码」；**通话中** 点击按键则向对端发送 RFC 2833 DTMF；其他状态下按键自动置灰。
- 在拨号输入框中按 `Enter` 可直接发起呼叫。

### 3. 通话状态

状态机共 8 个状态，界面状态灯、文字颜色与可用按钮随状态自动切换：

| 状态 | 界面显示 | 可用操作 | 触发条件（日志依据） |
|---|---|---|---|
| 未启动 | 灰 · 未启动 | 启动客户端、编辑配置 | 初始 / 客户端已停止 |
| 启动中 | 黄 · 启动中… | 停止 | 已启动子进程，等待 `PJSUA state changed: STARTING --> RUNNING` |
| 空闲 | 白 · 空闲 | 停止、发起呼叫、拨号键盘 | 启动完成或通话结束 |
| 呼叫中 | 蓝 · 呼叫中… | 停止、挂断 | `Call N state changed to CALLING` |
| 来电响铃 | 橙 · 来电响铃… | 停止、接听、拒接 | `Incoming call for account 1!`（对端取自 `From: <sip:...>`） |
| 接通中 | 青 · 接通中… | 停止、挂断 | `Call N state changed to CONNECTING` |
| 通话中 | 绿 · 通话中（开始计时） | 停止、挂断、保持/恢复、DTMF | `Call N state changed to CONFIRMED` |
| 正在关闭 | 灰 · 正在关闭… | — | `Call N is DISCONNECTED [reason=...]` 或发送 `q` 之后 |

- 退出码 200（主叫挂断）、603（被叫拒接）、487（主叫在振铃阶段取消）等挂断原因都会原样显示在日志中。

### 4. 实时日志

- **标准**：显示运行过程日志，隐藏逐条 SIP 报文；**关键**：只显示启动命令、状态变化、来电、DTMF、挂断原因等关键事件，最适合放进实验报告；**全部**：连同 `TX/RX … --end msg--` 的完整 SIP 报文一并显示（可对照 INVITE / 100 Trying / 180 Ringing / 200 OK / ACK / BYE 等报文）。
- 着色：状态变化（蓝）、成功事件（绿）、断开/警告（黄）、错误（红）、界面本地提示如「发起呼叫 → …」（紫）、SIP 报文（暗灰蓝）。
- 「清空」清空窗口；「保存」把**完整日志**（不受当前过滤级别影响）存为 `.log` 文本（UTF-8 带 BOM，记事本可直接打开）。

### 5. 使用说明与快捷键

- 点击右上角 **「使用说明」** 打开图文帮助窗口（含本节的快速上手、按钮对照与实现说明）。
- `Esc`：来电时拒接，通话中挂断；拨号框内 `Enter`：发起呼叫。
- 鼠标悬停在按钮/复选框/拨号键上会显示一行提示，说明其作用与对应 pjsua 命令。

---

## 六、测试与验证

### 1. 图形界面全流程（本机自环）

按第四节「方式 A」启动两个窗口后，完整可验证的场景如下（均已在开发环境实测通过）：

| # | 操作 | 预期界面 | 关键日志 |
|---|---|---|---|
| 1 | 两个窗口各自启动客户端 | 状态变为「空闲」，底部显示本地地址，顶部胶囊「运行中」 | `PJSUA state changed: STARTING --> RUNNING` |
| 2 | 主叫点击「发起呼叫」 | 主叫「呼叫中…」；被叫「来电响铃…」且「接听/拒接」亮起 | `Call 0 state changed to CALLING`、`Incoming call for account 1!` |
| 3 | 被叫点击「接听」 | 两端变为「通话中」并开始计时 | `Call 0 state changed to CONNECTING` → `CONFIRMED` |
| 4 | 主叫点击「保持」再点击「恢复」 | 按钮变为「恢复」（琥珀色），计时器变黄；再点恢复原状 | `Putting call 0 on hold` / `audio updated … (sendonly)` |
| 5 | 通话中点击拨号键盘 `1`、`2`、`#` | 日志出现「发送 DTMF：…」 | 主叫 `Call 0 dialing DTMF …`；被叫 `Incoming DTMF on call 0: …, using RFC2833 method` |
| 6 | 被叫「拒接」（重新呼叫一次） | 被叫回到「空闲」，主叫回到「空闲」 | `Call 0 is DISCONNECTED [reason=603 (Decline)]` |
| 7 | 振铃时主叫点击「挂断」 | 两端回到「空闲」 | `reason=487 (Request Terminated)` |
| 8 | 通话中任意一端「挂断」 | 两端回到「空闲」 | `reason=200 (OK)` / `reason=200 (Normal call clearing)` |
| 9 | 点击「停止」或关闭窗口 | 状态回到「未启动」，`bin/pjsua.exe` 子进程随之退出 | 窗口关闭时会先发 `q` 正常退出，超时才强制结束子进程 |

### 2. 原命令行流程（保留的批处理）

仍可双击 `启动-呼叫方1000.bat` / `启动-被叫方1001.bat`，在控制台输入 `m` → `sip:1001@127.0.0.1:5062`、被叫 `a` → `200`，与图形界面行为完全一致（图形界面底层驱动的就是同一条命令）。

### 3. 排错提示

- 启动后日志出现 `error: Address already in use`：端口被占用（上一个客户端未退出，或开了两个同端口实例）。先「停止」或换端口（主叫 5060 / 被叫 5062）。
- 两端都显示「空闲」但日志无 `RX/TX` 报文：检查主叫拨号目标的 IP、端口是否与被叫窗口底部显示的本地端口一致。
- 同一台机器上两个窗口都用空音频设备时，被叫的 RTP 端口（默认从 4000 起）可能与主叫冲突，pjsua 会在日志里提示并自动改用 4002 等备用端口，不影响信令流程与演示。

---

## 七、实现说明

### 1. 技术路线

课程要求未限定界面技术。本实现选择 **「Python 标准库 Tkinter 界面 + 子进程管道驱动 pjsua.exe」**：

- 不修改 PJSIP 源码、不引入 Qt/MFC 编译依赖，`bin/pjsua.exe` 即官方编译产物（对应 C 档基础）；
- 图形界面完全自研（对应 B 档「修改或自己实现图形化交互界面」）；
- 跨机器复现只需「Windows + Python 3（含 tkinter）」，双击批处理即可演示。

### 2. 模块划分

```
gui/sip_gui.py       界面层：布局、配色、控件状态、日志渲染、帮助窗口、命令行参数
        │ 只消费事件队列，不直接接触 pjsua
gui/sip_backend.py   后端层：PjsuaClient
        ├─ 参数拼装 build_args(ClientConfig)            → 启动 bin/pjsua.exe
        ├─ 命令发送 call / answer / reject / hangup / toggle_hold / send_dtmf / stop
        ├─ 读取线程 _read_loop：按 GBK 解码、按行切分、清洗时间戳与提示符
        ├─ 状态机 _parse_state_locked：解析日志 → 更新状态 → 投递 Snapshot
        └─ 事件队列：("log", LogLine) / ("state", Snapshot) / ("exit", code, intentional)
```

界面线程只做两件事：每 40ms 从队列取事件刷新界面（`after` 轮询，避免跨线程操作 Tk 控件）；每 250ms 刷新通话计时。

### 3. 关键实现细节

1. **控制台命令驱动**：pjsua 的控制台是「行缓冲 + 交互提示」模型。呼叫、接听、DTMF 均为「命令 + 参数」两行（如 `m\nsip:1001@127.0.0.1:5062\n`、`a\n200\n`、`#\n5\n`），一次写入管道，与手工逐行输入完全等价；后端在执行前先做状态校验（例如只有「来电响铃」时才允许接听），避免误操作。
2. **日志清洗与分级**：去除 ANSI 转义、时间戳、模块名与日志缩进点；`TX/RX … --end msg--` 之间的行识别为 SIP 报文块单独归类；启动横幅、交互提示等非时间戳文本不直接展示，但会从中提取 `From: <sip:...>`（来电号码）与错误信息。
3. **刷新心跳（解决 pjsua 输出缓冲）**：pjsua 的 stdout 重定向到管道时是全缓冲（约 4KB 才刷出），会导致「来电响铃」等日志滞后、界面反应迟钝。实测发现 pjsua 每处理完一条控制台命令都会刷出 stdout，因此后端每 80ms 发送一条无副作用的 `sleep 5` 命令（pjsua 控制台自带的休眠命令，5ms、无输出），保证日志即时到达，且不干扰呼叫/接听命令的顺序。
4. **高 DPI 适配**：启动时声明 DPI 感知并按屏幕 DPI 换算像素与字号，高分屏下字体清晰不发虚；窗口初始尺寸按内容自适应并限制在屏幕可用范围内。
5. **进程与资源清理**：`Stop` 先发 `q`，2 秒内未退出则补发并强制结束；关闭窗口时先尝试正常退出，1.6 秒兜底强杀，并注册 `atexit` 防止留下孤儿进程；`--max-calls=1` 限制为单路通话。

### 4. 为何不选官方 Qt/MFC 样例（Simple PJSUA / Vidgui）

PPT 第 62 页建议参考的 Simple PJSUA、Vidgui 均为 PJSIP 源码内的 C/C++ 程序，依赖 Qt 或 MFC 与 Visual Studio 环境（见 PPT 第 64 页 Vidgui 编译步骤），配置繁琐且需重编整个 PJSIP；而课程要求并未限定界面技术，重点是「可点击操作的图形化交互界面」。本实现以 Python 标准库完成界面，效果与交互完整，复现成本最低；若后续需要进一步提升「成色」，可在本项目已有后端接口的基础上换成 C++/Qt 直连 `pjsua2` 库，界面逻辑无需重写。

---

## 八、复现源码编译（可选，交付"源代码"用）

以下步骤用于**从 PJSIP 源码重新编译**出 `pjsua.exe`（当你需要交付源代码、或在其它环境重新构建时使用）。

### 第 1 步：获取 PJSIP 源码（国内镜像，速度快）

```bash
git clone --depth 1 https://gitee.com/mirrors/pjproject.git
```

> **重要**：源码必须放在**纯英文、无空格**的路径下（如 `D:\pjproject`）。
> 中文路径会导致 GNU Make 无法读取 `version.mak` 而编译失败。

### 第 2 步：覆盖本仓库的配置文件

将本仓库的 `pjlib/include/pj/config_site.h` 复制到 PJSIP 源码目录的对应位置：

```bash
copy pjlib\include\pj\config_site.h  <PJSIP源码目录>\pjlib\include\pj\config_site.h
```

### 第 3 步：配置（configure）

在 PJSIP 源码根目录执行（确保 MinGW 在 PATH 中）：

```bash
export PATH="/d/mingw64/bin:$PATH"     # Git Bash 环境
./configure --disable-video --disable-sdl --disable-ffmpeg \
            --disable-v4l2 --disable-opencore-amr --disable-libyuv --disable-libwebrtc
```

### 第 4 步：编译

```bash
mingw32-make dep
mingw32-make pjsua
```

编译产物：`<PJSIP源码目录>\pjsip-apps\bin\pjsua-x86_64-pc-mingw64.exe`（即本仓库内置的 `bin/pjsua.exe`）。

---

## 九、编译踩坑记录（重要）

PJSIP 2.18 在 MinGW 下编译时遇到并解决了以下问题，**复现部署时请务必注意**：

### 坑 1：中文路径导致 make 失败

- **现象**：`build.mak:2: .../version.mak: No such file or directory`
- **原因**：GNU Make 在 Windows 下无法 include 含中文的路径。
- **解决**：将 PJSIP 源码放到**纯英文路径**（如 `D:\pjproject`）。

### 坑 2：PJ_WIN64 未识别，静态断言失败

- **现象**：`error: static assertion failed: "pj_fd_set_t_must_hold_fd_set"`
- **原因**：MinGW x86_64 下 configure 未正确定义 `PJ_WIN64`，导致 `pj_ssize_t` 回退为 4 字节的 `long`，`pj_fd_set_t` 装不下 `fd_set`。
- **解决**：在 `config_site.h` 中手动添加 `#define PJ_WIN64 1`（本仓库的 `config_site.h` 已包含此定义）。

### 坑 3：pjsua2-test 编译失败（不影响目标）

- **现象**：`std::this_thread has not been declared`（缺 `#include <thread>`）
- **说明**：这是无关的 C++ 测试程序（`pjsua2-test`）的问题，**不影响** `pjsua` 主程序。
- **解决**：跳过 `make`（全量），改用 `mingw32-make pjsua` 单独编译主程序即可。

---

## 十、常见问题（图形界面）

| 问题 | 原因与处理 |
|---|---|
| 双击批处理提示 `[ERROR] Python 3 with tkinter was not found` | 未安装 Python 3 或安装时未勾选 tcl/tk。重新运行 Python 安装包，勾选 *tcl/tk and IDLE*（或修复安装 Modify）。 |
| 自己用 `python gui\sip_gui.py` 报 `No module named 'tkinter'` | 该 Python 是精简版/未勾选 tcl/tk。改用 `sip-gui.bat` 启动，它会自动挑选带 tkinter 的 Python。 |
| 两个窗口都启动后，拨号无反应 | 确认主叫「地址/端口」与被叫窗口底部显示的 `本地 10.x.x.x:5062` 端口一致；本机测试地址填 `127.0.0.1`。 |
| 启动后立即回到「未启动」 | 端口被占用或被安全软件拦截。看日志中的红色 `error` 行；换端口或结束残留的 `pjsua.exe`。 |
| 想听声音/说话 | 取消勾选「空音频设备」后重新启动客户端（使用系统默认麦克风与扬声器）；同一台机器上两个窗口建议一个用空音频、一个用声卡，或分两台机器测试。 |
| 日志窗口看不到 SIP 报文 | 把日志级别切到「全部」；「标准」会隐藏 `TX/RX … --end msg--` 之间的报文正文。 |
| 界面字体模糊 / 窗口超出屏幕 | 程序已声明 DPI 感知；若仍在缩放异常的远程桌面下，可调整系统缩放后重启程序，窗口初始尺寸会自动限制在屏幕范围内。 |

---

## 十一、许可

PJSIP 采用 GPL 或商业双许可。本项目的 `config_site.h`、`gui/` 图形界面代码及启动脚本为课程设计用途，可自由使用。
