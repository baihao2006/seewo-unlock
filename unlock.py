# -*- coding: utf-8 -*-
"""SeewoUnlock 入口（保留原文件名）。

旧版本这里是一整段"找标题为'希沃管家'的窗口并压到底层"的脚本，已失效：
  * 锁屏页 <title></title> 覆盖了 Electron 构造标题 -> 窗口文字是空串
  * 窗口用 SetWindowSubclass 子类化，专吞 hide/bottom 消息，且 close 后 0ms 重建
  * 进程被 SeewoKeLiteLady.sys 的 ObRegisterCallbacks 剥掉 PROCESS_TERMINATE
现在逻辑拆到 seewo_unlock/ 包里，本文件只做入口。

用法：
    python unlock.py                 # 托盘 + 常驻守护
    python unlock.py --status        # 看状态
    python unlock.py --once --force  # 立刻处置一次
    python unlock.py --dry-run       # 预演
    python unlock.py --install       # 装开机自启（管理员）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from seewo_unlock.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
