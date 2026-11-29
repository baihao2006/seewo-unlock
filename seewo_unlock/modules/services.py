# -*- coding: utf-8 -*-
"""② 停 + 禁用希沃服务，并清掉 SCM 的失败自动重启（sc failure）。

对应逆向结论：SeewoCore\\install.bat 里
    sc failure SeewoCoreService reset= 300 actions= restart/30000/restart/60000/restart/3600000
以及 ota_install.bat 的 /guardInterval=20 —— 不清它，进程杀了会被拉回来。
"""
from .base import Module

# 磁盘/文件系统相关驱动，只有显式打开 DisableKernelDrivers 才动
RISKY_DRIVERS = ("swace", "swbrook", "swfreeze", "swfrz")


class ServicesModule(Module):
    name = "Service"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("DisableServices"):
            ctx.note("配置关闭，跳过")
            return True

        targets = [
            (svc, False) for svc in ctx.snap.services
            if not any(k in svc.lower() for k in RISKY_DRIVERS)
        ]
        if ctx.cfg.as_bool("DisableKernelDrivers"):
            for d in ctx.snap.drivers:
                if not any(k in d.lower() for k in RISKY_DRIVERS):
                    targets.append((d, True))

        if not targets:
            ctx.note("没有发现希沃服务")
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
