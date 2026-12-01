"""
热点客户端查询
走 WinRT 取系统识别的连接列表与设备名，比 ARP 表准确且不会残留陈旧条目。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

import sys

_WIN32 = sys.platform == "win32"


def _load():
    """导入 WinRT 投影，返回所需符号元组；非 Windows 或依赖缺失返回 None。"""
    if not _WIN32:
        return None
    try:
        from winrt.runtime import MTA, init_apartment, uninit_apartment
        from winrt.windows.networking import HostNameType
        from winrt.windows.networking.connectivity import NetworkInformation
        from winrt.windows.networking.networkoperators import NetworkOperatorTetheringManager
    except Exception:
        return None
    return (MTA, init_apartment, uninit_apartment, HostNameType,
            NetworkInformation, NetworkOperatorTetheringManager)


def _dash(mac: str) -> str:
    """WinRT 给的是冒号分隔 MAC，统一成项目内部使用的短横小写格式。"""
    return (mac or "").replace(":", "-").lower()


class ClientSource:
    """下挂客户端查询器：WinRT 套间不能跨线程共享，谁用就在谁的线程里建。"""

    def __init__(self):
        self._api = _load()
        self._opened = False
        if self._api is None:
            return
        try:
            self._api[1](self._api[0])      # init_apartment(MTA)
            self._opened = True
        except Exception:
            self._api = None

    def available(self) -> bool:
        """WinRT 可用则为 True，否则调用方回落到纯 ARP 模式。"""
        return self._api is not None

    def clients(self):
        """当前下挂客户端 [{"mac": 短横格式, "name": 设备名或 ""}]；查询失败返回 None 表示结果不可信。"""
        if self._api is None:
            return None
        _, _, _, HostNameType, NetInfo, Mgr = self._api
        try:
            profile = NetInfo.get_internet_connection_profile()
            if profile is None:
                return []
            mgr = Mgr.create_from_connection_profile(profile)
            if not mgr.client_count:
                return []
            out = []
            for c in mgr.get_tethering_clients():
                out.append({"mac": _dash(c.mac_address), "name": self._name(c, HostNameType)})
            return out
        except Exception:
            return None

    @staticmethod
    def _name(client, host_name_type) -> str:
        """HostNames 混着设备名与 IP，只取域名类型的项。"""
        try:
            for h in client.host_names:
                if h.type == host_name_type.DOMAIN_NAME:
                    return h.display_name or ""
        except Exception:
            pass
        return ""

    def close(self):
        """线程退出前释放套间。"""
        if self._opened:
            try:
                self._api[2]()              # uninit_apartment()
            except Exception:
                pass
            self._opened = False
