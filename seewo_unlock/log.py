# -*- coding: utf-8 -*-
"""滚动日志：文件 + 控制台（有控制台时）。"""
import logging
import logging.handlers
import os
import sys

from . import paths

_ready = False


def setup(max_kb: int = 2048) -> logging.Logger:
    global _ready
    logger = logging.getLogger("seewo")
    if _ready:
        return logger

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

    _ready = True
    return logger


def get() -> logging.Logger:
    return logging.getLogger("seewo") if _ready else setup()
