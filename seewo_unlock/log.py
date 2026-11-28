# -*- coding: utf-8 -*-
"""滚动日志：文件 + 控制台（有控制台时）+ 内存环形缓冲（供 UI 实时流式展示）。"""
from collections import deque
import logging
import logging.handlers
import os
import re
import sys
import threading

from . import paths

_ready = False
_lock = threading.Lock()
_ring = deque(maxlen=600)
_listeners = []
_LOG_LINE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\s+(\d{2}:\d{2}:\d{2})\s+\[(\w+)\s*\]\s+\[pid\s+\d+\]\s+(.*)$")


def _seed_from_file(path: str, limit: int = 80):
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            tail = deque(f, maxlen=limit)
        parsed = []
        for raw in tail:
            line = raw.rstrip("\r\n")
            m = _LOG_LINE_RE.match(line)
            if m:
                parsed.append((m.group(1), m.group(2).strip(), m.group(3)))
        if parsed:
            with _lock:
                if not _ring:
                    _ring.extend(parsed)
    except Exception:
        pass


class _MemoryRingHandler(logging.Handler):
    def emit(self, record):
        try:
            ts = self.formatter.formatTime(record, "%H:%M:%S") if self.formatter else ""
            entry = (ts, record.levelname.strip(), record.getMessage())
            with _lock:
                _ring.append(entry)
                listeners = list(_listeners)
            for cb in listeners:
                try:
                    cb(entry)
                except Exception:
                    pass
        except Exception:
            pass


def add_listener(cb):
    with _lock:
        if cb not in _listeners:
            _listeners.append(cb)


def remove_listener(cb):
    with _lock:
        if cb in _listeners:
            _listeners.remove(cb)


def recent_entries():
    with _lock:
        return list(_ring)


def clear_entries():
    with _lock:
        _ring.clear()


def setup(max_kb: int = 2048) -> logging.Logger:
    global _ready
    logger = logging.getLogger("seewo")
    if _ready:
        return logger

    _seed_from_file(paths.log_file())

    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    fmt = logging.Formatter("%(asctime)s [%(levelname)-5s] [pid %(process)d] %(message)s",
                            datefmt="%Y-%m-%d %H:%M:%S")

    try:
        fh = logging.handlers.RotatingFileHandler(
            paths.log_file(), maxBytes=max_kb * 1024, backupCount=1, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except Exception:
        pass

    try:
        if sys.stdout is not None:
            ch = logging.StreamHandler(sys.stdout)
            ch.setLevel(logging.INFO)
            ch.setFormatter(fmt)
            logger.addHandler(ch)
    except Exception:
        pass

    mh = _MemoryRingHandler()
    mh.setLevel(logging.DEBUG)
    mh.setFormatter(fmt)
    logger.addHandler(mh)

    _ready = True
    return logger


def get() -> logging.Logger:
    return logging.getLogger("seewo") if _ready else setup()
