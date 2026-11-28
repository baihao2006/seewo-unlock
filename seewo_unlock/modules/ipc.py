# -*- coding: utf-8 -*-
"""⑥（可选）走 Electron 自己的 IPC 解锁，不需要杀任何东西。

逆向结论：main.js 里
    ipcMain.on("windowMessage", (e,t) => require("./"+t.eventName+".js")(t.data, t.windowName))
且所有窗口 nodeIntegration:true → 任意渲染进程执行
    require('electron').ipcRenderer.send("windowMessage",{eventName:"stopScreenLock",data:true})
即可解锁（不校验密码）。

前提：应用带了远程调试口（--remote-debugging-port）。默认关闭，本模块只做尝试。
"""
import base64
import json
import os
import socket
import struct
import urllib.request

from .base import Module

STOP_LOCK_JS = (
    "(function(){try{require('electron').ipcRenderer.send("
    "'windowMessage',{eventName:'stopScreenLock',data:true});return 'sent';}"
    "catch(e){return 'ERR:'+e.message}})()"
)


class MiniWS:
    """够用的 WebSocket 客户端（CDP 只需要文本帧）。"""

    def __init__(self, host, port, path, timeout=8):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\n"
               "Upgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("握手失败")
            buf += chunk
        if b"101" not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError("非 101 响应: " + buf[:80].decode("latin1"))

    def send(self, text):
        data = text.encode()
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        self.sock.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        def rd(n):
            b = b""
            while len(b) < n:
                c = self.sock.recv(n - len(b))
                if not c:
                    raise RuntimeError("连接已关闭")
                b += c
            return b

        h = rd(2)
        ln = h[1] & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", rd(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", rd(8))[0]
        return rd(ln).decode("utf-8", "ignore")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def discover_ports(candidates=(9222, 9223, 9229, 8315)):
    alive = []
    for p in candidates:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/json/version", timeout=0.6) as r:
                if r.status == 200:
                    alive.append(p)
        except Exception:
            continue
    return alive


def unlock_via_cdp(port):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=3) as r:
        targets = json.load(r)
    pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        return False, "没有 page 目标"
    pages.sort(key=lambda t: 0 if "screenlock" in (t.get("url", "").lower()) else 1)
    t = pages[0]
    ws_path = t["webSocketDebuggerUrl"].split(str(port), 1)[-1]
    ws = MiniWS("127.0.0.1", port, ws_path)
    try:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                            "params": {"expression": STOP_LOCK_JS, "returnByValue": True}}))
        reply = ws.recv()
        return ("sent" in reply), reply[:300]
    finally:
        ws.close()


class IpcModule(Module):
    name = "Ipc"
    needs_admin = False

    def run(self, ctx):
        if not ctx.cfg.as_bool("IpcUnlock"):
            ctx.note("未启用（配置 IpcUnlock=0）")
            return True
        if ctx.dry_run:
            ctx.note(f"[dry-run] 尝试 CDP 解锁，候选端口 {discover_ports()}")
            return True

        ports = discover_ports()
        if not ports:
            ctx.note("没有发现调试口（应用未开 --remote-debugging-port），跳过")
            return True
        ok_any = False
        for p in ports:
            try:
                ok, detail = unlock_via_cdp(p)
                ctx.note(f"CDP:{p} -> {ok} {detail}")
                ok_any = ok_any or ok
            except Exception as e:  # noqa: BLE001
                ctx.note(f"CDP:{p} 异常 {type(e).__name__}: {e}")
        return ok_any
