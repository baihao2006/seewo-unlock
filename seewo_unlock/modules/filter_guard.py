# -*- coding: utf-8 -*-
"""① 卸载希沃的自我保护 minifilter（SeewoKeLiteLady）。

它在内核里用 ObRegisterCallbacks 把 PROCESS_TERMINATE / THREAD_TERMINATE 位清掉，
不先卸载它，后面杀进程必然 ERROR_ACCESS_DENIED(5)。
"""
from .. import detect, shell
from .base import Module


class FilterGuardModule(Module):
    name = "Filter"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("UnloadFilters"):
            ctx.note("配置关闭，跳过")
            return True

        targets = list(ctx.snap.filters)
        if not targets:
            targets = [f for f in detect.list_filters() if detect.matches(f, detect.FILTER_HINTS)]
        if not targets:
            ctx.note("没有发现希沃 minifilter（未安装或已卸载）")
            return True

        all_ok = True
        for name in targets:
            if ctx.dry_run:
                ctx.note(f"[dry-run] fltmc unload {name}")
                continue
            res = shell.fltmc("unload", name)
            if not res.ok:
                res = shell.sc("stop", name)
            q_ok, after = detect.list_filters_checked()
            still = (name.lower() in {f.lower() for f in after}) if q_ok else (not res.ok)
            ctx.note(
                f"unload {name} -> {'ok' if res.ok else 'fail'}, "
                f"仍在列表={'未知' if not q_ok else still} ({res})"
            )
            if still:
                all_ok = False
        return all_ok
