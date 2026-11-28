# SeewoUnlock —— 希沃管家锁屏常驻处置工具（Python 版）

> 把原来那份"按窗口标题找窗口、压到底层"的 `unlock.py` 升级成模块化、可打包成单个 exe 的常驻守护：
> **检测锁屏窗 → 卸内核保护 → 断守护 → 杀进程 → 窗口兜底 → 验证**，全程 3 秒内完成。
>
> 📖 **逆向依据全部在上一级目录的 [agent.md](../agent.md)**：锁屏窗怎么造、驱动怎么剥权、
> 指令链长什么样、每条结论对应哪个文件偏移、换语言重写要注意什么，都在那一份里。

- 语言：Python 3（纯 ctypes，**不依赖 pywin32**；托盘用 pystray + Pillow，可选）
- 产物：`dist\SeewoUnlock.exe`（PyInstaller onefile，目标机**不需要装 Python**）
- 入口：`unlock.py`（保留原文件名，逻辑已拆分到 `seewo_unlock/` 包）

---

## 1. 旧脚本为什么失效

| 旧脚本的假设 | 现实 | 证据 |
|---|---|---|
| `GetWindowText(hwnd) == "希沃管家"` | 锁屏页 `<title></title>` 覆盖了 Electron 的构造标题 → **窗口文字是空串**；OEM 版还可能叫"教育管家/赣教管家/设备管家" | `app.asar/public/screenLock.html`、`main.js @220997` |
| `SetWindowPos(HWND_BOTTOM)+SWP_HIDEWINDOW` | 窗口被 `windowHookFfi.SubClassWindow` 子类化，专吞 hide/bottom 消息；每 1000ms 重设 `setAlwaysOnTop("screen-saver")`；`close` 后 0ms 重建 | `main.js @42200/@9485` |
| （没做）杀进程 | `SeewoKeLiteLady.sys` 的 `ObRegisterCallbacks` 剥掉 `PROCESS_TERMINATE` → `taskkill /F` 恒 `ERROR_ACCESS_DENIED(5)` | `.sys` call@file `0xBEA`/`0xC95`，尾 `83 30 01` |
| （没做）持久化 | `sc failure` 30s/60s/1h 重启 + `guard_zmodule` 看门狗（借 lsass/winlogon token 拉起）+ `SWFreeze` 还原卡 | `install.bat`、`guard_zmodule` |

完整逆向：仓库上层 `../analysis/REPORT.md`。

---

## 2. 处置链（7 个模块，顺序不能乱）

| # | 模块 | 动作 | 为什么必须 |
|---|---|---|---|
| 1 | `modules/filter_guard.py` | `fltmc unload SeewoKeLiteLady` | 不卸它，第 3 步必然 ACCESS_DENIED |
| 2 | `modules/services.py` | `sc failure reset=0 actions=""` → `sc stop` → `sc config start= disabled` | 断掉 SCM 自动重启与 `/guardInterval=20`；**自动排除希沃白板/EasiNote** |
| 3 | `modules/processes.py` | `OpenProcess(0x1FFFFF)` → `0x0001` → `taskkill /F` | 驱动 PreOp 对 `PROCESS_ALL_ACCESS` 有放行分支 |
| 4 | `modules/windows.py` | 锁屏窗移到 (-32000,-32000) | `WM_CLOSE` 无效；"挪走"不属于它过滤的消息类别 |
| 5 | `modules/freeze.py` | 可选：`SeewoFreezeUI.exe /disableCover` | 还原卡会让改动重启后回滚 |
| 6 | `modules/ipc.py` | 可选：CDP 里发 `stopScreenLock` | 窗口 `nodeIntegration:true`，IPC 解锁不校验密码 |
| 7 | `modules/report.py` | 落盘 + 判定是否清零 | 没验证的处置等于没做 |

常驻循环每 `PollSeconds`（默认 3s）轻量扫一次（不碰 fltmc/注册表），**只要锁屏窗出现**就深度扫描并跑链。

---

## 3. 目录结构

