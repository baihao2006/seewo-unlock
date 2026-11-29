# -*- coding: utf-8 -*-
"""命令行入口。"""
import argparse
import os
import subprocess
import sys
import time

from . import (components, config, daemon, detect, elevate, log, paths, persist,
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
        description="希沃管家锁屏常驻处置工具（Liquid Glass 控制中心 · 检测 → 卸内核保护 → 断守护 → 杀进程 → 窗口兜底）",
        add_help=True)
    p.add_argument("--version", action="store_true", help="显示版本")
    p.add_argument("-w", "--watch", action="store_true", help="无界面后台常驻（计划任务用）")
    p.add_argument("--boot", action="store_true", help="开机早期压制后退出")
    p.add_argument("--boot-watch", action="store_true", help="开机 SYSTEM 底层常驻守卫（ONSTART 任务用）")
    p.add_argument("--autostart", action="store_true", help="Windows 注册表 Run 启动项入口（协同计划任务去重）")
    p.add_argument("-t", "--tray", action="store_true", help="仅托盘 + 常驻（不打开主窗口）")
    p.add_argument("--ui", action="store_true", help="打开 Liquid Glass 控制中心（默认行为）")
    p.add_argument("--minimized", action="store_true", help="启动后隐藏主窗口到系统托盘")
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


def _prompt_non_admin_gui(argv: list[str]) -> str:
    """非管理员启动图形界面时弹窗提示，并允许一键以管理员身份重启。

    返回：
      - "relaunched": 用户确认并成功发起 UAC 提权重启，当前进程应退出
      - "continue":   用户选择继续普通权限（或提权再次被取消）
    """
    msg = (
        "当前未以管理员身份启动 SeewoUnlock。\n\n"
        "缺少管理员权限将导致部分核心功能受限：\n"
        "• 无法屏蔽希沃高权限全屏锁屏窗口（uiAccess）\n"
        "• 无法卸载自保护驱动、停用希沃服务或结束受保护进程\n"
        "• 无法安装免 UAC 管理员开机自启或写入系统配置目录\n\n"
        "是否立即以管理员身份重新启动？"
    )
    flags = win32.MB_YESNO | win32.MB_ICONWARNING | win32.MB_SETFOREGROUND | win32.MB_TOPMOST
    rc = win32.message_box(msg, "SeewoUnlock - 权限提示", flags)
    if rc == win32.IDYES:
        relaunch_args = [a for a in argv if a not in ("--no-elevate", "--elevated")]
        if elevate.relaunch_as_admin(relaunch_args):
            return "relaunched"
    return "continue"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    win32.enable_dpi_awareness()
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

    is_gui_launch = args.ui or not any([
        args.install, args.uninstall, args.once, args.watch,
        args.boot, args.boot_watch, args.autostart, args.tray, args.dry_run,
    ])
    privileged = (
        args.install or args.uninstall or args.once or args.watch
        or args.boot or args.boot_watch or args.tray or is_gui_launch
    )

    if privileged and not args.dry_run and not args.no_elevate:
        elev_state = elevate.try_elevate(argv)
        if elev_state == "relaunched":
            return 0
        if elev_state in ("cancelled", "already_tried"):
            if not is_gui_launch:
                msg = "需要管理员权限才能执行该操作（UAC 已取消或提权未生效）。"
                _out(msg)
                if not args.no_ui and not _has_console():
                    win32.message_box(msg, "SeewoUnlock")
                return 2
            # GUI 模式在提权被拒绝时以受限只读模式打开，方便用户在界面里看状态或重试提权
            logger.warning("提权未生效（%s），以普通权限进入 UI", elev_state)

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
        ok, detail = persist.install_detailed(exe, cfg)
        config.save(cfg)
        _out(f"安装自启: {ok} ({detail})")
        _out(f"程序副本: {exe}")
        _out(f"配置目录: {paths.data_dir()}")
        if ok:
            _spawn_background(exe, cfg)
        return 0 if ok else 2

    if args.boot:
        ok = daemon.run_boot_sweep(cfg)
        return 0 if ok else 1

    if args.boot_watch:
        reason = daemon.run_boot_watch(cfg, auto_reload=True)
        _out(f"SYSTEM 守卫退出: {reason}")
        return 0

    if args.autostart:
        # 注册表 Run 入口：等待最多 5 秒让计划任务免 UAC 管理员实例抢先就位；若已启动则静默退出，否则兜底拉起托盘
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if daemon.is_ui_running() or daemon.is_watch_running():
                logger.info("检测到常驻实例已由计划任务启动，Run 入口正常退出")
                return 0
            time.sleep(0.4)
        logger.info("未检测到计划任务常驻实例，由 Run 入口兜底启动托盘守护")
        args.minimized = True
        args.ui = True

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
        reason = daemon.watch(cfg, auto_reload=True)
        _out(f"守护退出: {reason}")
        return 0

    if args.tray:
        from . import tray
        if tray.available():
            tray.run(cfg)
            return 0
        _out("未安装 pystray/Pillow，退化为无托盘常驻。")
        reason = daemon.watch(cfg, auto_reload=True)
        _out(f"守护退出: {reason}")
        return 0

    # 默认：Liquid Glass 桌面控制中心（单实例防重复托盘图标）
    if not args.no_ui:
        if daemon.is_ui_running():
            if not args.minimized:
                daemon.signal_show_ui()
                logger.info("检测到已有控制中心运行，已发送唤醒信号")
            return 0
        admin_warned = False
        if not win32.is_admin() and not args.minimized:
            logger.warning("非管理员启动控制中心，弹出权限提示框")
            if _prompt_non_admin_gui(argv) == "relaunched":
                return 0
            admin_warned = True
        from . import tray, ui
        if ui.available():
            use_tray = cfg.as_bool("TrayOnStart") and tray.available()
            if args.minimized and not use_tray:
                reason = daemon.watch(cfg, auto_reload=True)
                _out(f"守护退出: {reason}")
                return 0
            ui.run_app(
                cfg,
                start_watch=True,
                start_hidden=args.minimized,
                with_tray=use_tray,
                admin_warned=admin_warned,
            )
            return 0

    from . import tray
    if cfg.as_bool("TrayOnStart") and tray.available():
        tray.run(cfg)
        return 0

    if not cfg.as_bool("TrayOnStart"):
        _out("配置 TrayOnStart=0，以无界面常驻模式运行。")
    else:
        _out("UI/托盘组件不可用，退化为无界面常驻模式。")
    reason = daemon.watch(cfg, auto_reload=True)
    _out(f"守护退出: {reason}")
    return 0


