# -*- coding: utf-8 -*-
"""模块基类与执行上下文。"""
from .. import detect, log


class Context:
    def __init__(self, cfg, snap, dry_run=False, force=False):
        self.cfg = cfg
        self.snap = snap
        self.dry_run = dry_run
        self.force = force
        self.notes = []
        self.bypassed_modules: set[str] = set()

    def note(self, msg):
        self.notes.append(msg)
        log.get().info("[%s] %s", self.module_name, msg)

    def mark_bypassed(self, reason: str):
        self.bypassed_modules.add(self.module_name)
        self.note(reason)

    module_name = "?"

    def refresh(self, deep: bool = True):
        self.snap = detect.scan(deep=deep)
        return self.snap


class Module:
    name = "module"
    needs_admin = False

    def run(self, ctx: Context) -> bool:  # pragma: no cover - 接口
        raise NotImplementedError

    # 便捷：带模块名记日志
    def enter(self, ctx):
        ctx.module_name = self.name
        return ctx
