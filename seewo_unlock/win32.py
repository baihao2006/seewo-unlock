# -*- coding: utf-8 -*-
"""最小 Win32 / DWM 封装（全部 ctypes，不依赖 pywin32）。"""
import ctypes
import ctypes.wintypes as wt
import os
import sys

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

# ---- 常量 ----
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000

PROCESS_TERMINATE = 0x0001
PROCESS_ALL_ACCESS = 0x1FFFFF        # 逆向发现：驱动 PreOp 对该值有放行分支

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

SW_HIDE = 0
SW_MINIMIZE = 6
SW_RESTORE = 9
WM_CLOSE = 0x0010

MB_OK = 0x00000000
MB_YESNO = 0x00000004
MB_ICONWARNING = 0x00000030
MB_SETFOREGROUND = 0x00010000
MB_TOPMOST = 0x00040000
IDYES = 6

TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


# ---- 结构体 ----
class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wt.DWORD)]


class MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", wt.LONG),
        ("dwFlags", wt.DWORD),
        ("szExeFile", wt.WCHAR * 260),
    ]


WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
MONITORENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HMONITOR, wt.HDC, ctypes.POINTER(RECT), wt.LPARAM)

# ---- 显式声明签名（避免 64 位下指针/返回值被截断）----
user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wt.BOOL
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wt.LONG
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
user32.SetWindowLongW.restype = wt.LONG
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.SetWindowPos.restype = wt.BOOL
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL
user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.MessageBoxW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.UINT]
user32.MessageBoxW.restype = ctypes.c_int
user32.EnumDisplayMonitors.argtypes = [wt.HDC, ctypes.c_void_p, MONITORENUMPROC, wt.LPARAM]
user32.EnumDisplayMonitors.restype = wt.BOOL
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wt.BOOL
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND

kernel32.GetCurrentProcess.argtypes = []
kernel32.GetCurrentProcess.restype = wt.HANDLE
kernel32.GetACP.argtypes = []
kernel32.GetACP.restype = wt.UINT
kernel32.GetOEMCP.argtypes = []
kernel32.GetOEMCP.restype = wt.UINT
kernel32.GetConsoleOutputCP.argtypes = []
kernel32.GetConsoleOutputCP.restype = wt.UINT
kernel32.LocalFree.argtypes = [ctypes.c_void_p]
kernel32.LocalFree.restype = wt.HLOCAL

advapi32.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
advapi32.OpenProcessToken.restype = wt.BOOL
advapi32.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
advapi32.GetTokenInformation.restype = wt.BOOL
advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.LPWSTR)]
advapi32.ConvertSidToStringSidW.restype = wt.BOOL

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
kernel32.TerminateProcess.restype = wt.BOOL
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.WaitForSingleObject.restype = wt.DWORD
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL
kernel32.AttachConsole.argtypes = [wt.DWORD]
kernel32.AttachConsole.restype = wt.BOOL
kernel32.GetConsoleWindow.argtypes = []
kernel32.GetConsoleWindow.restype = wt.HWND

shell32.IsUserAnAdmin.argtypes = []
shell32.IsUserAnAdmin.restype = wt.BOOL
shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
shell32.ShellExecuteW.restype = ctypes.c_void_p


# ---- 窗口 ----
def enum_windows():
    out = []

    def _cb(hwnd, lparam):
        out.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return out


def is_visible(hwnd) -> bool:
    return bool(user32.IsWindowVisible(hwnd))


def is_window(hwnd) -> bool:
    return bool(user32.IsWindow(hwnd))


def window_class(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.GetWindowTextW(hwnd, buf, n + 2)
    return buf.value


def window_rect(hwnd):
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right, r.bottom)


def ex_style(hwnd) -> int:
    return user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF


def window_pid(hwnd) -> int:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def set_window_pos(hwnd, x, y, cx, cy, flags) -> bool:
    return bool(user32.SetWindowPos(hwnd, None, x, y, cx, cy, flags))


def show_window(hwnd, cmd) -> bool:
    return bool(user32.ShowWindow(hwnd, cmd))


def post_close(hwnd) -> bool:
    return bool(user32.PostMessageW(hwnd, WM_CLOSE, 0, 0))


def find_window(cls_name: str, title: str | None = None) -> int:
    try:
        return int(user32.FindWindowW(cls_name, title) or 0)
    except Exception:
        return 0


def monitors():
    out = []

    def _cb(hmon, hdc, lprc, data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            m = mi.rcMonitor
            out.append((m.left, m.top, m.right, m.bottom))
        return True

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_cb), 0)
    return out


# ---- DPI 与 DWM 无边框窗口支持 ----
def enable_dpi_awareness():
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wt.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def get_hwnd_from_tk(tk_window) -> int:
    wid = tk_window.winfo_id()
    parent = user32.GetParent(wid)
    return int(parent or wid)


def setup_frameless_taskbar_window(hwnd: int):
    try:
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_MINIMIZEBOX | WS_SYSMENU)
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex = (ex | WS_EX_APPWINDOW) & (~WS_EX_TOOLWINDOW)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
        user32.SetWindowPos(
            hwnd, None, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
    except Exception:
        pass


def apply_dwm_attributes(hwnd: int, dark: bool = True, round_corners: bool = True,
                         border_rgb=None, extend_shadow: bool = True):
    try:
        dwmapi = ctypes.WinDLL("dwmapi")
        dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    except Exception:
        return

    try:
        val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass

    if round_corners:
        try:
            pref = ctypes.c_int(2)  # DWMWCP_ROUND
            dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
        except Exception:
            pass

    if border_rgb is not None:
        try:
            r, g, b = border_rgb
            colorref = ctypes.c_uint32((b << 16) | (g << 8) | r)
            dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(colorref), ctypes.sizeof(colorref))
        except Exception:
            pass

    if extend_shadow:
        try:
            dwmapi.DwmExtendFrameIntoClientArea.argtypes = [wt.HWND, ctypes.POINTER(MARGINS)]
            dwmapi.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
            margins = MARGINS(0, 0, 0, 1)
            dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        except Exception:
            pass


