# -*- coding: utf-8 -*-
"""开机自启三层保障：
  1. 计划任务 ONSTART (SYSTEM / HighestAvailable)：--boot-watch 独立互斥锁，登录前及延迟启动全程护航；
  2. 计划任务 ONLOGON (当前用户 SID / InteractiveToken / HighestAvailable)：零 UAC 弹窗启动托盘与 Session 1 守护；
  3. Windows 注册表 Run (HKLM 优先，非管理员降级 HKCU)：让系统「任务管理器 → 启动 / 设置 → 应用 → 启动」清晰可见且可兜底自启。
"""
import os
import shutil
import sys
import tempfile
import winreg
from xml.sax.saxutils import escape as xml_escape

from . import config, log, paths, shell, win32

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
RUN_VALUE_NAME = "SeewoUnlock"
LEGACY_RUN_VALUES = ("unlock", "unlock.exe")
SYSTEM_SID = "S-1-5-18"


def _task_exec_parts(exe=None, extra_args=("--watch",)) -> tuple[str, str, str]:
    """返回 (command, arguments, working_dir)。"""
    exe = os.path.abspath(exe or paths.exe_path())
    workdir = os.path.dirname(exe)
    args_str = " ".join(extra_args)
    if getattr(sys, "frozen", False):
        return exe, args_str, workdir
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.isfile(pyw):
        py = pyw
    return py, f'"{exe}" {args_str}'.strip(), workdir


def _task_command(exe=None, extra_args=("--watch",)) -> str:
    cmd, args, _wd = _task_exec_parts(exe, extra_args)
    return f'"{cmd}" {args}'.strip()


def _build_task_xml(
    description: str,
    trigger_xml: str,
    principal_xml: str,
    command: str,
    arguments: str,
    workdir: str,
    exec_limit: str = "PT0S",
) -> str:
    cmd_escaped = xml_escape(f'"{command}"')
    args_escaped = xml_escape(arguments)
    wd_escaped = xml_escape(workdir)
    desc_escaped = xml_escape(description)
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n'
        '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">\n'
        "  <RegistrationInfo>\n"
        f"    <Description>{desc_escaped}</Description>\n"
        "  </RegistrationInfo>\n"
        "  <Triggers>\n"
        f"{trigger_xml}\n"
        "  </Triggers>\n"
        "  <Principals>\n"
        f"{principal_xml}\n"
        "  </Principals>\n"
        "  <Settings>\n"
        "    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>\n"
        "    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>\n"
        "    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>\n"
        "    <AllowHardTerminate>true</AllowHardTerminate>\n"
        "    <StartWhenAvailable>true</StartWhenAvailable>\n"
        "    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>\n"
        "    <IdleSettings>\n"
        "      <StopOnIdleEnd>false</StopOnIdleEnd>\n"
        "      <RestartOnIdle>false</RestartOnIdle>\n"
        "    </IdleSettings>\n"
        "    <AllowStartOnDemand>true</AllowStartOnDemand>\n"
        "    <Enabled>true</Enabled>\n"
        "    <Hidden>false</Hidden>\n"
        "    <RunOnlyIfIdle>false</RunOnlyIfIdle>\n"
        "    <WakeToRun>false</WakeToRun>\n"
        f"    <ExecutionTimeLimit>{xml_escape(exec_limit)}</ExecutionTimeLimit>\n"
        "    <Priority>7</Priority>\n"
        "  </Settings>\n"
        '  <Actions Context="Author">\n'
        "    <Exec>\n"
        f"      <Command>{cmd_escaped}</Command>\n"
        f"      <Arguments>{args_escaped}</Arguments>\n"
        f"      <WorkingDirectory>{wd_escaped}</WorkingDirectory>\n"
        "    </Exec>\n"
        "  </Actions>\n"
        "</Task>\n"
    )


