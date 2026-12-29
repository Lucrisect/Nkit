"""
Nkit 入口
启动主窗口，处理单实例、托盘、图标与提权助手模式。
Copyright (c) 2026 Lucrisect.
Licensed under the GNU General Public License v3.0.
"""
import ctypes
import os
import struct
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from src.core import i18n, store, theme
from src.core.config import Config
from src.ui.window import AppWindow, apply_style

_APP_ID = "Nkit.PushGate"
_INSTANCE_KEY = "Nkit.SingleInstance"
_IPC_NAME = "Nkit.IPC"

_instance_memory = None
_ipc_server = None

_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x0010
_WM_SETICON = 0x0080
_ICON_SMALL, _ICON_BIG = 0, 1
_SM_CXICON, _SM_CXSMICON = 11, 49


def _set_app_id() -> None:
    """给进程一个独立 AppUserModelID（须在建窗前调用）。"""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(_APP_ID)
    except Exception:
        pass


def _register_app_identity(icon_path: str | None) -> None:
    """把 AUMID 注册进 HKCU，系统通知才会显示程序名与图标，否则只显示裸 ID。"""
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                              r"Software\Classes\AppUserModelId\%s" % _APP_ID) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, Config.APP_NAME)
            if icon_path:
                winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, icon_path)
    except Exception:
        pass


def _icon_path() -> str | None:
    """icon.ico 的绝对路径：源码运行取脚本目录，打包后取可执行文件目录。"""
    bases = (os.path.dirname(os.path.abspath(sys.argv[0] or __file__)),
             os.path.dirname(os.path.abspath(__file__)))
    for base in bases:
        path = os.path.join(base, "icon.ico")
        if os.path.isfile(path):
            return path
    return None


def _ico_sizes(path: str) -> list[int]:
    """ico 目录里各帧的边长（目录项为 0 表示 256）。"""
    try:
        with open(path, "rb") as fh:
            head = fh.read(6)
            if len(head) < 6:
                return []
            count = struct.unpack_from("<H", head, 4)[0]
            entries = fh.read(count * 16)
    except OSError:
        return []
    sizes = []
    for i in range(count):
        offset = i * 16
        if offset + 1 > len(entries):
            break
        sizes.append(entries[offset] or 256)
    return sizes


def _frame_for(sizes: list[int], want: int) -> int:
    """选不小于目标的最小帧；都不够就用最大帧——只缩小不放大，避免发糊。"""
    if not sizes:
        return want
    bigger = [s for s in sizes if s >= want]
    return min(bigger) if bigger else max(sizes)


def _apply_taskbar_icon(window, path: str) -> None:
    """按系统实际请求的像素尺寸从 ico 取帧，绕开 Qt 的 DPI 换算后再缩放。

    Qt 生成窗口 HICON 时会按设备像素比放大逻辑尺寸，Windows 再缩回任务栏槽位，
    小图标因此发糊；这里直接给 Windows 一张尺寸准确的帧。
    """
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.LoadImageW.restype = ctypes.c_void_p
        user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                        ctypes.c_void_p, ctypes.c_void_p]
        hwnd = int(window.winId())
        sizes = _ico_sizes(path)
        for kind, metric in ((_ICON_SMALL, _SM_CXSMICON), (_ICON_BIG, _SM_CXICON)):
            want = int(user32.GetSystemMetrics(metric) or 16)
            frame = _frame_for(sizes, want)
            hicon = user32.LoadImageW(None, path, _IMAGE_ICON, frame, frame,
                                      _LR_LOADFROMFILE)
            if hicon:
                user32.SendMessageW(hwnd, _WM_SETICON, kind, hicon)
    except Exception:
        pass


def _restore_prefs():
    """启动时恢复上次保存的外观偏好，须在建窗前调用。"""
    data = store.load()
    if isinstance(data.get("style"), str):
        theme.set_style(data["style"])
    if isinstance(data.get("theme"), str):
        theme.set_theme(data["theme"])


def _clean_update_cache():
    """启动时清空上次下载的更新包，失败不影响启动。"""
    try:
        from src.core.update import clear_cache
        clear_cache()
    except Exception:
        pass


def _helper_args():
    """解析 --tcp-helper <管道名> <令牌>；非助手进程返回 None。"""
    try:
        i = sys.argv.index("--tcp-helper")
        return sys.argv[i + 1], sys.argv[i + 2]
    except (ValueError, IndexError):
        return None


def run_tcp_helper(pipe: str, token: str) -> int:
    """提权助手进程：只跑命名管道服务，不建主窗口。"""
    from PySide6.QtCore import QCoreApplication
    from src.core.tcp_helper import HelperServer

    app = QCoreApplication(sys.argv[:1])
    server = HelperServer(pipe, token)
    if not server.listen():
        return 1
    return app.exec()


def _claim_instance() -> bool:
    """QSharedMemory 互斥：首次运行返回 True，已有实例返回 False。"""
    global _instance_memory
    from PySide6.QtCore import QSharedMemory
    mem = QSharedMemory(_INSTANCE_KEY)
    if mem.create(1):
        _instance_memory = mem
        return True
    if mem.attach():
        mem.detach()
        return False
    return True          # 共享内存不可用时放行，避免程序完全打不开


def _wake_running():
    """唤醒已运行实例的窗口，然后本进程退出。"""
    from PySide6.QtNetwork import QLocalSocket
    sock = QLocalSocket()
    sock.connectToServer(_IPC_NAME)
    if sock.waitForConnected(500):
        sock.write(b"show\n")
        sock.flush()
        sock.waitForBytesWritten(500)
        sock.disconnectFromServer()


def _serve_instance(win):
    """监听唤醒请求：重复启动本程序时把已运行窗口调回前台。"""
    global _ipc_server
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(_IPC_NAME)
    server = QLocalServer()
    if not server.listen(_IPC_NAME):
        return

    def _on_new():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.readyRead.connect(lambda: (conn.readAll(), win.restore_from_tray()))
        conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(_on_new)
    _ipc_server = server


def _plugin_helper_arg():
    """解析 --plugin-helper <请求文件>；非插件助手进程返回 None。"""
    try:
        i = sys.argv.index("--plugin-helper")
        return sys.argv[i + 1]
    except (ValueError, IndexError):
        return None


def main():
    helper = _helper_args()
    if helper:
        sys.exit(run_tcp_helper(*helper))
    plugin_helper = _plugin_helper_arg()
    if plugin_helper:
        from src.core.plugins import run_helper
        sys.exit(run_helper(plugin_helper))
    _set_app_id()
    app = QApplication(sys.argv)
    if not _claim_instance():
        _wake_running()
        return
    app.setApplicationName(Config.APP_NAME)
    _restore_prefs()
    i18n.initialize()
    _clean_update_cache()
    app.setStyleSheet(apply_style())

    path = _icon_path()
    if path:
        app.setWindowIcon(QIcon(path))
    _register_app_identity(path)

    win = AppWindow()
    _serve_instance(win)
    if "--tray" in sys.argv:
        win.start_in_tray()
    else:
        win.show()
        if path:
            _apply_taskbar_icon(win, path)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
