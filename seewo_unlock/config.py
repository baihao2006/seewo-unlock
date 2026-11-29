# -*- coding: utf-8 -*-
"""配置：简单的 key=value 文件（不引 yaml/json 依赖，兼容 UTF-8 BOM 与记事本 ANSI 编辑）。"""
import os

from . import components, paths

DEFAULTS = {
    # Preemptive = 默认主动守护（命中已勾选组件即自动压制）；OnDemand = 仅在检测到锁屏窗时动手
    "Mode": "Preemptive",
    "PollSeconds": 3,
    "PollWhenPreemptive": 3,
    # ---- 用户可自由选择的希沃屏蔽组件（默认仅屏蔽全屏锁屏窗口） ----
    **components.COMPONENT_DEFAULTS,
    # ---- 底层处置手段与进阶选项 ----
    "UnloadFilters": 1,          # 卸载 SeewoKeLiteLady（勾选自保护或受保护组件时生效）
    "DisableServices": 1,        # 停 + 禁用已勾选组件对应的希沃服务
    "ClearServiceRecovery": 1,   # 清 sc failure 自动重启
    "KillSeewoProcesses": 1,     # 结束已勾选组件对应的希沃进程
    "WindowFallback": 1,         # 移出全屏锁屏窗口至屏幕外 (-32000, -32000)
    "FreezeReset": 0,            # 勾选冰点还原组件时，额外调用 SeewoFreezeUI /disableCover
    "DisableKernelDrivers": 0,   # 同时禁用已勾选组件的非磁盘类内核驱动（始终跳过 SWAce/SWBrook/SWFreeze）
    "IpcUnlock": 0,              # 有 CDP 调试口时走 stopScreenLock IPC 解锁
    "TrayOnStart": 1,            # 双击启动时显示托盘
    "LogMaxKB": 2048,
    "WindowRecheckMs": 800,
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


def reload_if_changed(cfg: Config, last_mtime: float) -> tuple[bool, float]:
    """若磁盘上的 config.ini 已被更新，则原地热更新 cfg 并返回 (changed, new_mtime)。"""
    path = paths.config_file()
    try:
        if not os.path.isfile(path):
            return False, last_mtime
        mt = os.path.getmtime(path)
        if mt == last_mtime:
            return False, last_mtime
        fresh = load()
        changed = any(cfg.get(k) != fresh.get(k) for k in DEFAULTS)
        for k in DEFAULTS:
            cfg[k] = fresh[k]
        return changed, mt
    except Exception:
        return False, last_mtime


def save(cfg: Config) -> bool:
    lines = [
        "# SeewoUnlock 配置（UI 内修改组件即时生效；命令行修改后由守护热加载或重启生效）",
        "# Mode: Preemptive=主动守护（默认，命中已勾选组件即压制） | OnDemand=按需触发（仅检测到锁屏才动手）",
        "# Block*: 1=屏蔽该希沃组件，0=放行（默认仅 BlockLockScreen=1，其余由用户按需勾选）",
    ]
    for k in DEFAULTS:
        lines.append(f"{k}={cfg.get(k, DEFAULTS[k])}")
    try:
        with open(paths.config_file(), "w", encoding="utf-8-sig") as f:
            f.write("\n".join(lines) + "\n")
        return True
    except Exception:
        return False
