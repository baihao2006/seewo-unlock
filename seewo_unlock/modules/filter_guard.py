# -*- coding: utf-8 -*-
"""① 卸载希沃的自我保护 minifilter（SeewoKeLiteLady）。

它在内核里用 ObRegisterCallbacks 把 PROCESS_TERMINATE / THREAD_TERMINATE 位清掉，
并用 CmRegisterCallbackEx 保护核心服务注册表键。
仅在用户勾选「自我保护内核驱动」或勾选了受其保护的组件时才执行卸载。
"""
from .. import components, detect, shell
from .base import Module


class FilterGuardModule(Module):
    name = "Filter"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("UnloadFilters"):
            ctx.mark_bypassed("配置关闭（UnloadFilters=0），跳过")
            return True

        explicit = components.is_enabled(ctx.cfg, "self_defense")
        auto_reasons = [] if explicit else components.needs_self_defense_prerequisite(
            ctx.cfg, snap=ctx.snap, force=ctx.force,
        )
        if not explicit and not auto_reasons:
            ctx.mark_bypassed("未勾选自保护驱动或受保护组件，跳过")
            return True

        raw_filters = list(ctx.snap.filters)
        if not raw_filters and not ctx.dry_run:
            raw_filters = [f for f in detect.list_filters() if detect.matches(f, detect.FILTER_HINTS)]

        targets, _ = components.target_filters(ctx.cfg, raw_filters, snap=ctx.snap, force=ctx.force)
        if not targets:
            if auto_reasons:
                ctx.note(f"前置检查（联动: {'/'.join(auto_reasons)}）：未加载自保护 minifilter")
            else:
                ctx.note("没有发现希沃自保护 minifilter（未安装或已卸载）")
            return True

        if auto_reasons:
            ctx.note(f"因勾选受保护组件（{'/'.join(auto_reasons)}），自动前置卸载自保护驱动")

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
