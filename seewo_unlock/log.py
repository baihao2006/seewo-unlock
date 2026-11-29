# -*- coding: utf-8 -*-
"""滚动日志：UTF-8 (带首部 BOM 兼容记事本) 文件 + 控制台 + 内存环形缓冲（供 UI 实时展示）。"""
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


def _decode_log_line(raw: bytes) -> str:
    """兼容 UTF-8（含 BOM）与旧版/系统 GBK 混合日志行，防止历史日志出现乱码。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    try:
        return raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        try:
            return raw.decode("gb18030", "strict")
        except UnicodeDecodeError:
            return raw.decode("utf-8", "replace")


def _seed_from_file(path: str, limit: int = 120):
    if not os.path.isfile(path):
        return
    try:
        with open(path, "rb") as f:
            tail = deque(f, maxlen=limit)
        parsed = []
        for raw in tail:
            line = _decode_log_line(raw).lstrip("\ufeff").rstrip("\r\n")
            m = _LOG_LINE_RE.match(line)
            if m:
                parsed.append((m.group(1), m.group(2).strip(), m.group(3)))
        if parsed:
            with _lock:
                if not _ring:
                    _ring.extend(parsed)
    except Exception:
        pass


class _Utf8BomRotatingFileHandler(logging.handlers.RotatingFileHandler):
    """仅在新文件或轮转后首次打开空文件时写入 UTF-8 BOM，兼容 Windows 记事本且不重复插入 BOM。"""

    def _open(self):
        need_bom = (not os.path.exists(self.baseFilename)) or (os.path.getsize(self.baseFilename) == 0)
        stream = super()._open()
        if need_bom:
            try:
                stream.write("\ufeff")
                stream.flush()
            except Exception:
                pass
        return stream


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
        fh = _Utf8BomRotatingFileHandler(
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
