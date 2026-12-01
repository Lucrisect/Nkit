"""
TCP 压制助手
主程序保持普通权限，助手在独立提权进程里执行 netsh 邻居表命令。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from . import tcp_block

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
CONNECT_TIMEOUT_MS = 15000       # 等助手进程起来的时长（含 UAC 确认）
REQUEST_TIMEOUT_MS = 3000        # 单条协议请求的超时


def _default_runner(args) -> int:
    """实际执行 netsh 子命令，返回退出码。"""
    try:
        return subprocess.run(["netsh"] + args, capture_output=True,
                              creationflags=_NO_WINDOW).returncode
    except OSError:
        return -1


class HelperCore:
    """助手协议处理：鉴权、增删邻居记录、清理与恢复；命令执行器可注入以便测试。"""

    def __init__(self, token: str, runner=None):
        self.token = token
        self._run = runner or _default_runner
        self.authed = False
        self.applied: dict[tuple[int, str], bool] = {}

    def handle(self, req) -> dict | None:
        """处理一条请求；返回 None 表示鉴权失败，服务端应断开。"""
        if not isinstance(req, dict):
            return None
        op = req.get("op")
        if not self.authed:
            if op != "auth" or req.get("token") != self.token:
                return None
            self.authed = True
            return {"op": "result", "ok": True, "action": "auth"}
        if op == "apply":
            idx, ip = self._pair(req)
            ok = bool(ip) and self._set(idx, ip)
            if ok:
                self.applied[(idx, ip)] = True
            return {"op": "result", "ok": ok, "action": "apply", "idx": idx, "ip": ip}
        if op == "delete":
            idx, ip = self._pair(req)
            ok = bool(ip) and self._delete(idx, ip)
            if ok:
                self.applied.pop((idx, ip), None)
            return {"op": "result", "ok": ok, "action": "delete", "idx": idx, "ip": ip}
        if op == "purge":
            n = 0
            for item in req.get("items") or []:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    if self._delete(int(item[0]), str(item[1])):
                        n += 1
            return {"op": "result", "ok": True, "action": "purge", "n": n}
        if op == "restore_all":
            return {"op": "result", "ok": True, "action": "restore_all",
                    "n": self.restore_all()}
        if op == "quit":
            return {"op": "result", "ok": True, "action": "quit", "n": self.restore_all()}
        return {"op": "result", "ok": False, "action": op}

    def restore_all(self) -> int:
        """删除本进程记录的全部邻居表项，返回成功条数。"""
        n = 0
        for idx, ip in list(self.applied.keys()):
            if self._delete(idx, ip):
                n += 1
        self.applied.clear()
        return n

    @staticmethod
    def _pair(req) -> tuple[int, str]:
        try:
            return int(req.get("idx", 0)), str(req.get("ip", ""))
        except (TypeError, ValueError):
            return 0, ""

    def _set(self, idx: int, ip: str) -> bool:
        return self._run(["interface", "ipv4", "set", "neighbor",
                          str(idx), ip, tcp_block.DEAD_MAC]) == 0

    def _delete(self, idx: int, ip: str) -> bool:
        return self._run(["interface", "ipv4", "delete", "neighbors",
                          str(idx), ip]) == 0


class HelperServer(QObject):
    """提权助手进程内的命名管道服务端：按行 JSON，客户端断开即恢复全部记录。"""

    def __init__(self, pipe_name: str, token: str, runner=None, parent=None):
        super().__init__(parent)
        self.pipe_name = pipe_name
        self.core = HelperCore(token, runner)
        self._sock = None
        self._buf = b""
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._on_new_connection)

    def listen(self) -> bool:
        QLocalServer.removeServer(self.pipe_name)
        return self.server.listen(self.pipe_name)

    def _on_new_connection(self):
        sock = self.server.nextPendingConnection()
        if sock is None:
            return
        if self._sock is not None:          # 只服务一个客户端，重复连接直接拒绝
            sock.abort()
            sock.deleteLater()
            return
        self._sock = sock
        self._buf = b""
        sock.readyRead.connect(self._on_read)
        sock.disconnected.connect(self._on_disconnected)

    def _on_read(self):
        sock = self._sock
        if sock is None:
            return
        self._buf += bytes(sock.readAll())
        while b"\n" in self._buf:
            line, _, self._buf = self._buf.partition(b"\n")
            try:
                req = json.loads(line.decode("utf-8"))
            except ValueError:
                continue
            resp = self.core.handle(req)
            if resp is None:                # 鉴权失败：断开并恢复
                sock.abort()
                self._restore_on_drop()
                return
            sock.write((json.dumps(resp) + "\n").encode("utf-8"))
            sock.flush()
            if req.get("op") == "quit":
                self.shutdown()
                app = QCoreApplication.instance()
                if app is not None:
                    app.quit()
                return

    def _on_disconnected(self):
        self._restore_on_drop()

    def _restore_on_drop(self):
        self.core.restore_all()
        sock, self._sock, self._buf = self._sock, None, b""
        if sock is not None:
            sock.deleteLater()
        self.server.close()
        app = QCoreApplication.instance()
        if app is not None:                 # 客户端异常断开：恢复后退出助手进程
            app.quit()

    def shutdown(self):
        """主动退出：恢复记录并关闭监听。"""
        self.core.restore_all()
        self.server.close()
        sock, self._sock = self._sock, None
        if sock is not None:
            sock.disconnectFromServer()
            sock.deleteLater()


class NeighborClient:
    """主程序侧助手客户端：在压制线程内阻塞收发，首次使用时拉一次 UAC 启动助手。"""

    def __init__(self, pipe_name: str | None = None, token: str | None = None):
        self.pipe_name = pipe_name or "nkit-tcp-%d" % os.getpid()
        self.token = token or uuid.uuid4().hex
        self._sock = None
        self._buf = b""
        self._gave_up = False
        self.last_error_key = None

    def reset(self):
        """开始新一轮压制：允许重新尝试拉起助手。"""
        self._gave_up = False
        self.last_error_key = None

    def cancel(self):
        """退出时打断正在等待的连接重试，让压制线程尽快收敛。"""
        self._gave_up = True

    def ensure(self) -> bool:
        """确保助手已连接；失败时把原因写进 last_error_key。"""
        if self._sock is not None:
            return True
        if self._gave_up:
            return False
        self.last_error_key = None
        if not self._launch():
            self._gave_up = True
            self.last_error_key = "启动压制助手被取消，无法开始压制。"
            return False
        if not self._connect():
            self._gave_up = True
            self.last_error_key = "压制助手连接超时，请重试。"
            return False
        return True

    def apply(self, idx: int, ip: str) -> bool:
        resp = self._op("apply", idx=idx, ip=ip)
        return bool(resp and resp.get("ok"))

    def delete(self, idx: int, ip: str) -> bool:
        resp = self._op("delete", idx=idx, ip=ip)
        return bool(resp and resp.get("ok"))

    def purge(self, items) -> int:
        resp = self._op("purge", items=[[i, p] for i, p in items])
        return int(resp.get("n", 0)) if resp else 0

    def restore_all(self) -> int:
        if self._sock is None:
            return 0
        resp = self._request({"op": "restore_all"})
        return int(resp.get("n", 0)) if resp else 0

    def close(self):
        """主程序退出：请求助手恢复并结束进程（未连接时什么都不做）。"""
        sock = self._sock
        if sock is not None:
            try:
                sock.write((json.dumps({"op": "quit"}) + "\n").encode("utf-8"))
                sock.flush()
                sock.waitForBytesWritten(300)
            except Exception:
                pass
        self._drop()

    # ---------------- 内部 ----------------

    def _op(self, op: str, **kw):
        if not self.ensure():
            return None
        resp = self._request({"op": op, **kw})
        if resp is None:
            self._gave_up = True
            self.last_error_key = "压制助手已断开，请重新开始压制。"
        return resp

    def _launch(self) -> bool:
        """用 UAC 拉起同一程序的助手分支；返回是否成功发起。"""
        if sys.platform != "win32":
            return False
        import ctypes
        if getattr(sys, "frozen", False):
            exe, args = sys.executable, []
        else:
            exe = sys.executable
            pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.isfile(pyw):
                exe = pyw
            args = [os.path.abspath(sys.argv[0])]
        params = " ".join('"%s"' % a for a in args + ["--tcp-helper",
                                                      self.pipe_name, self.token])
        try:
            rc = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", exe, params, None, 0)   # SW_HIDE
        except Exception:
            return False
        return int(rc) > 32          # ShellExecuteW 约定：>32 为成功

    def _connect(self) -> bool:
        deadline = time.monotonic() + CONNECT_TIMEOUT_MS / 1000.0
        while time.monotonic() < deadline:
            if self._gave_up:            # 退出时被 cancel()，不再等待
                return False
            sock = QLocalSocket()
            sock.connectToServer(self.pipe_name)
            if sock.waitForConnected(400):
                self._sock = sock
                self._buf = b""
                resp = self._request({"op": "auth", "token": self.token})
                if resp and resp.get("ok"):
                    return True
                self._drop()
                return False
            sock.abort()
            time.sleep(0.2)
        return False

    def _request(self, req: dict):
        sock = self._sock
        if sock is None:
            return None
        try:
            sock.write((json.dumps(req) + "\n").encode("utf-8"))
            if not sock.waitForBytesWritten(REQUEST_TIMEOUT_MS):
                raise OSError("write timeout")
            while b"\n" not in self._buf:
                if not sock.waitForReadyRead(REQUEST_TIMEOUT_MS):
                    raise OSError("read timeout")
                self._buf += bytes(sock.readAll())
        except Exception:
            self._drop()
            return None
        line, _, self._buf = self._buf.partition(b"\n")
        try:
            return json.loads(line.decode("utf-8"))
        except ValueError:
            return None

    def _drop(self):
        sock, self._sock, self._buf = self._sock, None, b""
        if sock is not None:
            sock.abort()
