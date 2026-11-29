# -*- coding: utf-8 -*-
"""⑦ 收尾：落盘状态并判定锁屏是否真的被解决。"""
import datetime
import os

from .. import paths
from .base import Module


class ReportModule(Module):
    name = "Report"
    needs_admin = False

    def run(self, ctx):
        snap = ctx.snap if ctx.dry_run else ctx.refresh()
        solved = not snap.lock_windows
        ctx.note(f"锁屏窗剩余 {len(snap.lock_windows)} 个 -> {'已解决' if solved else '仍存在'}")

        if ctx.dry_run:
            return solved

        lines = [
            f"time={datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            f"exe={paths.exe_path()}",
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
