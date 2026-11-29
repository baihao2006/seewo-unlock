# -*- coding: utf-8 -*-
"""④ 窗口层屏蔽：把全屏锁屏窗挪出屏幕（默认核心守护能力，不杀进程、不动服务）。

为什么不能 WM_CLOSE / ShowWindow(SW_HIDE)（agent.md §5.1–§5.3）：
  seewo 用 windowHookFfi.SubClassWindow 子类化了锁屏窗 WndProc，专吞 "hide / bottom" 消息；
  且 on("close") 里 0ms 重建、每 1000ms 重设 setAlwaysOnTop("screen-saver")。
"挪到屏幕外"不属于它过滤的消息类别，且 reSetLockWindow 只在显示器变化时才重设 bounds。
"""
import ctypes
import time

from .. import components, win32
from .base import Module

OFF_X = -32000
OFF_Y = -32000


class WindowsModule(Module):
    name = "Window"
    needs_admin = False

    def run(self, ctx):
        if not components.is_enabled(ctx.cfg, "lockscreen"):
            ctx.mark_bypassed("未勾选「全屏锁屏窗口」，跳过")
            return True
        if not ctx.cfg.as_bool("WindowFallback"):
            ctx.mark_bypassed("配置关闭（WindowFallback=0），跳过")
            return True

        snap = ctx.snap if ctx.dry_run else ctx.refresh(deep=False)
        if not snap.lock_windows:
            ctx.note("没有锁屏窗")
            return True

        moved_entries = []
        for w in snap.lock_windows:
            if ctx.dry_run:
                ctx.note(f"[dry-run] 移出屏幕 {w.describe()}")
                continue
            moved = win32.set_window_pos(
                w.hwnd, OFF_X, OFF_Y, 0, 0,
                win32.SWP_NOSIZE | win32.SWP_NOZORDER | win32.SWP_NOACTIVATE)
            err = 0 if moved else ctypes.get_last_error()
            moved_entries.append((w, moved, err))

        if ctx.dry_run:
            return True

        recheck_s = max(0.05, min(ctx.cfg.as_int("WindowRecheckMs"), 2000) / 1000.0)
        time.sleep(recheck_s)

        all_ok = True
        for w, moved, err in moved_entries:
            if not win32.is_window(w.hwnd) or not win32.is_visible(w.hwnd):
                ctx.note(f"{w.describe()} 移出屏幕 -> ok（窗口已销毁或不可见）")
                continue
            rect_after = win32.window_rect(w.hwnd)
            away = bool(rect_after) and (rect_after[0] <= OFF_X + 8 or rect_after[1] <= OFF_Y + 8)
            err_tag = f" err={err}" if err else ""
            ctx.note(f"{w.describe()} 移出屏幕 -> {'ok' if moved and away else 'fail'}{err_tag} 新位置={rect_after}")
            if not away:
                all_ok = False
        return all_ok
