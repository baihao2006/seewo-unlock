# -*- coding: utf-8 -*-
"""配置：简单的 key=value 文件（不引 yaml/json 依赖）。"""
import os

from . import paths

DEFAULTS = {
    # OnDemand = 只在检测到锁屏窗时动手；Preemptive = 希沃进程/过滤器一出现就压制
    "Mode": "OnDemand",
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
    "PollWhenPreemptive": 5,
    "Theme": "dark",             # Liquid Glass 主题: dark / light
    "WindowOpacity": 96,         # 窗口不透明度 (82..100)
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
        return "Preemptive" if raw == "preemptive" else "OnDemand"


def _coerce(key, value):
    if isinstance(DEFAULTS.get(key), int):
        try:
            return int(value)
        except Exception:
            return DEFAULTS[key]
    return value


def load() -> Config:
    cfg = Config(DEFAULTS)
    path = paths.config_file()
    try:
        if not os.path.exists(path):
            save(cfg)
            return cfg
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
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
        "# Mode: OnDemand=检测到锁屏才动手 | Preemptive=启动即压制",
    ]
    for k in DEFAULTS:
        lines.append(f"{k}={cfg.get(k, DEFAULTS[k])}")
    try:
        with open(paths.config_file(), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception:
        pass