def _create_from_xml(task_name: str, xml_content: str) -> shell.Result:
    tmp_path = None
    try:
        fd, tmp_path = tempfile.mkstemp(prefix="seewo_task_", suffix=".xml")
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-16") as f:
            f.write(xml_content)
        return shell.schtasks("/Create", "/TN", task_name, "/XML", tmp_path, "/F")
    except Exception as e:  # noqa: BLE001
        return shell.Result(["schtasks.exe", "/Create", "/TN", task_name], code=-1, err=str(e))
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass


def _current_user_id() -> str:
    sid = win32.current_user_sid()
    if sid:
        return sid
    domain = os.environ.get("USERDOMAIN", "").strip()
    user = os.environ.get("USERNAME", "").strip()
    if domain and user:
        return f"{domain}\\{user}"
    return user or SYSTEM_SID


# ---- Windows 注册表 Run 启动项（让任务管理器「启动」与系统设置可见，同时作为兜底入口）----
def _ensure_startup_approved(root_hive):
    """清除任务管理器里可能残留的禁用标记，使启动项默认处于「已启用」。"""
    try:
        with winreg.CreateKeyEx(root_hive, APPROVED_KEY_PATH, 0, winreg.KEY_SET_VALUE) as k:
            # 前 4 字节 0x02 表示已启用，后 8 字节为 0
            winreg.SetValueEx(k, RUN_VALUE_NAME, 0, winreg.REG_BINARY, b"\x02" + b"\x00" * 11)
    except OSError:
        pass


def install_run_entry(exe=None, machine: bool = True) -> bool:
    """写入 HKLM（管理员）或 HKCU（普通用户）Run 启动项。"""
    cmd = _task_command(exe, ("--autostart",))
    hive = winreg.HKEY_LOCAL_MACHINE if machine else winreg.HKEY_CURRENT_USER
    try:
        with winreg.CreateKeyEx(hive, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        _ensure_startup_approved(hive)
        if machine:
            # 写入全局 HKLM 后清理旧的 HKCU 同名项，避免任务管理器出现重复两条
            _delete_reg_value(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, RUN_VALUE_NAME)
        log.get().info("注册表启动项 (%s) 写入成功: %s", "HKLM" if machine else "HKCU", cmd)
        return True
    except OSError as e:
        log.get().warning("注册表启动项 (%s) 写入失败: %s", "HKLM" if machine else "HKCU", e)
        return False


def _delete_reg_value(hive, subkey: str, name: str) -> bool:
    try:
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, name)
            return True
    except OSError:
        return False


def remove_run_entries() -> list[str]:
    removed = []
    for label, hive in (("HKLM", winreg.HKEY_LOCAL_MACHINE), ("HKCU", winreg.HKEY_CURRENT_USER)):
        if _delete_reg_value(hive, RUN_KEY_PATH, RUN_VALUE_NAME):
            removed.append(f"{label}\\{RUN_VALUE_NAME}")
        _delete_reg_value(hive, APPROVED_KEY_PATH, RUN_VALUE_NAME)
    return removed


def run_entry_status() -> tuple[bool, bool]:
    """返回 (hklm_installed, hkcu_installed)，普通权限亦可读取。"""
    res = []
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        found = False
        try:
            with winreg.OpenKey(hive, RUN_KEY_PATH, 0, winreg.KEY_QUERY_VALUE) as k:
                val, _ = winreg.QueryValueEx(k, RUN_VALUE_NAME)
                found = bool(str(val).strip())
        except OSError:
            found = False
        res.append(found)
    return res[0], res[1]


