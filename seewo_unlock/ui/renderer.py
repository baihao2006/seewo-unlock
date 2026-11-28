# -*- coding: utf-8 -*-
"""SeewoUnlock Liquid Glass UI 共享排版与渲染器（实时 Canvas 与离线预览共用）。"""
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
    ("Filter", "1", "卸载过滤", "fltmc unload SeewoKeLiteLady", "UnloadFilters"),
    ("Service", "2", "停用服务", "清 sc failure + disabled + stop", "DisableServices"),
    ("Process", "3", "结束进程", "0x1FFFFF -> 0x0001 -> taskkill", "KillSeewoProcesses"),
    ("Window", "4", "移出窗口", "SetWindowPos(-32000, -32000)", "WindowFallback"),
    ("Freeze", "5", "还原卡", "SeewoFreezeUI /disableCover", "FreezeReset"),
    ("Ipc", "6", "IPC 解锁", "stopScreenLock (CDP 调试口)", "IpcUnlock"),
    ("Report", "7", "验证落盘", "校验锁屏清零并写入报告", None),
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
        g_rgba = (*_rgb_tuple(text_color), 235)
        g = engine.glyph(glyph_kind, gs, g_rgba)
        gx = surface.s(x1 + 11)
        gy = surface.s(cy) - gs // 2
        surface.draw_image(g, (gx, gy))
        surface.draw_text(
            x1 + 28, cy, text, size=font_size, color=text_color, bold=bold,
            anchor="w", max_width=max(20, int(x2 - x1 - 34)),
        )
    elif dot_rgb is not None:
        dot = engine.badge_dot(max(5, surface.s(6)), dot_rgb, glow=True)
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


def _icon_pill(surface, engine, backdrop, box, theme, mood, glyph_kind,
               glyph_rgba, hover_key=None, hovered=False, callback=None, variant="secondary"):
    sbox = surface.sbox(box)
    img, pos = engine.glass_pill(
        backdrop, sbox, theme=theme, mood=mood, variant=variant,
        hovered=hovered, radius=surface.s(10),
    )
    surface.draw_image(img, pos)
    x1, y1, x2, y2 = box
    gs = surface.s(15)
    g = engine.glyph(glyph_kind, gs, glyph_rgba)
    gx = surface.s((x1 + x2) / 2) - gs // 2
    gy = surface.s((y1 + y2) / 2) - gs // 2
    surface.draw_image(g, (gx, gy))
    if callback or hover_key:
        surface.register_hit(box, callback=callback, hover_key=hover_key)


