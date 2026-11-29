# -*- coding: utf-8 -*-
"""sc / fltmc / schtasks / taskkill 统一执行器（隐藏窗口 + 超时 + Windows 代码页安全解码）。"""
import subprocess

from . import win32

CREATE_NO_WINDOW = 0x08000000


def decode_console_bytes(data: bytes) -> str:
    """将 Windows 系统命令输出解码为 Unicode，避免 Python UTF-8 模式下中文 CP936 乱码。"""
    if not data:
        return ""
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")

    oem_enc = win32.oem_encoding()
    ansi_enc = win32.ansi_encoding()

    # Windows 原生控制台工具（sc/fltmc/schtasks/taskkill）在 CREATE_NO_WINDOW 管道下
    # 始终使用系统 OEM/ANSI 代码页（简体中文为 CP936 / gb18030，UTF-8 Beta 系统为 utf-8）。
    order = []
    for enc in (oem_enc, ansi_enc, "utf-8", "gb18030"):
        if enc and enc not in order:
            order.append(enc)

    for enc in order:
        try:
            return data.decode(enc, "strict")
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode(order[0], "replace")


class Result:
    __slots__ = ("args", "code", "out", "err", "timeout")

    def __init__(self, args, code=-1, out="", err="", timeout=False):
        self.args = args
        self.code = code
        self.out = out
        self.err = err
        self.timeout = timeout

    @property
    def ok(self):
        return self.code == 0

    def text(self):
        s = (self.out + " " + self.err).strip().replace("\r", " ").replace("\n", " ")
        return s[:400] + ("…" if len(s) > 400 else "")

    def __str__(self):
        return f"exit={self.code}{'(timeout)' if self.timeout else ''} :: {self.text()}"


def run(args, timeout=20):
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW)
        return Result(args, p.returncode,
                      decode_console_bytes(p.stdout),
                      decode_console_bytes(p.stderr))
    except subprocess.TimeoutExpired:
        return Result(args, -1, "", "timeout", timeout=True)
    except FileNotFoundError as e:
        return Result(args, -1, "", f"not found: {e}")
    except Exception as e:  # noqa: BLE001
        return Result(args, -1, "", f"{type(e).__name__}: {e}")


def sc(*args, timeout=20):
    return run(["sc.exe"] + list(args), timeout=timeout)


def fltmc(*args, timeout=20):
    return run(["fltmc.exe"] + list(args), timeout=timeout)


def schtasks(*args, timeout=30):
    return run(["schtasks.exe"] + list(args), timeout=timeout)


def taskkill(pid, timeout=15):
    return run(["taskkill.exe", "/F", "/PID", str(pid)], timeout=timeout)
