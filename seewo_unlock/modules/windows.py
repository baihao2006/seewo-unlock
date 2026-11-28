# -*- coding: utf-8 -*-
"""④ 窗口层兜底：把锁屏窗挪出屏幕。

为什么不能 WM_CLOSE / ShowWindow(SW_HIDE)：
  seewo 用 windowHookFfi.SubClassWindow 子类化了锁屏窗 WndProc，专吞 "hide / bottom" 消息；
  且 on("close") 里 0ms 重建、每 1000ms 重设 setAlwaysOnTop("screen-saver")。
"挪到屏幕外"不属于它过滤的消息类别，且 reSetLockWindow 只在显示器变化时才重设 bounds。
"""
from .. import win32
from .base import Module

OFF_X = -32000
OFF_Y = -32000


class WindowsModule(Module):
    name = "Window"
    needs_admin = False

    def run(self, ctx):
        if not ctx.cfg.as_bool("WindowFallback"):
            ctx.note("配置关闭，跳过")
            return True

        snap = ctx.refresh()
        if not snap.lock_windows:
            ctx.note("没有锁屏窗")
            return True

        all_ok = True
        for w in snap.lock_windows:
            if ctx.dry_run:
                ctx.note(f"[dry-run] 移出屏幕 {w.describe()}")
                continue
            l, t, r, b = w.rect
            cx, cy = r - l, b - t
            moved = win32.set_window_pos(
                w.hwnd, OFF_X, OFF_Y, cx, cy,
                win32.SWP_NOZORDER | win32.SWP_NOACTIVATE)
            win32.show_window(w.hwnd, win32.SW_MINIMIZE)
            win32.show_window(w.hwnd, win32.SW_HIDE)
            rect_after = win32.window_rect(w.hwnd)
            away = bool(rect_after) and rect_after[0] <= OFF_X + 8
            ctx.note(f"{w.describe()} 移出屏幕 -> {'ok' if moved and away else 'fail'} 新位置={rect_after}")
            if not away:
                all_ok = False
        return all_ok