```
我的软件/
├─ unlock.py                 # 入口（保留原文件名）
├─ build.ps1                 # 打包：pyinstaller --onefile
├─ requirements.txt
├─ assets/app.ico            # 由 tools/make_icon.py 生成
├─ tools/make_icon.py
└─ seewo_unlock/
   ├─ cli.py                 # 参数解析与分发
   ├─ config.py              # config.ini（key=value）
   ├─ log.py                 # 滚动日志
   ├─ paths.py               # ProgramData → exe目录 → TEMP 降级
   ├─ win32.py               # 全部 ctypes 封装
   ├─ shell.py               # sc/fltmc/schtasks/taskkill
   ├─ detect.py              # 锁屏窗/进程/minifilter/服务/驱动
   ├─ fixer.py               # 模块编排
   ├─ daemon.py              # 常驻循环 + 单实例
   ├─ elevate.py             # UAC 自提权
   ├─ persist.py             # 计划任务自启（SYSTEM/最高权限）
   ├─ tray.py                # 托盘（pystray，可选）
   └─ modules/               # 七个处置模块
```

新增策略 = 写一个 `Module` 子类，加到 `fixer.CHAIN` 一行。

---

## 4. 使用

```powershell
# 源码直接跑
python unlock.py --status                 # 看状态（无需管理员）
python unlock.py --once --force --dry-run # 预演整套动作，零改动
python unlock.py                          # 托盘 + 常驻守护
python unlock.py --install                # 装开机自启（管理员，自动弹 UAC）

# 打包
powershell -ExecutionPolicy Bypass -File .\build.ps1
# -> dist\SeewoUnlock.exe

# exe 用法与源码一致
.\dist\SeewoUnlock.exe --install
.\dist\SeewoUnlock.exe --status
.\dist\SeewoUnlock.exe --uninstall
```

| 参数 | 说明 |
|---|---|
| （无参数） | 托盘 + 常驻 |
| `--watch` | 常驻，无托盘（计划任务用） |
| `--once` / `--force` | 处置一次；`--force` 无视"当前无锁屏" |
| `--dry-run` | 只打印动作 |
| `--status` | 打印状态（无控制台时弹窗） |
| `--install` / `--uninstall` | 装/拆计划任务（ONSTART=SYSTEM、ONLOGON=最高权限） |
| `--stop` | 让常驻进程退出 |
| `--unlock-ipc` | 试走 Electron CDP IPC 解锁 |
| `--no-ui` | 不弹窗（默认 `--status` 在无控制台时会弹 MessageBox，脚本调用请加它） |

> 说明：windowed 的 exe 从控制台启动时仍是会打印输出的（内部 `AttachConsole` 挂到父控制台）；
> 双击启动没有控制台，此时 `--status` 用弹窗展示，同一份内容也会写进 `status.txt`。

---

## 5. 配置（`%ProgramData%\SeewoGuardian\config.ini`）

| 键 | 默认 | 说明 |
|---|---|---|
| `Mode` | OnDemand | `Preemptive`=进程/过滤器一出现就压制 |
| `PollSeconds` | 3 | 轮询间隔 |
| `UnloadFilters` | 1 | 卸 minifilter（关键） |
| `DisableServices` | 1 | 停+禁服务 |
| `ClearServiceRecovery` | 1 | 清 `sc failure` |
| `KillSeewoProcesses` | 1 | 杀进程 |
| `WindowFallback` | 1 | 窗口挪出屏幕 |
| `FreezeReset` | 0 | 调 `/disableCover`（还原卡机型） |
| `DisableKernelDrivers` | 0 | 连驱动服务一起禁（磁盘类自动跳过） |
| `IpcUnlock` | 0 | CDP IPC 解锁 |
| `TrayOnStart` | 1 | 双击启动是否显示托盘 |

日志：`%ProgramData%\SeewoGuardian\guardian.log`；状态：同目录 `status.txt`。

---

## 6. 限制与风险

1. **必须先跑起来**：锁屏后桌面不可操作，只能靠 `--install` 的计划任务在开机/登录时拉起。
2. **需要管理员/SYSTEM**：普通用户只能 `--status`。
3. **还原卡机型**：`SWFreeze.sys` 重启回滚，需先开 `FreezeReset`（或从 PE 处理）。
4. 停掉管理代理可能触发学校侧设备离线告警；`TerminateProcess`+`fltmc unload` 也容易被 EDR 关注。
5. 只在你**有权处置**的设备上使用。

---

## 7. 排错

| 现象 | 处理 |
|---|---|
| `OpenProcess ... err=5` | minifilter 没卸掉，管理员重跑；或先 `sc stop SeewoKeLiteLady` |
| `sc config ... fail` | 注册表被驱动回调保护 → 先把 minifilter 卸干净 |
| 锁屏杀了又回来 | `ServiceModule` 未成功（guard 仍在拉起），看日志 `sc failure`/`config` 两行 |
| exe 双击没反应 | 默认会起托盘；看 `guardian.log`，或先跑 `--status` |
