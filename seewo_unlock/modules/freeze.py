# -*- coding: utf-8 -*-
"""⑤ 还原卡（SWFreeze.sys）处理。

逆向发现厂商自带开关：SeewoFreezeUI.exe 支持 /disableCover（DLL 串 "Disable SeewoFreezeUI"、
"disableCover"）。还原卡机型上不做这一步，重启会把服务与计划任务一并回滚。
"""
import os
import winreg

from .. import shell
from ..paths import app_dir
from .base import Module


def find_freeze_ui():
    cands = []
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(env)
        if not root:
            continue
        cands += [
            os.path.join(root, "Seewo", "SeewoFreeze", "SeewoFreezeUI.exe"),
            os.path.join(root, "Seewo", "SeewoFreezeUI.exe"),
            os.path.join(root, "Seewo", "SeewoService", "SeewoFreeze", "SeewoFreezeUI.exe"),
        ]
    cands.append(os.path.join(app_dir(), "SeewoFreezeUI.exe"))

    for path in cands:
        if os.path.isfile(path):
            return path

    # 再按服务 ImagePath 反推安装目录
    for name in ("SeewoFreeze", "SWFreeze", "SeewoFrzAlbendazole"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                rf"SYSTEM\CurrentControlSet\Services\{name}") as k:
                image = str(winreg.QueryValueEx(k, "ImagePath")[0]).strip('"')
            d = os.path.dirname(image)
            for sub in ("", ".."):
                p = os.path.normpath(os.path.join(d, sub, "SeewoFreezeUI.exe"))
                if os.path.isfile(p):
                    return p
        except OSError:
            continue
    return None


class FreezeModule(Module):
    name = "Freeze"
    needs_admin = True

    def run(self, ctx):
        if not ctx.cfg.as_bool("FreezeReset"):
            ctx.note("未启用（配置 FreezeReset=0）")
            return True

        exe = find_freeze_ui()
        if not exe:
            ctx.note("未找到 SeewoFreezeUI.exe")
            return True
        if ctx.dry_run:
            ctx.note(f"[dry-run] {exe} /disableCover")
            return True

        res = shell.run([exe, "/disableCover"], timeout=30)
        if not res.ok:
            res = shell.run([exe, "--disableCover"], timeout=30)
        ctx.note(f"{exe} /disableCover -> {res}")
        return res.ok
