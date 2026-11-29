# -*- coding: utf-8 -*-
"""SeewoUnlock Liquid Glass UI 共享排版与渲染器（极简克制风格 · 实时 Canvas 与离线预览共用）。"""
from .glass import THEMES
from .widgets import LOGICAL_H, LOGICAL_W

_MODULE_TAGS = ("[Filter]", "[Service]", "[Process]", "[Window]", "[Freeze]", "[Ipc]", "[Report]")


def filter_log_entries(entries, filter_key: str):
    if filter_key == "warn":
        return [e for e in entries if e[1] in ("WARNI", "WARN", "WARNING", "ERROR", "CRITICAL")]
    if filter_key == "module":
        return [e for e in entries if any(t in e[2] for t in _MODULE_TAGS) or "处置" in e[2] or "扫描" in e[2]]
    return list(entries)


PIPELINE_META = [
    ("Filter", "01", "卸载过滤", "fltmc unload SeewoKeLiteLady", "UnloadFilters"),
    ("Service", "02", "停用服务", "清 sc failure + disabled + stop", "DisableServices"),
    ("Process", "03", "结束进程", "0x1FFFFF -> 0x0001 -> taskkill", "KillSeewoProcesses"),
    ("Window", "04", "移出窗口", "SetWindowPos(-32000, -32000)", "WindowFallback"),
    ("Freeze", "05", "还原卡", "SeewoFreezeUI /disableCover", "FreezeReset"),
    ("Ipc", "06", "IPC 解锁", "stopScreenLock (CDP 调试口)", "IpcUnlock"),
    ("Report", "07", "验证落盘", "校验锁屏清零并写入报告", None),
]


