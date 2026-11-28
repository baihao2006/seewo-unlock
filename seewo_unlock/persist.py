# -*- coding: utf-8 -*-
"""开机自启：计划任务（SYSTEM / 最高权限），以及清理旧脚本留下的 HKCU Run 项。"""
import os
import subprocess
import sys
import winreg

from . import log, paths, shell

LEGACY_RUN_VALUES = ("unlock", "unlock.exe", "SeewoUnlock")


def _task_command(exe=None) -> str:
    exe = exe or paths.exe_path()
    if getattr(sys, "frozen", False):
        return f'"{exe}" --watch'
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.isfile(pyw):
        py = pyw
    return f'"{py}" "{exe}" --watch'


def install(exe=None) -> bool:
    cmd = _task_command(exe)
    onstart = shell.schtasks("/Create", "/TN", f"{paths.TASK_NAME}Boot", "/TR", cmd,
                             "/SC", "ONSTART", "/RU", "SYSTEM", "/RL", "HIGHEST", "/F")
    onlogon = shell.schtasks("/Create", "/TN", paths.TASK_NAME, "/TR", cmd,
                             "/SC", "ONLOGON", "/RL", "HIGHEST", "/F")
    log.get().info("计划任务 ONSTART=%s", onstart)
    log.get().info("计划任务 ONLOGON=%s", onlogon)
    return onstart.ok or onlogon.ok


def task_status():
    """返回 (onlogon_installed, onstart_installed)。"""
    r_logon = shell.schtasks("/Query", "/TN", paths.TASK_NAME, "/FO", "LIST")
    r_boot = shell.schtasks("/Query", "/TN", f"{paths.TASK_NAME}Boot", "/FO", "LIST")
    return r_logon.ok, r_boot.ok


def uninstall() -> bool:
    shell.schtasks("/End", "/TN", paths.TASK_NAME)
    shell.schtasks("/End", "/TN", f"{paths.TASK_NAME}Boot")
    a = shell.schtasks("/Delete", "/TN", paths.TASK_NAME, "/F")
    b = shell.schtasks("/Delete", "/TN", f"{paths.TASK_NAME}Boot", "/F")
    log.get().info("删除计划任务: %s | %s", a, b)
    onlogon, onstart = task_status()
    return (not onlogon) and (not onstart)


def query() -> str:
    parts = []
    for tn in (paths.TASK_NAME, f"{paths.TASK_NAME}Boot"):
        res = shell.schtasks("/Query", "/TN", tn, "/FO", "LIST")
        if res.ok and res.out.strip():
            parts.append(res.out.strip())
    return "\n\n".join(parts)


def copy_self(dest_dir=None) -> str:
    """把 exe 复制到 ProgramData，避免用户删源文件后任务失效。"""
    dest_dir = dest_dir or paths.data_dir()
    me = paths.exe_path()
    if not getattr(sys, "frozen", False):
        return me  # 源码运行时不动
    target = os.path.join(dest_dir, os.path.basename(me))
    try:
        if os.path.abspath(me) != os.path.abspath(target):
            import shutil
            shutil.copy2(me, target)
            log.get().info("已复制到 %s", target)
        return target
    except Exception as e:  # noqa: BLE001
        log.get().warning("复制自身失败（改用原路径）: %s", e)
        return me


def remove_legacy_autorun():
    """旧 unlock.py 会在 HKCU\\...\\Run 里写 unlock 项，这里顺手清掉。"""
    removed = []
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    for name in LEGACY_RUN_VALUES:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                                winreg.KEY_ALL_ACCESS) as k:
                winreg.DeleteValue(k, name)
                removed.append(name)
        except OSError:
            continue
    return removed