def install_detailed(exe=None, cfg=None) -> tuple[bool, str]:
    """安装三层开机自启（管理员：ONSTART SYSTEM + ONLOGON 免 UAC + HKLM Run；非管理员：HKCU Run）。"""
    cfg = cfg if cfg is not None else config.load()
    use_tray = cfg.as_bool("TrayOnStart") if hasattr(cfg, "as_bool") else bool(cfg.get("TrayOnStart", 1))

    if not win32.is_admin():
        ok_hkcu = install_run_entry(exe, machine=False)
        if ok_hkcu:
            return True, "已启用用户级自启（点击顶部「提权运行」可升级为管理员免 UAC 自启）"
        return False, "写入当前用户启动项失败，请以管理员身份重试"

    # 1) ONSTART (SYSTEM, Session 0): 独立互斥锁底层守卫，登录前与延迟启动期间全程压制
    boot_cmd, boot_args, boot_wd = _task_exec_parts(exe, ("--boot-watch", "--no-ui", "--no-elevate"))
    boot_xml = _build_task_xml(
        description="SeewoUnlock 开机 SYSTEM 底层主动守卫（独立互斥锁，交互守护运行时自动让位）",
        trigger_xml="    <BootTrigger>\n      <Enabled>true</Enabled>\n      <Delay>PT5S</Delay>\n    </BootTrigger>",
        principal_xml=(
            '    <Principal id="Author">\n'
            f"      <UserId>{SYSTEM_SID}</UserId>\n"
            "      <RunLevel>HighestAvailable</RunLevel>\n"
            "    </Principal>"
        ),
        command=boot_cmd,
        arguments=boot_args,
        workdir=boot_wd,
        exec_limit="PT0S",
    )
    onstart = _create_from_xml(f"{paths.TASK_NAME}Boot", boot_xml)
    if not onstart.ok:
        log.get().warning("ONSTART XML 注册失败，尝试命令行回退: %s", onstart)
        onstart = shell.schtasks(
            "/Create", "/TN", f"{paths.TASK_NAME}Boot",
            "/TR", _task_command(exe, ("--boot-watch", "--no-ui", "--no-elevate")),
            "/SC", "ONSTART", "/RU", "SYSTEM", "/RL", "HIGHEST", "/F",
        )

    # 2) ONLOGON (当前用户 SID, InteractiveToken + HighestAvailable): 零 UAC 弹窗启动托盘与 Session 1 守护
    logon_extra = ("--ui", "--minimized", "--no-elevate") if use_tray else ("--watch", "--no-elevate")
    logon_cmd, logon_args, logon_wd = _task_exec_parts(exe, logon_extra)
    uid = _current_user_id()
    uid_esc = xml_escape(uid)
    logon_xml = _build_task_xml(
        description="SeewoUnlock 登录自启（管理员免 UAC 托盘常驻与主动守护）",
        trigger_xml=(
            "    <LogonTrigger>\n"
            "      <Enabled>true</Enabled>\n"
            f"      <UserId>{uid_esc}</UserId>\n"
            "      <Delay>PT1S</Delay>\n"
            "    </LogonTrigger>"
        ),
        principal_xml=(
            '    <Principal id="Author">\n'
            f"      <UserId>{uid_esc}</UserId>\n"
            "      <LogonType>InteractiveToken</LogonType>\n"
            "      <RunLevel>HighestAvailable</RunLevel>\n"
            "    </Principal>"
        ),
        command=logon_cmd,
        arguments=logon_args,
        workdir=logon_wd,
        exec_limit="PT0S",
    )
    onlogon = _create_from_xml(paths.TASK_NAME, logon_xml)
    if not onlogon.ok:
        log.get().warning("ONLOGON XML 注册失败，尝试命令行回退: %s", onlogon)
        onlogon = shell.schtasks(
            "/Create", "/TN", paths.TASK_NAME,
            "/TR", _task_command(exe, logon_extra),
            "/SC", "ONLOGON", "/RL", "HIGHEST", "/F",
        )

    # 3) Windows 注册表 HKLM Run（确保任务管理器「启动」与系统设置可见，并为其他账户/异常兜底）
    run_ok = install_run_entry(exe, machine=True)
    if not run_ok:
        run_ok = install_run_entry(exe, machine=False)

    log.get().info("计划任务 ONSTART=%s", onstart)
    log.get().info("计划任务 ONLOGON=%s", onlogon)

    if onstart.ok and onlogon.ok and run_ok:
        return True, "开机自启已启用（开机压制 + 管理员自启 + 系统启动项）"
    if onstart.ok and onlogon.ok:
        return True, "开机自启已启用（开机压制 + 登录免 UAC 常驻）"
    if onlogon.ok or run_ok or onstart.ok:
        parts = []
        if onstart.ok:
            parts.append("开机压制")
        if onlogon.ok:
            parts.append("管理员登录自启")
        if run_ok:
            parts.append("系统启动项")
        return True, "开机自启已启用（" + " + ".join(parts) + "）"
    err = onlogon.text() or onstart.text() or "请确认已使用管理员权限运行"
    return False, f"安装自启失败: {err[:60]}"