def _rgb_tuple(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _pill_with_text(surface, engine, backdrop, box, theme, mood, variant, text,
                    text_color, font_size=12, bold=True, hover_key=None, hovered=False,
                    callback=None, radius=None, dot_rgb=None, glyph_kind=None):
    sbox = surface.sbox(box)
    img, pos = engine.glass_pill(
        backdrop, sbox, theme=theme, mood=mood, variant=variant,
        hovered=hovered, radius=surface.s(radius) if radius is not None else None,
    )
    surface.draw_image(img, pos)
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    if glyph_kind is not None:
        gs = surface.s(13)
        g_rgba = (*_rgb_tuple(text_color), 225)
        g = engine.glyph(glyph_kind, gs, g_rgba)
        gx = surface.s(x1 + 11)
        gy = surface.s(cy) - gs // 2
        surface.draw_image(g, (gx, gy))
        surface.draw_text(
            x1 + 29, cy, text, size=font_size, color=text_color, bold=bold,
            anchor="w", max_width=max(20, int(x2 - x1 - 36)),
        )
    elif dot_rgb is not None:
        dot = engine.badge_dot(max(5, surface.s(5)), dot_rgb, glow=True)
        dx = surface.s(x1 + 10)
        dy = surface.s(cy) - dot.height // 2
        surface.draw_image(dot, (dx, dy))
        surface.draw_text(
            x1 + 22, cy, text, size=font_size, color=text_color, bold=bold,
            anchor="w", max_width=max(20, int(x2 - x1 - 28)),
        )
    else:
        surface.draw_text(
            cx, cy, text, size=font_size, color=text_color, bold=bold,
            anchor="center", max_width=max(20, int(x2 - x1 - 14)),
        )
    if callback or hover_key:
        surface.register_hit(box, callback=callback, hover_key=hover_key)


def _bare_icon_btn(surface, engine, backdrop, box, theme, mood, glyph_kind,
                   glyph_rgba, hover_key=None, hovered=False, callback=None, danger=False):
    """极简无框图标按钮：静默时仅显示细腻矢量图标，悬停时浮现轻薄玻璃底。"""
    if hovered:
        sbox = surface.sbox(box)
        img, pos = engine.glass_pill(
            backdrop, sbox, theme=theme, mood=mood,
            variant="danger" if danger else "ghost",
            hovered=True, radius=surface.s(14),
        )
        surface.draw_image(img, pos)
    x1, y1, x2, y2 = box
    gs = surface.s(14)
    g = engine.glyph(glyph_kind, gs, glyph_rgba)
    gx = surface.s((x1 + x2) / 2) - gs // 2
    gy = surface.s((y1 + y2) / 2) - gs // 2
    surface.draw_image(g, (gx, gy))
    if callback or hover_key:
        surface.register_hit(box, callback=callback, hover_key=hover_key)


def _quiet_link(surface, engine, backdrop, box, theme, mood, text, color,
                glyph_kind=None, hover_key=None, hovered=False, callback=None, font_size=11):
    """开放画布上的极简幽灵链接：默认无边框，悬停时轻盈点亮。"""
    if hovered:
        sbox = surface.sbox(box)
        img, pos = engine.glass_pill(
            backdrop, sbox, theme=theme, mood=mood, variant="ghost",
            hovered=True, radius=surface.s(14),
        )
        surface.draw_image(img, pos)
    x1, y1, x2, y2 = box
    cy = (y1 + y2) / 2
    if glyph_kind is not None:
        gs = surface.s(13)
        g = engine.glyph(glyph_kind, gs, (*_rgb_tuple(color), 220))
        surface.draw_image(g, (surface.s(x1 + 10), surface.s(cy) - gs // 2))
        surface.draw_text(
            x1 + 28, cy, text, size=font_size, color=color, bold=False,
            anchor="w", max_width=max(24, int(x2 - x1 - 34)),
        )
    else:
        surface.draw_text(
            (x1 + x2) / 2, cy, text, size=font_size, color=color, bold=False,
            anchor="center", max_width=max(24, int(x2 - x1 - 12)),
        )
    if callback or hover_key:
        surface.register_hit(box, callback=callback, hover_key=hover_key)


def render_ui(surface, engine, state: dict, callbacks: dict | None = None):
    """把当前 UI 状态完整绘制到 Surface（TkCanvasSurface 或 PillowSurface）。"""
    cb = callbacks or {}
    theme = state.get("theme", "dark")
    if theme not in THEMES:
        theme = "dark"
    th = THEMES[theme]
    mood = state.get("mood", "calm")
    hover = state.get("hover")
    tab = state.get("tab", "overview")

    bw, bh = surface.s(LOGICAL_W), surface.s(LOGICAL_H)
    backdrop = engine.render_backdrop(bw, bh, theme=theme, mood=mood)
    surface.draw_image(backdrop, (0, 0))

    _render_header(surface, engine, backdrop, th, theme, mood, tab, hover, state, cb)

    if tab == "overview":
        _render_overview(surface, engine, backdrop, th, theme, mood, hover, state, cb)
    elif tab == "pipeline":
        _render_pipeline(surface, engine, backdrop, th, theme, mood, hover, state, cb)
    elif tab == "settings":
        _render_settings(surface, engine, backdrop, th, theme, mood, hover, state, cb)
    elif tab == "logs":
        _render_logs(surface, engine, backdrop, th, theme, mood, hover, state, cb)

    toast = state.get("toast")
    if toast:
        _render_toast(surface, engine, backdrop, th, theme, mood, toast)


def _render_header(surface, engine, backdrop, th, theme, mood, tab, hover, state, cb):
    surface.register_hit((0, 0, LOGICAL_W, 74), cursor="arrow", drag_window=True)

    # 左：细腻图标 + 品牌名 + 克制版本号
    ico_sz = surface.s(26)
    ico = engine.app_icon(size=ico_sz)
    surface.draw_image(ico, (surface.s(32), surface.s(24)))
    surface.draw_text(68, 37, "SeewoUnlock", size=14, color=th["text_primary"], bold=True, anchor="w")
    ver = str(state.get("version", "2.2.0")).lstrip("v")
    surface.draw_text(168, 38, ver, size=11, color=th["text_muted"], anchor="w", mono=True)

    # 中：轻盈悬浮玻璃胶囊导航（总览 / 处置 / 配置 / 日志）
    seg_box = (358, 19, 622, 55)
    seg_img, seg_pos = engine.glass_card(
        backdrop, surface.sbox(seg_box), radius=surface.s(18),
        theme=theme, mood=mood, surface="well", blur=16, shadow=True, pad_out=surface.s(8),
    )
    surface.draw_image(seg_img, seg_pos)

    tabs = [("overview", "总览"), ("pipeline", "处置"), ("settings", "配置"), ("logs", "日志")]
    tx = 362
    tw = 63
    gap = 2
    for key, label in tabs:
        box = (tx, 23, tx + tw, 51)
        active = (tab == key)
        hk = f"tab:{key}"
        var = "segmented_active" if active else "ghost"
        col = th["text_primary"] if active else th["text_secondary"]
        _pill_with_text(
            surface, engine, backdrop, box, theme, mood, var, label, col,
            font_size=12, bold=active, hover_key=hk, hovered=(hover == hk),
            callback=cb.get(hk), radius=14,
        )
        tx += tw + gap

    # 右：克制权限标识 + 细竖线 + 无边框窗口控制（严格右对齐到 x=948）
    is_admin = bool(state.get("is_admin"))
    if is_admin:
        dot = engine.badge_dot(max(5, surface.s(5)), _rgb_tuple(th["emerald"]), glow=True)
        surface.draw_image(dot, (surface.s(734), surface.s(37) - dot.height // 2))
        surface.draw_text(749, 37, "管理员", size=11, color=th["text_muted"], anchor="w")
    else:
        _pill_with_text(
            surface, engine, backdrop, (710, 24, 794, 50), theme, mood,
            "warning", "提权运行", th["amber"], font_size=11, bold=True,
            hover_key="act:elevate", hovered=(hover == "act:elevate"), callback=cb.get("act:elevate"),
            dot_rgb=_rgb_tuple(th["amber"]), radius=13,
        )

    surface.draw_line(806, 29, 806, 45, th["divider"], 1)

    is_dark = theme == "dark"
    base_col = (196, 208, 224, 210) if is_dark else (71, 85, 105, 210)
    hi_col = (245, 247, 250, 245) if is_dark else (15, 23, 42, 245)
    danger_col = (248, 113, 113, 245) if is_dark else (220, 53, 69, 245)

    _bare_icon_btn(
        surface, engine, backdrop, (818, 23, 846, 51), theme, mood,
        "sun" if is_dark else "moon", hi_col if hover == "act:theme" else base_col,
        hover_key="act:theme", hovered=(hover == "act:theme"), callback=cb.get("act:theme"),
    )
    _bare_icon_btn(
        surface, engine, backdrop, (852, 23, 880, 51), theme, mood,
        "minimize", hi_col if hover == "win:min" else base_col,
        hover_key="win:min", hovered=(hover == "win:min"), callback=cb.get("win:min"),
    )
    _bare_icon_btn(
        surface, engine, backdrop, (886, 23, 914, 51), theme, mood,
        "tray", hi_col if hover == "win:tray" else base_col,
        hover_key="win:tray", hovered=(hover == "win:tray"), callback=cb.get("win:tray"),
    )
    _bare_icon_btn(
        surface, engine, backdrop, (920, 23, 948, 51), theme, mood,
        "close", danger_col if hover == "win:close" else base_col,
        hover_key="win:close", hovered=(hover == "win:close"), callback=cb.get("win:close"),
        danger=True,
    )


def _render_overview(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    # ---- Tier 1: 一体化主控玻璃舞台 (x=32..948, y=86..280) ----
    hero_box = (32, 86, 948, 280)
    hero_img, hero_pos = engine.glass_card(
        backdrop, surface.sbox(hero_box), radius=surface.s(22),
        theme=theme, mood=mood, surface="elevated", blur=24, pad_out=surface.s(12),
    )
    surface.draw_image(hero_img, hero_pos)

    locks = state.get("lock_count", 0)
    busy = bool(state.get("busy"))
    mode = state.get("mode", "Preemptive")
    is_preemptive = (mode == "Preemptive")
    guard_state = state.get("guard_state", "paused")
    guard_on = guard_state in ("embedded", "external")

    if busy:
        eyebrow_txt, status_col = "正在执行处置链路", th["accent"]
        title_txt = "正在解除希沃锁屏"
    elif locks > 0:
        eyebrow_txt, status_col = "发现全屏锁屏阻挡", th["coral"]
        title_txt = f"检测到 {locks} 个锁屏窗口"
    elif guard_on:
        eyebrow_txt = "主动守护运行中" if is_preemptive else "按需守护运行中"
        status_col = th["emerald"]
        title_txt = "未检测到希沃锁屏"
    else:
        eyebrow_txt, status_col = "后台守护已暂停", th["text_muted"]
        title_txt = "未检测到希沃锁屏"

    # 左侧：主状态与双核心操作
    dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(status_col), glow=(status_col != th["text_muted"]))
    surface.draw_image(dot, (surface.s(60), surface.s(118) - dot.height // 2))
    surface.draw_text(76, 118, eyebrow_txt, size=12, color=status_col, bold=False, anchor="w")

    surface.draw_text(60, 138, title_txt, size=25, color=th["text_primary"], bold=True, max_width=530)

    poll_s = state.get("poll_seconds", 3)
    last_time = state.get("last_action_time", "暂无")
    last_sum = state.get("last_action_summary", "")
    mode_hint = "发现希沃进程或驱动自动压制" if is_preemptive else "仅在检测到全屏锁屏时触发"
    meta_line = f"{mode_hint} · 每 {poll_s} 秒巡检"
    if last_time and last_time != "暂无":
        meta_line += f" · 上次 {last_time}" + (f" ({last_sum})" if last_sum else "")
    surface.draw_text(60, 177, meta_line, size=12, color=th["text_secondary"], max_width=532)

    _pill_with_text(
        surface, engine, backdrop, (60, 214, 186, 252), theme, mood,
        "primary", "立即处置", "#FFFFFF", font_size=13, bold=True,
        hover_key="act:fix", hovered=(hover == "act:fix"), callback=cb.get("act:fix"), radius=19,
    )
    _pill_with_text(
        surface, engine, backdrop, (198, 214, 312, 252), theme, mood,
        "secondary", "重新扫描", th["text_primary"], font_size=12, bold=False,
        hover_key="act:scan", hovered=(hover == "act:scan"), callback=cb.get("act:scan"), radius=19,
    )

    # 内部分割细线（无嵌套卡片）
    surface.draw_line(616, 110, 616, 256, th["divider"], 1)

    # 右侧：两个几何完全对称的极简开关行（围绕 Hero 中线 y=183 分布）
    guard_title = "主动守护" if is_preemptive else "后台守护"
    if guard_state == "embedded":
        guard_sub = "运行中 · 发现希沃自动压制" if is_preemptive else "运行中 · 按需监测锁屏"
    elif guard_state == "external":
        guard_sub = "外部守护进程运行中"
    else:
        guard_sub = "已暂停 · 点击开关恢复"

    surface.draw_text(644, 115, guard_title, size=14, color=th["text_primary"], bold=True)
    surface.draw_text(644, 140, guard_sub, size=11, color=th["text_secondary"], max_width=218)

    gtbox = (874, 122, 920, 146)
    gtimg, gtpos = engine.glass_toggle(
        backdrop, surface.sbox(gtbox), theme=theme, mood=mood,
        on=guard_on, hovered=(hover == "act:toggle_guard"),
    )
    surface.draw_image(gtimg, gtpos)
    surface.register_hit(gtbox, callback=cb.get("act:toggle_guard"), hover_key="act:toggle_guard")

    surface.draw_line(644, 183, 920, 183, th["divider"], 1)

    boot_ok = bool(state.get("task_boot"))
    logon_ok = bool(state.get("task_logon"))
    run_ok = bool(state.get("run_hklm") or state.get("run_hkcu"))
    auto_on = boot_ok or logon_ok or run_ok
    if boot_ok and logon_ok and run_ok:
        auto_sub = "已启用 · 系统启动项 + 管理员自启"
    elif boot_ok and logon_ok:
        auto_sub = "已启用 · 开机压制 + 登录常驻"
    elif logon_ok:
        auto_sub = "已启用 · 登录后免 UAC 常驻"
    elif run_ok:
        auto_sub = "已启用（系统启动项）· 提权可升免 UAC" if not state.get("is_admin") else "已启用 · 系统启动项"
    elif boot_ok:
        auto_sub = "仅开机压制生效 · 建议重开"
    else:
        auto_sub = "未开启 · 开启后随系统自启"

    surface.draw_text(644, 206, "开机自启", size=14, color=th["text_primary"], bold=True)
    surface.draw_text(644, 231, auto_sub, size=11, color=th["text_secondary"], max_width=218)

    atbox = (874, 213, 920, 237)
    atimg, atpos = engine.glass_toggle(
        backdrop, surface.sbox(atbox), theme=theme, mood=mood,
        on=auto_on, hovered=(hover == "act:toggle_autostart"),
    )
    surface.draw_image(atimg, atpos)
    surface.register_hit(atbox, callback=cb.get("act:toggle_autostart"), hover_key="act:toggle_autostart")

    # ---- Tier 2: 一体化四栏状态玻璃条 (x=32..948, y=300..440) ----
    tel_box = (32, 300, 948, 440)
    timg, tpos = engine.glass_card(
        backdrop, surface.sbox(tel_box), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=22, pad_out=surface.s(12),
    )
    surface.draw_image(timg, tpos)

    lock_cnt = state.get("lock_count", 0)
    proc_cnt = state.get("proc_count", 0)
    flt_cnt = state.get("filter_count", 0)
    svc_cnt = state.get("service_count", 0) + state.get("driver_count", 0)

    metrics = [
        (
            "锁屏窗口", str(lock_cnt),
            th["coral"] if lock_cnt > 0 else th["emerald"],
            state.get("lock_detail", "无阻挡窗口"),
            lock_cnt > 0,
        ),
        (
            "希沃进程", str(proc_cnt),
            th["amber"] if proc_cnt > 0 else th["emerald"],
            state.get("proc_detail", "无运行进程"),
            proc_cnt > 0,
        ),
        (
            "过滤驱动", str(flt_cnt),
            th["coral"] if flt_cnt > 0 else th["accent_soft"],
            state.get("filter_detail", "SeewoKeLiteLady 未加载"),
            flt_cnt > 0,
        ),
        (
            "服务与驱动", str(svc_cnt),
            th["slate"],
            state.get("svc_detail", "已排除教学白板组件"),
            False,
        ),
    ]

    col_w = 229
    for idx, (label, val, dot_hex, detail, highlight) in enumerate(metrics):
        cx1 = 32 + idx * col_w
        if idx > 0:
            surface.draw_line(cx1, 322, cx1, 418, th["divider"], 1)
        px = cx1 + 26
        surface.draw_text(px, 320, label, size=12, color=th["text_secondary"], bold=False)
        mdot = engine.badge_dot(max(5, surface.s(5)), _rgb_tuple(dot_hex), glow=highlight)
        surface.draw_image(mdot, (surface.s(cx1 + col_w - 28), surface.s(327) - mdot.height // 2))
        surface.draw_text(px, 345, val, size=34, color=th["text_primary"], bold=True)
        detail_col = dot_hex if highlight else th["text_muted"]
        surface.draw_text(px, 402, detail, size=11, color=detail_col, max_width=col_w - 48)

    # ---- Tier 3: 极简 7 节点处置进度带 (x=32..948, y=460..566) ----
    strip_box = (32, 460, 948, 566)
    simg, spos = engine.glass_card(
        backdrop, surface.sbox(strip_box), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=22, pad_out=surface.s(12),
    )
    surface.draw_image(simg, spos)

    surface.draw_text(58, 478, "处置链路", size=12, color=th["text_secondary"], bold=True)
    detail_link_col = th["accent_soft"] if hover == "tab:pipeline" else th["text_muted"]
    surface.draw_text(922, 485, "查看 7 阶段详情 →", size=11, color=detail_link_col, anchor="e")
    surface.register_hit((806, 472, 932, 498), callback=cb.get("tab:pipeline"), hover_key="tab:pipeline")

    step_states = state.get("step_states", {})
    is_dark = theme == "dark"
    xs = [96 + i * 131 for i in range(7)]
    cy_node = 516
    surface.draw_line(xs[0] + 10, cy_node, xs[-1] - 10, cy_node, th["divider"], 1)

    for idx, (mod_name, _num, zh_title, _desc, cfg_key) in enumerate(PIPELINE_META):
        nx = xs[idx]
        st = step_states.get(mod_name, "idle")
        if st == "idle" and cfg_key and not state.get("cfg", {}).get(cfg_key, True):
            st = "disabled"

        if st == "ok":
            rgb = _rgb_tuple(th["emerald"])
            sdot = engine.step_dot(surface.s(18), (*rgb, 240), (*rgb, 150), (*rgb, 34))
            lbl_col = th["text_primary"]
        elif st == "fail":
            rgb = _rgb_tuple(th["coral"])
            sdot = engine.step_dot(surface.s(18), (*rgb, 240), (*rgb, 165), (*rgb, 38))
            lbl_col = th["coral"]
        elif st == "skip":
            rgb = _rgb_tuple(th["amber"])
            sdot = engine.step_dot(surface.s(18), (*rgb, 235), (*rgb, 150), (*rgb, 30))
            lbl_col = th["text_secondary"]
        elif st == "running":
            rgb = _rgb_tuple(th["accent"])
            sdot = engine.step_dot(surface.s(18), (*rgb, 245), (*rgb, 190), (*rgb, 48))
            lbl_col = th["accent_soft"]
        elif st == "disabled":
            c = (100, 114, 136, 120) if is_dark else (164, 178, 198, 160)
            r = (255, 255, 255, 28) if is_dark else (148, 163, 184, 90)
            sdot = engine.step_dot(surface.s(16), c, r, None)
            lbl_col = th["text_muted"]
        else:
            c = (148, 164, 188, 185) if is_dark else (100, 116, 139, 170)
            r = (255, 255, 255, 58) if is_dark else (148, 163, 184, 130)
            h = (255, 255, 255, 16) if is_dark else (255, 255, 255, 180)
            sdot = engine.step_dot(surface.s(16), c, r, h)
            lbl_col = th["text_secondary"]

        surface.draw_image(sdot, (surface.s(nx) - sdot.width // 2, surface.s(cy_node) - sdot.height // 2))
        surface.draw_text(nx, 543, zh_title, size=11, color=lbl_col, bold=False, anchor="center")
        surface.register_hit((nx - 46, 502, nx + 46, 558), callback=cb.get("tab:pipeline"), hover_key=f"node:{mod_name}")

    # ---- Open Whisper-Quiet Footer (y=582..620，光学齐平左右边距 x=32 / x=948) ----
    dir_col = th["text_primary"] if hover == "act:opendir" else th["text_muted"]
    data_dir_txt = state.get("data_dir", "")
    _quiet_link(
        surface, engine, backdrop, (22, 586, 472, 614), theme, mood,
        f"数据目录 · {data_dir_txt}" if data_dir_txt else "打开数据目录",
        dir_col, glyph_kind="folder", hover_key="act:opendir",
        hovered=(hover == "act:opendir"), callback=cb.get("act:opendir"), font_size=11,
    )

    author_col = th["text_primary"] if hover == "act:open_author" else th["text_muted"]
    repo_col = th["text_primary"] if hover == "act:open_repo" else th["text_muted"]
    _quiet_link(
        surface, engine, backdrop, (766, 586, 856, 614), theme, mood,
        "作者主页", author_col, glyph_kind="user",
        hover_key="act:open_author", hovered=(hover == "act:open_author"),
        callback=cb.get("act:open_author"), font_size=11,
    )
    _quiet_link(
        surface, engine, backdrop, (866, 586, 956, 614), theme, mood,
        "项目仓库", repo_col, glyph_kind="repo",
        hover_key="act:open_repo", hovered=(hover == "act:open_repo"),
        callback=cb.get("act:open_repo"), font_size=11,
    )


def _render_pipeline(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    bar_box = (32, 86, 948, 140)
    bimg, bpos = engine.glass_card(
        backdrop, surface.sbox(bar_box), radius=surface.s(18),
        theme=theme, mood=mood, surface="elevated", blur=22, pad_out=surface.s(10),
    )
    surface.draw_image(bimg, bpos)
    surface.draw_text(54, 99, "7 阶段处置链路", size=14, color=th["text_primary"], bold=True)
    surface.draw_text(
        54, 120,
        f"上次执行: {state.get('last_action_time', '暂无')} · {state.get('last_action_summary', '待命')}",
        size=11, color=th["text_muted"], max_width=430,
    )

    _pill_with_text(
        surface, engine, backdrop, (576, 96, 692, 130), theme, mood,
        "primary", "立即处置", "#FFFFFF", font_size=12, bold=True,
        hover_key="act:fix", hovered=(hover == "act:fix"), callback=cb.get("act:fix"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (702, 96, 812, 130), theme, mood,
        "secondary", "模拟运行", th["text_primary"], font_size=12, bold=False,
        hover_key="act:dry", hovered=(hover == "act:dry"), callback=cb.get("act:dry"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (822, 96, 930, 130), theme, mood,
        "secondary", "IPC 解锁", th["text_primary"], font_size=12, bold=False,
        hover_key="act:ipc", hovered=(hover == "act:ipc"), callback=cb.get("act:ipc"), radius=17,
    )

    step_states = state.get("step_states", {})
    step_notes = state.get("step_notes", {})
    cfg_dict = state.get("cfg", {})

    for idx, (mod_name, num, zh_title, desc, cfg_key) in enumerate(PIPELINE_META[:6]):
        col = idx % 2
        row = idx // 2
        x1 = 32 + col * 466
        y1 = 156 + row * 116
        box = (x1, y1, x1 + 450, y1 + 104)
        cimg, cpos = engine.glass_card(
            backdrop, surface.sbox(box), radius=surface.s(18),
            theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(10),
        )
        surface.draw_image(cimg, cpos)

        st = step_states.get(mod_name, "idle")
        enabled = cfg_dict.get(cfg_key, True) if cfg_key else True
        if st == "idle" and not enabled:
            st = "disabled"

        st_map = {
            "ok": ("成功", th["emerald"]),
            "fail": ("失败", th["coral"]),
            "skip": ("跳过", th["amber"]),
            "running": ("执行中", th["accent"]),
            "disabled": ("已关闭", th["text_muted"]),
            "idle": ("待命", th["text_secondary"]),
        }
        st_lbl, st_col = st_map.get(st, st_map["idle"])

        surface.draw_text(x1 + 22, y1 + 19, num, size=11, color=th["text_muted"], mono=True)
        surface.draw_text(x1 + 46, y1 + 16, f"{zh_title} · {mod_name}",
                          size=13, color=th["text_primary"], bold=True)
        surface.draw_text(x1 + 22, y1 + 43, desc, size=11, color=th["text_muted"], mono=True, max_width=340)

        note = step_notes.get(mod_name) or ("等待触发" if enabled else "在「配置」页开启")
        surface.draw_text(x1 + 22, y1 + 71, note, size=12, color=th["text_secondary"], max_width=406)

        dot = engine.badge_dot(max(5, surface.s(5)), _rgb_tuple(st_col), glow=(st in ("ok", "fail", "running")))
        surface.draw_image(dot, (surface.s(x1 + 368), surface.s(y1 + 24) - dot.height // 2))
        surface.draw_text(x1 + 383, y1 + 24, st_lbl, size=11, color=st_col, bold=False, anchor="w")

    # Step 7: Report
    rbox = (32, 504, 948, 612)
    rimg, rpos = engine.glass_card(
        backdrop, surface.sbox(rbox), radius=surface.s(18),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(rimg, rpos)
    st7 = step_states.get("Report", "idle")
    st7_map = {
        "ok": ("已清零", th["emerald"]),
        "fail": ("仍存在", th["coral"]),
        "running": ("校验中", th["accent"]),
        "idle": ("待校验", th["text_secondary"]),
    }
    lbl7, col7 = st7_map.get(st7, st7_map["idle"])
    surface.draw_text(54, 523, "07", size=11, color=th["text_muted"], mono=True)
    surface.draw_text(78, 520, "验证落盘 · Report", size=13, color=th["text_primary"], bold=True)
    surface.draw_text(54, 548, f"报告路径: {state.get('report_file', 'last_report.txt')}",
                      size=11, color=th["text_muted"], max_width=760)
    rnote = step_notes.get("Report") or "流程末尾重新探测锁屏窗口数并记录本次结果"
    surface.draw_text(54, 576, rnote, size=12, color=th["text_secondary"], max_width=868)

    dot7 = engine.badge_dot(max(5, surface.s(5)), _rgb_tuple(col7), glow=(st7 in ("ok", "fail", "running")))
    surface.draw_image(dot7, (surface.s(866), surface.s(528) - dot7.height // 2))
    surface.draw_text(881, 528, lbl7, size=11, color=col7, bold=False, anchor="w")


def _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover, x, y, w, key, title, desc, val, cb):
    surface.draw_text(x, y + 2, title, size=13, color=th["text_primary"], bold=False, max_width=w - 64)
    surface.draw_text(x, y + 22, desc, size=11, color=th["text_muted"], max_width=w - 64)
    tbox = (x + w - 46, y + 8, x + w, y + 32)
    hk = f"cfg_toggle:{key}"
    timg, tpos = engine.glass_toggle(
        backdrop, surface.sbox(tbox), theme=theme, mood=mood, on=bool(val), hovered=(hover == hk),
    )
    surface.draw_image(timg, tpos)
    surface.register_hit(tbox, callback=cb.get(hk), hover_key=hk)


def _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover, x, y, w, key, title, value_text, cb):
    surface.draw_text(x, y + 6, title, size=13, color=th["text_primary"], bold=False, max_width=w - 146)
    minus_box = (x + w - 130, y + 2, x + w - 100, y + 30)
    val_box = (x + w - 94, y + 2, x + w - 36, y + 30)
    plus_box = (x + w - 30, y + 2, x + w, y + 30)

    hk_m = f"cfg_dec:{key}"
    hk_p = f"cfg_inc:{key}"
    _pill_with_text(
        surface, engine, backdrop, minus_box, theme, mood, "secondary", "-",
        th["text_primary"], font_size=14, bold=True, hover_key=hk_m, hovered=(hover == hk_m),
        callback=cb.get(hk_m), radius=10,
    )
    vimg, vpos = engine.glass_card(
        backdrop, surface.sbox(val_box), radius=surface.s(10),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(vimg, vpos)
    surface.draw_text((val_box[0] + val_box[2]) / 2, (val_box[1] + val_box[3]) / 2,
                      value_text, size=12, color=th["text_primary"], bold=True, anchor="center", mono=True)
    _pill_with_text(
        surface, engine, backdrop, plus_box, theme, mood, "secondary", "+",
        th["text_primary"], font_size=14, bold=True, hover_key=hk_p, hovered=(hover == hk_p),
        callback=cb.get(hk_p), radius=10,
    )


def _render_settings(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    cfg = state.get("draft_cfg") or state.get("cfg", {})

    # Left Card: 守护与核心处置
    lbox = (32, 86, 482, 548)
    limg, lpos = engine.glass_card(
        backdrop, surface.sbox(lbox), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=22, pad_out=surface.s(12),
    )
    surface.draw_image(limg, lpos)
    surface.draw_text(54, 104, "守护与核心处置", size=13, color=th["text_secondary"], bold=True)

    surface.draw_text(54, 140, "运行模式", size=13, color=th["text_primary"], bold=False)
    mode_val = str(cfg.get("Mode", "Preemptive")).lower()
    is_pre = (mode_val != "ondemand")
    seg = (176, 134, 460, 166)
    simg, spos = engine.glass_card(
        backdrop, surface.sbox(seg), radius=surface.s(16),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(simg, spos)
    _pill_with_text(
        surface, engine, backdrop, (180, 138, 317, 162), theme, mood,
        "segmented_active" if is_pre else "ghost",
        "主动守护", th["text_primary"] if is_pre else th["text_secondary"],
        font_size=12, bold=is_pre, hover_key="cfg_mode:Preemptive",
        hovered=(hover == "cfg_mode:Preemptive"), callback=cb.get("cfg_mode:Preemptive"), radius=12,
    )
    _pill_with_text(
        surface, engine, backdrop, (319, 138, 456, 162), theme, mood,
        "segmented_active" if not is_pre else "ghost",
        "按需触发", th["text_primary"] if not is_pre else th["text_secondary"],
        font_size=12, bold=(not is_pre), hover_key="cfg_mode:OnDemand",
        hovered=(hover == "cfg_mode:OnDemand"), callback=cb.get("cfg_mode:OnDemand"), radius=12,
    )

    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      54, 180, 406, "PollWhenPreemptive", "主动守护轮询 (秒)", f"{cfg.get('PollWhenPreemptive', 3)}s", cb)
    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      54, 220, 406, "PollSeconds", "按需模式轮询 (秒)", f"{cfg.get('PollSeconds', 3)}s", cb)
    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      54, 260, 406, "WindowRecheckMs", "窗口复检延迟 (毫秒)", f"{cfg.get('WindowRecheckMs', 800)}", cb)

    surface.draw_line(54, 304, 460, 304, th["divider"], 1)

    left_toggles = [
        ("UnloadFilters", "卸载过滤驱动", "解除 SeewoKeLiteLady 进程保护回调"),
        ("DisableServices", "停用希沃服务", "自动排除希沃白板 EasiNote 组件"),
        ("ClearServiceRecovery", "清除自动重启", "清空 SCM 服务失败重启策略"),
        ("KillSeewoProcesses", "结束希沃进程", "OpenProcess(0x1FFFFF) 优先于 taskkill"),
        ("WindowFallback", "窗口移出屏幕", "将拦截关闭消息的窗口移至 (-32000, -32000)"),
    ]
    ty = 315
    for key, t, d in left_toggles:
        _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover,
                         54, ty, 406, key, t, d, cfg.get(key, 1), cb)
        ty += 45

    # Right Card: 进阶选项与外观
    rbox = (498, 86, 948, 548)
    rimg, rpos = engine.glass_card(
        backdrop, surface.sbox(rbox), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=22, pad_out=surface.s(12),
    )
    surface.draw_image(rimg, rpos)
    surface.draw_text(520, 104, "进阶与外观", size=13, color=th["text_secondary"], bold=True)

    right_toggles = [
        ("FreezeReset", "还原卡关闭覆盖", "调用 SeewoFreezeUI.exe /disableCover"),
        ("DisableKernelDrivers", "禁用内核驱动", "自动跳过 SWFreeze / SWAce 磁盘保护驱动"),
        ("IpcUnlock", "CDP IPC 解锁", "Electron 调试端口可用时发送解锁指令"),
        ("TrayOnStart", "常驻系统托盘", "登录自启与关闭窗口后在托盘后台守护"),
    ]
    ry = 136
    for key, t, d in right_toggles:
        _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover,
                         520, ry, 406, key, t, d, cfg.get(key, 0), cb)
        ry += 49

    surface.draw_line(520, 342, 926, 342, th["divider"], 1)

    surface.draw_text(520, 366, "界面主题", size=13, color=th["text_primary"], bold=False)
    th_val = str(cfg.get("Theme", "dark")).lower()
    tseg = (650, 360, 926, 392)
    tsimg, tspos = engine.glass_card(
        backdrop, surface.sbox(tseg), radius=surface.s(16),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(tsimg, tspos)
    _pill_with_text(
        surface, engine, backdrop, (654, 364, 787, 388), theme, mood,
        "segmented_active" if th_val == "dark" else "ghost",
        "深色", th["text_primary"] if th_val == "dark" else th["text_secondary"],
        font_size=12, bold=(th_val == "dark"), hover_key="cfg_theme:dark",
        hovered=(hover == "cfg_theme:dark"), callback=cb.get("cfg_theme:dark"), radius=12,
    )
    _pill_with_text(
        surface, engine, backdrop, (789, 364, 922, 388), theme, mood,
        "segmented_active" if th_val == "light" else "ghost",
        "浅色", th["text_primary"] if th_val == "light" else th["text_secondary"],
        font_size=12, bold=(th_val == "light"), hover_key="cfg_theme:light",
        hovered=(hover == "cfg_theme:light"), callback=cb.get("cfg_theme:light"), radius=12,
    )

    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      520, 406, 406, "WindowOpacity", "窗口不透明度", f"{cfg.get('WindowOpacity', 96)}%", cb)

    surface.draw_line(520, 452, 926, 452, th["divider"], 1)

    surface.draw_text(520, 466, "关于与开源项目", size=12, color=th["text_muted"], bold=False)

    _pill_with_text(
        surface, engine, backdrop, (520, 496, 717, 528), theme, mood,
        "secondary", "作者主页 · baihao2006",
        th["text_primary"] if hover == "act:open_author_cfg" else th["text_secondary"],
        font_size=11, bold=False, hover_key="act:open_author_cfg",
        hovered=(hover == "act:open_author_cfg"), callback=cb.get("act:open_author"),
        radius=16, glyph_kind="user",
    )
    _pill_with_text(
        surface, engine, backdrop, (729, 496, 926, 528), theme, mood,
        "secondary", "项目仓库 · seewo-unlock",
        th["text_primary"] if hover == "act:open_repo_cfg" else th["text_secondary"],
        font_size=11, bold=False, hover_key="act:open_repo_cfg",
        hovered=(hover == "act:open_repo_cfg"), callback=cb.get("act:open_repo"),
        radius=16, glyph_kind="repo",
    )

    # Bottom Save Bar
    sbar = (32, 562, 948, 614)
    sbimg, sbpos = engine.glass_card(
        backdrop, surface.sbox(sbar), radius=surface.s(16),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(sbimg, sbpos)
    dirty = bool(state.get("cfg_dirty"))
    surface.draw_text(54, 581, f"配置文件 · {state.get('config_file', 'config.ini')}",
                      size=11, color=th["text_muted"], max_width=520)
    if dirty:
        _pill_with_text(
            surface, engine, backdrop, (606, 576, 682, 600), theme, mood,
            "warning", "未保存", th["amber"], font_size=11, bold=False, radius=12,
        )

    _pill_with_text(
        surface, engine, backdrop, (694, 571, 796, 605), theme, mood,
        "secondary", "恢复默认", th["text_secondary"], font_size=12, bold=False,
        hover_key="cfg:reset", hovered=(hover == "cfg:reset"), callback=cb.get("cfg:reset"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (808, 571, 930, 605), theme, mood,
        "primary", "保存配置", "#FFFFFF", font_size=12, bold=True,
        hover_key="cfg:save", hovered=(hover == "cfg:save"), callback=cb.get("cfg:save"), radius=17,
    )


def _render_logs(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    tbar = (32, 86, 948, 138)
    timg, tpos = engine.glass_card(
        backdrop, surface.sbox(tbar), radius=surface.s(16),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(timg, tpos)

    f_val = state.get("log_filter", "all")
    fseg = (44, 94, 324, 130)
    fsimg, fspos = engine.glass_card(
        backdrop, surface.sbox(fseg), radius=surface.s(18),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(fsimg, fspos)
    filters = [("all", "全部"), ("warn", "告警"), ("module", "处置")]
    fx = 48
    for fk, flbl in filters:
        hk = f"log_filter:{fk}"
        active = (f_val == fk)
        _pill_with_text(
            surface, engine, backdrop, (fx, 98, fx + 90, 126), theme, mood,
            "segmented_active" if active else "ghost", flbl,
            th["text_primary"] if active else th["text_secondary"],
            font_size=12, bold=active, hover_key=hk, hovered=(hover == hk),
            callback=cb.get(hk), radius=14,
        )
        fx += 91

    _pill_with_text(
        surface, engine, backdrop, (656, 95, 738, 129), theme, mood,
        "secondary", "复制", th["text_primary"], font_size=12, bold=False,
        hover_key="log:copy", hovered=(hover == "log:copy"), callback=cb.get("log:copy"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (748, 95, 830, 129), theme, mood,
        "secondary", "清空", th["text_secondary"], font_size=12, bold=False,
        hover_key="log:clear", hovered=(hover == "log:clear"), callback=cb.get("log:clear"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (840, 95, 934, 129), theme, mood,
        "secondary", "打开目录", th["text_primary"], font_size=12, bold=False,
        hover_key="act:opendir", hovered=(hover == "act:opendir"), callback=cb.get("act:opendir"), radius=17,
    )

    term_box = (32, 152, 948, 614)
    mimg, mpos = engine.glass_card(
        backdrop, surface.sbox(term_box), radius=surface.s(18),
        theme=theme, mood=mood, surface="terminal", blur=20, pad_out=surface.s(12),
    )
    surface.draw_image(mimg, mpos)

    entries = filter_log_entries(state.get("logs", []), f_val)

    max_rows = 18
    total = len(entries)
    offset = max(0, min(int(state.get("log_offset", 0)), max(0, total - max_rows)))
    start = max(0, total - max_rows - offset)
    end = min(total, start + max_rows)
    visible = entries[start:end]

    if not visible:
        surface.draw_text(490, 372, "暂无日志记录", size=13, color=th["text_muted"], anchor="center")
    else:
        ly = 170
        for ts, lvl, msg in visible:
            lcol = th["text_secondary"]
            if lvl.startswith("ERR") or lvl.startswith("CRIT"):
                lcol = th["coral"]
            elif lvl.startswith("WARN"):
                lcol = th["amber"]
            elif any(tag in msg for tag in _MODULE_TAGS):
                lcol = th["accent_soft"]
            lvl_tag = "WARN" if lvl.startswith("WARN") else ("ERR" if lvl.startswith("ERR") else lvl[:5])
            surface.draw_text(52, ly, ts, size=11, color=th["text_muted"], mono=True)
            surface.draw_text(118, ly, f"[{lvl_tag:<4}]", size=11, color=lcol, bold=True, mono=True)
            # 中文日志正文采用 Microsoft YaHei UI（mono=False），避免等宽字体缺字导致错位或乱码
            surface.draw_text(
                176, ly - 1, msg, size=12,
                color=th["text_primary"] if lcol == th["text_secondary"] else lcol,
                mono=False, max_width=742,
            )
            ly += 23

    if total > max_rows:
        track_h = 410
        thumb_h = max(32, int(track_h * (max_rows / total)))
        frac = 1.0 - (offset / max(1, total - max_rows))
        thumb_y = 170 + int((track_h - thumb_h) * frac)
        surface.draw_rect(932, 170, 937, 580, fill=th["scrollbar_track"])
        surface.draw_rect(932, thumb_y, 937, thumb_y + thumb_h, fill=th["scrollbar_thumb"])

    surface.draw_text(52, 591, f"共 {total} 条 · {state.get('log_file', '')}",
                      size=11, color=th["text_muted"], max_width=866)


def _render_toast(surface, engine, backdrop, th, theme, mood, toast_text: str):
    tw = min(540, max(200, len(toast_text) * 13 + 52))
    x1 = (LOGICAL_W - tw) // 2
    x2 = x1 + tw
    box = (x1, 518, x2, 552)
    timg, tpos = engine.glass_card(
        backdrop, surface.sbox(box), radius=surface.s(17),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(timg, tpos)
    dot = engine.badge_dot(max(5, surface.s(5)), _rgb_tuple(th["accent"]), glow=True)
    surface.draw_image(dot, (surface.s(x1 + 14), surface.s(535) - dot.height // 2))
    surface.draw_text((x1 + x2) / 2 + 6, 535, toast_text, size=12, color=th["text_primary"],
                      bold=False, anchor="center", max_width=tw - 42)
