# -*- coding: utf-8 -*-
"""运行期目录：ProgramData -> exe 目录 -> TEMP 依次降级。"""
import os
import sys

APP_NAME = "SeewoGuardian"
TASK_NAME = "SeewoGuardian"


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(os.path.join(__file__, "..", "..")))


def exe_path() -> str:
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    return os.path.abspath(os.path.join(app_dir(), "unlock.py"))


def _writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".w")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("1")
        os.remove(probe)
        return True
    except Exception:
        return False


_cached = None


def data_dir() -> str:
    global _cached
    if _cached:
        return _cached
    cands = [
        os.path.join(os.environ.get("ProgramData", r"C:ProgramData"), APP_NAME),
        os.path.join(app_dir(), "data"),
        os.path.join(os.environ.get("TEMP", "."), APP_NAME),
    ]
    for c in cands:
        if _writable(c):
            _cached = c
            return c
    _cached = os.environ.get("TEMP", ".")
    return _cached


def log_file() -> str:
    return os.path.join(data_dir(), "guardian.log")


def status_file() -> str:
    return os.path.join(data_dir(), "status.txt")


def config_file() -> str:
    return os.path.join(data_dir(), "config.ini")


def stop_flag() -> str:
    return os.path.join(data_dir(), "stop.flag")
