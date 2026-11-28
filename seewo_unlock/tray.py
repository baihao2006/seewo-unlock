# -*- coding: utf-8 -*-
"""托盘图标（可选功能，依赖 pystray + Pillow；导入失败时自动退化为无托盘）。"""
import os
import threading

from . import config, daemon, detect, log, paths, persist, win32


def available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image, ImageDraw  # noqa: F401
        return True
    except Exception:
        return False


def _image():
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (64, 64), "black")
    d = ImageDraw.Draw(img)
    d.rectangle((32, 0, 64, 32), fill="white")
    d.rectangle((0, 32, 32, 64), fill="white")
    d.rectangle((24, 24, 40, 40), fill=(0, 128, 255))
    return img


def status_text() -> str:
    snap = detect.scan(deep=True)
    lines = [
        f"管理员: {'是' if snap.is_admin else '否'}",
        f"锁屏窗: {len(snap.lock_windows)}",
    ]
    lines += ["  " + w.describe() for w in snap.lock_windows]
    lines.append("希沃进程: " + (", ".join(n for _, n in snap.seewo_procs) or "无"))
    lines.append("minifilter: " + (", ".join(snap.filters) or "无"))
    lines.append("服务: " + (", ".join(snap.services) or "无"))
    lines.append("驱动: " + (", ".join(snap.drivers) or "无"))
    lines.append("计划任务: " + ("已安装" if persist.query().strip() else "未安装"))
    lines.append("日志: " + paths.log_file())
    return "\n".join(lines)


def run(cfg):
    """阻塞运行托盘；返回后进程退出。"""
    import pystray
    from pystray import Menu, MenuItem

    def do_status(icon, item):
        win32.message_box(status_text(), "SeewoUnlock 状态")

    def do_fix(icon, item):
        results, text = daemon.run_once(cfg, dry_run=False, force=True)
        win32.message_box(text or "没有需要处理的对象", "立即处置结果")

    def do_install(icon, item):
        exe = persist.copy_self()
        ok = persist.install(exe)
        win32.message_box("开机自启: " + ("安装成功" if ok else "安装失败，请用管理员重试"), "SeewoUnlock")

    def do_uninstall(icon, item):
        ok = persist.uninstall()
        persist.remove_legacy_autorun()
        win32.message_box("开机自启: " + ("已移除" if ok else "移除失败"), "SeewoUnlock")

    def do_open_log(icon, item):
        try:
            os.startfile(paths.data_dir())
        except Exception:
            pass

    def do_quit(icon, item):
        try:
            with open(paths.stop_flag(), "w", encoding="utf-8") as f:
                f.write("stop")
        except Exception:
            pass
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
    icon = pystray.Icon("SeewoUnlock", _image(), "希沃解锁", menu)

    t = threading.Thread(target=daemon.watch, args=(cfg,), daemon=True, name="watch")
    t.start()
    log.get().info("托盘已启动")
    icon.run()


def start_background_watch(cfg):
    """无托盘模式下的后台线程（供 --tray-less 或测试用）。"""
    t = threading.Thread(target=daemon.watch, args=(cfg,), daemon=True, name="watch")
    t.start()
    return t
