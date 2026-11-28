# -*- coding: utf-8 -*-
"""命令行入口。"""
import argparse
import os
import subprocess
import sys

from . import (config, daemon, detect, elevate, log, paths, persist, tray,
               win32, __version__)


def _has_console() -> bool:
    try:
        return bool(win32.kernel32.GetConsoleWindow())
    except Exception:
        return False


def _out(text=""):
    try:
        if sys.stdout:
            print(text)
    except Exception:
        pass


def _build_parser():
    p = argparse.ArgumentParser(
        prog="SeewoUnlock",
        description="希沃管家锁屏常驻处置工具（检测锁屏窗 → 拆内核保护 → 断守护 → 杀进程 → 窗口兜底）",
        add_help=True)
    p.add_argument("--version", action="store_true", help="显示版本")
    p.add_argument("-w", "--watch", action="store_true", help="前台常驻（无托盘，计划任务用）")
    p.add_argument("-t", "--tray", action="store_true", help="常驻 + 托盘（默认行为）")
    p.add_argument("-o", "--once", action="store_true", help="处置一次后退出")
    p.add_argument("-s", "--status", action="store_true", help="打印当前状态")
    p.add_argument("--install", action="store_true", help="安装开机自启并后台运行")
    p.add_argument("--uninstall", action="store_true", help="移除开机自启并停止")
    p.add_argument("--stop", action="store_true", help="让常驻进程退出")
    p.add_argument("--dry-run", "--dry", dest="dry_run", action="store_true",
                   help="只打印将要执行的动作")
    p.add_argument("-f", "--force", action="store_true", help="无视'当前没有锁屏'的判断")
    p.add_argument("--unlock-ipc", action="store_true", help="尝试通过 Electron CDP IPC 解锁")
    p.add_argument("--no-elevate", action="store_true", help="不自动提权")
    p.add_argument("--no-ui", action="store_true",
                   help="不弹窗（windowed exe 里 --status 默认弹 MessageBox，脚本调用时加它）")
    p.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    win32.attach_console()

    args = _build_parser().parse_args(argv)
    cfg = config.load()
    log.setup(cfg.as_int("LogMaxKB"))
    logger = log.get()

    if args.version:
        _out(f"SeewoUnlock v{__version__}")
        return 0

    if args.status:
        return cmd_status(no_ui=args.no_ui)

    if args.stop:
        try:
            with open(paths.stop_flag(), "w", encoding="utf-8") as f:
                f.write("stop")
        except Exception as e:  # noqa: BLE001
            logger.error("写停止标记失败: %s", e)
        _out("已请求停止守护进程。")
        return 0

    if args.unlock_ipc:
        cfg["IpcUnlock"] = 1
        args.once = True

    privileged = args.install or args.uninstall or args.once or args.watch or args.tray         or not any([args.install, args.uninstall, args.once, args.watch, args.tray])

    if privileged and not args.dry_run and not args.no_elevate:
        if not elevate.ensure_admin(argv, dry_run=args.dry_run):
            return 0

    logger.info("启动: argv=%s admin=%s", argv, win32.is_admin())

    if args.uninstall:
        ok = persist.uninstall()
        removed = persist.remove_legacy_autorun()
        try:
            with open(paths.stop_flag(), "w", encoding="utf-8") as f:
                f.write("stop")
        except Exception:
            pass
        _out(f"移除自启: {ok}；清理旧自启项: {removed or '无'}")
        return 0 if ok else 2

    if args.install:
        exe = persist.copy_self()
        ok = persist.install(exe)
        config.save(cfg)
        _out(f"安装自启: {ok}")
        _out(f"程序副本: {exe}")
        _out(f"配置目录: {paths.data_dir()}")
        _spawn_background(exe)
        return 0 if ok else 2

    if args.once or args.dry_run:
        results, text = daemon.run_once(cfg, dry_run=args.dry_run, force=args.force)
        if results is None:
            _out(text)
            if not args.no_ui and not _has_console():
                win32.message_box(text, "SeewoUnlock")
            return 0
        _out(text)
        if args.dry_run:
            _out("结果: dry-run 完成（未做任何修改）")
        if not args.no_ui and not _has_console():
            win32.message_box(text, "SeewoUnlock 处置结果")
        return 0 if all(v for v in results.values() if v is not None) else 1

    if args.watch:
        reason = daemon.watch(cfg)
        _out(f"守护退出: {reason}")
        return 0

    # 默认：托盘 + 守护
    if cfg.as_bool("TrayOnStart") and tray.available():
        tray.run(cfg)
        return 0

    _out("未安装 pystray/Pillow，退化为无托盘常驻。")
    reason = daemon.watch(cfg)
    _out(f"守护退出: {reason}")
    return 0


def cmd_status(no_ui=False) -> int:
    snap = detect.scan(deep=True)
    lines = [
        f"SeewoUnlock v{__version__}",
        f"管理员: {'是' if snap.is_admin else '否（fltmc/服务操作需要管理员）'}",
        f"数据目录: {paths.data_dir()}",
        f"配置: {paths.config_file()}",
        f"锁屏窗: {len(snap.lock_windows)}",
    ]
    lines += ["  " + w.describe() for w in snap.lock_windows]
    lines.append("希沃进程: " + (", ".join(f"{n}({p})" for p, n in snap.seewo_procs) or "无"))
    lines.append("minifilter: " + (", ".join(snap.filters) or "无"))
    lines.append("服务: " + (", ".join(snap.services) or "无"))
    lines.append("驱动: " + (", ".join(snap.drivers) or "无"))
    lines.append("计划任务: " + ("已安装" if persist.query().strip() else "未安装"))
    try:
        with open(paths.status_file(), "r", encoding="utf-8") as f:
            lines.append("--- 上次结果 ---")
            lines.append(f.read().strip())
    except Exception:
        pass

    text = "\n".join(lines)
    _out(text)
    try:
        with open(paths.status_file(), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except Exception:
        pass
    if not no_ui and not _has_console():
        win32.message_box(text, "SeewoUnlock 状态")
    return 0


def _spawn_background(exe):
    """安装后立刻后台拉起来（脱离当前控制台）。"""
    try:
        if not getattr(sys, "frozen", False):
            script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "unlock.py"))
            subprocess.Popen([sys.executable, script, "--watch"],
                             creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS|NEW_PROCESS_GROUP
            return
        subprocess.Popen([exe, "--watch"],
                         creationflags=0x00000008 | 0x00000200)
    except Exception as e:  # noqa: BLE001
        log.get().warning("后台启动失败: %s", e)
