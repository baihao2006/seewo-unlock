# -*- coding: utf-8 -*-
"""② 停 + 禁用已勾选组件对应的希沃服务，并清掉 SCM 的失败自动重启（sc failure）。

对应逆向结论（agent.md §3.2 / §3.3）：
  - SeewoCoreService 配有 sc failure 30s/60s/1h 自动重启 + /guardInterval=20 看门狗；
  - 始终排除教学软件（EasiNote 等）与高危磁盘引导驱动（SWAce / SWBrook / SWFreeze）。
"""
from .. import components
from .base import Module

# 磁盘/文件系统相关驱动：绝不直接 sc disable 防止蓝屏或破坏卷
RISKY_DRIVERS = components.RISKY_DRIVERS


class ServicesModule(Module):
    name = "Service"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("DisableServices"):
            ctx.mark_bypassed("配置关闭（DisableServices=0），跳过")
            return True

        if not components.step_is_active(ctx.cfg, self.name):
            ctx.mark_bypassed("未勾选服务类屏蔽组件，跳过")
            return True

        targets = components.target_services_and_drivers(ctx.cfg, ctx.snap)
        if not targets:
            ctx.note("所选组件未发现可停用的希沃服务")
            return True

        all_ok = True
        for svc, is_driver in targets:
            if ctx.dry_run:
                ctx.note(f"[dry-run] 停用{'驱动' if is_driver else '服务'} {svc}")
                continue
            if not is_driver and ctx.cfg.as_bool("ClearServiceRecovery"):
                r = shell_sc_failure(svc)
                ctx.note(f"清恢复策略 {svc} -> {r}")
            cfg = shell_disable(svc)
            stop = shell_stop(svc)
            # 1062=未启动，1060=不存在，1052=服务声明 NOT_STOPPABLE（如 SeewoCoreService，交由下一步强杀进程）
            stopped = stop.ok or stop.code in (1052, 1060, 1062)
            if stop.code in (1060, 1062):
                stop_tag = "already-stopped"
            elif stop.code == 1052:
                stop_tag = "not-stoppable(待进程步终止)"
            else:
                stop_tag = "ok" if stop.ok else f"fail({stop.code})"
            ctx.note(f"{svc} disable={'ok' if cfg.ok else f'fail({cfg.code})'} stop={stop_tag}")
            if not cfg.ok or not stopped:
                all_ok = False
        return all_ok


def shell_sc_failure(svc):
    from .. import shell
    r = shell.sc("failure", svc, "reset=", "0", "actions=", "")
    if not r.ok:
        r = shell.sc("failure", svc, "reset=", "0")
    return r


def shell_stop(svc):
    from .. import shell
    return shell.sc("stop", svc)


def shell_disable(svc):
    from .. import shell
    return shell.sc("config", svc, "start=", "disabled")
