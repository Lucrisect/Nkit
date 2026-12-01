"""
TCP 压制核心
识别热点网卡、解析 ARP 邻居表，并把压制动作交给管理员助手执行。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import re
import subprocess
import sys

from PySide6.QtCore import QThread, Signal

from . import oui, tether

DEAD_MAC = "00-00-00-00-00-02"   # 死 MAC：无人在听，用于阻断回包
POLL_MS = 2000                   # 设备清单扫描间隔（毫秒）

_WIN32 = sys.platform == "win32"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_MAC_PAT = r"[0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5}"
_ARP_IFACE_RE = re.compile(r"(\d+\.\d+\.\d+\.\d+)\s+---\s+0x([0-9a-fA-F]+)")
_ARP_ROW_RE = re.compile(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+(%s)\b" % _MAC_PAT)


def _decode(raw: bytes) -> str:
    """netsh / arp 在 Windows 上按 UTF-8 输出；个别环境回落到本地编码。"""
    for enc in ("utf-8", "mbcs"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _run(cmd):
    """执行只读命令并返回 (returncode, 合并后的输出)。"""
    try:
        r = subprocess.run(cmd, capture_output=True, creationflags=_NO_WINDOW)
    except Exception as e:
        return -1, str(e)
    return r.returncode, _decode(r.stdout) + "\n" + _decode(r.stderr)


def is_hotspot_name(name: str) -> bool:
    """热点虚拟网卡：中文「本地连接* N」/ 英文「Local Area Connection* N」，以及 Wi-Fi Direct 虚拟适配器。"""
    n = name.strip()
    low = n.lower()
    if "wi-fi direct" in low:
        return True
    if "*" in n and n.startswith("本地连接"):
        return True
    return "*" in low and low.startswith("local area connection")


def hotspot_interfaces():
    """返回本机热点类虚拟网卡 [(接口索引, 网卡名), ...]。"""
    if not _WIN32:
        return []
    code, out = _run(["netsh", "interface", "ipv4", "show", "interfaces"])
    if code != 0:
        return []
    found = []
    for ln in out.splitlines():
        parts = ln.split()
        # 数据行以数字索引开头；表头/分隔线的首列不是数字
        if len(parts) >= 5 and parts[0].isdigit():
            name = " ".join(parts[4:])
            if is_hotspot_name(name):
                found.append((int(parts[0]), name))
    return found


def arp_groups():
    """解析 arp -a，返回 {接口索引: [(ip, mac), ...]}。"""
    if not _WIN32:
        return {}
    code, out = _run(["arp", "-a"])
    if code != 0:
        return {}
    groups, cur = {}, None
    for ln in out.splitlines():
        m = _ARP_IFACE_RE.search(ln)
        if m:                                   # 分组头：切到该接口
            cur = int(m.group(2), 16)
            groups.setdefault(cur, [])
            continue
        if cur is None:
            continue
        m = _ARP_ROW_RE.match(ln)
        if m:
            groups[cur].append((m.group(1), m.group(2).lower()))
    return groups


def is_noise(ip: str, mac: str) -> bool:
    """广播 / 组播条目不是真实下挂设备。"""
    if mac == "ff-ff-ff-ff-ff-ff" or mac.startswith("01-00-5e"):
        return True
    return ip.startswith(("224.", "239.")) or ip == "255.255.255.255"


def normalize_mac(text: str):
    """把用户输入规范成 aa-bb-cc-dd-ee-ff；格式不合法返回 None。"""
    s = re.sub(r"[^0-9a-fA-F]", "", text or "")
    if len(s) != 12:
        return None
    s = s.lower()
    return "-".join(s[i:i + 2] for i in range(0, 12, 2))


class BlockWorker(QThread):
    """后台压制线程：周期扫描热点邻居表，把目标 MAC 经助手压成死 MAC；扫描常驻，只按页面需要决定是否上报。"""

    devices_ready = Signal(list)     # [{"idx","iface","ip","mac","blocked","name","vendor"}]
    device_event = Signal(str, dict) # ("online"/"offline", {"mac","name","vendor"})
    log = Signal(str, str, dict)     # (level, i18n 键, 键的参数)
    released = Signal(int)           # 停止压制后恢复的记录条数
    suppression_failed = Signal()    # 助手不可用（UAC 取消/连接失败），压制没有真正开始

    def __init__(self, controller=None, parent=None):
        super().__init__(parent)
        self._stop = False
        self._visible = False
        self._watchers = set()       # 正在看设备表的页面集合（仅界面线程读写）
        self._suppressing = False
        self._purge = False
        self._poke = False
        self._targets = frozenset()
        self._suppressed = {}        # (idx, ip) -> 设备真实 MAC
        self._source = None          # WinRT 下挂客户端查询器（仅线程内建/用/销毁）
        self._known = None           # 上轮系统连接快照 {mac: 设备名}；None 表示基线未建立
        self._ctl = controller       # 邻居表控制器（真实运行时在 run() 里创建助手客户端）
        self._retry = False          # 下次循环重试连接助手
        self._helper_failed = False

    # ---------------- 界面线程调用 ----------------

    def set_visible(self, on: bool, who: str = "tcp"):
        """登记某页面是否要看设备表；扫描本身常驻（否则发现不了上下线变更），这里只决定要不要上报。"""
        if on:
            self._watchers.add(who)
        else:
            self._watchers.discard(who)
        self._visible = bool(self._watchers)

    @property
    def suppressing(self) -> bool:
        """是否处于压制状态（供概览页显示，布尔读取本身是原子的）。"""
        return self._suppressing

    def poke(self):
        """打断当前等待，立刻跑一轮扫描（页面显示、点刷新时用）。"""
        self._poke = True

    def set_targets(self, macs):
        self._targets = frozenset(macs)

    def start_suppression(self):
        self._purge = True           # 先清掉上次遗留的死 MAC 记录
        self._suppressing = True
        self._retry = True
        self._helper_failed = False

    def stop_suppression(self):
        self._suppressing = False

    def shutdown(self):
        """退出前停线程并同步恢复所有被压制的记录，避免留下被污染的邻居表。"""
        self._stop = True
        ctl = self._ctl
        if ctl is not None:
            ctl.cancel()
        self.wait(3000)
        if ctl is not None:
            ctl.restore_all()
            ctl.close()

    # ---------------- 线程内 ----------------

    def run(self):
        self._source = tether.ClientSource()
        if self._ctl is None:
            from .tcp_helper import NeighborClient
            self._ctl = NeighborClient()
        try:
            while not self._stop:
                try:
                    self._cycle()
                except Exception as e:
                    self.log.emit("error", "压制线程异常：{err}", {"err": e})
                # 分片睡眠，保证 shutdown() 能迅速返回；poke() 可提前唤醒
                for _ in range(max(1, POLL_MS // 100)):
                    if self._stop:
                        return
                    if self._poke:
                        self._poke = False
                        break
                    self.msleep(100)
        finally:
            self._source.close()

    def _cycle(self):
        if self._retry:
            self._retry = False
            if self._ctl is not None:
                self._ctl.reset()
        if self._purge:
            self._purge = False
            self._purge_stale()

        targets = self._targets
        groups = arp_groups()
        clients = self._source.clients() if self._source is not None else None
        names = {c["mac"]: c["name"] for c in clients} if clients else {}
        # 热点把客户端邻居记录钉成静态，设备走了也不老化；有 WinRT 就以它的实时客户端列表为准
        live = None
        if self._source is not None and self._source.available() and clients is not None:
            live = {c["mac"] for c in clients if c["mac"]}
        rows = []

        for idx, name in hotspot_interfaces():
            for ip, mac in groups.get(idx, ()):
                key = (idx, ip)
                if key in self._suppressed:
                    real = self._suppressed[key]
                    if mac != DEAD_MAC and mac != real:
                        # 记录被系统刷回真实 MAC，按最新值重压
                        real = mac
                        self._apply(idx, ip, real, "记录被刷新，重新压制 {ip}（{mac}）")
                        self._suppressed[key] = real
                    rows.append(self._row(idx, name, ip, real, True, names))
                    continue
                if is_noise(ip, mac) or mac == DEAD_MAC:
                    continue
                if live is not None and mac not in live:
                    continue
                if self._suppressing and mac in targets:
                    if self._apply(idx, ip, mac, "已压制 {ip}（{mac}）"):
                        self._suppressed[key] = mac
                        rows.append(self._row(idx, name, ip, mac, True, names))
                    else:
                        rows.append(self._row(idx, name, ip, mac, False, names))
                    continue
                rows.append(self._row(idx, name, ip, mac, False, names))

        rows.sort(key=lambda r: (r["idx"], tuple(int(p) for p in r["ip"].split("."))))
        self._track(rows, clients)
        if self._visible:
            self.devices_ready.emit(rows)

        if self._suppressing:
            self._release_unwanted()
        elif self._suppressed:
            self.released.emit(self._release_all())

    def _track(self, rows, clients):
        """用系统连接列表对比出上下线事件；WinRT 不可用时退回 ARP 结果，本轮查询失败则保持上轮快照以免误报。"""
        if self._source is not None and self._source.available():
            if clients is None:
                return
            seen = {c["mac"]: c["name"] for c in clients if c["mac"]}
        else:
            seen = {r["mac"]: r["name"] for r in rows}
        if self._known is None:          # 首轮只立基线，不报事件
            self._known = seen
            return
        info = {r["mac"]: r for r in rows}
        for mac, name in seen.items():
            if mac not in self._known:
                self.device_event.emit("online", self._event(mac, name, info))
        for mac, name in self._known.items():
            if mac not in seen:
                self.device_event.emit("offline", self._event(mac, name, info))
        self._known = seen

    @staticmethod
    def _event(mac, name, info):
        """事件载荷：名称取系统设备名，取不到由界面回落到厂商或 MAC。"""
        row = info.get(mac) or {}
        return {"mac": mac, "name": name or row.get("name", ""),
                "vendor": row.get("vendor", "")}

    def _release_unwanted(self):
        """把已不在目标集合里的设备恢复联网（取消勾选 / 移除手动 MAC）。"""
        for key, mac in list(self._suppressed.items()):
            if mac in self._targets:
                continue
            idx, ip = key
            del self._suppressed[key]
            if self._ctl is not None and self._ctl.delete(idx, ip):
                self.log.emit("info", "已取消压制 {ip}（{mac}）", {"ip": ip, "mac": mac})

    def _release_all(self) -> int:
        n = 0
        for idx, ip in list(self._suppressed.keys()):
            if self._ctl is not None and self._ctl.delete(idx, ip):
                n += 1
        self._suppressed.clear()
        return n

    def _purge_stale(self):
        """清理上次运行遗留、本进程未跟踪的死 MAC 记录。"""
        groups = arp_groups()
        items = []
        for idx, _name in hotspot_interfaces():
            for ip, mac in groups.get(idx, ()):
                if mac == DEAD_MAC and (idx, ip) not in self._suppressed:
                    items.append((idx, ip))
        if items and self._ctl is not None:
            n = self._ctl.purge(items)
            if n:
                self.log.emit("warn", "已清理 {n} 条上次运行遗留的死 MAC 记录。", {"n": n})

    def _apply(self, idx: int, ip: str, mac: str, key: str) -> bool:
        """交给助手写入死 MAC；key 是成功时的日志文案（普通压制 / 记录被刷新）。"""
        ok = self._ctl is not None and self._ctl.apply(idx, ip)
        if ok:
            self.log.emit("ok", key, {"ip": ip, "mac": mac})
            return True
        if not self._helper_failed:
            self._helper_failed = True
            err = getattr(self._ctl, "last_error_key", None)
            if err:      # 助手级错误：UAC 取消 / 连接失败 / 中途断开
                self.log.emit("error", err, {"ip": ip, "mac": mac})
                self.suppression_failed.emit()
            else:        # 单条 netsh 失败，助手本身仍在
                self.log.emit("error", "压制 {ip} 失败，请确认压制助手已获得管理员权限。",
                              {"ip": ip, "mac": mac})
        return False

    @staticmethod
    def _row(idx, iface, ip, mac, blocked, names):
        return {"idx": idx, "iface": iface, "ip": ip, "mac": mac, "blocked": blocked,
                "name": names.get(mac, ""), "vendor": oui.vendor(mac) or ""}
