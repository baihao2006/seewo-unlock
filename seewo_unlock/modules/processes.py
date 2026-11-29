# -*- coding: utf-8 -*-
"""③ 结束已勾选组件对应的希沃进程。三级降级（agent.md §6.1 / §9.2）：

    ① OpenProcess(0x1FFFFF) —— 逆向发现驱动 PreOp 对 PROCESS_ALL_ACCESS 有放行分支
    ② OpenProcess(PROCESS_TERMINATE)
    ③ taskkill /F
"""
import ctypes
import time

from .. import components, win32
from .base import Module


class ProcessesModule(Module):
    name = "Process"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("KillSeewoProcesses"):
            ctx.mark_bypassed("配置关闭（KillSeewoProcesses=0），跳过")
            return True

        want_names = components.enabled_process_names(ctx.cfg)
        if not want_names:
            ctx.mark_bypassed("未勾选进程类屏蔽组件，跳过")
            return True

        if ctx.dry_run:
            targets = components.target_processes(ctx.cfg, ctx.snap.seewo_procs)
        else:
            targets = components.target_processes(ctx.cfg, win32.list_processes())

        if not targets:
            ctx.note("所选组件当前无运行进程")
            return True

        # 先杀看门狗与核心服务，最后杀助手进程，防止拉起链重试
        targets.sort(key=lambda item: 1 if item[1].lower() == "seewoserviceassistant.exe" else 0)

        all_ok = True
        for pid, name in targets:
            if ctx.dry_run:
                ctx.note(f"[dry-run] kill {name} ({pid})")
                continue
            if not self._kill(pid, name, ctx):
                all_ok = False
        return all_ok

    def _kill(self, pid, name, ctx):
        h, err = win32.open_process(pid, win32.PROCESS_ALL_ACCESS)
        if h:
            try:
                ok = win32.terminate_process(h)
                err2 = ctypes.get_last_error()
                if not ok and win32.wait_for_single_object(h, 0) == 0:
                    ctx.note(f"{name}({pid}) 已退出（句柄已就绪）")
                    return True
                ctx.note(f"{name}({pid}) TerminateProcess[0x1FFFFF] -> {ok} err={err2}")
                if ok:
                    win32.wait_for_single_object(h, 1500)
                    return True
            finally:
                win32.close_handle(h)
        else:
            if err == 87 and not any(p == pid for p, _ in win32.list_processes()):
                ctx.note(f"{name}({pid}) 已退出")
                return True
            ctx.note(f"{name}({pid}) OpenProcess[0x1FFFFF] 失败 err={err}")

        h, err = win32.open_process(pid, win32.PROCESS_TERMINATE)
        if h:
            try:
                ok = win32.terminate_process(h)
                err2 = ctypes.get_last_error()
                if not ok and win32.wait_for_single_object(h, 0) == 0:
                    ctx.note(f"{name}({pid}) 已退出（句柄已就绪）")
                    return True
                ctx.note(f"{name}({pid}) TerminateProcess[0x0001] -> {ok} err={err2}")
                if ok:
                    win32.wait_for_single_object(h, 1500)
                    return True
            finally:
                win32.close_handle(h)
        else:
            if err == 87 and not any(p == pid for p, _ in win32.list_processes()):
                ctx.note(f"{name}({pid}) 已退出")
                return True
            ctx.note(f"{name}({pid}) OpenProcess[0x0001] 失败 err={err}（Ob 回调剥权特征）")

        from .. import shell
        res = shell.taskkill(pid)
        ctx.note(f"{name}({pid}) taskkill -> {res}")
        time.sleep(0.2)
        alive = any(p == pid for p, _ in win32.list_processes())
        return not alive
