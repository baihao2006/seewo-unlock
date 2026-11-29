# -*- coding: utf-8 -*-
"""系统托盘图标（可选功能，依赖 pystray + Pillow；异步执行回调防卡顿）。"""
import os
import threading
import time

from . import daemon, detect, log, paths, persist, win32


def available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except Exception:
        return False


_icon_cache = {}


def _image(status=None):
    if status in _icon_cache:
        return _icon_cache[status]
    try:
        from .ui.icon import build_icon_image
        img = build_icon_image(size=64, status=status)
    except Exception:
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (64, 64), (14, 24, 46, 255))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((6, 6, 58, 58), radius=14, outline=(56, 189, 248, 255), width=3)
    _icon_cache[status] = img
    return img


def status_text() -> str:
    snap = detect.scan(deep=True)
    auto = persist.autostart_status()
    logon, boot = auto["logon"], auto["boot"]
    lines = [
        f"管理员: {'是' if snap.is_admin else '否'}",
        f"锁屏窗: {len(snap.lock_windows)}",
    ]
    lines += ["  " + w.describe() for w in snap.lock_windows]
    lines.append("希沃进程: " + (", ".join(n for _, n in snap.seewo_procs) or "无"))
    lines.append("minifilter: " + (", ".join(snap.filters) or "无"))
    lines.append("服务: " + (", ".join(snap.services) or "无"))
    lines.append("驱动: " + (", ".join(snap.drivers) or "无"))
    lines.append(f"计划任务: ONSTART={'已装' if boot else '未装'} / ONLOGON={'已装' if logon else '未装'}")
    lines.append(f"系统启动项(Run): HKLM={'已启用' if auto['run_hklm'] else '未设置'} / HKCU={'已启用' if auto['run_hkcu'] else '未设置'}")
    lines.append("日志: " + paths.log_file())
    return "\n".join(lines)


def _bg(fn):
    threading.Thread(target=fn, daemon=True, name="tray-action").start()


class TrayController:
    """与 Liquid Glass 主窗口同步联动的非阻塞托盘控制器。"""

    def __init__(self, cfg, on_open=None, on_fix=None, on_quit=None):
        self.cfg = cfg
        self.on_open = on_open
        self.on_fix = on_fix
        self.on_quit = on_quit
        self.icon = None
        self.running = False
        self._status = None

    def start(self):
        if self.running:
            return
        import pystray
        from pystray import Menu, MenuItem

        def do_open(_icon, _item):
            if self.on_open:
                self.on_open()

        def do_fix(_icon, _item):
            if self.on_fix:
                self.on_fix()
            else:
                _bg(lambda: daemon.run_once(self.cfg, dry_run=False, force=True))

        def do_status(_icon, _item):
            _bg(lambda: win32.message_box(status_text(), "SeewoUnlock 状态"))

        def do_install(_icon, _item):
            def _job():
                exe = persist.copy_self()
                ok, msg = persist.install_detailed(exe, self.cfg)
                win32.message_box(msg, "SeewoUnlock")
            _bg(_job)

        def do_uninstall(_icon, _item):
            def _job():
                ok = persist.uninstall()
                persist.remove_legacy_autorun()
                win32.message_box("开机自启: " + ("已移除" if ok else "移除失败"), "SeewoUnlock")
            _bg(_job)

        def do_open_dir(_icon, _item):
            try:
                os.startfile(paths.data_dir())
            except Exception:
                pass

        def do_quit(_icon, _item):
            if self.on_quit:
                self.on_quit()
            else:
                self.stop()

        menu = Menu(
            MenuItem("打开控制台", do_open, default=True),
            MenuItem("立即处置", do_fix),
            MenuItem("查看状态", do_status),
            Menu.SEPARATOR,
            MenuItem("安装开机自启", do_install),
            MenuItem("移除开机自启", do_uninstall),
            MenuItem("打开数据目录", do_open_dir),
            Menu.SEPARATOR,
            MenuItem("退出程序", do_quit),
        )
        self.icon = pystray.Icon("SeewoUnlock", _image("safe"), "SeewoUnlock · 希沃解锁", menu)
        self._status = "safe"
        self.running = True

        def _launch_when_shell_ready():
            # 开机登录瞬间资源管理器任务栏可能尚未初始化，等待 Shell_TrayWnd 就绪再挂载托盘
            deadline = time.monotonic() + 20.0
            while self.running and time.monotonic() < deadline:
                if win32.find_window("Shell_TrayWnd"):
                    break
                time.sleep(0.5)
            if not self.running or self.icon is None:
                return
            try:
                self.icon.run_detached()
                log.get().info("托盘控制器已启动 (detached)")
            except Exception as e:  # noqa: BLE001
                log.get().warning("托盘挂载失败: %s", e)
                self.running = False

        if win32.find_window("Shell_TrayWnd"):
            self.icon.run_detached()
            log.get().info("托盘控制器已启动 (detached)")
        else:
            threading.Thread(target=_launch_when_shell_ready, daemon=True, name="tray-wait").start()

    def set_status(self, status: str):
        if not self.running or self.icon is None or status == self._status:
            return
        self._status = status
        try:
            self.icon.icon = _image(status)
        except Exception:
            pass

    def stop(self):
        if not self.running:
            return
        self.running = False
        try:
            if self.icon is not None:
                self.icon.stop()
        except Exception:
            pass


def run(cfg):
    """独立无主窗口模式：阻塞运行托盘 + 内置守护线程；返回后进程退出。"""
    import pystray
    from pystray import Menu, MenuItem

    stop_event = threading.Event()

    def do_status(_icon, _item):
        _bg(lambda: win32.message_box(status_text(), "SeewoUnlock 状态"))

    def do_fix(_icon, _item):
        def _job():
            _results, text = daemon.run_once(cfg, dry_run=False, force=True)
            win32.message_box(text or "没有需要处理的对象", "立即处置结果")
        _bg(_job)

    def do_install(_icon, _item):
        def _job():
            exe = persist.copy_self()
            _ok, msg = persist.install_detailed(exe, cfg)
            win32.message_box(msg, "SeewoUnlock")
        _bg(_job)

    def do_uninstall(_icon, _item):
        def _job():
            ok = persist.uninstall()
            persist.remove_legacy_autorun()
            win32.message_box("开机自启: " + ("已移除" if ok else "移除失败"), "SeewoUnlock")
        _bg(_job)

    def do_open_log(_icon, _item):
        try:
            os.startfile(paths.data_dir())
        except Exception:
            pass

    def do_quit(icon, _item):
        stop_event.set()
        icon.stop()

    menu = Menu(
        MenuItem("状态", do_status, default=True),
        MenuItem("立即处置", do_fix),
        Menu.SEPARATOR,
        MenuItem("安装开机自启", do_install),
        MenuItem("移除开机自启", do_uninstall),
        MenuItem("打开数据目录", do_open_log),
        Menu.SEPARATOR,
        MenuItem("退出", do_quit),
    )
    icon = pystray.Icon("SeewoUnlock", _image("safe"), "SeewoUnlock · 希沃解锁", menu)

    t = threading.Thread(
        target=daemon.watch,
        args=(cfg,),
        kwargs={"stop_event": stop_event},
        daemon=True,
        name="watch",
    )
    t.start()
    log.get().info("独立托盘已启动")
    icon.run()


def start_background_watch(cfg):
    """无托盘模式下的后台线程（供测试用）。"""
    t = threading.Thread(target=daemon.watch, args=(cfg,), daemon=True, name="watch")
    t.start()
    return t
