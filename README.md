<div align="center">

<img src="assets/app-icon.png" width="96" alt="SeewoUnlock" />

# SeewoUnlock

检测并解除希沃管家全屏锁屏的 Windows 常驻工具。

[![Version](https://img.shields.io/badge/v2.2.0-0A84FF?style=flat-square)](https://github.com/baihao2006/seewo-unlock)
[![Author](https://img.shields.io/badge/Author-baihao2006-111827?style=flat-square&logo=github)](https://github.com/baihao2006)
[![Repo](https://img.shields.io/badge/Repo-seewo--unlock-1F2937?style=flat-square&logo=github)](https://github.com/baihao2006/seewo-unlock)
[![Platform](https://img.shields.io/badge/Windows%2010%20%2F%2011-334155?style=flat-square)](#快速开始)
[![Build](https://img.shields.io/badge/Single%20EXE-0F766E?style=flat-square)](#打包构建)

[界面](#界面) · [处置流程](#处置流程) · [快速开始](#快速开始) · [命令行参数](#命令行参数) · [配置说明](#配置说明) · [免责声明](#免责声明) · [作者主页](https://github.com/baihao2006) · [项目仓库](https://github.com/baihao2006/seewo-unlock)

</div>

---

## 界面

<p align="center">
  <img src="assets/preview-dark.png" alt="SeewoUnlock Dark UI" width="49%" />
  <img src="assets/preview-light.png" alt="SeewoUnlock Light UI" width="49%" />
</p>

- **控制中心与托盘联动**：极简液态玻璃（Liquid Glass）界面，提供总览、处置、配置与实时日志 4 个标签页，支持深色 / 浅色主题与透明窗口调节，关闭窗口后在系统托盘后台轮询。
- **默认主动守护**：默认启用 `Preemptive` 主动守护模式，希沃管控进程或内核过滤驱动一出现即自动压制；也可随时切换为 `OnDemand` 按需触发模式。
- **教学组件保护**：服务与驱动扫描自动排除 `EasiNote`（希沃白板）、`EasiLive`、`SeewoNote`、`SeewoBoard` 等教学软件，避免影响正常授课。
- **纯 `ctypes` 交付**：Win32 / DWM 全部基于 Python 标准库 `ctypes` 封装，不依赖 `pywin32`，可通过 PyInstaller 打包为单个 `SeewoUnlock.exe`。

---

## 处置流程

```mermaid
flowchart LR
    S0["状态探测<br/>锁屏窗 / 进程 / 驱动"] --> S1["1. Filter<br/>卸载 Minifilter"]
    S1 --> S2["2. Service<br/>清恢复策略 + 禁用服务"]
    S2 --> S3["3. Process<br/>0x1FFFFF → 0x0001 → taskkill"]
    S3 --> S4["4. Window<br/>移出屏幕 (-32000,-32000)"]
    S4 --> S5["5. Freeze<br/>还原卡 /disableCover"]
    S5 --> S6["6. Ipc<br/>CDP stopScreenLock"]
    S6 --> S7["7. Report<br/>校验清零并落盘"]
```

| 阶段 | 模块 | 核心动作 | 原因说明 |
| :---: | :--- | :--- | :--- |
| **1** | `modules/filter_guard.py` | `fltmc unload SeewoKeLiteLady` | 内核回调会剥离 `PROCESS_TERMINATE` 权限，不先卸载后续杀进程会返回 `ACCESS_DENIED(5)` |
| **2** | `modules/services.py` | `sc failure` 清零 → `disabled` → `sc stop` | 先禁启动项再停服务，切断 SCM 失败自动重启与看门狗拉起 |
| **3** | `modules/processes.py` | `OpenProcess(0x1FFFFF)` → `0x0001` → `taskkill /F` | 驱动对 `PROCESS_ALL_ACCESS` 存在放行分支；优先终止看门狗，再清理助手进程 |
| **4** | `modules/windows.py` | `SetWindowPos` 移至 `(-32000, -32000)` | 锁屏窗口子类化拦截 `WM_CLOSE` 与 `SW_HIDE`，移出视口不受该消息过滤影响 |
| **5** | `modules/freeze.py` | 可选：`SeewoFreezeUI.exe /disableCover` | 还原卡机型不关闭覆盖开关时，重启会回滚服务与计划任务改动 |
| **6** | `modules/ipc.py` | 可选：向 Electron CDP 发送 `stopScreenLock` | 目标应用开启远程调试端口时，直接走原生 IPC 解除锁屏 |
| **7** | `modules/report.py` | 重新探测并写入 `last_report.txt` / `status.txt` | 以处置后实际锁屏窗口数是否清零作为结果判定 |

---

## 快速开始

### 源码运行

```powershell
# 安装可选运行依赖（系统托盘与图形界面渲染）
pip install -r requirements.txt

# 启动控制中心、系统托盘与常驻守护（自动请求 UAC）
python unlock.py

# 查看当前状态（无需管理员权限）
python unlock.py --status

# 预演完整处置流程（不修改系统）
python unlock.py --once --force --dry-run

# 安装开机自启计划任务（SYSTEM + 当前用户最高权限）
python unlock.py --install
```

### 打包构建

```powershell
# 生成图标并打包为单文件 dist\SeewoUnlock.exe
powershell -ExecutionPolicy Bypass -File .\build.ps1 -Clean

# 保留控制台窗口以便调试输出
powershell -ExecutionPolicy Bypass -File .\build.ps1 -Clean -Console
```

生成的 `dist\SeewoUnlock.exe` 可直接拷贝到目标 Windows 主机运行，无需目标机安装 Python。

---

## 命令行参数

| 参数 | 说明 |
| :--- | :--- |
| （无参数） / `--ui` | 启动控制中心并运行后台守护（按配置联动托盘） |
| `--minimized` | 启动后直接隐藏主窗口到系统托盘 |
| `-w`, `--watch` | 无界面后台常驻 |
| `--boot-watch` | 开机 `SYSTEM` 底层常驻守卫（独立互斥锁，交互守护运行时自动让位） |
| `--autostart` | Windows 注册表 `Run` 启动项入口（协同计划任务免 UAC 去重并在异常时兜底拉起） |
| `-t`, `--tray` | 仅运行系统托盘与后台守护 |
| `-o`, `--once` | 执行一次处置后退出（搭配 `-f` / `--force` 强制执行） |
| `--dry-run` | 仅输出将执行的动作，不做实际改动 |
| `-s`, `--status` | 输出锁屏窗、进程、过滤器、服务与计划任务状态 |
| `--install` / `--uninstall` | 安装或删除开机/登录计划任务，并清理旧版 `HKCU\Run` 残留 |
| `--stop` | 写入 `stop.flag` 通知后台守护进程退出 |
| `--unlock-ipc` | 临时启用 `IpcUnlock=1` 并尝试通过 CDP 解锁 |
| `--no-elevate` / `--no-ui` | 跳过自动提权 / 禁止弹出窗口或 `MessageBox` |

---

## 配置说明

配置文件位于 `%ProgramData%\SeewoGuardian\config.ini`（不可写时依次降级至程序目录 `data\` 或 `%TEMP%\SeewoGuardian`）。在界面「配置」页点击保存后立即生效。

| 配置键 | 默认值 | 说明 |
| :--- | :---: | :--- |
| `Mode` | `Preemptive` | `Preemptive`（默认，主动守护：发现希沃进程或驱动即压制）/ `OnDemand`（按需触发：仅检测到锁屏时动手） |
| `PollSeconds` | `3` | `OnDemand` 模式轮询间隔（秒） |
| `PollWhenPreemptive` | `3` | `Preemptive` 主动守护模式轮询间隔（秒） |
| `UnloadFilters` | `1` | 卸载希沃 Minifilter 驱动 |
| `DisableServices` | `1` | 停用并禁用希沃守护服务（自动保护白板组件） |
| `ClearServiceRecovery` | `1` | 清空服务失败重启策略（`sc failure reset= 0`） |
| `KillSeewoProcesses` | `1` | 三级降级终止希沃进程 |
| `WindowFallback` | `1` | 进程残留时将锁屏窗口移出屏幕 |
| `FreezeReset` | `0` | 还原卡机型调用 `SeewoFreezeUI.exe /disableCover` |
| `DisableKernelDrivers` | `0` | 禁用非磁盘类内核驱动（自动跳过 `SWFreeze`/`SWAce`） |
| `IpcUnlock` | `0` | 尝试通过 Electron CDP 调试端口发送解锁指令 |
| `TrayOnStart` | `1` | 启动时显示系统托盘 |
| `WindowRecheckMs` | `800` | 窗口移出屏幕后的复检等待时间（毫秒） |
| `Theme` | `dark` | 界面主题：`dark`（深色）/ `light`（浅色） |
| `WindowOpacity` | `96` | 窗口不透明度（`84`–`100`） |
| `LogMaxKB` | `2048` | 滚动日志文件 `guardian.log` 上限（KB） |

---

## 免责声明

> [!WARNING]
> **本软件及源代码仅供计算机安全技术研究、逆向分析学习与个人技术交流使用，严禁用于任何非法用途或未经授权的设备。**

1. **学习交流定位**：本项目旨在记录与交流 Windows 进程管理、Minifilter 驱动交互、计划任务与桌面界面开发等技术实现，不针对任何特定厂商或产品提供商业替代、破解或破坏性服务。
2. **合法授权前提**：请仅在本人拥有合法所有权或明确管理授权的设备上测试与学习；严禁在未经设备所有者/管理员许可的学校、企业或公共设备上运行。
3. **风险自担**：涉及系统服务、内核驱动与进程终止的操作可能引发管理端离线告警、系统异常或数据丢失。使用、修改或传播本项目所产生的一切直接或间接后果均由使用者自行承担，作者不对任何损失或法律责任负责。
4. **合规与下架**：下载、编译或运行本仓库代码即视为你已阅读并同意本声明；如本项目无意中涉及第三方合法权益，请通过 GitHub 仓库 Issue 联系作者处理。

---

## 使用须知

> [!IMPORTANT]
> 锁屏覆盖桌面后无法操作前台界面，需提前运行守护进程或通过 `--install` 安装自启任务。卸载驱动、停用服务和注册计划任务需要管理员 / `SYSTEM` 权限；普通用户可运行 `--status` 查询状态。

> [!CAUTION]
> 带有 `SWFreeze.sys` 还原卡的设备在重启后会恢复改动（需配合 `FreezeReset=1` 或在维护环境下处理）；停止管理代理可能触发管理端离线告警。请仅在你有合法管理权限的设备上使用。

---

## 细节与排错

<details>
<summary><b>技术背景：为什么早期按标题隐藏窗口的脚本会失效？</b></summary>

| 早期脚本假设 | 实际情况 | 当前处理方式 |
| :--- | :--- | :--- |
| `GetWindowText(hwnd) == "希沃管家"` | 锁屏页 HTML 空 `<title></title>` 覆盖标题，窗口文字为空串；OEM 版本名称各异 | `detect.py` 根据 `Chrome_WidgetWin` 类名、全屏覆屏、置顶与工具窗特征识别 |
| `SetWindowPos(HWND_BOTTOM) + SWP_HIDEWINDOW` | 窗口被 `SubClassWindow` 子类化吞掉 hide/bottom 消息，并定时重置置顶与关闭重建 | 先断开服务与进程源头；窗口层采用移出视口 `(-32000, -32000)` 绕过消息拦截 |
| 未卸载过滤驱动 | `SeewoKeLiteLady.sys` 通过 `ObRegisterCallbacks` 剥离 `PROCESS_TERMINATE` 权限 | Step 1 先 `fltmc unload` 卸载过滤驱动，并在 Step 3 优先使用 `0x1FFFFF` 权限 |
| 未清除服务恢复策略 | `sc failure` 与看门狗会在数秒内重启被终止的守护进程 | Step 2 先清空恢复策略并设启动类型为 `disabled`，再执行 `sc stop` |

</details>

<details>
<summary><b>目录结构</b></summary>

```text
seewo-unlock/
├─ unlock.py                 # 入口脚本
├─ build.ps1                 # PyInstaller 单文件打包脚本
├─ requirements.txt          # 运行与打包依赖
├─ assets/                   # 图标与界面预览图
├─ tools/make_icon.py        # 图标生成脚本
├─ tests/test_core.py        # 核心模块、回归与 UI 冒烟测试
└─ seewo_unlock/
   ├─ cli.py                 # 命令行分发与 UAC 调度
   ├─ config.py              # config.ini 读写
   ├─ daemon.py              # 单实例互斥锁与守护循环
   ├─ detect.py              # 锁屏窗 / 进程 / 驱动 / 服务探测
   ├─ elevate.py             # UAC 防递归提权
   ├─ fixer.py               # 7 阶段处置编排
   ├─ log.py                 # 文件滚动日志与内存缓冲
   ├─ paths.py               # 运行期路径解析
   ├─ persist.py             # 计划任务管理
   ├─ shell.py               # 隐藏窗口命令行执行器
   ├─ tray.py                # 异步系统托盘
   ├─ win32.py               # 64 位 ctypes Win32 / DWM 封装
   ├─ ui/                    # 桌面图形界面模块
   └── modules/               # 7 个可插拔处置模块
```

</details>

<details id="常见问题排错">
<summary><b>常见问题排错</b></summary>

| 现象 | 处理方法 |
| :--- | :--- |
| `OpenProcess ... err=5` | 内核过滤驱动尚未卸载，请以管理员身份重新运行或先执行 `fltmc unload SeewoKeLiteLady` |
| `sc config ... fail` | 注册表保护回调未退出，确认第一步 `FilterGuardModule` 执行成功 |
| 锁屏结束后数秒重现 | 查看「日志」页或 `guardian.log` 中 `sc failure` / `sc config` 返回结果，确认看门狗已停用 |
| 重启后自启失效 | 设备存在 `SWFreeze.sys` 还原卡，请在配置中开启 `FreezeReset=1` 后重新安装 |
| 双击 EXE 无命令行输出 | EXE 使用 `--noconsole` 打包，默认启动控制中心；需要文本输出请带 `--status` 运行或用 `-Console` 重新打包 |

</details>

<details>
<summary><b>更新记录 (v2.2.0)</b></summary>

- **三层开机自启与启动项权限**：结合 `ONSTART`（`SYSTEM` 独立互斥锁底层常驻 `--boot-watch`，覆盖延迟启动与登录前场景）、`ONLOGON`（当前用户 SID 交互式免 UAC 管理员自启）与 Windows 注册表 `Run`（写入 `HKLM\...\Run` + `StartupApproved\Run` 已启用状态，确保在 Windows「任务管理器 → 启动」与「设置 → 应用 → 启动」清晰可见；非管理员亦支持用户级 `HKCU\Run` 自启）。
- **修复日志中文乱码**：修复 Python UTF-8 模式下 `shell.py` 误用 UTF-8 解码 Windows CP936/GBK 命令输出的问题；`guardian.log` / `config.ini` / 报告文件在新建时写入 UTF-8 BOM 兼容记事本；日志面板正文改用 `Microsoft YaHei UI` 并兼容历史混合编码行读取。
- **默认开启主动守护**：`Mode` 默认改为 `Preemptive`（`PollWhenPreemptive=3`），启动首轮即深度巡检过滤驱动与希沃进程。
- **极简高雅界面重构**：总览页精简为一体化主控舞台（内嵌主动守护与开机自启双开关）、四栏细线遥测条、极简 7 节点链路带与开放式页脚，顶栏窗口按钮改为无框悬停玻璃态；新增单实例唤醒防重复托盘图标、`TrayOnStart` 配置热生效、Win32 原生多屏流畅拖拽，并修复 `FilterGuard` 查询失败误报成功、进程退出竞态及代理环境下 CDP 环回连接受阻等问题。

</details>