def cmd_status(no_ui=False) -> int:
    cfg = config.load()
    snap = detect.scan(deep=True)
    auto = persist.autostart_status()
    logon, boot = auto["logon"], auto["boot"]
    run_hklm, run_hkcu = auto["run_hklm"], auto["run_hkcu"]
    enabled_names = [c.title for c in components.COMPONENTS if components.is_enabled(cfg, c.key)]
    lines = [
        f"SeewoUnlock v{__version__}",
        f"管理员: {'是' if snap.is_admin else '否（fltmc/服务操作需要管理员）'}",
        f"运行模式: {cfg.as_mode()} | 屏蔽策略: {components.describe_scope(cfg)}",
        "已选屏蔽组件: " + ("、".join(enabled_names) if enabled_names else "无"),
        f"数据目录: {paths.data_dir()}",
        f"配置: {paths.config_file()}",
        f"锁屏窗: {len(snap.lock_windows)}",
    ]
    lines += ["  " + w.describe() for w in snap.lock_windows]
    lines.append("希沃进程: " + (", ".join(f"{n}({p})" for p, n in snap.seewo_procs) or "无"))
    lines.append("minifilter: " + (", ".join(snap.filters) or "无"))
    lines.append("服务: " + (", ".join(snap.services) or "无"))
    lines.append("驱动: " + (", ".join(snap.drivers) or "无"))
    lines.append(f"计划任务: ONSTART={'已安装' if boot else '未安装'} / ONLOGON={'已安装' if logon else '未安装'}")
    lines.append(f"系统启动项(Run): HKLM={'已启用' if run_hklm else '未设置'} / HKCU={'已启用' if run_hkcu else '未设置'}")

    snapshot_text = "\n".join(lines)
    display_lines = list(lines)
    try:
        with open(paths.report_file(), "r", encoding="utf-8-sig") as f:
            last_report = f.read().strip()
        if last_report:
            display_lines.append("--- 上次处置结果 ---")
            display_lines.append(last_report)
    except Exception:
        pass

    text = "\n".join(display_lines)
    _out(text)
    try:
        with open(paths.status_file(), "w", encoding="utf-8-sig") as f:
            f.write(snapshot_text + "\n")
    except Exception:
        pass
    if not no_ui and not _has_console():
        win32.message_box(text, "SeewoUnlock 状态")
    return 0


def _spawn_background(exe, cfg=None):
    """安装后立刻后台拉起（启用托盘时与登录自启一致，避免重复图标）。"""
    if daemon.is_ui_running() or daemon.is_external_watch_running():
        return
    use_tray = cfg.as_bool("TrayOnStart") if cfg is not None else True
    launch_args = ["--ui", "--minimized", "--no-elevate"] if use_tray else ["--watch", "--no-elevate"]
    try:
        if not getattr(sys, "frozen", False):
            script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "unlock.py"))
            py = sys.executable
            pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
            if os.path.isfile(pyw):
                py = pyw
            subprocess.Popen(
                [py, script] + launch_args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS|NEW_PROCESS_GROUP
            )
            return
        subprocess.Popen(
            [exe] + launch_args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=0x00000008 | 0x00000200,
        )
    except Exception as e:  # noqa: BLE001
        log.get().warning("后台启动失败: %s", e)
