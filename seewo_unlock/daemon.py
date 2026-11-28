# -*- coding: utf-8 -*-
"""常驻守护：轮询 -> 命中 -> 跑处置链 -> 再验证。"""
import ctypes
import os
import time
import ctypes.wintypes as wt

from . import detect, fixer, log, paths, win32

MUTEX_NAME = "Global\\SeewoGuardian_watch"
ERROR_ALREADY_EXISTS = 183


def _acquire_mutex():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CreateMutexW.restype = wt.HANDLE
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return None
    return handle


def _clear_stop_flag():
    try:
        if os.path.exists(paths.stop_flag()):
            os.remove(paths.stop_flag())
    except Exception:
        pass


def write_idle_status(snap):
    import datetime
    try:
        with open(paths.status_file(), "w", encoding="utf-8") as f:
            f.write(f"time={datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n"
                    f"idle=1\nsummary={snap.summary()}\n")
    except Exception:
        pass


def run_once(cfg, dry_run=False, force=False):
    snap = detect.scan(deep=True)
    logger = log.get()
    logger.info("单次扫描: %s", snap.summary())

    if not force and not snap.has_lock and cfg.get("Mode") != "Preemptive":
        return None, "没有需要处理的对象（锁屏窗为 0）"

    results, ctx = fixer.run_chain(cfg, snap, dry_run=dry_run, force=force)
    return results, fixer.format_results(results)


def watch(cfg):
    """阻塞式常驻循环；返回退出原因。"""
    logger = log.get()
    mutex = _acquire_mutex()
    if mutex is None:
        logger.warning("已有守护进程在运行，本实例退出")
        return "already-running"

    _clear_stop_flag()
    from . import __version__
    logger.info("守护启动 v%s mode=%s poll=%ss admin=%s data=%s",
                __version__, cfg.get("Mode"),
                cfg.as_int("PollSeconds"), win32.is_admin(), paths.data_dir())

    idle = 0
    try:
        while True:
            if os.path.exists(paths.stop_flag()):
                _clear_stop_flag()
                logger.info("收到停止标记，退出")
                return "stopped"

            snap = detect.scan(deep=False)          # 轻量扫描
            need = snap.has_lock or (
                str(cfg.get("Mode", "OnDemand")).lower() == "preemptive" and snap.has_activity)

            if need:
                deep = detect.scan(deep=True)
                logger.info("触发处置: %s", deep.summary())
                fixer.run_chain(cfg, deep)
                idle = 0
            else:
                idle += 1
                if idle % 20 == 0:
                    write_idle_status(snap)

            time.sleep(max(1, cfg.as_int("PollSeconds")))
    finally:
        try:
            if mutex:
                win32.close_handle(mutex)
        except Exception:
            pass
