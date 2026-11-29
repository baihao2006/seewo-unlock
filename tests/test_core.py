# -*- coding: utf-8 -*-
"""SeewoUnlock v2.3.0 核心逻辑、组件选择策略、Bug 回归与 Liquid Glass UI 冒烟测试。"""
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

from seewo_unlock import cli, components, config, daemon, detect, elevate, fixer, paths, shell, win32
from seewo_unlock.modules.base import Context
from seewo_unlock.modules.freeze import _extract_exe_path
from seewo_unlock.modules.ipc import MiniWS, unlock_via_cdp
from seewo_unlock.modules.report import ReportModule
from seewo_unlock.modules.services import ServicesModule
from seewo_unlock.modules.windows import WindowsModule


class CoreRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 先初始化默认日志处理器，避免单测临时目录被 RotatingFileHandler 持久化句柄占用
        from seewo_unlock import log as log_mod
        log_mod.get()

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
        cfg["BlockCore"] = 1
        cfg["BlockSelfDefense"] = 1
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
        cfg2 = config.Config(config.DEFAULTS)
        cfg2["BlockCore"] = 1
        ctx2 = Context(cfg2, snap2)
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
                    for tab_key in ("overview", "components", "settings", "logs"):
                        app._switch_tab(tab_key)
                        app.root.update()
                    self.assertNotIn("tab:pipeline", app._callbacks)
                    self.assertNotIn("act:fix", app._callbacks)
                    self.assertNotIn("act:dry", app._callbacks)
                    self.assertNotIn("act:ipc", app._callbacks)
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
        cfg["BlockSelfDefense"] = 1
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

    def test_default_only_blocks_lockscreen_without_killing_seewo(self):
        cfg = config.Config(config.DEFAULTS)
        self.assertEqual(components.enabled_keys(cfg), {"lockscreen"})
        self.assertEqual(components.active_preset(cfg), "lockscreen_only")

        # 希沃全套后台在跑但没有锁屏窗：默认策略绝不触发处置
        snap_idle = detect.Snapshot()
        snap_idle.seewo_procs = [
            (100, "SeewoCore.exe"),
            (101, "SeewoAbility.exe"),
            (102, "SeewoServiceAssistant.exe"),
            (103, "SeewoFreezeUpdateAssist.exe"),
        ]
        snap_idle.filters = ["SeewoKeLiteLady"]
        snap_idle.services = ["SeewoCoreService", "SeewoProxyLayerService"]
        snap_idle.drivers = ["SeewoKeLiteLady", "SeewoZoroWall", "SWFreeze"]
        need, _reason = components.needs_disposal(cfg, snap_idle)
        self.assertFalse(need)

        # 出现全屏锁屏窗：立即触发，且只执行 Window + Report，绝不调用 fltmc / sc / OpenProcess
        snap_locked = detect.Snapshot()
        snap_locked.seewo_procs = list(snap_idle.seewo_procs)
        snap_locked.filters = list(snap_idle.filters)
        snap_locked.services = list(snap_idle.services)
        snap_locked.drivers = list(snap_idle.drivers)
        snap_locked.lock_windows = [
            detect.LockWindow(
                555, 102, "SeewoServiceAssistant.exe", "Chrome_WidgetWin_1", "",
                (0, 0, 1920, 1080), True, True,
            ),
        ]
        need2, _ = components.needs_disposal(cfg, snap_locked)
        self.assertTrue(need2)

        snap_after = detect.Snapshot()
        snap_after.seewo_procs = list(snap_idle.seewo_procs)
        snap_after.filters = list(snap_idle.filters)
        cfg["WindowRecheckMs"] = 50

        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(paths, "status_file", return_value=os.path.join(tmp, "status.txt")),
            mock.patch.object(paths, "report_file", return_value=os.path.join(tmp, "last_report.txt")),
            mock.patch.object(win32, "is_admin", return_value=True),
            mock.patch.object(shell, "fltmc") as m_fltmc,
            mock.patch.object(shell, "sc") as m_sc,
            mock.patch.object(win32, "open_process") as m_open,
            mock.patch.object(detect, "scan", side_effect=[snap_locked, snap_after]),
            mock.patch.object(win32, "set_window_pos", return_value=True) as m_swp,
            mock.patch.object(win32, "is_window", return_value=True),
            mock.patch.object(win32, "is_visible", return_value=True),
            mock.patch.object(win32, "window_rect", return_value=(-32000, -32000, -30080, -30920)),
        ):
            results, ctx = fixer.run_chain(cfg, snap_locked, dry_run=False, force=False)

        m_fltmc.assert_not_called()
        m_sc.assert_not_called()
        m_open.assert_not_called()
        m_swp.assert_called_once()
        self.assertEqual(ctx.bypassed_modules, {"Filter", "Service", "Process", "Freeze", "Ipc"})
        self.assertIsNone(results["Filter"])
        self.assertIsNone(results["Service"])
        self.assertIsNone(results["Process"])
        self.assertTrue(results["Window"])
        self.assertTrue(results["Report"])

    def test_selective_component_blocking_and_auto_self_defense_prerequisite(self):
        from seewo_unlock.modules.filter_guard import FilterGuardModule
        from seewo_unlock.modules.processes import ProcessesModule

        # 场景 1: 只勾 BlockAssistant=1（未显式勾 BlockSelfDefense） -> 自动前置卸载 SeewoKeLiteLady，且只杀 Assistant
        cfg = config.Config(config.DEFAULTS)
        cfg["BlockAssistant"] = 1
        snap = detect.Snapshot()
        snap.seewo_procs = [
            (201, "SeewoCore.exe"),
            (202, "SeewoAbility.exe"),
            (203, "SeewoServiceAssistant.exe"),
            (204, "SeewoFreezeUI.exe"),
        ]
        snap.filters = ["SeewoKeLiteLady"]
        snap.services = ["SeewoCoreService", "SeewoProxyLayerService"]

        need, _ = components.needs_disposal(cfg, snap)
        self.assertTrue(need)

        ctx = Context(cfg, snap, dry_run=False)
        with (
            mock.patch.object(shell, "fltmc", return_value=shell.Result(["fltmc", "unload"], code=0)) as m_flt,
            mock.patch.object(detect, "list_filters_checked", return_value=(True, [])),
        ):
            self.assertTrue(FilterGuardModule().run(ctx))
            m_flt.assert_called_once_with("unload", "SeewoKeLiteLady")

        killed_pids = []

        def fake_kill(self_mod, pid, name, _ctx):
            killed_pids.append((pid, name))
            return True

        with (
            mock.patch.object(win32, "list_processes", return_value=snap.seewo_procs),
            mock.patch.object(ProcessesModule, "_kill", fake_kill),
        ):
            self.assertTrue(ProcessesModule().run(ctx))
        self.assertEqual(killed_pids, [(203, "SeewoServiceAssistant.exe")])

        # ServicesModule 不应动 SeewoCoreService / SeewoProxyLayerService
        with mock.patch.object(shell, "sc") as m_sc:
            self.assertTrue(ServicesModule().run(ctx))
            m_sc.assert_not_called()

        # 场景 2: 只勾 BlockProxyNet=1 -> 只停代理服务与非磁盘网络驱动，绝不动 SWAce/SWFreeze/SeewoCoreService
        cfg_net = config.Config(config.DEFAULTS)
        cfg_net["BlockProxyNet"] = 1
        snap_net = detect.Snapshot()
        snap_net.services = ["SeewoCoreService", "SeewoProxyLayerService", "EasiUpdate3"]
        snap_net.drivers = ["SeewoZoroWall", "SWZoroHttps", "SWAce", "SWFreeze", "SeewoKeLiteLady"]
        targets_net = components.target_services_and_drivers(cfg_net, snap_net)
        self.assertEqual(
            targets_net,
            [("SeewoProxyLayerService", False), ("SeewoZoroWall", True), ("SWZoroHttps", True)],
        )

        # 场景 3: 只勾 BlockFreeze=1 -> 杀冰点 UI/更新助手并停用户态服务，绝不直接禁 SWFreeze/SWAce 磁盘驱动
        cfg_frz = config.Config(config.DEFAULTS)
        cfg_frz["BlockFreeze"] = 1
        snap_frz = detect.Snapshot()
        snap_frz.seewo_procs = [(301, "SeewoFreezeUI.exe"), (302, "SeewoFreezeUpdateAssist.exe"), (303, "SeewoCore.exe")]
        snap_frz.services = ["SeewoFreezeUpdateAssist", "SeewoCoreService"]
        snap_frz.drivers = ["SWFreeze", "SWFrzAlbendazole", "SWAce"]
        self.assertEqual(
            components.target_processes(cfg_frz, snap_frz.seewo_procs),
            [(301, "SeewoFreezeUI.exe"), (302, "SeewoFreezeUpdateAssist.exe")],
        )
        self.assertEqual(
            components.target_services_and_drivers(cfg_frz, snap_frz),
            [("SeewoFreezeUpdateAssist", False)],
        )
        self.assertFalse(components.should_handle_freeze(cfg_frz))
        cfg_frz["FreezeReset"] = 1
        self.assertTrue(components.should_handle_freeze(cfg_frz))

        # 场景 4: 只勾 BlockOtaDriver=1 -> 识别 OtaTool/DriverService 并始终排除 EasiUpdate3
        cfg_ota = config.Config(config.DEFAULTS)
        cfg_ota["BlockOtaDriver"] = 1
        snap_ota = detect.Snapshot()
        snap_ota.services = ["SeewoDriverService", "EasiUpdate3", "SeewoCoreService"]
        snap_ota.service_images = {
            "SeewoDriverService": r"C:\Program Files (x86)\Seewo\SeewoService\SeewoDriverService\DriverService.exe",
            "EasiUpdate3": r"C:\ProgramData\Seewo\Easiupdate3\EasiUpdate3.exe",
            "SeewoCoreService": r"C:\Program Files (x86)\Seewo\SeewoService\SeewoCore\SeewoCore.exe",
        }
        self.assertEqual(
            components.target_services_and_drivers(cfg_ota, snap_ota),
            [("SeewoDriverService", False)],
        )

    def test_component_presets_hot_reload_and_ui_tab(self):
        from seewo_unlock import ui

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.ini")
            with (
                mock.patch.object(paths, "data_dir", return_value=tmp),
                mock.patch.object(paths, "config_file", return_value=cfg_path),
                mock.patch.object(paths, "log_file", return_value=os.path.join(tmp, "guardian.log")),
                mock.patch.object(paths, "status_file", return_value=os.path.join(tmp, "status.txt")),
                mock.patch.object(paths, "report_file", return_value=os.path.join(tmp, "last_report.txt")),
                mock.patch("seewo_unlock.persist.task_status", return_value=(False, False)),
            ):
                cfg = config.load()
                self.assertEqual(components.enabled_keys(cfg), {"lockscreen"})

                # 热重载测试：外部写入新组件配置后 reload_if_changed 能原地刷新
                mt = os.path.getmtime(cfg_path)
                cfg_ext = config.Config(cfg)
                components.apply_preset(cfg_ext, "unlock_core")
                config.save(cfg_ext)
                os.utime(cfg_path, (mt + 2, mt + 2))
                changed, mt2 = config.reload_if_changed(cfg, mt)
                self.assertTrue(changed)
                self.assertNotEqual(mt2, mt)
                self.assertEqual(components.active_preset(cfg), "unlock_core")

                # 组件页 UI 交互：切换单项组件与一键预设均即时落盘
                app = ui.SeewoGlassApp(cfg, start_watch=False, start_hidden=True, with_tray=False)
                try:
                    app._switch_tab("components")
                    app.root.update()
                    comp_keys = {h["hover_key"] for h in app.surface._hits if h["hover_key"]}
                    for spec in components.COMPONENTS:
                        self.assertIn(f"comp_toggle:{spec.key}", comp_keys)
                    for pid, _lbl, _ks in components.PRESETS:
                        self.assertIn(f"comp_preset:{pid}", comp_keys)

                    # 验证组件页也不含手动处置按钮（防误触）
                    self.assertNotIn("comp:fix", comp_keys)
                    self.assertNotIn("act:fix", comp_keys)

                    app._callbacks["comp_preset:lockscreen_only"]()
                    self.assertEqual(components.enabled_keys(config.load()), {"lockscreen"})

                    app._callbacks["comp_toggle:proxy_net"]()
                    self.assertEqual(components.enabled_keys(config.load()), {"lockscreen", "proxy_net"})

                    app._callbacks["comp_preset:block_all"]()
                    self.assertEqual(len(components.enabled_keys(config.load())), len(components.COMPONENTS))

                    # 全部取消勾选后 run_once_detailed 返回温和提示，不崩溃
                    for spec in components.COMPONENTS:
                        app.cfg[spec.cfg_key] = 0
                    res, msg, _ctx, _snap = daemon.run_once_detailed(app.cfg, dry_run=True, force=True)
                    self.assertIsNone(res)
                    self.assertIn("未勾选", msg)
                finally:
                    app.quit_app()

    def test_non_admin_launch_popup_and_in_app_modal(self):
        from seewo_unlock import ui

        # 1) 非管理员直接启动 UI：弹窗提示；用户选「是」则去掉 --no-elevate 发起管理员重启并退出
        with (
            mock.patch.object(win32, "is_admin", return_value=False),
            mock.patch.object(daemon, "is_ui_running", return_value=False),
            mock.patch.object(win32, "message_box", return_value=win32.IDYES) as m_box,
            mock.patch.object(elevate, "relaunch_as_admin", return_value=True) as m_rel,
            mock.patch.object(ui, "run_app") as m_run,
        ):
            rc = cli.main(["--ui", "--no-elevate"])
            self.assertEqual(rc, 0)
            m_box.assert_called_once()
            self.assertIn("管理员", m_box.call_args[0][0])
            m_rel.assert_called_once_with(["--ui"])
            m_run.assert_not_called()

        # 2) 非管理员启动 UI 且用户选「否」：继续进入 UI 并传 admin_warned=True 避免重复弹窗
        with (
            mock.patch.object(win32, "is_admin", return_value=False),
            mock.patch.object(daemon, "is_ui_running", return_value=False),
            mock.patch.object(win32, "message_box", return_value=7) as m_box,
            mock.patch.object(ui, "available", return_value=True),
            mock.patch.object(ui, "run_app") as m_run,
        ):
            rc = cli.main(["--ui", "--no-elevate"])
            self.assertEqual(rc, 0)
            m_box.assert_called_once()
            self.assertTrue(m_run.call_args.kwargs.get("admin_warned"))

        # 3) 托盘静默启动（--minimized）非管理员：首次打开主窗口时弹出应用内液态玻璃权限提示模态窗
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config.Config(config.DEFAULTS)
            with (
                mock.patch.object(paths, "data_dir", return_value=tmp),
                mock.patch.object(paths, "config_file", return_value=os.path.join(tmp, "config.ini")),
                mock.patch.object(paths, "status_file", return_value=os.path.join(tmp, "status.txt")),
                mock.patch.object(paths, "report_file", return_value=os.path.join(tmp, "last_report.txt")),
                mock.patch("seewo_unlock.persist.task_status", return_value=(False, False)),
                mock.patch.object(win32, "is_admin", return_value=False),
            ):
                app = ui.SeewoGlassApp(
                    cfg, start_watch=False, start_hidden=True, with_tray=False, admin_warned=False,
                )
                try:
                    self.assertFalse(app.admin_modal_open)
                    app.show_window()
                    app.root.update()
                    self.assertTrue(app.admin_modal_open)
                    modal_keys = {h["hover_key"] for h in app.surface._hits if h["hover_key"]}
                    self.assertIn("modal:admin_elevate", modal_keys)
                    self.assertIn("modal:admin_dismiss", modal_keys)
                    app._callbacks["modal:admin_dismiss"]()
                    app.root.update()
                    self.assertFalse(app.admin_modal_open)
                finally:
                    app.quit_app()


if __name__ == "__main__":
    unittest.main()
