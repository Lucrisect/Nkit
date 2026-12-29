"""运行环境：识别打包形态、取真实可执行文件，并提供 UAC 提权调用。

Copyright (c) 2026 Lucrisect
Licensed under the MIT License.
"""

from __future__ import annotations

import os
import sys


def is_compiled() -> bool:
    """是否打包运行（PyInstaller 或 Nuitka）。"""
    if getattr(sys, "frozen", False):
        return True
    if "__compiled__" in globals():
        return True
    argv0 = str(sys.argv[0]) if sys.argv else ""
    return not argv0.lower().endswith(".py")


def executable() -> str:
    """当前进程的真实 exe 路径；Nuitka 下 sys.executable 可能指向不存在的 python.exe。"""
    if not is_compiled():
        return sys.executable
    if sys.platform == "win32":
        import ctypes
        try:
            buf = ctypes.create_unicode_buffer(1024)
            n = ctypes.windll.kernel32.GetModuleFileNameW(None, buf, len(buf))
            if n and os.path.isfile(buf.value):
                return buf.value
        except Exception:
            pass
    argv0 = str(sys.argv[0]) if sys.argv else ""
    return argv0 if argv0.lower().endswith(".exe") else sys.executable


def launch_command() -> tuple[str, list[str]]:
    """启动自身：打包后直接跑 exe，源码运行优先用 pythonw 加脚本路径。"""
    if is_compiled():
        return executable(), []
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.isfile(pyw):
        exe = pyw
    return exe, [os.path.abspath(sys.argv[0])]


def request_elevation(exe: str, params: str) -> tuple[bool, int]:
    """以管理员权限启动程序；返回是否成功发起与错误码（1223 为用户取消）。"""
    if sys.platform != "win32":
        return False, 0
    import ctypes
    from ctypes import wintypes

    class _SEI(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong),
            ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    # ShellExecuteEx 依赖 COM；后台线程默认未初始化，先按单线程套间初始化
    ole32 = ctypes.windll.ole32
    hr = ole32.CoInitializeEx(None, 0x2)
    initialized = hr in (0, 1)
    try:
        sei = _SEI()
        sei.cbSize = ctypes.sizeof(_SEI)
        sei.fMask = 0x00000040          # SEE_MASK_NOCLOSEPROCESS
        sei.lpVerb = "runas"
        sei.lpFile = exe
        sei.lpParameters = params
        sei.nShow = 1
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        if shell32.ShellExecuteExW(ctypes.byref(sei)):
            if sei.hProcess:
                ctypes.windll.kernel32.CloseHandle(sei.hProcess)
            return True, 0
        return False, ctypes.get_last_error()
    finally:
        if initialized:
            ole32.CoUninitialize()
