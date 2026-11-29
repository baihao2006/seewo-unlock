# -*- coding: utf-8 -*-
"""生成深色/浅色双主题界面预览图（供 README 与视觉走查）。"""
import os

from .glass import GlassEngine
from .renderer import render_ui
from .widgets import LOGICAL_H, LOGICAL_W, PillowSurface


def build_sample_state(theme: str = "dark") -> dict:
    if theme == "dark":
        return {
            "theme": "dark",
            "mood": "calm",
            "tab": "overview",
            "version": "2.2.0",
            "guard_state": "embedded",
            "busy": False,
            "is_admin": True,
            "mode": "Preemptive",
            "poll_seconds": 3,
            "last_action_time": "08:14",
            "last_action_summary": "已解除",
            "task_boot": True,
            "task_logon": True,
            "run_hklm": True,
            "run_hkcu": False,
            "lock_count": 0,
            "lock_detail": "无阻挡窗口",
            "proc_count": 0,
            "proc_detail": "无运行进程",
            "filter_count": 0,
            "filter_detail": "SeewoKeLiteLady 已卸载",
            "service_count": 2,
            "driver_count": 1,
            "svc_detail": "已排除 EasiNote 教学组件",
            "data_dir": r"C:\ProgramData\SeewoGuardian",
            "step_states": {
                "Filter": "ok",
                "Service": "ok",
                "Process": "ok",
                "Window": "ok",
                "Freeze": "disabled",
                "Ipc": "disabled",
                "Report": "ok",
            },
            "cfg": {
                "UnloadFilters": 1,
                "DisableServices": 1,
                "ClearServiceRecovery": 1,
                "KillSeewoProcesses": 1,
                "WindowFallback": 1,
                "FreezeReset": 0,
                "DisableKernelDrivers": 0,
                "IpcUnlock": 0,
                "TrayOnStart": 1,
            },
        }
    return {
        "theme": "light",
        "mood": "calm",
        "tab": "overview",
        "version": "2.2.0",
        "guard_state": "embedded",
        "busy": False,
        "is_admin": True,
        "mode": "Preemptive",
        "poll_seconds": 3,
        "last_action_time": "08:14",
        "last_action_summary": "已解除",
        "task_boot": True,
        "task_logon": True,
        "run_hklm": True,
        "run_hkcu": False,
        "lock_count": 0,
        "lock_detail": "无阻挡窗口",
        "proc_count": 0,
        "proc_detail": "无运行进程",
        "filter_count": 0,
        "filter_detail": "SeewoKeLiteLady 未加载",
        "service_count": 2,
        "driver_count": 1,
        "svc_detail": "已排除 EasiNote 教学组件",
        "data_dir": r"C:\ProgramData\SeewoGuardian",
        "step_states": {
            "Filter": "ok",
            "Service": "ok",
            "Process": "ok",
            "Window": "ok",
            "Freeze": "disabled",
            "Ipc": "disabled",
            "Report": "ok",
        },
        "cfg": {
            "UnloadFilters": 1,
            "DisableServices": 1,
            "ClearServiceRecovery": 1,
            "KillSeewoProcesses": 1,
            "WindowFallback": 1,
            "FreezeReset": 0,
            "DisableKernelDrivers": 0,
            "IpcUnlock": 0,
            "TrayOnStart": 1,
        },
    }


def render_preview(out_dir: str | None = None, scale: float = 1.25):
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out_dir = out_dir or os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    engine = GlassEngine()
    out_paths = []
    for theme in ("dark", "light"):
        surface = PillowSurface(LOGICAL_W, LOGICAL_H, scale=scale)
        render_ui(surface, engine, build_sample_state(theme))
        out_path = os.path.join(out_dir, f"preview-{theme}.png")
        surface.image.convert("RGB").save(out_path, optimize=True)
        out_paths.append(out_path)
        print("preview ->", out_path)
    return out_paths


if __name__ == "__main__":
    render_preview()