def minimize_window(hwnd: int):
    try:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    except Exception:
        pass


def restore_window(hwnd: int):
    try:
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


# ---- 进程 ----
def list_processes():
    """[(pid, exe_name), ...]"""
    out = []
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return out
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            out.append((pe.th32ProcessID, pe.szExeFile))
            ok = kernel32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        kernel32.CloseHandle(snap)
    return out


def open_process(pid, access):
    """-> (handle|None, last_error)"""
    h = kernel32.OpenProcess(access, False, pid)
    if not h:
        return None, ctypes.get_last_error()
    return h, 0


def terminate_process(handle) -> bool:
    return bool(kernel32.TerminateProcess(handle, 1))


def wait_for_single_object(handle, timeout_ms: int = 1500) -> int:
    try:
        return int(kernel32.WaitForSingleObject(handle, timeout_ms))
    except Exception:
        return -1


def close_handle(handle):
    try:
        kernel32.CloseHandle(handle)
    except Exception:
        pass


# ---- 杂项 ----
def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


def shell_execute_runas(exe, params, cwd=None) -> int:
    rc = shell32.ShellExecuteW(None, "runas", exe, params, cwd or os.path.dirname(exe), 1)
    return int(rc or 0)


def message_box(text, title="SeewoUnlock", flags=0x40) -> int:
    return user32.MessageBoxW(None, text, title, flags)


class _NullWriter:
    """windowed exe 里 sys.stdout 是 None，任何 print 都会炸；用它兜底。"""

    def write(self, *_a, **_k):
        return 0

    def flush(self):
        pass

    def isatty(self):
        return False

    def close(self):
        pass

    def writable(self):
        return True

    def readable(self):
        return False

    encoding = "utf-8"
    errors = "replace"


def _ensure_streams():
    if sys.stdout is None:
        sys.stdout = _NullWriter()
    if sys.stderr is None:
        sys.stderr = _NullWriter()


class _SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wt.DWORD)]


class _TOKEN_USER(ctypes.Structure):
    _fields_ = [("User", _SID_AND_ATTRIBUTES)]


def current_user_sid() -> str | None:
    """获取当前进程令牌的用户 SID（如 S-1-5-21-...），不受中文用户名或微软账户名影响。"""
    htok = wt.HANDLE()
    if not advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(htok)):
        return None
    try:
        sz = wt.DWORD(0)
        advapi32.GetTokenInformation(htok, 1, None, 0, ctypes.byref(sz))
        if not sz.value:
            return None
        buf = ctypes.create_string_buffer(sz.value)
        if not advapi32.GetTokenInformation(htok, 1, buf, sz.value, ctypes.byref(sz)):
            return None
        tu = ctypes.cast(buf, ctypes.POINTER(_TOKEN_USER)).contents
        sp = wt.LPWSTR()
        if not advapi32.ConvertSidToStringSidW(tu.User.Sid, ctypes.byref(sp)):
            return None
        try:
            return sp.value
        finally:
            kernel32.LocalFree(sp)
    except Exception:
        return None
    finally:
        close_handle(htok)


def codepage_to_encoding(cp: int) -> str:
    if cp == 65001:
        return "utf-8"
    if cp == 936:
        return "gb18030"
    if cp > 0:
        return f"cp{cp}"
    return "utf-8"


def oem_encoding() -> str:
    try:
        cp = int(kernel32.GetOEMCP() or kernel32.GetACP() or 0)
        if cp:
            return codepage_to_encoding(cp)
    except Exception:
        pass
    return "gb18030"


def ansi_encoding() -> str:
    try:
        cp = int(kernel32.GetACP() or 0)
        if cp:
            return codepage_to_encoding(cp)
    except Exception:
        pass
    return "gb18030"


def console_output_encoding() -> str:
    try:
        cp = int(kernel32.GetConsoleOutputCP() or kernel32.GetOEMCP() or kernel32.GetACP() or 0)
        if cp:
            return codepage_to_encoding(cp)
    except Exception:
        pass
    return "utf-8"


def attach_console():
    """把 --noconsole 的 exe 挂到父进程控制台，让 --status 等命令有输出。

    注意：PyInstaller onefile 会再 fork 一个子进程，子进程的父进程是 bootloader，
    没有控制台，所以 windowed 版本 AttachConsole 通常失败 —— 此时退化为
    "输出写日志 + MessageBox"，不会崩。
    """
    _ensure_streams()
    try:
        if kernel32.GetConsoleWindow():
            return True
        if not kernel32.AttachConsole(0xFFFFFFFF):  # ATTACH_PARENT_PROCESS
            return False
        enc = console_output_encoding()
        sys.stdout = open("CONOUT$", "w", encoding=enc, errors="replace", buffering=1)
        sys.stderr = open("CONOUT$", "w", encoding=enc, errors="replace", buffering=1)
        return True
    except Exception:
        _ensure_streams()
        return False
