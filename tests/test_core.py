# -*- coding: utf-8 -*-
"""SeewoUnlock v2.2.0 核心逻辑、Bug 回归与 Liquid Glass UI 冒烟测试。"""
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
        snap.services = ["SeewoCoreService", "SWAce"]
        snap.drivers = ["SeewoKeLiteLady"]
        cfg = config.Config(config.DEFAULTS)
        cfg["DisableKernelDrivers"] = 1
        ctx = Context(cfg, snap)

        with mock.patch.object(shell, "sc", side_effect=fake_sc):
            ok = ServicesModule().run(ctx)

        self.assertTrue(ok)
        # 对普通服务：failure -> config disabled -> stop；SWAce 自动跳过
        self.assertEqual(calls[0][0], "failure")
        self.assertEqual(calls[1][0], "config")
        self.assertEqual(calls[2][0], "stop")
        # 对内核驱动：跳过 failure，直接 config disabled -> stop
        self.assertEqual(calls[3], ("config", "SeewoKeLiteLady", "start=", "disabled"))
        self.assertEqual(calls[4], ("stop", "SeewoKeLiteLady"))

        # 验证 NOT_STOPPABLE (1052，如 SeewoCoreService) 在 disable 成功后不误报 FAIL
        def fake_sc_1052(*args, **_kw):
            if args[0] == "stop":
                return shell.Result(["sc.exe", *args], code=1052, out="requested control is not valid")
            return shell.Result(["sc.exe", *args], code=0, out="SUCCESS")

        snap2 = detect.Snapshot()
        snap2.services = ["SeewoCoreService"]
        ctx2 = Context(config.Config(config.DEFAULTS), snap2)
        with mock.patch.object(shell, "sc", side_effect=fake_sc_1052):
            self.assertTrue(ServicesModule().run(ctx2))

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
        self.assertEqual(config.DEFAULTS["Mode"], "Preemptive")
        cfg = config.Config(config.DEFAULTS)
        self.assertEqual(cfg.as_mode(), "Preemptive")
        cfg["Mode"] = "ondemand"
        self.assertEqual(cfg.as_mode(), "OnDemand")
        cfg["Mode"] = "preemptive"
        self.assertEqual(cfg.as_mode(), "Preemptive")
        cfg["Mode"] = "other"
        self.assertEqual(cfg.as_mode(), "Preemptive")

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
                    # 验证 4 个右上角无边框小图标均拥有不同 PhotoImage 实例
                    base_col = (196, 208, 224, 210)
                    sun_p = app.surface._photo_cache[id(app.engine.glyph("sun", app.surface.s(14), base_col))][1]
                    min_p = app.surface._photo_cache[id(app.engine.glyph("minimize", app.surface.s(14), base_col))][1]
                    tray_p = app.surface._photo_cache[id(app.engine.glyph("tray", app.surface.s(14), base_col))][1]
                    cls_p = app.surface._photo_cache[id(app.engine.glyph("close", app.surface.s(14), base_col))][1]
                    self.assertEqual(len({id(sun_p), id(min_p), id(tray_p), id(cls_p)}), 4)

                    # 3. 验证日志滚轮偏移量正确钳位
                    app._switch_tab("logs")
                    with mock.patch.object(log, "recent_entries", return_value=[("00:00:01", "INFO", f"msg {i}") for i in range(25)]):
                        ev = type("Ev", (), {"delta": 120})()
                        for _ in range(10):
                            app._on_wheel(ev)
                        self.assertEqual(app.log_offset, 7)

                    # 4. 验证总览页开关、作者主页与项目仓库按钮存在且点击打开正确链接
                    app._switch_tab("overview")
                    app.root.update()
                    ov_keys = {h["hover_key"] for h in app.surface._hits if h["hover_key"]}
                    self.assertIn("act:toggle_guard", ov_keys)
                    self.assertIn("act:toggle_autostart", ov_keys)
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

    def test_shell_decode_gbk_cp936_no_garbled_chinese(self):
        sample_zh = '成功: 成功创建计划任务 "SeewoGuardian"。\r\n错误: 拒绝访问。\r\n'
        gbk_bytes = sample_zh.encode("gb18030")
        with (
            mock.patch.object(win32, "oem_encoding", return_value="gb18030"),
            mock.patch.object(win32, "ansi_encoding", return_value="gb18030"),
        ):
            decoded = shell.decode_console_bytes(gbk_bytes)
        self.assertEqual(decoded, sample_zh)
        self.assertNotIn("\ufffd", decoded)

        bom_utf8 = sample_zh.encode("utf-8-sig")
        self.assertEqual(shell.decode_console_bytes(bom_utf8), sample_zh)

    def test_log_utf8_bom_and_mixed_encoding_seed(self):
        import logging
        from seewo_unlock import log as log_mod

        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "guardian.log")
            h1 = log_mod._Utf8BomRotatingFileHandler(p, maxBytes=1024 * 64, backupCount=1, encoding="utf-8")
            rec = logging.LogRecord("seewo", logging.INFO, "", 1, "中文日志测试", (), None)
            h1.emit(rec)
            h1.close()

            # 二次追加打开不应插入重复 BOM
            h2 = log_mod._Utf8BomRotatingFileHandler(p, maxBytes=1024 * 64, backupCount=1, encoding="utf-8")
            h2.emit(rec)
            h2.close()

            with open(p, "rb") as f:
                raw = f.read()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertEqual(raw.count(b"\xef\xbb\xbf"), 1)

            # 混合 UTF-8 BOM 行与旧版 GBK 行均可无乱码读取
            mixed_path = os.path.join(tmp, "mixed.log")
            with open(mixed_path, "wb") as f:
                f.write("2026-11-29 08:00:01 [INFO ] [pid 10] UTF8中文行\r\n".encode("utf-8-sig"))
                f.write("2026-11-29 08:00:02 [WARN ] [pid 10] GBK旧日志行\r\n".encode("gb18030"))
            prev_ring = list(log_mod._ring)
            try:
                log_mod.clear_entries()
                log_mod._seed_from_file(mixed_path)
                entries = log_mod.recent_entries()
                self.assertEqual(len(entries), 2)
                self.assertEqual(entries[0][2], "UTF8中文行")
                self.assertEqual(entries[1][2], "GBK旧日志行")
            finally:
                with log_mod._lock:
                    log_mod._ring.clear()
                    log_mod._ring.extend(prev_ring)

    def test_persist_xml_autostart_and_boot_sweep_no_watch_mutex(self):
        import xml.etree.ElementTree as ET
        from seewo_unlock import persist

        captured = {}

        def fake_schtasks(*args, **_kw):
            if args and args[0] == "/Create" and "/XML" in args:
                tn = args[args.index("/TN") + 1]
                xml_path = args[args.index("/XML") + 1]
                with open(xml_path, "r", encoding="utf-16") as f:
                    captured[tn] = f.read()
                return shell.Result(["schtasks.exe", *args], code=0, out="SUCCESS")
            return shell.Result(["schtasks.exe", *args], code=0, out="SUCCESS")

        cfg = config.Config(config.DEFAULTS)
        with (
            mock.patch.object(win32, "is_admin", return_value=True),
            mock.patch.object(shell, "schtasks", side_effect=fake_schtasks),
            mock.patch.object(win32, "current_user_sid", return_value="S-1-5-21-100-200-300-1001"),
            mock.patch.object(persist, "install_run_entry", return_value=True) as run_inst,
        ):
            ok, msg = persist.install_detailed(r"C:\ProgramData\SeewoGuardian\SeewoUnlock.exe", cfg)

        self.assertTrue(ok)
        self.assertIn("系统启动项", msg)
        run_inst.assert_called_once_with(r"C:\ProgramData\SeewoGuardian\SeewoUnlock.exe", machine=True)
        self.assertIn("SeewoGuardianBoot", captured)
        self.assertIn("SeewoGuardian", captured)

        boot_xml = captured["SeewoGuardianBoot"]
        logon_xml = captured["SeewoGuardian"]
        ET.fromstring(boot_xml)
        ET.fromstring(logon_xml)

        self.assertIn("<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>", boot_xml)
        self.assertIn("<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>", boot_xml)
        self.assertIn("<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>", boot_xml)
        self.assertIn("<UserId>S-1-5-18</UserId>", boot_xml)
        self.assertIn("--boot-watch --no-ui --no-elevate", boot_xml)

        self.assertIn("<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>", logon_xml)
        self.assertIn("<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>", logon_xml)
        self.assertIn("<UserId>S-1-5-21-100-200-300-1001</UserId>", logon_xml)
        self.assertIn("<LogonType>InteractiveToken</LogonType>", logon_xml)
        self.assertIn("<RunLevel>HighestAvailable</RunLevel>", logon_xml)
        self.assertIn("--ui --minimized --no-elevate", logon_xml)

        # 验证非管理员点击自启可写入 HKCU Run 而不直接报错无权限
        with (
            mock.patch.object(win32, "is_admin", return_value=False),
            mock.patch.object(persist, "install_run_entry", return_value=True) as hkcu_inst,
        ):
            ok_u, msg_u = persist.install_detailed(r"C:\ProgramData\SeewoGuardian\SeewoUnlock.exe", cfg)
            self.assertTrue(ok_u)
            self.assertIn("用户级自启", msg_u)
            hkcu_inst.assert_called_once_with(r"C:\ProgramData\SeewoGuardian\SeewoUnlock.exe", machine=False)

        # 验证 --autostart 检测到计划任务已运行常驻实例时静默退出不产生重复托盘
        with (
            mock.patch.object(daemon, "is_ui_running", return_value=True),
            mock.patch.object(win32, "is_admin", return_value=False),
        ):
            self.assertEqual(cli.main(["--autostart"]), 0)

        # 验证 --boot 早期压制绝不占用 Global\SeewoGuardian_watch 互斥锁
        fake_snap = detect.Snapshot()
        with (
            mock.patch.object(daemon, "_acquire_mutex") as acq,
            mock.patch.object(detect, "scan", return_value=fake_snap),
            mock.patch.object(daemon, "_sleep_interruptible", return_value=False),
        ):
            self.assertTrue(daemon.run_boot_sweep(cfg))
            acq.assert_not_called()

    def test_filter_guard_query_failure_does_not_false_ok(self):
        from seewo_unlock.modules.filter_guard import FilterGuardModule

        cfg = config.Config(config.DEFAULTS)
        snap = detect.Snapshot()
        snap.filters = ["SeewoKeLiteLady"]
        ctx = Context(cfg, snap, dry_run=False)

        fail_res = shell.Result(["fltmc.exe", "unload", "SeewoKeLiteLady"], code=1, err="Access is denied")
        with (
            mock.patch.object(shell, "fltmc", return_value=fail_res),
            mock.patch.object(shell, "sc", return_value=fail_res),
            mock.patch.object(detect, "list_filters_checked", return_value=(False, [])),
        ):
            self.assertFalse(FilterGuardModule().run(ctx))

    def test_processes_exited_handle_and_ipc_direct_opener(self):
        import urllib.request
        from seewo_unlock.modules.ipc import _LOCAL_OPENER
        from seewo_unlock.modules.processes import ProcessesModule

        # 验证 CDP 本地请求不挂载任何代理处理器（绕过系统代理）
        active_proxies = [
            h.proxies for h in _LOCAL_OPENER.handlers
            if isinstance(h, urllib.request.ProxyHandler) and h.proxies
        ]
        self.assertEqual(active_proxies, [])

        # 验证 TerminateProcess 返回 False 但句柄已就绪 (WAIT_OBJECT_0=0) 判定为已退出
        cfg = config.Config(config.DEFAULTS)
        snap = detect.Snapshot()
        ctx = Context(cfg, snap, dry_run=False)
        with (
            mock.patch.object(win32, "open_process", return_value=(777, 0)),
            mock.patch.object(win32, "terminate_process", return_value=False),
            mock.patch.object(win32, "wait_for_single_object", return_value=0),
            mock.patch.object(win32, "close_handle") as closer,
        ):
            self.assertTrue(ProcessesModule()._kill(1234, "SeewoCore.exe", ctx))
            closer.assert_called_once_with(777)

    def test_single_instance_ui_wake_and_autostart_toggle_consistency(self):
        with tempfile.TemporaryDirectory() as tmp:
            sf = os.path.join(tmp, "show.flag")
            with (
                mock.patch.object(paths, "show_flag", return_value=sf),
                mock.patch.object(daemon, "is_ui_running", return_value=True),
                mock.patch.object(win32, "is_admin", return_value=True),
            ):
                rc = cli.main(["--ui", "--no-elevate"])
                self.assertEqual(rc, 0)
                self.assertTrue(os.path.exists(sf))


if __name__ == "__main__":
    unittest.main()
