# -*- coding: utf-8 -*-
"""SeewoUnlock v2.1.0 核心逻辑、Bug 回归与 Liquid Glass UI 冒烟测试。"""
import base64
import ctypes
import json
import os
import socket
import struct
import tempfile
import threading
import unittest
from unittest import mock

from seewo_unlock import cli, config, daemon, detect, elevate, paths, shell, win32
from seewo_unlock.modules.base import Context
from seewo_unlock.modules.freeze import _extract_exe_path
from seewo_unlock.modules.ipc import MiniWS, unlock_via_cdp
from seewo_unlock.modules.report import ReportModule
from seewo_unlock.modules.services import ServicesModule
from seewo_unlock.modules.windows import WindowsModule


class CoreRegressionTests(unittest.TestCase):
    def test_paths_source_dir(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertEqual(os.path.normcase(paths.app_dir()), os.path.normcase(root))
        self.assertEqual(
            os.path.normcase(paths.exe_path()),
            os.path.normcase(os.path.join(root, "unlock.py")),
        )
        self.assertTrue(paths.report_file().endswith("last_report.txt"))

    def test_win32_64bit_signatures(self):
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual(ctypes.sizeof(win32.PROCESSENTRY32W), 568)
        self.assertIs(win32.shell32.ShellExecuteW.restype, ctypes.c_void_p)
        self.assertIs(win32.kernel32.WaitForSingleObject.restype, ctypes.wintypes.DWORD)

    def test_detect_chrome_widgetwin_1_match_and_guard(self):
        # hwnd 101: 真正的希沃锁屏窗 (SeewoServiceAssistant.exe + Chrome_WidgetWin_1 + 空标题)
        # hwnd 102: 正常全屏 Chrome 浏览器 (有标题且非 toolwindow) -> 不应误报
        # hwnd 103: 未知进程 + Chrome_WidgetWin_1 + 空标题 + toolwindow + topmost -> 弱信号命中
        windows = {
            101: ("Chrome_WidgetWin_1", "", (0, 0, 1920, 1080), 2001, win32.WS_EX_TOPMOST | win32.WS_EX_TOOLWINDOW),
            102: ("Chrome_WidgetWin_1", "Google Chrome", (0, 0, 1920, 1080), 2002, win32.WS_EX_TOPMOST),
            103: ("Chrome_WidgetWin_1", " ", (0, 0, 1920, 1080), 2003, win32.WS_EX_TOPMOST | win32.WS_EX_TOOLWINDOW),
        }
        procs = [(2001, "SeewoServiceAssistant.exe"), (2002, "chrome.exe"), (2003, "custom_oem.exe")]

        with (
            mock.patch.object(win32, "list_processes", return_value=procs),
            mock.patch.object(win32, "monitors", return_value=[(0, 0, 1920, 1080)]),
            mock.patch.object(win32, "enum_windows", return_value=[101, 102, 103]),
            mock.patch.object(win32, "is_visible", return_value=True),
            mock.patch.object(win32, "window_class", side_effect=lambda h: windows[h][0]),
            mock.patch.object(win32, "window_title", side_effect=lambda h: windows[h][1]),
            mock.patch.object(win32, "window_rect", side_effect=lambda h: windows[h][2]),
            mock.patch.object(win32, "window_pid", side_effect=lambda h: windows[h][3]),
            mock.patch.object(win32, "ex_style", side_effect=lambda h: windows[h][4]),
        ):
            snap = detect.scan(deep=False)

        hwnds = [w.hwnd for w in snap.lock_windows]
        self.assertEqual(hwnds, [101, 103])

    def test_list_filters_locale_and_error(self):
        err_res = shell.Result(["fltmc.exe", "filters"], code=1, out="", err="Filter listing failed\nAccess is denied.")
        with mock.patch.object(shell, "fltmc", return_value=err_res):
            self.assertEqual(detect.list_filters(), [])

        zh_out = (
            "\n筛选器名称                      实例数          高度    帧\n"
            "------------------------------  -------------  ------------  -----\n"
            "SeewoKeLiteLady                         2       385100         0\n"
            "WdFilter                                4       328010         0\n"
        )
        zh_res = shell.Result(["fltmc.exe", "filters"], code=0, out=zh_out)
        with mock.patch.object(shell, "fltmc", return_value=zh_res):
            self.assertEqual(detect.list_filters(), ["SeewoKeLiteLady", "WdFilter"])

    def test_status_no_recursive_nesting(self):
        with tempfile.TemporaryDirectory() as tmp:
            status_p = os.path.join(tmp, "status.txt")
            report_p = os.path.join(tmp, "last_report.txt")
            cfg_p = os.path.join(tmp, "config.ini")
            with open(report_p, "w", encoding="utf-8") as f:
                f.write("time=2026-11-29 01:00:00\nsummary=ok\n")

            fake_snap = detect.Snapshot()
            fake_snap.is_admin = False

            with (
                mock.patch.object(paths, "data_dir", return_value=tmp),
                mock.patch.object(paths, "status_file", return_value=status_p),
                mock.patch.object(paths, "report_file", return_value=report_p),
                mock.patch.object(paths, "config_file", return_value=cfg_p),
                mock.patch.object(detect, "scan", return_value=fake_snap),
                mock.patch("seewo_unlock.persist.task_status", return_value=(False, False)),
            ):
                cli.cmd_status(no_ui=True)
                cli.cmd_status(no_ui=True)
                with open(status_p, "r", encoding="utf-8") as f:
                    content = f.read()

            self.assertNotIn("--- 上次处置结果 ---", content)

    def test_elevate_anti_loop_and_cancel(self):
        with (
            mock.patch.object(win32, "is_admin", return_value=False),
            mock.patch.object(win32, "shell_execute_runas", return_value=5) as runas,
        ):
            self.assertEqual(elevate.try_elevate(["--once", "--elevated"]), "already_tried")
            runas.assert_not_called()
            self.assertEqual(elevate.try_elevate(["--once"]), "cancelled")
            runas.assert_called_once()

        with (
            mock.patch.object(win32, "is_admin", return_value=False),
            mock.patch.object(win32, "shell_execute_runas", return_value=42),
        ):
            self.assertEqual(elevate.try_elevate(["--once"]), "relaunched")

    def test_services_order_and_already_stopped(self):
        calls = []

        def fake_sc(*args, **_kw):
            calls.append(args)
            if args[0] == "stop":
                return shell.Result(["sc.exe", *args], code=1062, out="service has not been started")
            return shell.Result(["sc.exe", *args], code=0, out="SUCCESS")

        snap = detect.Snapshot()
        snap.services = ["SeewoCoreService"]
        snap.drivers = ["SeewoKeLiteLady"]
        cfg = config.Config(config.DEFAULTS)
        cfg["DisableKernelDrivers"] = 1
        ctx = Context(cfg, snap)

        with mock.patch.object(shell, "sc", side_effect=fake_sc):
            ok = ServicesModule().run(ctx)

        self.assertTrue(ok)
        # 对普通服务：failure -> config disabled -> stop
        self.assertEqual(calls[0][0], "failure")
        self.assertEqual(calls[1][0], "config")
        self.assertEqual(calls[2][0], "stop")
        # 对内核驱动：跳过 failure，直接 config disabled -> stop
        self.assertEqual(calls[3], ("config", "SeewoKeLiteLady", "start=", "disabled"))
        self.assertEqual(calls[4], ("stop", "SeewoKeLiteLady"))

    def test_freeze_extract_exe_path(self):
        self.assertEqual(
            _extract_exe_path(r'"C:\Program Files\Seewo\SeewoFreeze\SeewoFreeze.exe" -service'),
            r"C:\Program Files\Seewo\SeewoFreeze\SeewoFreeze.exe",
        )
        self.assertEqual(
            _extract_exe_path(r"\??\C:\Windows\System32\drivers\SWFreeze.sys"),
            r"C:\Windows\System32\drivers\SWFreeze.sys",
        )
        self.assertEqual(
            _extract_exe_path(r"C:\Program Files\Seewo\SeewoFreeze\SeewoFreeze.exe /run"),
            r"C:\Program Files\Seewo\SeewoFreeze\SeewoFreeze.exe",
        )

    def test_daemon_config_mode_and_mutex_close(self):
        cfg = config.Config(config.DEFAULTS)
        cfg["Mode"] = "preemptive"
        self.assertEqual(cfg.as_mode(), "Preemptive")
        cfg["Mode"] = "other"
        self.assertEqual(cfg.as_mode(), "OnDemand")

        with mock.patch.object(win32, "close_handle") as closer, mock.patch("ctypes.WinDLL") as dll:
            k32 = dll.return_value
            k32.CreateMutexW.return_value = 999
            with mock.patch("ctypes.get_last_error", return_value=daemon.ERROR_ALREADY_EXISTS):
                res = daemon._acquire_mutex()
            self.assertIsNone(res)
            closer.assert_called_once_with(999)

    def test_ipc_miniws_handles_extra_bytes_and_events(self):
        def pack_text(text: str) -> bytes:
            data = text.encode("utf-8")
            return bytes([0x81, len(data)]) + data

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def server_worker():
            conn, _ = srv.accept()
            with conn:
                conn.recv(4096)
                # 握手响应粘连了第一条无关事件帧，紧接着才是 id=1 结果
                handshake = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n\r\n"
                ).encode()
                evt_frame = pack_text(json.dumps({"method": "Runtime.consoleAPICalled"}))
                ans_frame = pack_text(json.dumps({"id": 1, "result": {"result": {"value": "sent"}}}))
                conn.sendall(handshake + evt_frame)
                conn.recv(4096)
                conn.sendall(ans_frame)

        t = threading.Thread(target=server_worker, daemon=True)
        t.start()

        ws = MiniWS("127.0.0.1", port, "/devtools/page/1", timeout=3)
        try:
            ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate"}))
            frames = [json.loads(ws.recv()), json.loads(ws.recv())]
            self.assertEqual(frames[0]["method"], "Runtime.consoleAPICalled")
            self.assertEqual(frames[1]["id"], 1)
            self.assertEqual(frames[1]["result"]["result"]["value"], "sent")
        finally:
            ws.close()
            srv.close()

    def test_liquid_glass_ui_smoke(self):
        from seewo_unlock import ui
        self.assertTrue(ui.available())
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config.Config(config.DEFAULTS)
            with (
                mock.patch.object(paths, "data_dir", return_value=tmp),
                mock.patch.object(paths, "config_file", return_value=os.path.join(tmp, "config.ini")),
                mock.patch.object(paths, "log_file", return_value=os.path.join(tmp, "guardian.log")),
                mock.patch.object(paths, "status_file", return_value=os.path.join(tmp, "status.txt")),
                mock.patch.object(paths, "report_file", return_value=os.path.join(tmp, "last_report.txt")),
                mock.patch("seewo_unlock.persist.task_status", return_value=(False, False)),
            ):
                app = ui.SeewoGlassApp(cfg, start_watch=False, start_hidden=True, with_tray=False)
                try:
                    for tab_key in ("overview", "pipeline", "settings", "logs"):
                        app._switch_tab(tab_key)
                        app.root.update()
                    app._toggle_theme()
                    app.root.update()
                    app._switch_tab("overview")
                    app.root.update()
                finally:
                    app.quit_app()

    def test_tk_surface_no_photo_collision_taskbar_and_log_clamp(self):
        from seewo_unlock import log, ui
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config.Config(config.DEFAULTS)
            with (
                mock.patch.object(paths, "data_dir", return_value=tmp),
                mock.patch.object(paths, "config_file", return_value=os.path.join(tmp, "config.ini")),
                mock.patch.object(paths, "log_file", return_value=os.path.join(tmp, "guardian.log")),
                mock.patch.object(paths, "status_file", return_value=os.path.join(tmp, "status.txt")),
                mock.patch.object(paths, "report_file", return_value=os.path.join(tmp, "last_report.txt")),
                mock.patch("seewo_unlock.persist.task_status", return_value=(False, False)),
            ):
                app = ui.SeewoGlassApp(cfg, start_watch=False, start_hidden=False, with_tray=False)
                try:
                    app.root.update()
                    # 1. 验证无边框窗口在设置 -alpha 后仍保留任务栏 WS_EX_APPWINDOW
                    ex = win32.ex_style(app._hwnd)
                    self.assertTrue(bool(ex & win32.WS_EX_APPWINDOW))
                    # 2. 验证每个缓存的 PhotoImage 都持有独立原始 PIL.Image，不发生地址碰撞
                    cached_imgs = [img for img, _photo in app.surface._photo_cache.values()]
                    self.assertEqual(len({id(i) for i in cached_imgs}), len(cached_imgs))
                    # 验证 4 个右上角小图标均拥有不同 PhotoImage 实例
                    sun_p = app.surface._photo_cache[id(app.engine.glyph("sun", app.surface.s(15), (241, 245, 249, 235)))][1]
                    min_p = app.surface._photo_cache[id(app.engine.glyph("minimize", app.surface.s(15), (241, 245, 249, 235)))][1]
                    tray_p = app.surface._photo_cache[id(app.engine.glyph("tray", app.surface.s(15), (241, 245, 249, 235)))][1]
                    cls_p = app.surface._photo_cache[id(app.engine.glyph("close", app.surface.s(15), (241, 245, 249, 235)))][1]
                    self.assertEqual(len({id(sun_p), id(min_p), id(tray_p), id(cls_p)}), 4)

                    # 3. 验证日志滚轮偏移量正确钳位
                    app._switch_tab("logs")
                    with mock.patch.object(log, "recent_entries", return_value=[("00:00:01", "INFO", f"msg {i}") for i in range(25)]):
                        ev = type("Ev", (), {"delta": 120})()
                        for _ in range(10):
                            app._on_wheel(ev)
                        self.assertEqual(app.log_offset, 7)

                    # 4. 验证作者 GitHub 主页与项目仓库按钮存在且点击打开正确链接
                    app._switch_tab("overview")
                    app.root.update()
                    ov_keys = {h["hover_key"] for h in app.surface._hits if h["hover_key"]}
                    self.assertIn("act:open_author", ov_keys)
                    self.assertIn("act:open_repo", ov_keys)

                    app._switch_tab("settings")
                    app.root.update()
                    cfg_keys = {h["hover_key"] for h in app.surface._hits if h["hover_key"]}
                    self.assertIn("act:open_author_cfg", cfg_keys)
                    self.assertIn("act:open_repo_cfg", cfg_keys)

                    with mock.patch("webbrowser.open", return_value=True) as wb:
                        app._callbacks["act:open_author"]()
                        app._callbacks["act:open_repo"]()
                        wb.assert_any_call("https://github.com/baihao2006")
                        wb.assert_any_call("https://github.com/baihao2006/seewo-unlock")
                finally:
                    app.quit_app()

    def test_daemon_external_watch_ignores_local_mutex(self):
        with mock.patch("ctypes.WinDLL") as dll:
            with daemon._local_mutex_lock:
                prev = daemon._local_mutex_held
                daemon._local_mutex_held = True
            try:
                self.assertFalse(daemon.is_external_watch_running())
                dll.assert_not_called()
            finally:
                with daemon._local_mutex_lock:
                    daemon._local_mutex_held = prev

    def test_report_dry_run_no_disk_write_and_verdict_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            status_p = os.path.join(tmp, "status.txt")
            report_p = os.path.join(tmp, "last_report.txt")
            cfg = config.Config(config.DEFAULTS)
            snap = detect.Snapshot()

            with (
                mock.patch.object(paths, "status_file", return_value=status_p),
                mock.patch.object(paths, "report_file", return_value=report_p),
                mock.patch.object(detect, "scan", return_value=snap),
            ):
                dry_ctx = Context(cfg, snap, dry_run=True)
                self.assertTrue(ReportModule().run(dry_ctx))
                self.assertFalse(os.path.exists(status_p))
                self.assertFalse(os.path.exists(report_p))

                real_ctx = Context(cfg, snap, dry_run=False)
                self.assertTrue(ReportModule().run(real_ctx))
                with open(report_p, "r", encoding="utf-8") as f:
                    txt = f.read()
                self.assertIn("锁屏窗剩余 0 个 -> 已解决", txt)

    def test_ipc_miniws_fragmented_frames(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        def server_worker():
            conn, _ = srv.accept()
            with conn:
                conn.recv(4096)
                handshake = (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n\r\n"
                ).encode()
                f1 = bytes([0x01, 5]) + b"hello"       # FIN=0 text
                f2 = bytes([0x80, 6]) + b" world"      # FIN=1 continuation
                conn.sendall(handshake + f1 + f2)

        threading.Thread(target=server_worker, daemon=True).start()
        ws = MiniWS("127.0.0.1", port, "/devtools/page/1", timeout=3)
        try:
            self.assertEqual(ws.recv(), "hello world")
        finally:
            ws.close()
            srv.close()

    def test_windows_module_uses_swp_nosize(self):
        cfg = config.Config(config.DEFAULTS)
        cfg["WindowRecheckMs"] = 50
        snap = detect.Snapshot()
        snap.lock_windows = [detect.LockWindow(1234, 99, "SeewoServiceAssistant.exe", "Chrome_WidgetWin_1", "", (0, 0, 1920, 1080), True, True)]
        ctx = Context(cfg, snap, dry_run=False)

        with (
            mock.patch.object(detect, "scan", return_value=snap),
            mock.patch.object(win32, "set_window_pos", return_value=True) as swp,
            mock.patch.object(win32, "is_window", return_value=True),
            mock.patch.object(win32, "is_visible", return_value=True),
            mock.patch.object(win32, "window_rect", return_value=(-32000, -32000, -30080, -30920)),
        ):
            self.assertTrue(WindowsModule().run(ctx))
            args = swp.call_args[0]
            self.assertEqual((args[1], args[2], args[3], args[4]), (-32000, -32000, 0, 0))
            self.assertTrue(bool(args[5] & win32.SWP_NOSIZE))


if __name__ == "__main__":
    unittest.main()
