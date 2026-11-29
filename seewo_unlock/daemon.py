# -*- coding: utf-8 -*-
"""常驻守护：轮询 -> 按已选组件命中 -> 跑处置链 -> 再验证。"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

from . import components, config, detect, fixer, log, paths, win32

MUTEX_NAME = "Global\\SeewoGuardian_watch"
SYSBOOT_MUTEX_NAME = "Global\\SeewoGuardian_sysboot"
UI_MUTEX_NAME = "Local\\SeewoGuardian_ui"
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
SYNCHRONIZE = 0x00100000

_chain_lock = threading.Lock()
_local_mutex_lock = threading.Lock()
_local_mutex_held = False


def _create_named_mutex(name: str):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CreateMutexW.restype = wt.HANDLE
    handle = k32.CreateMutexW(None, False, name)
    if not handle:
        return None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        win32.close_handle(handle)
        return None
    return handle


def _acquire_mutex():
    return _create_named_mutex(MUTEX_NAME)


def acquire_ui_mutex():
    return _create_named_mutex(UI_MUTEX_NAME)


def is_ui_running() -> bool:
    """检查当前登录会话中是否已有 SeewoUnlock 控制中心在运行（含托盘隐藏态）。"""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.OpenMutexW.restype = wt.HANDLE
    handle = k32.OpenMutexW(SYNCHRONIZE, False, UI_MUTEX_NAME)
    if handle:
        win32.close_handle(handle)
        return True
    return ctypes.get_last_error() == ERROR_ACCESS_DENIED


def signal_show_ui() -> bool:
    """通知已运行的托盘/控制中心实例弹出主窗口。"""
    try:
        with open(paths.show_flag(), "w", encoding="utf-8") as f:
            f.write("show")
        return True
    except Exception:
        return False


def is_watch_running() -> bool:
    """探测全局常驻守护互斥锁是否已被持有（供 --boot-watch 让位与 --autostart 去重）。"""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.OpenMutexW.restype = wt.HANDLE
    handle = k32.OpenMutexW(SYNCHRONIZE, False, MUTEX_NAME)
    if handle:
        win32.close_handle(handle)
        return True
    return ctypes.get_last_error() == ERROR_ACCESS_DENIED


def is_external_watch_running() -> bool:
    """探测是否已有其他进程（如 SYSTEM 计划任务）持有守护互斥锁。"""
    with _local_mutex_lock:
        if _local_mutex_held:
            return False
    return is_watch_running()


def _clear_stop_flag():
    try:
        if os.path.exists(paths.stop_flag()):
            os.remove(paths.stop_flag())
    except Exception:
        pass


def _config_mtime() -> float:
    try:
        p = paths.config_file()
        return os.path.getmtime(p) if os.path.isfile(p) else -1.0
    except Exception:
        return -1.0


def write_idle_status(snap):
    import datetime
    try:
        with open(paths.status_file(), "w", encoding="utf-8-sig") as f:
            f.write(f"time={datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n"
                    f"idle=1\nsummary={snap.summary()}\n")
    except Exception:
        pass


def run_boot_sweep(cfg) -> bool:
    """开机早期 SYSTEM 压制（按用户勾选组件执行，执行后立即退出，不占用常驻互斥锁）。"""
    logger = log.get()
    mode = cfg.as_mode()
    logger.info("开机早期压制启动 mode=%s scope=%s admin=%s",
                mode, components.describe_scope(cfg), win32.is_admin())
    if mode != "Preemptive":
        logger.info("当前为按需触发模式，跳过开机早期压制")
        return True

    disposed = False
    for pass_idx in (1, 2):
        if os.path.exists(paths.stop_flag()):
            logger.info("开机早期压制收到停止标记，提前结束")
            return True
        deep = detect.scan(deep=True)
        need, reason = components.needs_disposal(cfg, deep)
        logger.info("开机早期扫描 #%d: need=%s (%s) %s", pass_idx, need, reason or "无命中", deep.summary())
        if need:
            with _chain_lock:
                fixer.run_chain(cfg, deep)
            disposed = True
        if pass_idx == 1:
            if _sleep_interruptible(10.0):
                return True
    logger.info("开机早期压制完成 disposed=%s", disposed)
    return True


def run_boot_watch(cfg, stop_event=None, auto_reload: bool = False) -> str:
    """开机 SYSTEM 常驻底层守卫（ONSTART 用）：
    - 使用独立互斥锁 Global\\SeewoGuardian_sysboot，绝不阻塞登录后的交互式托盘实例；
    - 当交互式管理员实例持有 Global\\SeewoGuardian_watch 时自动静默让位；
    - 严格按用户勾选的组件执行压制，并在 config.ini 更新后自动热加载。
    """
    logger = log.get()
    mutex = _create_named_mutex(SYSBOOT_MUTEX_NAME)
    if mutex is None:
        logger.info("开机 SYSTEM 守卫已在运行，本实例退出")
        return "already-running"

    logger.info("开机 SYSTEM 底层守卫启动 mode=%s scope=%s admin=%s",
                cfg.as_mode(), components.describe_scope(cfg), win32.is_admin())
    last_mtime = _config_mtime()
    last_sig = components.enabled_signature(cfg)
    need_deep = True
    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                return "stopped"
            if os.path.exists(paths.stop_flag()):
                logger.info("开机 SYSTEM 底层守卫收到停止标记，退出")
                return "stopped"

            if auto_reload:
                changed, last_mtime = config.reload_if_changed(cfg, last_mtime)
                if changed:
                    logger.info("SYSTEM 守卫热加载配置: mode=%s scope=%s",
                                cfg.as_mode(), components.describe_scope(cfg))
                    need_deep = True

            if is_watch_running():
                # 登录后的交互式守护已在运行，静默让位避免重复处置
                if _sleep_interruptible(5.0, stop_event=stop_event):
                    return "stopped"
                continue

            cur_sig = components.enabled_signature(cfg)
            if cur_sig != last_sig:
                last_sig = cur_sig
                need_deep = True

            mode = cfg.as_mode()
            if mode == "Preemptive":
                do_deep = need_deep and components.is_enabled(cfg, "self_defense")
                snap = detect.scan(deep=do_deep)
                need_deep = False
                need, reason = components.needs_disposal(cfg, snap)
                if need:
                    with _chain_lock:
                        deep = snap if do_deep else detect.scan(deep=True)
                        logger.info("SYSTEM 底层守卫触发压制（%s）: %s", reason, deep.summary())
                        fixer.run_chain(cfg, deep)

            interval = max(3, cfg.as_int("PollWhenPreemptive"))
            if _sleep_interruptible(interval, stop_event=stop_event):
                return "stopped"
    finally:
        win32.close_handle(mutex)


def run_once_detailed(cfg, dry_run=False, force=False, on_step=None):
    """返回 (results|None, summary_text, ctx|None, snap)。"""
    snap = detect.scan(deep=True)
    logger = log.get()
    logger.info("单次扫描 (scope=%s): %s", components.describe_scope(cfg), snap.summary())

    if not components.enabled_keys(cfg) and not cfg.as_bool("IpcUnlock"):
        return None, "未勾选任何屏蔽组件（请在「组件」页勾选需要屏蔽的希沃组件）", None, snap

    if not force:
        need, _reason = components.needs_disposal(cfg, snap)
        if not need:
            return None, "没有需要处理的对象（当前所选组件未触发）", None, snap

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


def watch(cfg, stop_event=None, on_snapshot=None, on_disposal=None, auto_reload: bool = False):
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
    logger.info("守护启动 v%s mode=%s scope=%s poll=%ss admin=%s data=%s",
                __version__, cfg.as_mode(), components.describe_scope(cfg),
                cfg.as_int("PollWhenPreemptive") if cfg.as_mode() == "Preemptive" else cfg.as_int("PollSeconds"),
                win32.is_admin(), paths.data_dir())

    idle = 0
    last_mtime = _config_mtime()
    last_sig = components.enabled_signature(cfg)
    need_deep = True
    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                logger.info("收到线程停止信号，退出")
                return "stopped"
            if os.path.exists(paths.stop_flag()):
                _clear_stop_flag()
                logger.info("收到停止标记，退出")
                return "stopped"

            if auto_reload:
                changed, last_mtime = config.reload_if_changed(cfg, last_mtime)
                if changed:
                    logger.info("守护进程热加载配置: mode=%s scope=%s",
                                cfg.as_mode(), components.describe_scope(cfg))
                    need_deep = True

            cur_sig = components.enabled_signature(cfg)
            if cur_sig != last_sig:
                last_sig = cur_sig
                need_deep = True

            mode = cfg.as_mode()
            # 仅在勾选自保护驱动组件且首轮/配置变更时做深度探测，避免无谓拉起 fltmc
            do_deep = need_deep and mode == "Preemptive" and components.is_enabled(cfg, "self_defense")
            snap = detect.scan(deep=do_deep)
            need_deep = False
            if on_snapshot:
                try:
                    on_snapshot(snap)
                except Exception:
                    pass

            need, reason = components.needs_disposal(cfg, snap)

            if need:
                with _chain_lock:
                    only_window = (components.enabled_keys(cfg) == {"lockscreen"})
                    deep = snap if (only_window or do_deep) else detect.scan(deep=True)
                    logger.info("触发处置（%s）: %s", reason, deep.summary())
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
