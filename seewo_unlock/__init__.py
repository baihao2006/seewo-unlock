# -*- coding: utf-8 -*-
"""SeewoUnlock —— 希沃管家锁屏常驻处置工具（纯 ctypes 实现，无 pywin32 依赖）。

模块划分：
    win32      -> 最小 Win32 / DWM API 封装
    shell      -> sc / fltmc / schtasks / taskkill 统一执行器
    components -> 希沃组件目录与按组件精准屏蔽策略
    detect     -> 状态探测（锁屏窗 / 进程 / minifilter / 服务 / 驱动）
    modules/*  -> 每个处置动作一个模块（可插拔）
    fixer      -> 模块编排
    daemon     -> 常驻循环
    ui         -> Liquid Glass 桌面控制中心（可选，依赖 tkinter + Pillow）
    tray       -> 托盘（可选，依赖 pystray）
    cli        -> 命令行入口
"""

__version__ = "2.3.0"
AUTHOR_URL = "https://github.com/baihao2006"
REPO_URL = "https://github.com/baihao2006/seewo-unlock"
