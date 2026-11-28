# -*- coding: utf-8 -*-
"""常驻守护：轮询 -> 命中 -> 跑处置链 -> 再验证。"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

from . import detect, fixer, log, paths, win32

MUTEX_NAME = "Global\\SeewoGuardian_watch"
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
SYNCHRONIZE = 0x00100000

_chain_lock = threading.Lock()
_local_mutex_lock = threading.Lock()
_local_mutex_held = False


def _acquire_mutex():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CreateMutexW.restype = wt.HANDLE
    handle = k32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        win32.close_handle(handle)
        return None
    return handle


def is_external_watch_running() -> bool:
    """探测是否已有其他进程（如 SYSTEM 计划任务）持有守护互斥锁。"""
    with _local_mutex_lock:
        if _local_mutex_held:
            return False
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.OpenMutexW.restype = wt.HANDLE
    handle = k32.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
    if handle:
        win32.close_handle(handle)
        return True
    return ctypes.get_last_error() == ERROR_ACCESS_DENIED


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


def run_once_detailed(cfg, dry_run=False, force=False, on_step=None):
    """返回 (results|None, summary_text, ctx|None, snap)。"""
    snap = detect.scan(deep=True)
    logger = log.get()
    logger.info("单次扫描: %s", snap.summary())

    if not force and not snap.has_lock and cfg.as_mode() != "Preemptive":
        return None, "没有需要处理的对象（锁屏窗为 0）", None, snap

    with _chain_lock:
        results, ctx = fixer.run_chain(cfg, snap, dry_run=dry_run, force=force, on_step=on_step)
    return results, fixer.format_results(results), ctx, snap


def run_once(cfg, dry_run=False, force=False, on_step=None):
    results, text, _ctx, _snap = run_once_detailed(cfg, dry_run=dry_run, force=force, on_step=on_step)
    return results, text


def _sleep_interruptible(seconds: float, stop_event=None) -> bool:
    """分片休眠以便快速响应停止请求；若触发停止返回 True。"""
    end = time.monotonic() + max(0.25, seconds)
    while time.monotonic() < end:
        if stop_event is not None and stop_event.is_set():
            return True
        if os.path.exists(paths.stop_flag()):
            return True
        time.sleep(min(0.25, max(0.05, end - time.monotonic())))
    return False


def watch(cfg, stop_event=None, on_snapshot=None, on_disposal=None):
    """阻塞式常驻循环；返回退出原因。"""
    global _local_mutex_held
    logger = log.get()
    mutex = _acquire_mutex()
    if mutex is None:
        logger.warning("已有守护进程在运行，本实例退出")
        return "already-running"

    with _local_mutex_lock:
        _local_mutex_held = True
    _clear_stop_flag()
    from . import __version__
    logger.info("守护启动 v%s mode=%s poll=%ss admin=%s data=%s",
                __version__, cfg.as_mode(),
                cfg.as_int("PollSeconds"), win32.is_admin(), paths.data_dir())

    idle = 0
    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                logger.info("收到线程停止信号，退出")
                return "stopped"
            if os.path.exists(paths.stop_flag()):
                _clear_stop_flag()
                logger.info("收到停止标记，退出")
                return "stopped"

            mode = cfg.as_mode()
            snap = detect.scan(deep=False)          # 轻量扫描
            if on_snapshot:
                try:
                    on_snapshot(snap)
                except Exception:
                    pass

            need = snap.has_lock or (mode == "Preemptive" and snap.has_activity)

            if need:
                with _chain_lock:
                    deep = detect.scan(deep=True)
                    logger.info("触发处置: %s", deep.summary())
                    results, ctx = fixer.run_chain(cfg, deep)
                if on_disposal:
                    try:
                        on_disposal(results, ctx)
                    except Exception:
                        pass
                idle = 0
            else:
                idle += 1
                if idle % 20 == 0:
                    write_idle_status(snap)

            interval = (
                cfg.as_int("PollWhenPreemptive")
                if mode == "Preemptive"
                else cfg.as_int("PollSeconds")
            )
            if _sleep_interruptible(max(1, interval), stop_event=stop_event):
                if os.path.exists(paths.stop_flag()):
                    _clear_stop_flag()
                logger.info("守护响应停止信号退出")
                return "stopped"
    finally:
        with _local_mutex_lock:
            _local_mutex_held = False
        try:
            if mutex:
                win32.close_handle(mutex)
        except Exception:
            pass
