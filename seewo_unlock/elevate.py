# -*- coding: utf-8 -*-
"""UAC 自提权。"""
import os
import subprocess
import sys

from . import log, win32


def _relaunch_command(extra_args):
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable), subprocess.list2cmdline(extra_args)
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "unlock.py"))
    return sys.executable, subprocess.list2cmdline([script] + extra_args)


def ensure_admin(args, dry_run=False) -> bool:
    """已提权返回 True；刚发起提权返回 False（调用方应退出）。"""
    if win32.is_admin():
        return True
    if dry_run:
        return True

    exe, params = _relaunch_command(list(args) + ["--elevated"])
    log.get().warning("非管理员，发起 UAC 提权: %s %s", exe, params)
    rc = win32.shell_execute_runas(exe, params)
    if rc <= 32:
        log.get().error("提权失败（ShellExecuteW 返回 %s，126/1223 通常是用户取消 UAC）", rc)
        return False
    return False
