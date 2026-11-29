# -*- coding: utf-8 -*-
"""模块编排：固定顺序执行整条处置链，按用户勾选组件精准裁剪，单模块失败不影响后续。"""
from . import components, log, win32
from .modules import (Context, FilterGuardModule, FreezeModule, IpcModule,
                      ProcessesModule, ReportModule, ServicesModule, WindowsModule)

CHAIN = [
    FilterGuardModule(),   # ① 卸 minifilter（勾选自保护或受保护组件时自动前置执行）
    ServicesModule(),      # ② 停禁已勾选组件服务 + 清 SCM 自动重启
    ProcessesModule(),     # ③ 杀已勾选组件进程（三级降级）
    WindowsModule(),       # ④ 全屏锁屏窗口移出屏幕
    FreezeModule(),        # ⑤ 还原卡开关（勾选冰点且启用关闭覆盖）
    IpcModule(),           # ⑥ CDP IPC 解锁（可选）
    ReportModule(),        # ⑦ 验证 + 落盘
]


def run_chain(cfg, snap, dry_run=False, force=False, on_step=None):
    """返回 {'模块名': True/False/None(跳过)} 与 Context（含 notes 与 bypassed_modules）。"""
    ctx = Context(cfg, snap, dry_run=dry_run, force=force)
    results = {}
    logger = log.get()
    logger.info("处置策略: %s", components.describe_scope(cfg))

    for module in CHAIN:
        ctx.module_name = module.name
        start_idx = len(ctx.notes)
        if on_step:
            try:
                on_step(module.name, "running", [])
            except Exception:
                pass

        # 若该步骤在当前组件策略下未激活，则直接按配置旁路，不误报「需要管理员权限」
        if module.needs_admin and not win32.is_admin() and not dry_run and components.step_is_active(cfg, module.name):
            results[module.name] = None
            ctx.note("跳过：需要管理员权限")
            if on_step:
                try:
                    on_step(module.name, "skip", ctx.notes[start_idx:])
                except Exception:
                    pass
            continue

        try:
            ok = module.run(ctx)
        except Exception as e:  # noqa: BLE001
            logger.exception("模块 %s 异常", module.name)
            ctx.note(f"异常 {type(e).__name__}: {e}")
            ok = False

        if module.name in ctx.bypassed_modules:
            results[module.name] = None
            step_state = "disabled"
            logger.info("[%s] 跳过（按当前组件配置）", module.name)
        else:
            results[module.name] = ok
            step_state = "ok" if ok else "fail"
            logger.info("[%s] %s", module.name, "OK" if ok else "FAIL")

        if on_step:
            try:
                on_step(module.name, step_state, ctx.notes[start_idx:])
            except Exception:
                pass

    return results, ctx


def format_results(results):
    out = []
    for name, ok in results.items():
        state = "跳过" if ok is None else ("OK" if ok else "FAIL")
        out.append(f"[{name}] {state}")
    return "\n".join(out)
