# -*- coding: utf-8 -*-
"""⑦ 收尾：落盘状态并按当前已勾选组件判定处置是否达成目标。"""
import datetime

from .. import components, paths
from .base import Module


class ReportModule(Module):
    name = "Report"
    needs_admin = False

    def run(self, ctx):
        snap = ctx.snap if ctx.dry_run else ctx.refresh(deep=True)
        scope = components.describe_scope(ctx.cfg)

        if components.is_enabled(ctx.cfg, "lockscreen"):
            solved = not snap.lock_windows
            ctx.note(f"锁屏窗剩余 {len(snap.lock_windows)} 个 -> {'已解决' if solved else '仍存在'}")
        else:
            rem_procs = (
                components.target_processes(ctx.cfg, snap.seewo_procs)
                if ctx.cfg.as_bool("KillSeewoProcesses")
                else []
            )
            rem_flts = (
                components.target_filters(ctx.cfg, snap.filters, snap=snap, force=False)[0]
                if components.is_enabled(ctx.cfg, "self_defense") and ctx.cfg.as_bool("UnloadFilters")
                else []
            )
            solved = (not rem_procs) and (not rem_flts)
            ctx.note(
                f"所选组件残留进程 {len(rem_procs)} 个 · 过滤驱动 {len(rem_flts)} 个 -> "
                f"{'已压制' if solved else '仍有残留'}"
            )

        if ctx.dry_run:
            return solved

        lines = [
            f"time={datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            f"exe={paths.exe_path()}",
            f"scope={scope}",
            f"summary={snap.summary()}",
        ]
        lines += [f"lock={w.describe()}" for w in snap.lock_windows]
        lines += [f"proc={name} pid={pid}" for pid, name in snap.seewo_procs]
        lines.append("--- actions ---")
        lines += ctx.notes
        content = "\n".join(lines) + "\n"
        for target_path in (paths.report_file(), paths.status_file()):
            try:
                with open(target_path, "w", encoding="utf-8-sig") as f:
                    f.write(content)
            except Exception:
                pass

        return solved
