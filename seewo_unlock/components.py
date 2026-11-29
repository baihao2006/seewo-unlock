# -*- coding: utf-8 -*-
"""希沃组件目录与按组件精准屏蔽策略。

所有组件定义均严格对应 SeewoService 1.6.9.4019 逆向结果（agent.md §2.2 / §3.3 / §5 / §6）：
  - 默认仅开启 BlockLockScreen（仅移出全屏锁屏窗口，不杀进程、不动服务、不影响其他功能）；
  - 其余 7 项希沃组件由用户按需自由勾选；
  - 若勾选了受 SeewoKeLiteLady 自我保护驱动保护的组件，处置时自动前置卸载自保护驱动；
  - 始终排除教学软件（EasiNote / EasiUpdate 等）与高危磁盘引导驱动（SWAce / SWBrook / SWFreeze）。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ComponentSpec:
    key: str
    cfg_key: str
    title: str
    short_title: str
    summary: str
    default: int
    protected: bool = False          # 终止/禁服务前是否受 SeewoKeLiteLady 内核回调保护
    processes: tuple[str, ...] = ()
    service_hints: tuple[str, ...] = ()
    driver_hints: tuple[str, ...] = ()
    filter_hints: tuple[str, ...] = ()
    is_lockscreen: bool = False
    is_self_defense: bool = False
    is_freeze: bool = False
    allow_demand_driver_stop: bool = False


# 明确不动的教学组件与自身任务/服务名
SERVICE_EXCLUDE = (
    "easinote", "easiupdate", "easiagent", "easibrowser", "easilive",
    "easiclass", "seewonote", "seewoboard", "seewoguardian", "seewounlock",
)

# 磁盘/文件系统引导类驱动：仅探测展示，绝不直接 sc config disabled 防止蓝屏或破坏卷
RISKY_DRIVERS = ("swace", "swbrook", "swfreeze", "swfrz")


COMPONENTS: tuple[ComponentSpec, ...] = (
    ComponentSpec(
        key="lockscreen",
        cfg_key="BlockLockScreen",
        title="全屏锁屏窗口",
        short_title="锁屏窗口",
        summary="移出 screenLock 置顶覆盖窗，不终止后台进程",
        default=1,
        protected=False,
        is_lockscreen=True,
    ),
    ComponentSpec(
        key="assistant",
        cfg_key="BlockAssistant",
        title="服务助手 UI",
        short_title="服务助手",
        summary="SeewoServiceAssistant · 锁屏/弹窗/悬浮球与键盘钩子",
        default=0,
        protected=True,
        processes=("seewoserviceassistant.exe",),
        service_hints=("seewoserviceassistant", "serviceassistant"),
    ),
    ComponentSpec(
        key="core",
        cfg_key="BlockCore",
        title="管家主服务与看门狗",
        short_title="管家主服务",
        summary="SeewoCoreService · 远控连接与 20 秒自动拉起守护",
        default=0,
        protected=True,
        processes=("seewocore.exe", "seewohugolauncher.exe"),
        service_hints=("seewocore", "seewoguard", "seewohugo", "seewoservice"),
    ),
    ComponentSpec(
        key="ability",
        cfg_key="BlockAbility",
        title="设备能力与锁屏指令",
        short_title="设备能力",
        summary="SeewoAbility · 平台 1211 锁屏指令与窗口管控",
        default=0,
        protected=True,
        processes=("seewoability.exe",),
        service_hints=("seewoability",),
    ),
    ComponentSpec(
        key="self_defense",
        cfg_key="BlockSelfDefense",
        title="自我保护内核驱动",
        short_title="自保护驱动",
        summary="SeewoKeLiteLady · 内核防杀进程与注册表写保护",
        default=0,
        protected=False,
        driver_hints=("seewokelitelady", "kelitelady"),
        filter_hints=("seewokelitelady", "kelitelady"),
        is_self_defense=True,
    ),
    ComponentSpec(
        key="proxy_net",
        cfg_key="BlockProxyNet",
        title="网络代理与流控驱动",
        short_title="网络流控",
        summary="ProxyLayer / ZoroWall / SWZoroHttps 网络管控与代理",
        default=0,
        protected=True,
        processes=("seewoproxylayerservice.exe", "proxylayerservice.exe"),
        service_hints=("proxylayer", "seewoproxy", "zorowall", "swzoro"),
        driver_hints=("seewozorowall", "zorowall", "swzoro", "swzorohttps"),
        allow_demand_driver_stop=True,
    ),
    ComponentSpec(
        key="freeze",
        cfg_key="BlockFreeze",
        title="冰点还原组件",
        short_title="冰点还原",
        summary="SeewoFreezeUI / UpdateAssist · 还原卡管理助手",
        default=0,
        protected=True,
        processes=("seewofreezeui.exe", "seewofreezeupdateassist.exe"),
        service_hints=("seewofreeze", "swfreeze", "swfrz"),
        driver_hints=("swfreeze", "swfrz"),
        filter_hints=("swfreeze", "swfrz"),
        is_freeze=True,
    ),
    ComponentSpec(
        key="ota_driver",
        cfg_key="BlockOtaDriver",
        title="OTA 更新与驱动管理",
        short_title="更新与驱动",
        summary="OtaTool / DriverService · 后台更新与驱动拉起服务",
        default=0,
        protected=True,
        processes=("otatool.exe", "driverservice.exe"),
        service_hints=("seewodriverservice", "driverservice", "seewoota", "otatool"),
    ),
)

COMPONENT_BY_KEY: dict[str, ComponentSpec] = {c.key: c for c in COMPONENTS}
COMPONENT_BY_CFG: dict[str, ComponentSpec] = {c.cfg_key: c for c in COMPONENTS}
COMPONENT_DEFAULTS: dict[str, int] = {c.cfg_key: c.default for c in COMPONENTS}

ALL_PROCESS_NAMES: frozenset[str] = frozenset(
    p for c in COMPONENTS for p in c.processes
)
_PROC_TO_COMP: dict[str, str] = {
    p: c.key for c in COMPONENTS for p in c.processes
}

# 一键预设方案（组件 UI 顶部快速切换）
PRESETS: tuple[tuple[str, str, frozenset[str]], ...] = (
    ("lockscreen_only", "仅屏蔽锁屏", frozenset({"lockscreen"})),
    ("unlock_core", "解除锁屏管控", frozenset({"lockscreen", "assistant", "core", "ability", "self_defense"})),
    ("block_all", "全部屏蔽", frozenset(c.key for c in COMPONENTS)),
)
PRESET_MAP: dict[str, frozenset[str]] = {pid: keys for pid, _lbl, keys in PRESETS}


def _cfg_bool(cfg, key: str, default: bool = False) -> bool:
    if hasattr(cfg, "as_bool"):
        return cfg.as_bool(key)
    v = cfg.get(key, default)
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def is_risky_driver(name: str) -> bool:
    low = (name or "").lower()
    return any(k in low for k in RISKY_DRIVERS)


def is_excluded_service(name: str, image: str = "") -> bool:
    low_n = (name or "").lower()
    low_i = (image or "").lower()
    return any(k in low_n or k in low_i for k in SERVICE_EXCLUDE)


def enabled_keys(cfg) -> set[str]:
    return {c.key for c in COMPONENTS if _cfg_bool(cfg, c.cfg_key, bool(c.default))}


def enabled_signature(cfg) -> tuple[str, ...]:
    return tuple(sorted(enabled_keys(cfg)))


def is_enabled(cfg, comp_key: str) -> bool:
    spec = COMPONENT_BY_KEY.get(comp_key)
    if spec is None:
        return False
    return _cfg_bool(cfg, spec.cfg_key, bool(spec.default))


def active_preset(cfg) -> str | None:
    cur = frozenset(enabled_keys(cfg))
    for pid, _lbl, keys in PRESETS:
        if cur == keys:
            return pid
    return None


def apply_preset(cfg, preset_id: str) -> bool:
    keys = PRESET_MAP.get(preset_id)
    if keys is None:
        return False
    for c in COMPONENTS:
        cfg[c.cfg_key] = 1 if c.key in keys else 0
    return True


def classify_process(proc_name: str) -> str | None:
    return _PROC_TO_COMP.get((proc_name or "").lower())


def classify_service(svc_name: str, image_path: str = "") -> str | None:
    if is_excluded_service(svc_name, image_path):
        return None
    low_n = (svc_name or "").lower()
    low_i = (image_path or "").lower()
    # 先匹配特异性最高的组件，最后再落回 core
    for key in ("proxy_net", "freeze", "ota_driver", "ability", "assistant", "core"):
        spec = COMPONENT_BY_KEY[key]
        if any(h in low_n or h in low_i for h in spec.service_hints):
            return key
    # 兜底：其它未知 OEM 希沃服务归入 core
    if "seewo" in low_n or "seewo" in low_i:
        return "core"
    return None


def classify_driver(drv_name: str, image_path: str = "") -> str | None:
    if is_excluded_service(drv_name, image_path):
        return None
    low_n = (drv_name or "").lower()
    low_i = (image_path or "").lower()
    for key in ("self_defense", "proxy_net", "freeze"):
        spec = COMPONENT_BY_KEY[key]
        if any(h in low_n or h in low_i for h in spec.driver_hints):
            return key
    if "swace" in low_n or "swbrook" in low_n:
        return "freeze"
    if "seewo" in low_n or "seewo" in low_i:
        return "self_defense"
    return None


def classify_filter(flt_name: str) -> str | None:
    low = (flt_name or "").lower()
    if any(h in low for h in COMPONENT_BY_KEY["freeze"].filter_hints):
        return "freeze"
    if any(h in low for h in COMPONENT_BY_KEY["self_defense"].filter_hints) or "seewo" in low:
        return "self_defense"
    return None


def enabled_process_names(cfg) -> set[str]:
    names = set()
    for c in COMPONENTS:
        if is_enabled(cfg, c.key):
            names.update(c.processes)
    return names


def target_processes(cfg, procs: list[tuple[int, str]]) -> list[tuple[int, str]]:
    want = enabled_process_names(cfg)
    if not want:
        return []
    return [(pid, name) for pid, name in procs if name.lower() in want]


def target_services_and_drivers(cfg, snap) -> list[tuple[str, bool]]:
    """返回本次处置应当停用/禁用的 [(名称, is_driver)]（始终排除高危磁盘驱动与白板）。"""
    enabled = enabled_keys(cfg)
    images = getattr(snap, "service_images", {}) or {}
    targets: list[tuple[str, bool]] = []
    seen: set[str] = set()

    for svc in getattr(snap, "services", ()):
        if is_risky_driver(svc) or is_excluded_service(svc, images.get(svc, "")):
            continue
        ckey = classify_service(svc, images.get(svc, ""))
        if ckey and ckey in enabled:
            low = svc.lower()
            if low not in seen:
                seen.add(low)
                targets.append((svc, False))

    disable_kdrv = _cfg_bool(cfg, "DisableKernelDrivers", False)
    for drv in getattr(snap, "drivers", ()):
        if is_risky_driver(drv) or is_excluded_service(drv, images.get(drv, "")):
            continue
        ckey = classify_driver(drv, images.get(drv, ""))
        if not ckey or ckey not in enabled:
            continue
        spec = COMPONENT_BY_KEY[ckey]
        # 仅在用户显式开启 DisableKernelDrivers 或该组件允许按需停用非磁盘驱动（如 ZoroWall/SWZoroHttps）时动驱动
        if disable_kdrv or spec.allow_demand_driver_stop:
            low = drv.lower()
            if low not in seen:
                seen.add(low)
                targets.append((drv, True))

    return targets


def protected_enabled_components(cfg) -> list[ComponentSpec]:
    """已勾选且受 SeewoKeLiteLady 内核保护的组件列表。"""
    return [c for c in COMPONENTS if c.protected and is_enabled(cfg, c.key)]


def needs_self_defense_prerequisite(cfg, snap=None, force: bool = False) -> list[str]:
    """若勾选了受保护组件且存在对应处置对象（或强制执行），返回触发联动卸载的组件短名列表。"""
    prot = protected_enabled_components(cfg)
    if not prot:
        return []
    # 如果既不开杀进程也不开禁服务，无需联动卸载内核保护
    can_kill = _cfg_bool(cfg, "KillSeewoProcesses", True)
    can_svc = _cfg_bool(cfg, "DisableServices", True)
    if not can_kill and not can_svc:
        return []
    if snap is None or force:
        return [c.short_title for c in prot]

    active_keys: set[str] = set()
    if can_kill:
        for _pid, name in target_processes(cfg, getattr(snap, "seewo_procs", ())):
            ckey = classify_process(name)
            if ckey and COMPONENT_BY_KEY[ckey].protected:
                active_keys.add(ckey)
    if can_svc:
        images = getattr(snap, "service_images", {}) or {}
        for svc, is_drv in target_services_and_drivers(cfg, snap):
            ckey = classify_driver(svc, images.get(svc, "")) if is_drv else classify_service(svc, images.get(svc, ""))
            if ckey and COMPONENT_BY_KEY[ckey].protected:
                active_keys.add(ckey)
    return [c.short_title for c in prot if c.key in active_keys]


def target_filters(cfg, filters: list[str], snap=None, force: bool = False) -> tuple[list[str], list[str]]:
    """返回 (要卸载的 minifilter 列表, 自动联动原因组件短名列表)。"""
    explicit = is_enabled(cfg, "self_defense")
    auto_reasons = [] if explicit else needs_self_defense_prerequisite(cfg, snap=snap, force=force)
    if not explicit and not auto_reasons:
        return [], []
    out = []
    for f in filters:
        if is_risky_driver(f):
            continue
        if classify_filter(f) == "self_defense":
            out.append(f)
    return out, auto_reasons


def should_handle_windows(cfg) -> bool:
    return is_enabled(cfg, "lockscreen") and _cfg_bool(cfg, "WindowFallback", True)


def should_handle_freeze(cfg) -> bool:
    return is_enabled(cfg, "freeze") and _cfg_bool(cfg, "FreezeReset", False)


def should_handle_ipc(cfg, force: bool = False) -> bool:
    return _cfg_bool(cfg, "IpcUnlock", False) and (is_enabled(cfg, "lockscreen") or force)


def step_is_active(cfg, mod_name: str) -> bool:
    """判断 7 阶段链路中的某一步在当前组件 + 进阶配置下是否会激活。"""
    if mod_name == "Report":
        return True
    if mod_name == "Window":
        return should_handle_windows(cfg)
    if mod_name == "Ipc":
        return should_handle_ipc(cfg)
    if mod_name == "Freeze":
        return should_handle_freeze(cfg)
    if mod_name == "Process":
        return _cfg_bool(cfg, "KillSeewoProcesses", True) and bool(enabled_process_names(cfg))
    if mod_name == "Service":
        if not _cfg_bool(cfg, "DisableServices", True):
            return False
        enabled = enabled_keys(cfg)
        for key in enabled:
            c = COMPONENT_BY_KEY[key]
            if c.service_hints or (c.driver_hints and (_cfg_bool(cfg, "DisableKernelDrivers", False) or c.allow_demand_driver_stop)):
                return True
        return False
    if mod_name == "Filter":
        if not _cfg_bool(cfg, "UnloadFilters", True):
            return False
        return is_enabled(cfg, "self_defense") or bool(needs_self_defense_prerequisite(cfg, snap=None, force=True))
    return True


def needs_disposal(cfg, snap) -> tuple[bool, str]:
    """判断常驻守护循环在当前扫描快照下是否需要触发处置，返回 (need, reason)。"""
    enabled = enabled_keys(cfg)
    if not enabled:
        return False, ""

    # 1) 全屏锁屏窗口：无论主动模式还是按需模式，只要命中即触发
    if snap.has_lock:
        if "lockscreen" in enabled or _cfg_bool(cfg, "IpcUnlock", False):
            return True, f"检测到 {len(snap.lock_windows)} 个锁屏窗"
        # 即使用户关掉了窗口移出，如果勾选了能干掉锁屏的进程组件且进程在跑，也触发
        if _cfg_bool(cfg, "KillSeewoProcesses", True) and target_processes(cfg, snap.seewo_procs):
            return True, "锁屏期间命中已勾选进程"

    mode = cfg.as_mode() if hasattr(cfg, "as_mode") else str(cfg.get("Mode", "Preemptive"))
    if mode != "Preemptive":
        return False, ""

    # 2) 主动守护模式：只针对用户已勾选组件对应的运行中进程或已加载自保护过滤驱动触发
    if _cfg_bool(cfg, "KillSeewoProcesses", True):
        hit_procs = target_processes(cfg, snap.seewo_procs)
        if hit_procs:
            names = ", ".join(sorted({n for _, n in hit_procs})[:3])
            return True, f"命中已选进程 ({names})"

    if "self_defense" in enabled and _cfg_bool(cfg, "UnloadFilters", True):
        hit_flts = [f for f in getattr(snap, "filters", ()) if not is_risky_driver(f) and classify_filter(f) == "self_defense"]
        if hit_flts:
            return True, f"命中自保护过滤驱动 ({', '.join(hit_flts)})"

    return False, ""


def component_runtime_map(snap) -> dict[str, dict]:
    """把 Snapshot 中的实时探测项按组件归类，供「组件」界面实时展示。"""
    out = {
        c.key: {
            "lock_windows": [],
            "procs": [],
            "services": [],
            "drivers": [],
            "filters": [],
        }
        for c in COMPONENTS
    }
    if snap is None:
        return out

    out["lockscreen"]["lock_windows"] = list(getattr(snap, "lock_windows", ()))
    for pid, name in getattr(snap, "seewo_procs", ()):
        ckey = classify_process(name)
        if ckey and ckey in out:
            out[ckey]["procs"].append((pid, name))

    images = getattr(snap, "service_images", {}) or {}
    for svc in getattr(snap, "services", ()):
        ckey = classify_service(svc, images.get(svc, ""))
        if ckey and ckey in out:
            out[ckey]["services"].append(svc)

    for drv in getattr(snap, "drivers", ()):
        ckey = classify_driver(drv, images.get(drv, ""))
        if ckey and ckey in out:
            out[ckey]["drivers"].append(drv)

    for flt in getattr(snap, "filters", ()):
        ckey = classify_filter(flt)
        if ckey and ckey in out:
            out[ckey]["filters"].append(flt)

    return out


def describe_scope(cfg) -> str:
    """简明可读的当前屏蔽范围摘要。"""
    enabled = enabled_keys(cfg)
    total = len(COMPONENTS)
    if not enabled:
        return "未勾选任何屏蔽组件"
    if enabled == {"lockscreen"}:
        return "仅屏蔽全屏锁屏窗口"
    if len(enabled) == total:
        return f"全部希沃组件 ({total}/{total})"
    if active_preset(cfg) == "unlock_core":
        return f"解除锁屏管控 ({len(enabled)}/{total})"
    ordered = [c.short_title for c in COMPONENTS if c.key in enabled]
    if len(ordered) <= 2:
        return "屏蔽 " + " + ".join(ordered)
    return f"已选 {len(enabled)}/{total} 项组件"
