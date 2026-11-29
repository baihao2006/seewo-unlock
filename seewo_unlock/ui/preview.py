# -*- coding: utf-8 -*-
"""生成深色/浅色双主题界面预览图（供 README 与视觉走查）。"""
import os

from .. import components, config
from .glass import GlassEngine
from .renderer import render_ui
from .widgets import LOGICAL_H, LOGICAL_W, PillowSurface


def build_sample_state(theme: str = "dark", tab: str = "overview") -> dict:
    base_cfg = dict(config.DEFAULTS)
    sample_rt = {
        c.key: {"lock_windows": [], "procs": [], "services": [], "drivers": [], "filters": []}
        for c in components.COMPONENTS
    }
    sample_rt["assistant"]["procs"] = [(4210, "SeewoServiceAssistant.exe")]
    sample_rt["core"]["procs"] = [(1980, "SeewoCore.exe")]
    sample_rt["core"]["services"] = ["SeewoCoreService"]
    sample_rt["ability"]["procs"] = [(3104, "SeewoAbility.exe")]
    sample_rt["self_defense"]["filters"] = ["SeewoKeLiteLady"]
    sample_rt["self_defense"]["drivers"] = ["SeewoKeLiteLady"]
    sample_rt["freeze"]["procs"] = [(2650, "SeewoFreezeUpdateAssist.exe")]
    sample_rt["proxy_net"]["services"] = ["SeewoProxyLayerService"]

    return {
        "theme": theme,
        "mood": "calm",
        "tab": tab,
        "version": "2.3.0",
        "guard_state": "embedded",
        "is_admin": True,
        "admin_modal": False,
        "mode": "Preemptive",
        "poll_seconds": 3,
        "last_action_time": "08:14",
        "last_action_summary": "已拦截 2/2",
        "task_boot": True,
        "task_logon": True,
        "run_hklm": True,
        "run_hkcu": False,
        "lock_count": 0,
        "lock_detail": "无阻挡窗口",
        "proc_count": 4,
        "proc_targeted": 0,
        "proc_detail": "SeewoCore.exe 等 4 个 · 已放行",
        "filter_count": 1,
        "filter_targeted": 0,
        "filter_detail": "SeewoKeLiteLady · 已放行",
        "service_count": 2,
        "driver_count": 1,
        "svc_detail": "服务 2 · 驱动 1",
        "data_dir": r"C:\ProgramData\SeewoGuardian",
        "scope_text": components.describe_scope(base_cfg),
        "comp_runtime": sample_rt,
        "cfg": base_cfg,
        "draft_cfg": dict(base_cfg),
    }


def render_preview(out_dir: str | None = None, scale: float = 1.25):
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out_dir = out_dir or os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    engine = GlassEngine()
    out_paths = []
    # 预览图左深右浅：深色展示「总览」，浅色展示「组件」，一次看清两大核心界面
    specs = (("dark", "overview", "preview-dark.png"), ("light", "components", "preview-light.png"))
    for theme, tab, filename in specs:
        surface = PillowSurface(LOGICAL_W, LOGICAL_H, scale=scale)
        render_ui(surface, engine, build_sample_state(theme, tab=tab))
        out_path = os.path.join(out_dir, filename)
        surface.image.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path)
        print("preview ->", out_path)
    return out_paths


if __name__ == "__main__":
    render_preview()
