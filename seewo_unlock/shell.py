# -*- coding: utf-8 -*-
"""sc / fltmc / schtasks / taskkill 统一执行器（隐藏窗口 + 超时 + 中文解码）。"""
import locale
import subprocess

CREATE_NO_WINDOW = 0x08000000

try:
    ENC = locale.getpreferredencoding(False) or "mbcs"
except Exception:
    ENC = "mbcs"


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
                      p.stdout.decode(ENC, "replace"),
                      p.stderr.decode(ENC, "replace"))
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