def _draw_node_circle(surface, engine, cx: float, cy: float, diameter: float, num: str,
                      fill_rgba, border_rgba, text_color: str):
    d = max(16, surface.s(diameter))
    img = engine.node_circle(d, fill_rgba, border_rgba, line_width=max(1, surface.s(1.2)))
    px = surface.s(cx) - d // 2
    py = surface.s(cy) - d // 2
    surface.draw_image(img, (px, py))
    surface.draw_text(cx, cy, num, size=12, color=text_color, bold=True, anchor="center")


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
    # 开放式顶栏（无额外外框嵌套），整条顶栏空白区支持拖拽移动窗口
    surface.register_hit((0, 0, LOGICAL_W, 72), cursor="arrow", drag_window=True)

    # 左：图标 + 品牌名 + 轻量版本号
    ico_sz = surface.s(28)
    ico = engine.app_icon(size=ico_sz)
    surface.draw_image(ico, (surface.s(24), surface.s(24)))
    surface.draw_text(62, 38, "SeewoUnlock", size=15, color=th["text_primary"], bold=True, anchor="w")
    ver = str(state.get("version", "2.1.0")).lstrip("v")
    surface.draw_text(168, 39, ver, size=11, color=th["text_muted"], anchor="w", mono=True)

    # 中：悬浮分段式玻璃选项卡（总览 / 处置 / 配置 / 日志）
    seg_box = (348, 20, 632, 58)
    seg_img, seg_pos = engine.glass_card(
        backdrop, surface.sbox(seg_box), radius=surface.s(19),
        theme=theme, mood=mood, surface="well", blur=16, shadow=True, pad_out=surface.s(8),
    )
    surface.draw_image(seg_img, seg_pos)

    tabs = [("overview", "总览"), ("pipeline", "处置"), ("settings", "配置"), ("logs", "日志")]
    tx = 352
    tw = 68
    gap = 2
    for key, label in tabs:
        box = (tx, 24, tx + tw, 54)
        active = (tab == key)
        hk = f"tab:{key}"
        var = "segmented_active" if active else "ghost"
        col = th["text_primary"] if active else th["text_secondary"]
        _pill_with_text(
            surface, engine, backdrop, box, theme, mood, var, label, col,
            font_size=12, bold=active, hover_key=hk, hovered=(hover == hk),
            callback=cb.get(hk), radius=15,
        )
        tx += tw + gap

    # 右：权限指示 + 主题切换 + 窗口控制（严格右对齐到 x=956）
    is_admin = bool(state.get("is_admin"))
    if is_admin:
        dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(th["emerald"]), glow=True)
        surface.draw_image(dot, (surface.s(716), surface.s(38) - dot.height // 2))
        surface.draw_text(732, 38, "管理员", size=12, color=th["text_secondary"], anchor="w")
    else:
        _pill_with_text(
            surface, engine, backdrop, (704, 24, 792, 54), theme, mood,
            "warning", "提权运行", th["amber"], font_size=11, bold=True,
            hover_key="act:elevate", hovered=(hover == "act:elevate"), callback=cb.get("act:elevate"),
            dot_rgb=_rgb_tuple(th["amber"]), radius=15,
        )

    glyph_col = (241, 245, 249, 235) if theme == "dark" else (15, 23, 42, 225)
    danger_col = (255, 110, 100, 245) if hover == "win:close" else glyph_col

    _icon_pill(
        surface, engine, backdrop, (804, 24, 836, 54), theme, mood,
        "sun" if theme == "dark" else "moon", glyph_col,
        hover_key="act:theme", hovered=(hover == "act:theme"), callback=cb.get("act:theme"),
    )
    _icon_pill(
        surface, engine, backdrop, (844, 24, 876, 54), theme, mood,
        "minimize", glyph_col,
        hover_key="win:min", hovered=(hover == "win:min"), callback=cb.get("win:min"),
    )
    _icon_pill(
        surface, engine, backdrop, (884, 24, 916, 54), theme, mood,
        "tray", glyph_col,
        hover_key="win:tray", hovered=(hover == "win:tray"), callback=cb.get("win:tray"),
    )
    _icon_pill(
        surface, engine, backdrop, (924, 24, 956, 54), theme, mood,
        "close", danger_col,
        hover_key="win:close", hovered=(hover == "win:close"), callback=cb.get("win:close"),
        variant="danger" if hover == "win:close" else "secondary",
    )


def _render_overview(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    # ---- Row 1 Left: Hero Card (x=24..606) ----
    hero_box = (24, 80, 606, 268)
    hero_img, hero_pos = engine.glass_card(
        backdrop, surface.sbox(hero_box), radius=surface.s(20),
        theme=theme, mood=mood, surface="elevated", blur=22, pad_out=surface.s(12),
    )
    surface.draw_image(hero_img, hero_pos)

    locks = state.get("lock_count", 0)
    busy = bool(state.get("busy"))
    if busy:
        status_lbl, status_col = "正在解除锁屏", th["accent"]
        title_txt = "正在按顺序执行 7 阶段处置"
        glyph_kind = "shield_ok"
    elif locks > 0:
        status_lbl, status_col = f"检测到 {locks} 个锁屏窗口", th["coral"]
        title_txt = f"发现 {locks} 个希沃全屏锁屏正在阻挡"
        glyph_kind = "shield_alert"
    else:
        status_lbl, status_col = "状态正常", th["emerald"]
        title_txt = "未检测到希沃锁屏窗口"
        glyph_kind = "shield_ok"

    sg = engine.glyph(glyph_kind, surface.s(44), (*_rgb_tuple(status_col), 240))
    surface.draw_image(sg, (surface.s(46), surface.s(108)))

    dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(status_col), glow=True)
    surface.draw_image(dot, (surface.s(104), surface.s(117) - dot.height // 2))
    surface.draw_text(122, 117, status_lbl, size=12, color=status_col, bold=True, anchor="w")

    # 右上角轻量开源链接胶囊（与状态行居中对齐）
    _pill_with_text(
        surface, engine, backdrop, (406, 103, 492, 129), theme, mood,
        "secondary", "作者主页",
        th["text_primary"] if hover == "act:open_author" else th["text_secondary"],
        font_size=11, bold=False, hover_key="act:open_author",
        hovered=(hover == "act:open_author"), callback=cb.get("act:open_author"),
        radius=13, glyph_kind="user",
    )
    _pill_with_text(
        surface, engine, backdrop, (500, 103, 586, 129), theme, mood,
        "secondary", "项目仓库",
        th["text_primary"] if hover == "act:open_repo" else th["text_secondary"],
        font_size=11, bold=False, hover_key="act:open_repo",
        hovered=(hover == "act:open_repo"), callback=cb.get("act:open_repo"),
        radius=13, glyph_kind="repo",
    )

    surface.draw_text(106, 134, title_txt, size=21, color=th["text_primary"], bold=True, max_width=478)

    mode_txt = "主动压制" if state.get("mode") == "Preemptive" else "按需触发"
    poll_s = state.get("poll_seconds", 3)
    last_time = state.get("last_action_time", "暂无")
    last_sum = state.get("last_action_summary", "尚未运行")
    meta_line = f"{mode_txt} · 轮询 {poll_s}s"
    if last_time and last_time != "暂无":
        meta_line += f" · 最近处置 {last_time} ({last_sum})"
    surface.draw_text(
        106, 168,
        meta_line,
        size=12, color=th["text_secondary"], max_width=478,
    )

    # Hero 严格限制 2 个主操作按钮
    _pill_with_text(
        surface, engine, backdrop, (46, 208, 178, 246), theme, mood,
        "primary", "立即处置", "#FFFFFF", font_size=13, bold=True,
        hover_key="act:fix", hovered=(hover == "act:fix"), callback=cb.get("act:fix"), radius=19,
    )
    _pill_with_text(
        surface, engine, backdrop, (190, 208, 310, 246), theme, mood,
        "secondary", "深度扫描", th["text_primary"], font_size=12, bold=True,
        hover_key="act:scan", hovered=(hover == "act:scan"), callback=cb.get("act:scan"), radius=19,
    )

    # ---- Row 1 Right: Guard & Autostart Card (x=622..956) ----
    ctl_box = (622, 80, 956, 268)
    ctl_img, ctl_pos = engine.glass_card(
        backdrop, surface.sbox(ctl_box), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(12),
    )
    surface.draw_image(ctl_img, ctl_pos)

    guard_state = state.get("guard_state", "paused")
    guard_on = guard_state in ("embedded", "external")
    g_label = "运行中" if guard_state == "embedded" else ("外部守护" if guard_state == "external" else "已暂停")
    g_col = th["emerald"] if guard_on else th["text_muted"]

    surface.draw_text(644, 102, "后台守护", size=14, color=th["text_primary"], bold=True)
    surface.draw_text(644, 125, g_label, size=12, color=g_col, bold=True)

    tbox = (890, 104, 934, 128)
    timg, tpos = engine.glass_toggle(
        backdrop, surface.sbox(tbox), theme=theme, mood=mood,
        on=guard_on, hovered=(hover == "act:toggle_guard"),
    )
    surface.draw_image(timg, tpos)
    surface.register_hit(tbox, callback=cb.get("act:toggle_guard"), hover_key="act:toggle_guard")

    surface.draw_line(644, 152, 934, 152, th["divider"], 1)

    boot_ok = bool(state.get("task_boot"))
    logon_ok = bool(state.get("task_logon"))
    surface.draw_text(644, 166, "开机计划任务", size=13, color=th["text_primary"], bold=True)

    b_dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(th["emerald"] if boot_ok else th["text_muted"]), glow=boot_ok)
    l_dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(th["emerald"] if logon_ok else th["text_muted"]), glow=logon_ok)
    surface.draw_image(b_dot, (surface.s(746), surface.s(174) - b_dot.height // 2))
    surface.draw_text(762, 174, "SYSTEM", size=11, color=th["text_secondary"] if boot_ok else th["text_muted"], anchor="w")
    surface.draw_image(l_dot, (surface.s(828), surface.s(174) - l_dot.height // 2))
    surface.draw_text(844, 174, "LOGON", size=11, color=th["text_secondary"] if logon_ok else th["text_muted"], anchor="w")

    _pill_with_text(
        surface, engine, backdrop, (644, 208, 744, 246), theme, mood,
        "secondary", "安装自启", th["text_primary"], font_size=12, bold=True,
        hover_key="act:install", hovered=(hover == "act:install"), callback=cb.get("act:install"), radius=19,
    )
    _pill_with_text(
        surface, engine, backdrop, (754, 208, 834, 246), theme, mood,
        "secondary", "移除", th["text_secondary"], font_size=12, bold=True,
        hover_key="act:uninstall", hovered=(hover == "act:uninstall"), callback=cb.get("act:uninstall"), radius=19,
    )
    _pill_with_text(
        surface, engine, backdrop, (844, 208, 934, 246), theme, mood,
        "secondary", "打开目录", th["text_secondary"], font_size=12, bold=True,
        hover_key="act:opendir", hovered=(hover == "act:opendir"), callback=cb.get("act:opendir"), radius=19,
    )

    # ---- Row 2: 4 Telemetry Metric Cards (x=24..956, 221px each, 16px gap) ----
    cards = [
        (
            "锁屏窗口",
            str(state.get("lock_count", 0)),
            th["coral"] if state.get("lock_count", 0) > 0 else th["emerald"],
            state.get("lock_detail", "无阻挡窗口"),
        ),
        (
            "希沃进程",
            str(state.get("proc_count", 0)),
            th["amber"] if state.get("proc_count", 0) > 0 else th["emerald"],
            state.get("proc_detail", "无运行进程"),
        ),
        (
            "过滤驱动",
            str(state.get("filter_count", 0)),
            th["coral"] if state.get("filter_count", 0) > 0 else th["accent_soft"],
            state.get("filter_detail", "未加载" if state.get("is_admin") else "需要管理员权限读取"),
        ),
        (
            "服务与驱动",
            str(state.get("service_count", 0) + state.get("driver_count", 0)),
            th["slate"],
            state.get("svc_detail", "已排除白板教学组件"),
        ),
    ]
    mx = 24
    mw = 221
    mgap = 16
    for title, value, accent_hex, detail_line in cards:
        mbox = (mx, 284, mx + mw, 446)
        cimg, cpos = engine.glass_card(
            backdrop, surface.sbox(mbox), radius=surface.s(18),
            theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(10),
        )
        surface.draw_image(cimg, cpos)
        dot = engine.badge_dot(max(5, surface.s(7)), _rgb_tuple(accent_hex), glow=True)
        surface.draw_image(dot, (surface.s(mx + mw - 28), surface.s(304)))
        surface.draw_text(mx + 20, 304, title, size=13, color=th["text_secondary"], bold=True)
        surface.draw_text(mx + 20, 336, value, size=34, color=th["text_primary"], bold=True)
        surface.draw_text(mx + 20, 404, detail_line, size=12, color=accent_hex, max_width=mw - 38)
        mx += mw + mgap

    # ---- Row 3: Flat 7-Step Flow Rail (x=24..956, no nested card boxes) ----
    strip_box = (24, 462, 956, 616)
    simg, spos = engine.glass_card(
        backdrop, surface.sbox(strip_box), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(12),
    )
    surface.draw_image(simg, spos)
    surface.draw_text(46, 482, "处置流程", size=14, color=th["text_primary"], bold=True)
    _pill_with_text(
        surface, engine, backdrop, (854, 478, 936, 504), theme, mood,
        "secondary", "查看详情", th["text_secondary"], font_size=11, bold=True,
        hover_key="tab:pipeline", hovered=(hover == "tab:pipeline"), callback=cb.get("tab:pipeline"), radius=13,
    )

    step_states = state.get("step_states", {})
    is_dark = theme == "dark"
    xs = [90 + i * 133 for i in range(7)]
    cy_node = 542

    # 细连线贯穿 7 个节点
    surface.draw_line(xs[0] + 16, cy_node, xs[-1] - 16, cy_node, th["divider"], 1)

    for idx, (mod_name, num, zh_title, _desc, cfg_key) in enumerate(PIPELINE_META):
        nx = xs[idx]
        st = step_states.get(mod_name, "idle")
        if st == "idle" and cfg_key and not state.get("cfg", {}).get(cfg_key, True):
            st = "disabled"

        if st == "ok":
            st_lbl, st_col = "正常", th["emerald"]
            rgb = _rgb_tuple(th["emerald"])
            fill_rgba = (*rgb, 48 if is_dark else 36)
            border_rgba = (*rgb, 175)
        elif st == "fail":
            st_lbl, st_col = "失败", th["coral"]
            rgb = _rgb_tuple(th["coral"])
            fill_rgba = (*rgb, 56 if is_dark else 40)
            border_rgba = (*rgb, 185)
        elif st == "skip":
            st_lbl, st_col = "跳过", th["amber"]
            rgb = _rgb_tuple(th["amber"])
            fill_rgba = (*rgb, 48 if is_dark else 36)
            border_rgba = (*rgb, 170)
        elif st == "running":
            st_lbl, st_col = "执行中", th["accent"]
            rgb = _rgb_tuple(th["accent"])
            fill_rgba = (*rgb, 64)
            border_rgba = (*rgb, 210)
        elif st == "disabled":
            st_lbl, st_col = "关闭", th["text_muted"]
            fill_rgba = (255, 255, 255, 10) if is_dark else (226, 232, 240, 140)
            border_rgba = (255, 255, 255, 42) if is_dark else (148, 163, 184, 120)
        else:
            st_lbl, st_col = "待命", th["text_secondary"]
            fill_rgba = (255, 255, 255, 18) if is_dark else (255, 255, 255, 210)
            border_rgba = (255, 255, 255, 76) if is_dark else (148, 163, 184, 150)

        _draw_node_circle(surface, engine, nx, cy_node, 30, num, fill_rgba, border_rgba,
                          th["text_primary"] if st != "disabled" else th["text_muted"])
        surface.draw_text(nx, 572, zh_title, size=12, color=th["text_primary"] if st != "disabled" else th["text_muted"],
                          bold=True, anchor="center")
        surface.draw_text(nx, 592, st_lbl, size=11, color=st_col, anchor="center")
        surface.register_hit((nx - 48, 520, nx + 48, 606), callback=cb.get("tab:pipeline"), hover_key=f"node:{mod_name}")


def _render_pipeline(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    bar_box = (24, 80, 956, 136)
    bimg, bpos = engine.glass_card(
        backdrop, surface.sbox(bar_box), radius=surface.s(18),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(bimg, bpos)
    surface.draw_text(46, 95, "处置流程", size=15, color=th["text_primary"], bold=True)
    surface.draw_text(
        46, 116,
        f"上次执行: {state.get('last_action_time', '暂无')} · {state.get('last_action_summary', '待命')}",
        size=11, color=th["text_secondary"], max_width=440,
    )

    _pill_with_text(
        surface, engine, backdrop, (574, 90, 694, 126), theme, mood,
        "primary", "立即处置", "#FFFFFF", font_size=12, bold=True,
        hover_key="act:fix", hovered=(hover == "act:fix"), callback=cb.get("act:fix"), radius=18,
    )
    _pill_with_text(
        surface, engine, backdrop, (704, 90, 818, 126), theme, mood,
        "secondary", "模拟运行", th["text_primary"], font_size=12, bold=True,
        hover_key="act:dry", hovered=(hover == "act:dry"), callback=cb.get("act:dry"), radius=18,
    )
    _pill_with_text(
        surface, engine, backdrop, (828, 90, 936, 126), theme, mood,
        "secondary", "IPC 解锁", th["text_primary"], font_size=12, bold=True,
        hover_key="act:ipc", hovered=(hover == "act:ipc"), callback=cb.get("act:ipc"), radius=18,
    )

    step_states = state.get("step_states", {})
    step_notes = state.get("step_notes", {})
    cfg_dict = state.get("cfg", {})

    for idx, (mod_name, num, zh_title, desc, cfg_key) in enumerate(PIPELINE_META[:6]):
        col = idx % 2
        row = idx // 2
        x1 = 24 + col * 474
        y1 = 150 + row * 118
        box = (x1, y1, x1 + 458, y1 + 106)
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

        surface.draw_text(x1 + 20, y1 + 16, f"{num}. {mod_name} · {zh_title}",
                          size=14, color=th["text_primary"], bold=True)
        surface.draw_text(x1 + 20, y1 + 42, desc, size=11, color=th["text_muted"], mono=True, max_width=340)

        note = step_notes.get(mod_name) or ("等待触发" if enabled else "在「配置」页开启")
        surface.draw_text(x1 + 20, y1 + 72, note, size=12, color=th["text_secondary"], max_width=418)

        dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(st_col), glow=(st != "disabled"))
        surface.draw_image(dot, (surface.s(x1 + 372), surface.s(y1 + 25) - dot.height // 2))
        surface.draw_text(x1 + 388, y1 + 25, st_lbl, size=12, color=st_col, bold=True, anchor="w")

    # Step 7: Report
    rbox = (24, 504, 956, 616)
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
    surface.draw_text(46, 520, "7. Report · 结果验证与落盘", size=14, color=th["text_primary"], bold=True)
    surface.draw_text(46, 548, f"报告路径: {state.get('report_file', 'last_report.txt')}",
                      size=11, color=th["text_muted"], max_width=760)
    rnote = step_notes.get("Report") or "流程末尾重新探测锁屏窗口数并记录本次结果"
    surface.draw_text(46, 578, rnote, size=12, color=th["text_secondary"], max_width=880)

    dot7 = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(col7), glow=True)
    surface.draw_image(dot7, (surface.s(868), surface.s(529) - dot7.height // 2))
    surface.draw_text(884, 529, lbl7, size=12, color=col7, bold=True, anchor="w")


def _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover, x, y, w, key, title, desc, val, cb):
    surface.draw_text(x, y + 2, title, size=13, color=th["text_primary"], bold=True, max_width=w - 64)
    surface.draw_text(x, y + 22, desc, size=11, color=th["text_muted"], max_width=w - 64)
    tbox = (x + w - 46, y + 8, x + w, y + 32)
    hk = f"cfg_toggle:{key}"
    timg, tpos = engine.glass_toggle(
        backdrop, surface.sbox(tbox), theme=theme, mood=mood, on=bool(val), hovered=(hover == hk),
    )
    surface.draw_image(timg, tpos)
    surface.register_hit(tbox, callback=cb.get(hk), hover_key=hk)


def _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover, x, y, w, key, title, value_text, cb):
    surface.draw_text(x, y + 6, title, size=13, color=th["text_primary"], bold=True, max_width=w - 150)
    minus_box = (x + w - 134, y + 2, x + w - 102, y + 30)
    val_box = (x + w - 96, y + 2, x + w - 38, y + 30)
    plus_box = (x + w - 32, y + 2, x + w, y + 30)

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
                      value_text, size=12, color=th["accent_soft"], bold=True, anchor="center", mono=True)
    _pill_with_text(
        surface, engine, backdrop, plus_box, theme, mood, "secondary", "+",
        th["text_primary"], font_size=14, bold=True, hover_key=hk_p, hovered=(hover == hk_p),
        callback=cb.get(hk_p), radius=10,
    )


def _render_settings(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    cfg = state.get("draft_cfg") or state.get("cfg", {})

    # Left Card: 守护与核心处置
    lbox = (24, 80, 482, 548)
    limg, lpos = engine.glass_card(
        backdrop, surface.sbox(lbox), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(12),
    )
    surface.draw_image(limg, lpos)
    surface.draw_text(44, 98, "守护与核心处置", size=14, color=th["text_primary"], bold=True)

    surface.draw_text(44, 136, "运行模式", size=13, color=th["text_primary"], bold=True)
    mode_val = str(cfg.get("Mode", "OnDemand")).lower()
    seg = (168, 130, 462, 162)
    simg, spos = engine.glass_card(
        backdrop, surface.sbox(seg), radius=surface.s(16),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(simg, spos)
    _pill_with_text(
        surface, engine, backdrop, (172, 134, 314, 158), theme, mood,
        "segmented_active" if mode_val != "preemptive" else "ghost",
        "按需触发 OnDemand", th["text_primary"] if mode_val != "preemptive" else th["text_secondary"],
        font_size=11, bold=(mode_val != "preemptive"), hover_key="cfg_mode:OnDemand",
        hovered=(hover == "cfg_mode:OnDemand"), callback=cb.get("cfg_mode:OnDemand"), radius=12,
    )
    _pill_with_text(
        surface, engine, backdrop, (316, 134, 458, 158), theme, mood,
        "segmented_active" if mode_val == "preemptive" else "ghost",
        "主动压制 Preemptive", th["text_primary"] if mode_val == "preemptive" else th["text_secondary"],
        font_size=11, bold=(mode_val == "preemptive"), hover_key="cfg_mode:Preemptive",
        hovered=(hover == "cfg_mode:Preemptive"), callback=cb.get("cfg_mode:Preemptive"), radius=12,
    )

    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      44, 176, 418, "PollSeconds", "正常轮询间隔 (秒)", f"{cfg.get('PollSeconds', 3)}s", cb)
    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      44, 218, 418, "PollWhenPreemptive", "主动模式轮询 (秒)", f"{cfg.get('PollWhenPreemptive', 5)}s", cb)
    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      44, 260, 418, "WindowRecheckMs", "窗口复检延迟 (毫秒)", f"{cfg.get('WindowRecheckMs', 800)}", cb)

    surface.draw_line(44, 304, 462, 304, th["divider"], 1)

    left_toggles = [
        ("UnloadFilters", "卸载过滤驱动", "解除 SeewoKeLiteLady 进程保护回调"),
        ("DisableServices", "停用希沃服务", "自动排除希沃白板 EasiNote 组件"),
        ("ClearServiceRecovery", "清除自动重启", "清空 SCM 服务失败重启策略"),
        ("KillSeewoProcesses", "结束希沃进程", "OpenProcess(0x1FFFFF) 优先于 taskkill"),
        ("WindowFallback", "窗口移出屏幕", "将拦截关闭消息的窗口移至 (-32000, -32000)"),
    ]
    ty = 314
    for key, t, d in left_toggles:
        _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover,
                         44, ty, 418, key, t, d, cfg.get(key, 1), cb)
        ty += 45

    # Right Card: 进阶选项与外观
    rbox = (498, 80, 956, 548)
    rimg, rpos = engine.glass_card(
        backdrop, surface.sbox(rbox), radius=surface.s(20),
        theme=theme, mood=mood, surface="card", blur=20, pad_out=surface.s(12),
    )
    surface.draw_image(rimg, rpos)
    surface.draw_text(518, 98, "进阶选项与外观", size=14, color=th["text_primary"], bold=True)

    right_toggles = [
        ("FreezeReset", "还原卡关闭覆盖", "调用 SeewoFreezeUI.exe /disableCover"),
        ("DisableKernelDrivers", "禁用内核驱动", "自动跳过 SWFreeze / SWAce 磁盘保护驱动"),
        ("IpcUnlock", "CDP IPC 解锁", "Electron 调试端口可用时发送解锁指令"),
        ("TrayOnStart", "常驻系统托盘", "关闭主窗口后最小化到托盘继续运行"),
    ]
    ry = 134
    for key, t, d in right_toggles:
        _draw_toggle_row(surface, engine, backdrop, th, theme, mood, hover,
                         518, ry, 418, key, t, d, cfg.get(key, 0), cb)
        ry += 50

    surface.draw_line(518, 344, 936, 344, th["divider"], 1)
    surface.draw_text(518, 358, "外观", size=14, color=th["text_primary"], bold=True)

    surface.draw_text(518, 396, "界面主题", size=13, color=th["text_primary"], bold=True)
    th_val = str(cfg.get("Theme", "dark")).lower()
    tseg = (646, 390, 936, 422)
    tsimg, tspos = engine.glass_card(
        backdrop, surface.sbox(tseg), radius=surface.s(16),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(tsimg, tspos)
    _pill_with_text(
        surface, engine, backdrop, (650, 394, 790, 418), theme, mood,
        "segmented_active" if th_val == "dark" else "ghost",
        "深色", th["text_primary"] if th_val == "dark" else th["text_secondary"],
        font_size=12, bold=(th_val == "dark"), hover_key="cfg_theme:dark",
        hovered=(hover == "cfg_theme:dark"), callback=cb.get("cfg_theme:dark"), radius=12,
    )
    _pill_with_text(
        surface, engine, backdrop, (792, 394, 932, 418), theme, mood,
        "segmented_active" if th_val == "light" else "ghost",
        "浅色", th["text_primary"] if th_val == "light" else th["text_secondary"],
        font_size=12, bold=(th_val == "light"), hover_key="cfg_theme:light",
        hovered=(hover == "cfg_theme:light"), callback=cb.get("cfg_theme:light"), radius=12,
    )

    _draw_stepper_row(surface, engine, backdrop, th, theme, mood, hover,
                      518, 434, 418, "WindowOpacity", "不透明度", f"{cfg.get('WindowOpacity', 96)}%", cb)

    surface.draw_text(518, 474, f"数据目录: {state.get('data_dir', '')}",
                      size=11, color=th["text_muted"], max_width=418)

    _pill_with_text(
        surface, engine, backdrop, (518, 502, 721, 534), theme, mood,
        "secondary", "作者 GitHub (baihao2006)",
        th["text_primary"] if hover == "act:open_author_cfg" else th["text_secondary"],
        font_size=11, bold=True, hover_key="act:open_author_cfg",
        hovered=(hover == "act:open_author_cfg"), callback=cb.get("act:open_author"),
        radius=16, glyph_kind="user",
    )
    _pill_with_text(
        surface, engine, backdrop, (733, 502, 936, 534), theme, mood,
        "secondary", "项目仓库 (seewo-unlock)",
        th["text_primary"] if hover == "act:open_repo_cfg" else th["text_secondary"],
        font_size=11, bold=True, hover_key="act:open_repo_cfg",
        hovered=(hover == "act:open_repo_cfg"), callback=cb.get("act:open_repo"),
        radius=16, glyph_kind="repo",
    )

    # Bottom Save Bar
    sbar = (24, 562, 956, 616)
    sbimg, sbpos = engine.glass_card(
        backdrop, surface.sbox(sbar), radius=surface.s(16),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(sbimg, sbpos)
    dirty = bool(state.get("cfg_dirty"))
    surface.draw_text(44, 581, f"配置文件: {state.get('config_file', 'config.ini')}",
                      size=12, color=th["text_secondary"], max_width=540)
    if dirty:
        _pill_with_text(
            surface, engine, backdrop, (600, 577, 680, 601), theme, mood,
            "warning", "未保存", th["amber"], font_size=11, bold=True, radius=12,
        )

    _pill_with_text(
        surface, engine, backdrop, (694, 572, 798, 606), theme, mood,
        "secondary", "恢复默认", th["text_secondary"], font_size=12, bold=True,
        hover_key="cfg:reset", hovered=(hover == "cfg:reset"), callback=cb.get("cfg:reset"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (810, 572, 938, 606), theme, mood,
        "primary", "保存配置", "#FFFFFF", font_size=12, bold=True,
        hover_key="cfg:save", hovered=(hover == "cfg:save"), callback=cb.get("cfg:save"), radius=17,
    )


def _render_logs(surface, engine, backdrop, th, theme, mood, hover, state, cb):
    tbar = (24, 80, 956, 134)
    timg, tpos = engine.glass_card(
        backdrop, surface.sbox(tbar), radius=surface.s(16),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(timg, tpos)

    f_val = state.get("log_filter", "all")
    fseg = (36, 89, 326, 125)
    fsimg, fspos = engine.glass_card(
        backdrop, surface.sbox(fseg), radius=surface.s(18),
        theme=theme, mood=mood, surface="well", blur=10, shadow=False,
    )
    surface.draw_image(fsimg, fspos)
    filters = [("all", "全部"), ("warn", "告警"), ("module", "处置")]
    fx = 40
    for fk, flbl in filters:
        hk = f"log_filter:{fk}"
        active = (f_val == fk)
        _pill_with_text(
            surface, engine, backdrop, (fx, 93, fx + 92, 121), theme, mood,
            "segmented_active" if active else "ghost", flbl,
            th["text_primary"] if active else th["text_secondary"],
            font_size=12, bold=active, hover_key=hk, hovered=(hover == hk),
            callback=cb.get(hk), radius=14,
        )
        fx += 94

    _pill_with_text(
        surface, engine, backdrop, (656, 90, 742, 124), theme, mood,
        "secondary", "复制", th["text_primary"], font_size=12, bold=True,
        hover_key="log:copy", hovered=(hover == "log:copy"), callback=cb.get("log:copy"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (752, 90, 838, 124), theme, mood,
        "secondary", "清空", th["text_secondary"], font_size=12, bold=True,
        hover_key="log:clear", hovered=(hover == "log:clear"), callback=cb.get("log:clear"), radius=17,
    )
    _pill_with_text(
        surface, engine, backdrop, (848, 90, 942, 124), theme, mood,
        "secondary", "打开目录", th["text_primary"], font_size=12, bold=True,
        hover_key="act:opendir", hovered=(hover == "act:opendir"), callback=cb.get("act:opendir"), radius=17,
    )

    term_box = (24, 148, 956, 616)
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
        surface.draw_text(490, 368, "暂无日志记录", size=13, color=th["text_muted"], anchor="center")
    else:
        ly = 166
        for ts, lvl, msg in visible:
            lcol = th["text_secondary"]
            if lvl.startswith("ERR") or lvl.startswith("CRIT"):
                lcol = th["coral"]
            elif lvl.startswith("WARN"):
                lcol = th["amber"]
            elif any(tag in msg for tag in _MODULE_TAGS):
                lcol = th["accent_soft"]
            lvl_tag = "WARN" if lvl.startswith("WARN") else ("ERR" if lvl.startswith("ERR") else lvl[:5])
            surface.draw_text(42, ly, ts, size=12, color=th["text_muted"], mono=True)
            surface.draw_text(108, ly, f"[{lvl_tag:<5}]", size=12, color=lcol, bold=True, mono=True)
            surface.draw_text(172, ly, msg, size=12, color=th["text_primary"] if lcol == th["text_secondary"] else lcol,
                              mono=True, max_width=756)
            ly += 23

    if total > max_rows:
        track_h = 414
        thumb_h = max(32, int(track_h * (max_rows / total)))
        frac = 1.0 - (offset / max(1, total - max_rows))
        thumb_y = 166 + int((track_h - thumb_h) * frac)
        surface.draw_rect(938, 166, 944, 580, fill=th["scrollbar_track"])
        surface.draw_rect(938, thumb_y, 944, thumb_y + thumb_h, fill=th["scrollbar_thumb"])

    surface.draw_text(42, 592, f"共 {total} 条 · {state.get('log_file', '')}",
                      size=11, color=th["text_muted"], max_width=880)


def _render_toast(surface, engine, backdrop, th, theme, mood, toast_text: str):
    tw = min(520, max(200, len(toast_text) * 14 + 48))
    x1 = (LOGICAL_W - tw) // 2
    x2 = x1 + tw
    box = (x1, 566, x2, 602)
    timg, tpos = engine.glass_card(
        backdrop, surface.sbox(box), radius=surface.s(18),
        theme=theme, mood=mood, surface="elevated", blur=20, pad_out=surface.s(10),
    )
    surface.draw_image(timg, tpos)
    dot = engine.badge_dot(max(5, surface.s(6)), _rgb_tuple(th["accent"]), glow=True)
    surface.draw_image(dot, (surface.s(x1 + 14), surface.s(584) - dot.height // 2))
    surface.draw_text((x1 + x2) / 2 + 6, 584, toast_text, size=12, color=th["text_primary"],
                      bold=True, anchor="center", max_width=tw - 40)
