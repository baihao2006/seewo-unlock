# -*- coding: utf-8 -*-
"""状态探测：锁屏窗 / 希沃进程 / minifilter / 服务 / 驱动。

判据来自逆向结论（见仓库上层 analysis/REPORT.md）：
  锁屏窗 = SeewoServiceAssistant.exe 里的 Electron BrowserWindow
           类名 Chrome_WidgetWin_1、标题空串、WS_EX_TOOLWINDOW/TOPMOST、逐显示器铺满
"""
import winreg

from . import shell, win32

# 希沃自家进程
PROCESS_NAMES = {
    "seewocore.exe", "seewoability.exe", "seewoserviceassistant.exe",
    "seewofreezeui.exe", "seewofreezeupdateassist.exe", "seewoproxylayerservice.exe",
    "otatool.exe", "driverservice.exe", "seewohugolauncher.exe",
}

# 自我保护 minifilter（ObRegisterCallbacks 剥 PROCESS_TERMINATE 的就是它）
FILTER_HINTS = ("seewo", "kelitelady", "swfreeze", "swfrz")

# 服务名 / ImagePath 关键字（管理代理 + 自保护驱动）
SERVICE_HINTS = ("seewo", "kelitelady", "swfreeze", "swfrz", "zorowall", "swzoro", "swace", "swbrook")

# 明确不动的：希沃白板 / EasiNote 等教学软件，以及自身服务名
SERVICE_EXCLUDE = ("easinote", "easiupdate", "easiagent", "easibrowser", "easilive",
                   "easiclass", "seewonote", "seewoboard", "seewoguardian", "seewounlock")


class LockWindow:
    __slots__ = ("hwnd", "pid", "proc", "cls", "title", "rect", "topmost", "toolwindow")

    def __init__(self, hwnd, pid, proc, cls, title, rect, topmost, toolwindow):
        self.hwnd = hwnd
        self.pid = pid
        self.proc = proc
        self.cls = cls
        self.title = title
        self.rect = rect
        self.topmost = topmost
        self.toolwindow = toolwindow

    def describe(self):
        l, t, r, b = self.rect
        return (f"hwnd=0x{self.hwnd:X} pid={self.pid} proc={self.proc} cls={self.cls} "
                f"title={self.title!r} rect=({l},{t})-({r},{b}) topmost={self.topmost} tool={self.toolwindow}")


class Snapshot:
    __slots__ = ("lock_windows", "seewo_procs", "filters", "services", "drivers", "is_admin")

    def __init__(self):
        self.lock_windows = []
        self.seewo_procs = []      # [(pid, name)]
        self.filters = []
        self.services = []
        self.drivers = []
        self.is_admin = win32.is_admin()

    @property
    def has_lock(self):
        return len(self.lock_windows) > 0

    @property
    def has_activity(self):
        return bool(self.seewo_procs) or bool(self.filters)

    def summary(self):
        return (f"admin={self.is_admin} lockWindows={len(self.lock_windows)} "
                f"procs={[p[1] for p in self.seewo_procs]} filters={self.filters} "
                f"services={self.services} drivers={self.drivers}")


def _matches(text, hints):
    t = (text or "").lower()
    return any(h in t for h in hints)


matches = _matches


def _covers(rect, mons, tol=8):
    l, t, r, b = rect
    for (ml, mt, mr, mb) in mons:
        exact = abs(l - ml) <= tol and abs(t - mt) <= tol and abs(r - mr) <= tol and abs(b - mb) <= tol
        encloses = l <= ml + tol and t <= mt + tol and r >= mr - tol and b >= mb - tol
        if exact or encloses:
            return True
    return False


def list_filters_checked() -> tuple[bool, list[str]]:
    """返回 (query_ok, filter_names)，区分“确实无过滤器”与“fltmc 执行失败”。"""
    res = shell.fltmc("filters")
    names = []
    if res.timeout or not res.ok:
        return False, names
    in_table = False
    for raw in res.out.splitlines():
        line = raw.strip()
        if not line:
            continue
        if not in_table:
            if set(line.replace(" ", "")) <= {"-"} and "---" in line:
                in_table = True
            continue
        parts = line.split()
        if len(parts) >= 2:
            names.append(parts[0])
    return True, names


def list_filters():
    _ok, names = list_filters_checked()
    return names


def _scan_services(snap):
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services")
    except OSError:
        return
    try:
        i = 0
        while True:
            try:
                name = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            name_hit = _matches(name, SERVICE_HINTS)
            image = ""
            stype = 0
            try:
                with winreg.OpenKey(root, name) as k:
                    try:
                        image = str(winreg.QueryValueEx(k, "ImagePath")[0])
                    except OSError:
                        image = ""
                    try:
                        stype = int(winreg.QueryValueEx(k, "Type")[0])
                    except OSError:
                        stype = 0
            except OSError:
                continue
            if not name_hit and not _matches(image, SERVICE_HINTS):
                continue
            if _matches(name, SERVICE_EXCLUDE) or _matches(image, SERVICE_EXCLUDE):
                continue
            # 无 Type 值（如 SWAce 参数占位键）并非有效 SCM 服务或驱动，直接忽略
            if stype == 0:
                continue
            is_driver = bool(stype & 0x0F)
            (snap.drivers if is_driver else snap.services).append(name)
    finally:
        try:
            winreg.CloseKey(root)
        except Exception:
            pass


def scan(deep=False) -> Snapshot:
    snap = Snapshot()

    procs = win32.list_processes()
    by_pid = {pid: name for pid, name in procs}
    snap.seewo_procs = [(pid, name) for pid, name in procs if name.lower() in PROCESS_NAMES]

    mons = win32.monitors()
    for hwnd in win32.enum_windows():
        try:
            if not win32.is_visible(hwnd):
                continue
            cls = win32.window_class(hwnd)
            if "chromewidgetwin" not in cls.lower().replace("_", ""):
                continue
            rect = win32.window_rect(hwnd)
            if not rect:
                continue
            pid = win32.window_pid(hwnd)
            proc = by_pid.get(pid, "")
            ex = win32.ex_style(hwnd)
            topmost = bool(ex & win32.WS_EX_TOPMOST)
            tool = bool(ex & win32.WS_EX_TOOLWINDOW)
            title = win32.window_title(hwnd)
            fullscreen = _covers(rect, mons)

            # 强信号：归属进程就是希沃助手；弱信号：空标题 + 工具窗 + 置顶 + 覆盖整屏
            is_seewo = proc.lower() == "seewoserviceassistant.exe"
            if fullscreen and topmost and (is_seewo or (not title.strip() and tool)):
                snap.lock_windows.append(LockWindow(hwnd, pid, proc, cls, title, rect, topmost, tool))
        except Exception:
            continue

    if deep:
        snap.filters = [f for f in list_filters() if _matches(f, FILTER_HINTS)]
        _scan_services(snap)
    return snap
