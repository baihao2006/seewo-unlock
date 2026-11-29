# -*- coding: utf-8 -*-
"""SeewoUnlock Liquid Glass 桌面控制中心（Tkinter + Pillow + Windows DWM）。"""
import datetime
import os
import queue
import threading
import webbrowser

from .. import (AUTHOR_URL, REPO_URL, config, daemon, detect, elevate, fixer,
                log, paths, persist, win32, __version__)
from .glass import GlassEngine, THEMES
from .renderer import PIPELINE_META, filter_log_entries, render_ui
from .widgets import LOGICAL_H, LOGICAL_W, TkCanvasSurface


def available() -> bool:
    try:
        import tkinter  # noqa: F401
        from PIL import Image, ImageTk  # noqa: F401
        return True
    except Exception:
        return False


class SeewoGlassApp:
    """无边框 Liquid Glass 桌面控制台（支持拖动、托盘联动、后台守护与实时日志）。"""

    def __init__(self, cfg, start_watch: bool = True, start_hidden: bool = False,
                 with_tray: bool = True):
        win32.enable_dpi_awareness()
        import tkinter as tk

        self.tk = tk
        self.cfg = cfg
        self.draft_cfg = config.Config(cfg)
        self.cfg_dirty = False

        self.root = tk.Tk()
        self.root.title("SeewoUnlock")
        self.root.withdraw()

        # 基于当前屏幕 DPI 自适应计算清晰缩放倍率（确保 100%~200% DPI 均不模糊不溢出）
        dpi = float(self.root.winfo_fpixels("1i"))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        raw_scale = max(1.0, min(1.5, dpi / 96.0))
        max_fit = min((sw * 0.90) / LOGICAL_W, (sh * 0.88) / LOGICAL_H)
        self.scale = round(min(raw_scale, max_fit), 2)
        self.win_w = int(round(LOGICAL_W * self.scale))
        self.win_h = int(round(LOGICAL_H * self.scale))

        self.root.overrideredirect(True)
        theme_name = str(cfg.get("Theme", "dark")).lower()
        if theme_name not in THEMES:
            theme_name = "dark"
        self.root.configure(bg=THEMES[theme_name]["win_bg"])

        x = max(0, (sw - self.win_w) // 2)
        y = max(0, (sh - self.win_h) // 2)
        self.root.geometry(f"{self.win_w}x{self.win_h}+{x}+{y}")

        self.canvas = tk.Canvas(
            self.root, width=self.win_w, height=self.win_h,
            highlightthickness=0, bd=0, bg=THEMES[theme_name]["win_bg"],
        )
        self.canvas.pack(fill="both", expand=True)

        self.engine = GlassEngine()
        self.surface = TkCanvasSurface(self.canvas, scale=self.scale)
        self.events = queue.Queue()

        self.tab = "overview"
        self.hover = None
        self.busy = False
        self.log_filter = "all"
        self.log_offset = 0
        self.toast = None
        self._toast_after = None
        self._redraw_after = None
        self._drain_after = None
        self._periodic_after = None
        self._drag_origin = None
        self._needs_redraw = False
        self._closed = False
        self._hwnd = 0
        self._task_busy = False
        self._drain_ticks = 0
        self._ui_mutex = daemon.acquire_ui_mutex()

        self.last_snap = detect.Snapshot()
        self.task_boot = False
        self.task_logon = False
        self.run_hklm = False
        self.run_hkcu = False
        self.external_guard = False
        self.last_action_time = "暂无"
        self.last_action_summary = "待命"
        self.step_states = {m[0]: "idle" for m in PIPELINE_META}
        self.step_notes = {}

        self._watch_stop = threading.Event()
        self._watch_thread = None
        self._guard_active = False
        self._user_paused_guard = False
        self._tray = None
        self._with_tray = bool(with_tray)

        self._log_listener = lambda entry: self.events.put(("log", entry))
        log.add_listener(self._log_listener)

        self._callbacks = self._build_callbacks()
        self._bind_events()

        self.root.update_idletasks()
        self._hwnd = win32.get_hwnd_from_tk(self.root)
        self._apply_window_style()
        self._apply_icon()

        if start_watch:
            self._start_watch()
        if self._with_tray:
            self._start_tray()

        self.redraw()
        self._trigger_deep_scan(include_tasks=True)
        if not start_hidden:
            self.show_window()

        self._drain_after = self.root.after(45, self._drain_events)
        self._periodic_after = self.root.after(15000, self._periodic_status_refresh)

    def _apply_icon(self):
        try:
            from PIL import ImageTk
            self._win_icon = ImageTk.PhotoImage(self.engine.app_icon(64))
            self.root.iconphoto(True, self._win_icon)
        except Exception:
            pass

    def _theme_name(self) -> str:
        t = str(self.draft_cfg.get("Theme", self.cfg.get("Theme", "dark"))).lower()
        return t if t in THEMES else "dark"

    def _apply_window_style(self):
        t = self._theme_name()
        th = THEMES[t]
        op = max(82, min(100, int(self.draft_cfg.get("WindowOpacity", 96))))
        try:
            self.root.configure(bg=th["win_bg"])
            self.canvas.configure(bg=th["win_bg"])
            # 注意：SetLayeredWindowAttributes(-alpha) 会重设 GWL_EXSTYLE，因此必须在之后恢复 APPWINDOW
            self.root.attributes("-alpha", op / 100.0)
        except Exception:
            pass
        if self._hwnd:
            win32.setup_frameless_taskbar_window(self._hwnd)
            win32.apply_dwm_attributes(
                self._hwnd, dark=(t == "dark"), round_corners=True,
                border_rgb=th["dwm_border"], extend_shadow=True,
            )

    def _build_callbacks(self) -> dict:
        cb = {}
        for tab_key in ("overview", "pipeline", "settings", "logs"):
            cb[f"tab:{tab_key}"] = (lambda k=tab_key: self._switch_tab(k))

        cb["win:min"] = self._minimize
        cb["win:tray"] = self.hide_to_tray
        cb["win:close"] = self._on_close_btn
        cb["act:theme"] = self._toggle_theme
        cb["act:elevate"] = self._request_elevate
        cb["act:fix"] = lambda: self._run_chain_async(dry_run=False, force=True, ipc=False)
        cb["act:dry"] = lambda: self._run_chain_async(dry_run=True, force=True, ipc=False)
        cb["act:ipc"] = lambda: self._run_chain_async(dry_run=False, force=True, ipc=True)
        cb["act:scan"] = self._trigger_deep_scan
        cb["act:toggle_guard"] = self._toggle_guard
        cb["act:toggle_autostart"] = self._toggle_autostart
        cb["act:install"] = self._install_autostart
        cb["act:uninstall"] = self._uninstall_autostart
        cb["act:opendir"] = self._open_data_dir
        cb["act:open_author"] = lambda: self._open_url(AUTHOR_URL, "作者 GitHub 主页")
        cb["act:open_repo"] = lambda: self._open_url(REPO_URL, "项目仓库")

        for key in (
            "UnloadFilters", "DisableServices", "ClearServiceRecovery",
            "KillSeewoProcesses", "WindowFallback", "FreezeReset",
            "DisableKernelDrivers", "IpcUnlock", "TrayOnStart",
        ):
            cb[f"cfg_toggle:{key}"] = (lambda k=key: self._toggle_cfg(k))

        cb["cfg_mode:OnDemand"] = lambda: self._set_cfg("Mode", "OnDemand")
        cb["cfg_mode:Preemptive"] = lambda: self._set_cfg("Mode", "Preemptive")
        cb["cfg_theme:dark"] = lambda: self._set_theme("dark")
        cb["cfg_theme:light"] = lambda: self._set_theme("light")

        for key, step, lo, hi in (
            ("PollSeconds", 1, 1, 60),
            ("PollWhenPreemptive", 1, 1, 60),
            ("WindowRecheckMs", 100, 100, 2000),
            ("WindowOpacity", 2, 84, 100),
        ):
            cb[f"cfg_dec:{key}"] = (lambda k=key, s=step, a=lo, b=hi: self._step_cfg(k, -s, a, b))
            cb[f"cfg_inc:{key}"] = (lambda k=key, s=step, a=lo, b=hi: self._step_cfg(k, s, a, b))

        cb["cfg:save"] = self._save_cfg
        cb["cfg:reset"] = self._reset_cfg

        for fk in ("all", "warn", "module"):
            cb[f"log_filter:{fk}"] = (lambda k=fk: self._set_log_filter(k))
        cb["log:copy"] = self._copy_logs
        cb["log:clear"] = self._clear_logs
        return cb

    def _bind_events(self):
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Leave>", self._on_leave)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.root.protocol("WM_DELETE_WINDOW", self.quit_app)

    def _on_motion(self, ev):
        hit = self.surface.hit_test(ev.x, ev.y)
        hk = hit["hover_key"] if hit else None
        cursor = hit["cursor"] if (hit and hit.get("callback")) else "arrow"
        try:
            self.canvas.configure(cursor=cursor)
        except Exception:
            pass
        if hk != self.hover:
            self.hover = hk
            self._schedule_redraw()

    def _on_leave(self, _ev):
        if self.hover is not None:
            self.hover = None
            self._schedule_redraw()

    def _on_press(self, ev):
        hit = self.surface.hit_test(ev.x, ev.y)
        if hit and hit.get("callback"):
            self._drag_origin = None
            hit["callback"]()
            return
        if hit and hit.get("drag_window"):
            self._drag_origin = (ev.x_root - self.root.winfo_x(), ev.y_root - self.root.winfo_y())

    def _on_drag(self, ev):
        if self._drag_origin is not None:
            nx = int(ev.x_root - self._drag_origin[0])
            ny = int(ev.y_root - self._drag_origin[1])
            if self._hwnd:
                win32.set_window_pos(
                    self._hwnd, nx, ny, 0, 0,
                    win32.SWP_NOSIZE | win32.SWP_NOZORDER | win32.SWP_NOACTIVATE,
                )
            else:
                self.root.geometry(f"{nx:+d}{ny:+d}")

    def _on_release(self, _ev):
        self._drag_origin = None

    def _on_wheel(self, ev):
        if self.tab != "logs":
            return
        max_off = max(0, len(self._filtered_logs()) - 18)
        delta = 3 if ev.delta > 0 else -3
        self.log_offset = max(0, min(max_off, self.log_offset + delta))
        self._schedule_redraw()

    # ---- Navigation & Window Actions ----
    def _switch_tab(self, tab_key: str):
        self.tab = tab_key
        if tab_key == "logs":
            self.log_offset = 0
        self.redraw()

    def _minimize(self):
        if self._hwnd:
            win32.minimize_window(self._hwnd)

    def show_window(self):
        self.root.deiconify()
        self.root.update_idletasks()
        self._hwnd = win32.get_hwnd_from_tk(self.root)
        self._apply_window_style()
        if self._hwnd:
            win32.restore_window(self._hwnd)
        self.root.lift()
        self.redraw()

    def hide_to_tray(self):
        if self._tray is None or not self._tray.running:
            self._minimize()
            self.show_toast("未启用系统托盘，已最小化到任务栏")
            return
        self.root.withdraw()

    def _on_close_btn(self):
        if self._tray is not None and self._tray.running and self.cfg.as_bool("TrayOnStart"):
            self.root.withdraw()
        else:
            self.quit_app()

    def quit_app(self):
        if self._closed:
            return
        self._closed = True
        self._guard_active = False
        self._watch_stop.set()
        log.remove_listener(self._log_listener)
        for attr in ("_redraw_after", "_toast_after", "_drain_after", "_periodic_after"):
            aid = getattr(self, attr, None)
            if aid is not None:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass
                setattr(self, attr, None)
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
        if self._ui_mutex:
            win32.close_handle(self._ui_mutex)
            self._ui_mutex = None
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    def show_toast(self, text: str, duration_ms: int = 2600):
        self.toast = text
        if self._toast_after is not None:
            try:
                self.root.after_cancel(self._toast_after)
            except Exception:
                pass
        self._toast_after = self.root.after(duration_ms, self._clear_toast)
        self._schedule_redraw()

    def _clear_toast(self):
        self._toast_after = None
        self.toast = None
        self._schedule_redraw()

    # ---- Settings Actions ----
    def _toggle_theme(self):
        cur = self._theme_name()
        nxt = "light" if cur == "dark" else "dark"
        self.draft_cfg["Theme"] = nxt
        self.cfg["Theme"] = nxt
        config.save(self.cfg)
        self.engine.clear_cache()
        self.surface.clear_photo_cache()
        self._apply_window_style()
        self.redraw()
        self.show_toast(f"已切换为{THEMES[nxt]['label']}主题")

    def _set_theme(self, theme_name: str):
        self.draft_cfg["Theme"] = theme_name
        self.cfg_dirty = True
        self.engine.clear_cache()
        self.surface.clear_photo_cache()
        self._apply_window_style()
        self.redraw()

    def _toggle_cfg(self, key: str):
        cur = self.draft_cfg.as_bool(key)
        self.draft_cfg[key] = 0 if cur else 1
        self.cfg_dirty = True
        self.redraw()

    def _set_cfg(self, key: str, value):
        self.draft_cfg[key] = value
        self.cfg_dirty = True
        self.redraw()

    def _step_cfg(self, key: str, delta: int, lo: int, hi: int):
        cur = self.draft_cfg.as_int(key)
        nxt = max(lo, min(hi, cur + delta))
        self.draft_cfg[key] = nxt
        self.cfg_dirty = True
        if key == "WindowOpacity":
            self._apply_window_style()
        self.redraw()

    def _save_cfg(self):
        for k in config.DEFAULTS:
            self.cfg[k] = self.draft_cfg.get(k, config.DEFAULTS[k])
        config.save(self.cfg)
        self.cfg_dirty = False
        # 托盘开关即时热生效
        want_tray = self.cfg.as_bool("TrayOnStart")
        if want_tray and (self._tray is None or not self._tray.running):
            self._with_tray = True
            self._start_tray()
        elif not want_tray and self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
            self._tray = None
            self._with_tray = False
        self._apply_window_style()
        self.redraw()
        self.show_toast("配置已保存")

    def _reset_cfg(self):
        self.draft_cfg = config.Config(config.DEFAULTS)
        self.cfg_dirty = True
        self.engine.clear_cache()
        self.surface.clear_photo_cache()
        self._apply_window_style()
        self.redraw()
        self.show_toast("已恢复默认配置，请点击保存")

    # ---- Log Actions ----
    def _filtered_logs(self):
        return filter_log_entries(log.recent_entries(), self.log_filter)

    def _set_log_filter(self, fk: str):
        self.log_filter = fk
        self.log_offset = 0
        self.redraw()

    def _copy_logs(self):
        entries = self._filtered_logs()
        if not entries:
            self.show_toast("当前没有可复制的日志")
            return
        text = "\n".join(f"{ts} [{lvl}] {msg}" for ts, lvl, msg in entries)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.show_toast(f"已复制 {len(entries)} 条日志")
        except Exception:
            self.show_toast("剪贴板访问失败")

    def _clear_logs(self):
        log.clear_entries()
        self.log_offset = 0
        self.redraw()
        self.show_toast("已清空日志")

    # ---- Background Worker & Daemon Control ----
    def _start_watch(self):
        if self._watch_thread is not None and self._watch_thread.is_alive():
            self._guard_active = True
            return
        if daemon.is_external_watch_running():
            self.external_guard = True
            self._guard_active = False
            return
        self._watch_stop.clear()
        self.external_guard = False
        self._guard_active = True

        def _worker():
            reason = "stopped"
            try:
                reason = daemon.watch(
                    self.cfg,
                    stop_event=self._watch_stop,
                    on_snapshot=lambda snap: self.events.put(("light_snap", snap)),
                    on_disposal=lambda res, ctx: self.events.put(("disposal_done", (res, ctx))),
                )
            except Exception as e:  # noqa: BLE001
                log.get().exception("后台守护线程异常")
                reason = f"error:{e}"
            self.events.put(("watch_exit", reason))

        self._watch_thread = threading.Thread(target=_worker, daemon=True, name="ui-watch")
        self._watch_thread.start()

    def _stop_watch(self):
        self._guard_active = False
        self._watch_stop.set()
        if self.external_guard:
            try:
                with open(paths.stop_flag(), "w", encoding="utf-8") as f:
                    f.write("stop")
            except Exception:
                pass

    def _toggle_guard(self):
        if self._guard_active and self._watch_thread is not None and self._watch_thread.is_alive():
            self._user_paused_guard = True
            self._guard_active = False
            self._watch_stop.set()
            self.redraw()
            self.show_toast("已暂停后台守护")
        elif self.external_guard:
            self._user_paused_guard = True
            self._stop_watch()
            self.redraw()
            self.show_toast("已向外部守护发送停止信号")
            self.root.after(1200, lambda: self._trigger_deep_scan(include_tasks=False))
        else:
            self._user_paused_guard = False
            self._start_watch()
            self.redraw()
            self.show_toast("后台守护已启动")

    def _start_tray(self):
        try:
            from .. import tray
            if not tray.available():
                return
            self._tray = tray.TrayController(
                self.cfg,
                on_open=lambda: self.events.put(("show", None)),
                on_fix=lambda: self.events.put(("trigger_fix", None)),
                on_quit=lambda: self.events.put(("quit", None)),
            )
            self._tray.start()
        except Exception as e:  # noqa: BLE001
            log.get().warning("托盘初始化失败: %s", e)
            self._tray = None

    def _trigger_deep_scan(self, include_tasks: bool = True):
        def _job():
            try:
                snap = detect.scan(deep=True)
                if include_tasks:
                    st = persist.autostart_status()
                    logon, boot = st["logon"], st["boot"]
                    rhklm, rhkcu = st["run_hklm"], st["run_hkcu"]
                else:
                    logon, boot = self.task_logon, self.task_boot
                    rhklm, rhkcu = self.run_hklm, self.run_hkcu
                ext = daemon.is_external_watch_running()
                self.events.put(("deep_snap", (snap, logon, boot, rhklm, rhkcu, ext)))
            except Exception as e:  # noqa: BLE001
                log.get().warning("深度扫描异常: %s", e)

        threading.Thread(target=_job, daemon=True, name="ui-scan").start()

    def _periodic_status_refresh(self):
        self._periodic_after = None
        if self._closed:
            return
        self._trigger_deep_scan(include_tasks=False)
        self._periodic_after = self.root.after(15000, self._periodic_status_refresh)

    def _run_chain_async(self, dry_run: bool = False, force: bool = True, ipc: bool = False):
        if self.busy:
            self.show_toast("正在执行处置，请稍候")
            return
        self.busy = True
        self.step_states = {m[0]: "idle" for m in PIPELINE_META}
        self.step_notes = {}
        self.redraw()

        run_cfg = config.Config(self.cfg)
        if ipc:
            run_cfg["IpcUnlock"] = 1

        def _on_step(name, state_name, notes):
            self.events.put(("step", (name, state_name, notes)))

        def _job():
            try:
                results, _text, ctx, snap = daemon.run_once_detailed(
                    run_cfg, dry_run=dry_run, force=force, on_step=_on_step,
                )
                self.events.put(("manual_done", (results, ctx, snap, dry_run)))
            except Exception as e:  # noqa: BLE001
                log.get().exception("处置链执行异常")
                self.events.put(("manual_error", str(e)))

        threading.Thread(target=_job, daemon=True, name="ui-chain").start()

    def _autostart_any(self) -> bool:
        return bool(self.task_boot or self.task_logon or self.run_hklm or self.run_hkcu)

    def _toggle_autostart(self):
        if self._task_busy:
            self.show_toast("正在更新开机自启设置，请稍候")
            return
        if self._autostart_any():
            self._uninstall_autostart()
        else:
            self._install_autostart()

    def _install_autostart(self):
        if self._task_busy:
            self.show_toast("正在更新开机自启设置，请稍候")
            return
        self._task_busy = True

        def _job():
            try:
                exe = persist.copy_self()
                ok, msg = persist.install_detailed(exe, self.cfg)
                config.save(self.cfg)
                st = persist.autostart_status()
                self.events.put(("task_updated", (ok, msg, st["logon"], st["boot"], st["run_hklm"], st["run_hkcu"])))
            except Exception as e:  # noqa: BLE001
                log.get().warning("安装自启异常: %s", e)
                self.events.put((
                    "task_updated",
                    (False, f"安装自启失败: {e}", self.task_logon, self.task_boot, self.run_hklm, self.run_hkcu),
                ))

        threading.Thread(target=_job, daemon=True).start()

    def _uninstall_autostart(self):
        if self._task_busy:
            self.show_toast("正在更新开机自启设置，请稍候")
            return
        if not win32.is_admin() and (self.task_boot or self.task_logon or self.run_hklm):
            self.show_toast("移除系统级自启需要管理员权限，请先点击顶部「提权运行」")
            return
        self._task_busy = True

        def _job():
            try:
                ok = persist.uninstall()
                persist.remove_legacy_autorun()
                st = persist.autostart_status()
                msg = "已关闭开机自启" if ok else "移除自启失败"
                self.events.put(("task_updated", (ok, msg, st["logon"], st["boot"], st["run_hklm"], st["run_hkcu"])))
            except Exception as e:  # noqa: BLE001
                log.get().warning("移除自启异常: %s", e)
                self.events.put((
                    "task_updated",
                    (False, f"移除自启失败: {e}", self.task_logon, self.task_boot, self.run_hklm, self.run_hkcu),
                ))

        threading.Thread(target=_job, daemon=True).start()

    def _open_data_dir(self):
        try:
            os.startfile(paths.data_dir())
        except Exception:
            self.show_toast("无法打开目录: " + paths.data_dir())

    def _open_url(self, url: str, label: str):
        try:
            if not webbrowser.open(url):
                os.startfile(url)
            self.show_toast(f"已在浏览器打开{label}")
        except Exception:
            try:
                os.startfile(url)
                self.show_toast(f"已在浏览器打开{label}")
            except Exception:
                self.show_toast("无法打开链接: " + url)

    def _request_elevate(self):
        if win32.is_admin():
            return
        was_watching = self._guard_active
        self._guard_active = False
        self._watch_stop.set()
        if self._watch_thread is not None and self._watch_thread.is_alive():
            self._watch_thread.join(timeout=0.6)
        if elevate.relaunch_as_admin(["--ui"]):
            self.quit_app()
        else:
            if was_watching:
                self._start_watch()
            self.redraw()
            self.show_toast("UAC 提权已取消或失败")

    # ---- Event Loop & Redraw ----
    def _snap_sig(self, snap):
        return (
            len(snap.lock_windows),
            tuple(snap.seewo_procs),
            tuple(snap.filters),
            tuple(snap.services),
            tuple(snap.drivers),
            bool(snap.is_admin),
        )

    def _drain_events(self):
        self._drain_after = None
        if self._closed:
            return
        dirty = False
        for _ in range(80):
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "light_snap":
                prev = (len(self.last_snap.lock_windows), tuple(self.last_snap.seewo_procs), bool(self.last_snap.is_admin))
                curr = (len(payload.lock_windows), tuple(payload.seewo_procs), bool(payload.is_admin))
                if curr != prev:
                    self.last_snap.lock_windows = payload.lock_windows
                    self.last_snap.seewo_procs = payload.seewo_procs
                    self.last_snap.is_admin = payload.is_admin
                    self._sync_tray_status()
                    dirty = True
            elif kind == "deep_snap":
                snap, logon, boot, rhklm, rhkcu, ext = payload
                was_ext = self.external_guard
                prev = (
                    self._snap_sig(self.last_snap), self.task_logon, self.task_boot,
                    self.run_hklm, self.run_hkcu, self.external_guard,
                )
                curr = (self._snap_sig(snap), logon, boot, rhklm, rhkcu, ext)
                if curr != prev:
                    self.last_snap = snap
                    self.task_logon = logon
                    self.task_boot = boot
                    self.run_hklm = rhklm
                    self.run_hkcu = rhkcu
                    self.external_guard = ext
                    if was_ext and not ext and not self._guard_active and not self._user_paused_guard:
                        self._start_watch()
                    self._sync_tray_status()
                    dirty = True
            elif kind == "step":
                name, st, notes = payload
                self.step_states[name] = st
                if notes:
                    self.step_notes[name] = notes[-1]
                dirty = True
            elif kind == "manual_done":
                results, _ctx, snap, dry_run = payload
                self.busy = False
                self.last_snap = snap
                self.last_action_time = datetime.datetime.now().strftime("%H:%M:%S")
                if results:
                    ok_cnt = sum(1 for v in results.values() if v is True)
                    self.last_action_summary = f"{'模拟 ' if dry_run else ''}完成 {ok_cnt}/{len(results)}"
                self.show_toast("模拟运行完成（未修改系统）" if dry_run else "处置执行完成")
                self._sync_tray_status()
                dirty = True
            elif kind == "manual_error":
                self.busy = False
                self.last_action_time = datetime.datetime.now().strftime("%H:%M:%S")
                self.last_action_summary = "执行异常"
                self.show_toast(f"执行异常: {payload}")
                self._sync_tray_status()
                dirty = True
            elif kind == "disposal_done":
                results, ctx = payload
                self.last_action_time = datetime.datetime.now().strftime("%H:%M:%S")
                ok_cnt = sum(1 for v in results.values() if v is True)
                self.last_action_summary = f"自动处置 {ok_cnt}/{len(results)}"
                if ctx is not None and ctx.snap is not None:
                    self.last_snap = ctx.snap
                for mod_name, val in results.items():
                    self.step_states[mod_name] = "skip" if val is None else ("ok" if val else "fail")
                self._sync_tray_status()
                dirty = True
            elif kind == "watch_exit":
                if payload == "already-running":
                    self.external_guard = True
                    self._guard_active = False
                else:
                    self._guard_active = False
                    self.external_guard = False
                dirty = True
            elif kind == "task_updated":
                _ok, msg, logon, boot, rhklm, rhkcu = payload
                self._task_busy = False
                self.task_logon = logon
                self.task_boot = boot
                self.run_hklm = rhklm
                self.run_hkcu = rhkcu
                self.show_toast(msg)
                dirty = True
            elif kind == "show":
                self.show_window()
            elif kind == "trigger_fix":
                self._run_chain_async(dry_run=False, force=True, ipc=False)
            elif kind == "quit":
                self.quit_app()
                return
            elif kind == "log":
                if self.tab == "logs":
                    dirty = True

        self._drain_ticks += 1
        if self._drain_ticks % 8 == 0:
            sf = paths.show_flag()
            if os.path.exists(sf):
                try:
                    os.remove(sf)
                except Exception:
                    pass
                self.show_window()

        if dirty or self._needs_redraw:
            self._needs_redraw = False
            self.redraw()

        if not self._closed:
            self._drain_after = self.root.after(45, self._drain_events)

    def _sync_tray_status(self):
        if self._tray is None:
            return
        if self.busy:
            self._tray.set_status("working")
        elif self.last_snap.has_lock:
            self._tray.set_status("alert")
        else:
            self._tray.set_status("safe")

    def _schedule_redraw(self):
        self._needs_redraw = True
        if self._redraw_after is None and not self._closed:
            self._redraw_after = self.root.after(12, self._flush_redraw)

    def _flush_redraw(self):
        self._redraw_after = None
        if self._needs_redraw and not self._closed:
            self._needs_redraw = False
            self.redraw()

    def _build_state(self) -> dict:
        snap = self.last_snap
        guard_state = "paused"
        if self._guard_active and self._watch_thread is not None and self._watch_thread.is_alive():
            guard_state = "embedded"
        elif self.external_guard:
            guard_state = "external"

        if self.busy:
            mood = "working"
        elif snap.has_lock:
            mood = "alert"
        else:
            mood = "calm"

        proc_names = [n for _, n in snap.seewo_procs]
        proc_detail = ", ".join(proc_names[:3]) if proc_names else "无运行进程"
        if len(proc_names) > 3:
            proc_detail += f" +{len(proc_names) - 3}"

        if snap.filters:
            filter_detail = ", ".join(snap.filters)
        elif snap.is_admin:
            filter_detail = "SeewoKeLiteLady 未加载"
        else:
            filter_detail = "需管理员权限查询"

        lock_detail = (
            f"{snap.lock_windows[0].proc or '未知进程'} ({len(snap.lock_windows)})"
            if snap.lock_windows
            else "无阻挡窗口"
        )
        svc_detail = (
            f"服务 {len(snap.services)} · 驱动 {len(snap.drivers)}"
            if (snap.services or snap.drivers)
            else "无关联服务 · 白板已排除"
        )

        return {
            "theme": self._theme_name(),
            "mood": mood,
            "tab": self.tab,
            "hover": self.hover,
            "version": f"v{__version__}",
            "guard_state": guard_state,
            "busy": self.busy,
            "is_admin": snap.is_admin,
            "mode": self.cfg.as_mode(),
            "poll_seconds": (
                self.cfg.as_int("PollWhenPreemptive")
                if self.cfg.as_mode() == "Preemptive"
                else self.cfg.as_int("PollSeconds")
            ),
            "last_action_time": self.last_action_time,
            "last_action_summary": self.last_action_summary,
            "task_boot": self.task_boot,
            "task_logon": self.task_logon,
            "run_hklm": self.run_hklm,
            "run_hkcu": self.run_hkcu,
            "lock_count": len(snap.lock_windows),
            "lock_detail": lock_detail,
            "proc_count": len(snap.seewo_procs),
            "proc_detail": proc_detail,
            "filter_count": len(snap.filters),
            "filter_detail": filter_detail,
            "service_count": len(snap.services),
            "driver_count": len(snap.drivers),
            "svc_detail": svc_detail,
            "step_states": dict(self.step_states),
            "step_notes": dict(self.step_notes),
            "cfg": dict(self.cfg),
            "draft_cfg": dict(self.draft_cfg),
            "cfg_dirty": self.cfg_dirty,
            "data_dir": paths.data_dir(),
            "config_file": paths.config_file(),
            "report_file": paths.report_file(),
            "log_file": paths.log_file(),
            "logs": log.recent_entries(),
            "log_filter": self.log_filter,
            "log_offset": self.log_offset,
            "toast": self.toast,
        }

    def redraw(self):
        if self._closed:
            return
        self.surface.begin_frame()
        render_ui(self.surface, self.engine, self._build_state(), callbacks=self._callbacks)
        self.surface.end_frame()

    def run(self):
        self.root.mainloop()


def run_app(cfg, start_watch: bool = True, start_hidden: bool = False, with_tray: bool = True):
    app = SeewoGlassApp(
        cfg, start_watch=start_watch, start_hidden=start_hidden, with_tray=with_tray,
    )
    app.run()
