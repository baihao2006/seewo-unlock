# -*- coding: utf-8 -*-
"""配置：简单的 key=value 文件（不引 yaml/json 依赖，兼容 UTF-8 BOM 与记事本 ANSI 编辑）。"""
import os

from . import paths

DEFAULTS = {
    # Preemptive = 默认主动守护（希沃进程/过滤器一出现就压制）；OnDemand = 仅在检测到锁屏窗时动手
    "Mode": "Preemptive",
    "PollSeconds": 3,
    "UnloadFilters": 1,          # 卸载 SeewoKeLiteLady（解除 Ob 剥权）——关键步骤
    "DisableServices": 1,        # 停 + 禁用希沃服务
    "ClearServiceRecovery": 1,   # 清 sc failure 自动重启
    "KillSeewoProcesses": 1,     # 结束希沃进程
    "WindowFallback": 1,         # 进程杀不掉时把窗口挪出屏幕
    "FreezeReset": 0,            # 调 SeewoFreezeUI /disableCover（还原卡机型）
    "DisableKernelDrivers": 0,   # 连 SWAce/SWFreeze 等磁盘类驱动也停（有风险）
    "IpcUnlock": 0,              # 有 CDP 调试口时走 stopScreenLock IPC 解锁
    "TrayOnStart": 1,            # 双击启动时显示托盘
    "LogMaxKB": 2048,
    "WindowRecheckMs": 800,
    "PollWhenPreemptive": 3,
    "Theme": "dark",             # Liquid Glass 主题: dark / light
    "WindowOpacity": 96,         # 窗口不透明度 (84..100)
}

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


class Config(dict):
    def __getattr__(self, item):
        try:
            return self[item]
        except KeyError:
            raise AttributeError(item)

    def as_int(self, key):
        try:
            return int(self.get(key, DEFAULTS[key]))
        except Exception:
            return int(DEFAULTS[key])

    def as_bool(self, key):
        v = self.get(key, DEFAULTS[key])
        if isinstance(v, bool):
            return v
        s = str(v).strip().lower()
        if s in _TRUE:
            return True
        if s in _FALSE:
            return False
        return bool(DEFAULTS[key])

    def as_mode(self) -> str:
        raw = str(self.get("Mode", DEFAULTS["Mode"])).strip().lower()
        if raw == "ondemand":
            return "OnDemand"
        if raw == "preemptive":
            return "Preemptive"
        return DEFAULTS["Mode"]


def _coerce(key, value):
    if isinstance(DEFAULTS.get(key), int):
        try:
            return int(value)
        except Exception:
            return DEFAULTS[key]
    return value


def _read_text(path: str) -> str:
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc, "strict")
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def load() -> Config:
    cfg = Config(DEFAULTS)
    path = paths.config_file()
    try:
        if not os.path.exists(path):
            save(cfg)
            return cfg
        for line in _read_text(path).splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith(";") or line.startswith("["):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k in DEFAULTS:
                cfg[k] = _coerce(k, v)
    except Exception:
        pass
    return cfg


def save(cfg: Config):
    lines = [
        "# SeewoUnlock 配置（命令行修改后需重启；UI 内保存即时生效）",
        "# Mode: Preemptive=主动守护（默认，发现希沃即压制） | OnDemand=按需触发（仅检测到锁屏才动手）",
    ]
    for k in DEFAULTS:
        lines.append(f"{k}={cfg.get(k, DEFAULTS[k])}")
    try:
        with open(paths.config_file(), "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines) + "\n")
    except Exception:
        pass
