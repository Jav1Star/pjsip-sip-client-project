# SIP 客户端项目（基于 PJSIP）

本项目是《计算机网络实践》课程设计的 SIP 客户端部分。基于开源 **PJSIP** 协议栈，编译生成 Windows 可执行的 SIP 软电话客户端（`pjsua`），支持 SIP 注册、呼叫、语音通话。

> 定位：对应实验评分标准的 **C 档**（直接使用 PJSIP 开源代码编译生成可执行程序，无改动）。图形化界面由协作者在此基础上二次开发，可冲刺 B 档。

---

## 一、项目结构

```
sip-client-project/
├── README.md                  # 本说明文档
├── bin/
│   └── pjsua.exe              # 已编译好的 SIP 客户端（clone 即用，无需重新编译）
├── pjlib/include/pj/
│   └── config_site.h          # 站点自定义配置（本项目唯一修改的配置文件）
├── 启动-呼叫方1000.bat         # 呼叫方启动脚本（账号 1000，端口 5060）
└── 启动-被叫方1001.bat         # 被叫方启动脚本（账号 1001，端口 5062）
```

> **本仓库已内置编译好的 `bin/pjsua.exe`**，协作者 clone 后**无需重新编译**即可直接运行（见第四节）。
>
> 若需要**复现源码编译**（交付"源代码"要求），本仓库**不包含** PJSIP 完整源码（约 142MB）。PJSIP 源码需按下方第三节步骤自行获取，然后将本仓库的 `config_site.h` 覆盖进去即可复现编译。

---

## 二、环境要求

| 依赖 | 版本 | 说明 |
|---|---|---|
| Windows | 10 / 11（x64） | — |
| MinGW-w64 | GCC 8.1.0 | 位于 `D:\mingw64\bin`（含 `gcc`、`g++`、`mingw32-make`） |
| Git | 2.x | 拉取源码用 |
| PJSIP | 2.18-dev | 从 Gitee 镜像获取（见下） |

> 无需安装 Visual Studio。全程使用 MinGW 编译，`make` 命令用 `mingw32-make`。

---

## 三、运行（clone 即用，无需编译）

本仓库已内置 `bin/pjsua.exe`，**无需重新编译**即可直接运行。请直接跳到 [第四节 运行与测试](#四运行与测试)。

---

## 四、复现源码编译（可选，交付"源代码"用）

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

编译产物：`<PJSIP源码目录>\pjsip-apps\bin\pjsua-x86_64-pc-mingw64.exe`（即本仓库内置的 `bin/pjsua.exe`）

---

## 五、运行与测试

### 单机测试（验证 SIP 呼叫全流程）

需要开两个命令行窗口，分别运行本仓库的两个脚本（或手动执行等价命令）。

**窗口 1（被叫方，账号 1001）：**

```bash
bin\pjsua.exe --null-audio --no-tcp --local-port 5062 --id sip:1001@127.0.0.1
```

**窗口 2（呼叫方，账号 1000）：**

```bash
bin\pjsua.exe --null-audio --no-tcp --local-port 5060 --id sip:1000@127.0.0.1
```

然后在呼叫方窗口输入 `m` 回车，再输入被叫地址：

```
sip:1001@127.0.0.1:5062
```

被叫方输入 `a` 回车接听。两端日志出现 **`Call 0 state changed to CONFIRMED`** 即表示呼叫成功。

### 关键启动参数说明

| 参数 | 作用 |
|---|---|
| `--id=sip:用户@IP` | 本机 SIP 身份 |
| `--local-port=N` | 本机 SIP 端口（两台终端需错开） |
| `--null-audio` | 使用空音频设备（无麦克风时测试信令） |
| `--no-tcp` | 仅用 UDP 传输 |
| `--registrar=sip:服务器IP` | 指定注册服务器（连接中间服务器时用） |
| `--auto-answer=200` | 自动接听来电 |

### 交互命令（pjsua 命令行内）

| 按键 | 功能 |
|---|---|
| `m` | 发起呼叫 |
| `a` | 接听来电 |
| `h` | 挂断 |
| `q` | 退出 |

---

## 六、编译踩坑记录（重要）

本项目在 MinGW 下编译 PJSIP 2.18 时遇到并解决了以下问题，**复现部署时请务必注意**：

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

## 七、关于图形化界面（协作者）

B 档要求"修改或自己实现图形化交互界面"。**课程要求并未强制指定用哪种技术做界面**（Qt、MFC、Python 均可），重点是有"可点击操作的图形化交互界面"。以下是实现方式的选择说明，请协作者据此决定。

### 课程讲义（PPT 第 62 页）建议参考的官方样例

PPT 建议"借鉴" PJSIP 官方自带的两个图形界面样例：

- **Simple PJSUA**：更简单，是官方提供的最小图形界面示例，适合入门参考；
- **Vidgui**：功能完整但复杂，基于 Qt。

> ⚠️ **注意**：Vidgui 和 Simple PJSUA 都是 PJSIP 源码里的 **C/C++ 程序**，依赖 **Qt 或 MFC**，编译它们需要 **Visual Studio + Qt 环境**（配置繁琐，见 PPT 第 64 页的 Vidgui 编译步骤）。

### 实际可选的两条路线（请协作者选择）

| 路线 | 说明 | 环境要求 | 是否推荐 |
|---|---|---|---|
| **① Python 驱动 exe（轻量）** | 用 Python（Tkinter / PyQt）+ `subprocess` 调用本项目内置的 `bin/pjsua.exe`，实现"拨号框 + 呼叫/接听/挂断按钮 + 实时日志显示"。功能上对标 Simple PJSUA 要演示的注册、呼叫、接听、挂断。 | 只需 Windows + 任意 Python（3.8+），无需编译 | ⭐ 推荐，最省事 |
| **② 官方样例改造（C/C++）** | 参考 Simple PJSUA / Vidgui，用 Qt 或 MFC 直接调 PJSIP 库写界面。 | 需 Visual Studio + Qt + 重新编译 PJSIP 库 | 成色更高，但环境复杂、易踩坑 |

### 重要提示

- 课程要求里，图形界面**用什么技术实现不影响得分**，关键是有图形化交互界面；所以**优先推荐路线 ①**（Python 驱动 exe），最快最稳。
- PyPI 上的 `pjsua2` Python 包已损坏（`pip install pjsua2` 会报 `FileNotFoundError`），**不要**直接安装使用；应通过子进程驱动 `pjsua.exe` 实现界面。
- 若协作者能力强、时间充裕，可再升级到路线 ②（Qt + PJSIP 库直连），成色更好，向 PPT 推荐的 Vidgui 做法靠拢。

---

## 八、许可

PJSIP 采用 GPL 或商业双许可。本项目的 `config_site.h` 及启动脚本为课程设计用途，可自由使用。
