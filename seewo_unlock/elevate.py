# -*- coding: utf-8 -*-
"""UAC 自提权（防无限循环与取消检测）。"""
import os
import subprocess
import sys

from . import log, win32


def _relaunch_command(extra_args):
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable), subprocess.list2cmdline(extra_args)
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "unlock.py"))
    return sys.executable, subprocess.list2cmdline([script] + extra_args)


def try_elevate(args) -> str:
    """尝试 UAC 提权。

    返回状态码：
      - "admin":         当前已是管理员
      - "already_tried": 已带 --elevated 仍非管理员（防止 UAC 无限递归重启）
      - "relaunched":    已成功拉起提权后的新实例，调用方应退出
      - "cancelled":     提权被拒绝或失败（ShellExecuteW <= 32）
    """
    if win32.is_admin():
        return "admin"

    argv_list = list(args)
    if "--elevated" in argv_list:
        log.get().error("已带 --elevated 仍非管理员，停止递归提权")
        return "already_tried"

    exe, params = _relaunch_command(argv_list + ["--elevated"])
    log.get().warning("非管理员，发起 UAC 提权: %s %s", exe, params)
    rc = win32.shell_execute_runas(exe, params)
    if rc <= 32:
        log.get().error("提权失败（ShellExecuteW 返回 %s，126/1223 通常是用户取消 UAC）", rc)
        return "cancelled"
    return "relaunched"


def ensure_admin(args, dry_run=False) -> bool:
    """已提权或 dry_run 返回 True；发起重启或被拒返回 False（向后兼容接口）。"""
    if dry_run:
        return True
    return try_elevate(args) == "admin"


def relaunch_as_admin(extra_args=None) -> bool:
    """供 UI 按钮调用：以管理员权限重新拉起自身。"""
    if win32.is_admin():
        return True
    args = list(extra_args or [])
    if "--elevated" not in args:
        args.append("--elevated")
    exe, params = _relaunch_command(args)
    rc = win32.shell_execute_runas(exe, params)
    if rc <= 32:
        log.get().error("UI 请求 UAC 提权失败（ShellExecuteW 返回 %s）", rc)
        return False
    return True
