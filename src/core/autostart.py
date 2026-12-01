"""
开机自启
用计划任务在登录时启动 Nkit，任务不提权以保证主程序仍是普通权限。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

import os
import subprocess
import sys
import time

from PySide6.QtCore import QThread, Signal

TASK_NAME = "Nkit"
TRAY_FLAG = "--tray"        # 自启时只驻留托盘，不弹主窗口
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_WIN32 = sys.platform == "win32"


def command_line() -> str:
    """任务要跑的命令行：打包后直接跑 exe，源码运行则优先用 pythonw 加脚本路径。"""
    if getattr(sys, "frozen", False):
        return '"%s" %s' % (sys.executable, TRAY_FLAG)
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.isfile(pyw):
        exe = pyw
    return '"%s" "%s" %s' % (exe, os.path.abspath(sys.argv[0]), TRAY_FLAG)


def create_args() -> list[str]:
    """创建登录自启任务；不带 /rl highest，登录后主程序保持普通权限。"""
    return ["/create", "/tn", TASK_NAME, "/tr", command_line(), "/sc", "onlogon", "/f"]


def delete_args() -> list[str]:
    return ["/delete", "/tn", TASK_NAME, "/f"]


def _run(args):
    return subprocess.run(["schtasks"] + args, capture_output=True,
                          creationflags=_NO_WINDOW).returncode


def is_enabled() -> bool:
    """计划任务是否存在。"""
    if not _WIN32:
        return False
    try:
        return _run(["/query", "/tn", TASK_NAME]) == 0
    except OSError:
        return False


def _run_elevated(args) -> bool:
    """弹一次 UAC 执行 schtasks；取消返回 False。"""
    if not _WIN32:
        return False
    import ctypes
    params = subprocess.list2cmdline(args)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "schtasks.exe", params, None, 0)   # SW_HIDE
    except Exception:
        return False
    return int(rc) > 32


def set_enabled(on: bool) -> bool:
    """建或删计划任务；返回实际状态是否与请求一致。"""
    if not _WIN32:
        return False
    if not on and not is_enabled():        # 本来就没有，不算失败
        return True
    if not _run_elevated(create_args() if on else delete_args()):
        return False
    for _ in range(20):                    # 提权进程异步落盘，轮询实际状态
        if is_enabled() == on:
            return True
        time.sleep(0.1)
    return is_enabled() == on


class SetEnabledWorker(QThread):
    """后台执行计划任务开关：UAC 弹窗与 schtasks 轮询都不能阻塞界面。"""

    done = Signal(bool, bool)              # (是否成功, 实际是否开启)

    def __init__(self, on: bool, parent=None):
        super().__init__(parent)
        self._on = on

    def run(self):
        ok = set_enabled(self._on)
        self.done.emit(ok, is_enabled())
