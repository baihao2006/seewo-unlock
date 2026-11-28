# -*- coding: utf-8 -*-
"""③ 结束希沃进程。三级降级：

    ① OpenProcess(0x1FFFFF) —— 逆向发现驱动 PreOp 对 PROCESS_ALL_ACCESS 有放行分支
    ② OpenProcess(PROCESS_TERMINATE)
    ③ taskkill /F
"""
import ctypes
import time

from .. import win32
from .base import Module


class ProcessesModule(Module):
    name = "Process"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("KillSeewoProcesses"):
            ctx.note("配置关闭，跳过")
            return True

        targets = list(ctx.snap.seewo_procs)
        if not targets:
            ctx.note("没有希沃进程在跑")
            return True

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
                ctx.note(f"{name}({pid}) TerminateProcess[0x1FFFFF] -> {ok} err={err2}")
                if ok:
                    return True
            finally:
                win32.close_handle(h)
        else:
            ctx.note(f"{name}({pid}) OpenProcess[0x1FFFFF] 失败 err={err}")

        h, err = win32.open_process(pid, win32.PROCESS_TERMINATE)
        if h:
            try:
                ok = win32.terminate_process(h)
                ctx.note(f"{name}({pid}) TerminateProcess[0x0001] -> {ok} err={ctypes.get_last_error()}")
                if ok:
                    return True
            finally:
                win32.close_handle(h)
        else:
            ctx.note(f"{name}({pid}) OpenProcess[0x0001] 失败 err={err}（Ob 回调剥权特征）")

        from .. import shell
        res = shell.taskkill(pid)
        ctx.note(f"{name}({pid}) taskkill -> {res}")
        time.sleep(0.2)
        alive = any(p == pid for p, _ in win32.list_processes())
        return not alive