def install(exe=None, cfg=None) -> bool:
    ok, _msg = install_detailed(exe=exe, cfg=cfg)
    return ok


def task_status():
    """返回 (onlogon_installed, onstart_installed)。"""
    r_logon = shell.schtasks("/Query", "/TN", paths.TASK_NAME, "/FO", "LIST")
    r_boot = shell.schtasks("/Query", "/TN", f"{paths.TASK_NAME}Boot", "/FO", "LIST")
    return r_logon.ok, r_boot.ok


def autostart_status() -> dict:
    """汇总计划任务与系统启动项状态。"""
    logon, boot = task_status()
    run_hklm, run_hkcu = run_entry_status()
    return {
        "logon": logon,
        "boot": boot,
        "run_hklm": run_hklm,
        "run_hkcu": run_hkcu,
        "any": logon or boot or run_hklm or run_hkcu,
        "full": logon and boot and (run_hklm or run_hkcu),
    }


def uninstall() -> bool:
    if win32.is_admin():
        shell.schtasks("/End", "/TN", paths.TASK_NAME)
        shell.schtasks("/End", "/TN", f"{paths.TASK_NAME}Boot")
        a = shell.schtasks("/Delete", "/TN", paths.TASK_NAME, "/F")
        b = shell.schtasks("/Delete", "/TN", f"{paths.TASK_NAME}Boot", "/F")
        log.get().info("删除计划任务: %s | %s", a, b)
    removed_run = remove_run_entries()
    if removed_run:
        log.get().info("移除注册表启动项: %s", removed_run)
    st = autostart_status()
    if win32.is_admin():
        return not st["any"]
    return not st["run_hkcu"]


def query() -> str:
    parts = []
    for tn in (paths.TASK_NAME, f"{paths.TASK_NAME}Boot"):
        res = shell.schtasks("/Query", "/TN", tn, "/FO", "LIST")
        if res.ok and res.out.strip():
            parts.append(res.out.strip())
    run_hklm, run_hkcu = run_entry_status()
    parts.append(f"注册表启动项: HKLM={'已启用' if run_hklm else '未设置'} / HKCU={'已启用' if run_hkcu else '未设置'}")
    return "\n\n".join(parts)


def copy_self(dest_dir=None) -> str:
    """把 exe 复制到 ProgramData，避免用户删源文件或 Low 完整性目录导致计划任务启动失败。"""
    dest_dir = dest_dir or paths.data_dir()
    me = paths.exe_path()
    if not getattr(sys, "frozen", False):
        return me  # 源码运行时不动
    target = os.path.join(dest_dir, os.path.basename(me))
    old_target = target + ".old"
    if os.path.exists(old_target):
        try:
            os.remove(old_target)
        except Exception:
            pass
    try:
        if os.path.abspath(me) != os.path.abspath(target):
            if os.path.exists(target):
                try:
                    os.replace(target, old_target)
                except Exception:
                    pass
            shutil.copyfile(me, target)
            try:
                ads = target + ":Zone.Identifier"
                if os.path.exists(ads):
                    os.remove(ads)
            except Exception:
                pass
            log.get().info("已复制到 %s", target)
        return target
    except Exception as e:  # noqa: BLE001
        log.get().warning("复制自身失败（改用原路径）: %s", e)
        return me


def remove_legacy_autorun():
    """清理旧 unlock.py 留下的 HKCU\\...\\Run 项。"""
    removed = []
    for name in LEGACY_RUN_VALUES:
        if _delete_reg_value(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, name):
            removed.append(name)
    return removed
