"""
静态硬件规格
CPU / 内存 / 显卡的型号与规格。这些值开机后不变，取一次缓存，界面只读。

来源尽量走系统自带能力，按代价从低到高：
- CPU 型号：注册表 ProcessorNameString（瞬时）
- 显卡型号与显存容量：DXGI 适配器描述（瞬时，顺带排除软件渲染器）
- 内存容量与频率：Win32_PhysicalMemory（需起一次 PowerShell，约 100ms）
- 显存频率：nvidia-smi 的 clocks.max.mem（仅 NVIDIA，约 100ms）

后两项要起子进程，所以整体放在后台线程里做；取不到的项留空，
界面上就不显示那一段，不用占位符凑数。

Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import ctypes
import json
import re
import subprocess
import sys
import threading
from dataclasses import dataclass, replace
from ctypes import wintypes

from PySide6.QtCore import QObject, Signal

_CREATE_NO_WINDOW = 0x08000000
_TIMEOUT = 4.0                  # 子进程上限：真卡住了宁可没有规格，也不拖住界面
_NVIDIA_VENDOR = 0x10DE


@dataclass(frozen=True)
class HardwareInfo:
    """一份硬件规格快照；字段为空表示该项没取到。"""

    cpu_model: str = ""
    ram_total: float = 0.0          # GB（按已装容量算，含核显保留）
    ram_speed: int = 0              # MHz（MT/s）
    gpu_model: str = ""
    vram_total: float = 0.0         # GB（独立显存；核显为 0）
    vram_speed: int = 0             # MHz


# ---------------- 单项读取 ----------------

def _clean_name(text: str) -> str:
    """去掉商标后缀与尾部的「CPU @ 2.30GHz」，只留可读型号。"""
    s = re.sub(r"\((?:R|TM|C)\)", "", text or "", flags=re.I)
    s = re.sub(r"\s+CPU\s*@.*$", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _cpu_model() -> str:
    if sys.platform != "win32":
        return ""
    try:
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return _clean_name(str(winreg.QueryValueEx(key, "ProcessorNameString")[0]))
    except OSError:
        return ""


class _Guid(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _Luid(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _AdapterDesc(ctypes.Structure):
    """DXGI_ADAPTER_DESC1：只需要名称、厂商与两种显存容量。"""

    _fields_ = [("Description", wintypes.WCHAR * 128),
                ("VendorId", wintypes.UINT), ("DeviceId", wintypes.UINT),
                ("SubSysId", wintypes.UINT), ("Revision", wintypes.UINT),
                ("DedicatedVideoMemory", ctypes.c_size_t),
                ("DedicatedSystemMemory", ctypes.c_size_t),
                ("SharedSystemMemory", ctypes.c_size_t),
                ("AdapterLuid", _Luid), ("Flags", wintypes.UINT)]


def _guid(text: str) -> _Guid:
    """把 {xxxxxxxx-xxxx-...} 转成 GUID 结构：前三段按大端，末 8 字节按原序。"""
    raw = bytes.fromhex(text.strip("{}").replace("-", ""))
    g = _Guid()
    g.Data1 = int.from_bytes(raw[0:4], "big")
    g.Data2 = int.from_bytes(raw[4:6], "big")
    g.Data3 = int.from_bytes(raw[6:8], "big")
    for i, b in enumerate(raw[8:]):
        g.Data4[i] = b
    return g


def _vtable(ptr, index: int):
    """取 COM 对象第 index 个虚函数；DXGI 用不到 C++ 继承，按序号调即可。"""
    table = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    return table[index]


def _gpu() -> tuple[str, float]:
    """返回 (显卡型号, 独立显存 GB)；排除软件渲染器，独显优先。"""
    if sys.platform != "win32":
        return "", 0.0
    try:
        dxgi = ctypes.WinDLL("dxgi.dll")
        dxgi.CreateDXGIFactory1.argtypes = [ctypes.POINTER(_Guid),
                                            ctypes.POINTER(ctypes.c_void_p)]
        dxgi.CreateDXGIFactory1.restype = ctypes.c_long
        factory = ctypes.c_void_p()
        if dxgi.CreateDXGIFactory1(ctypes.byref(_guid(
                "{770aae78-f26f-4dba-a829-253c83d1b387}")),
                ctypes.byref(factory)) != 0 or not factory:
            return "", 0.0

        enum = ctypes.CFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.UINT,
                                ctypes.POINTER(ctypes.c_void_p))(_vtable(factory, 12))
        best: tuple[str, float, float] = ("", 0.0, 0.0)
        i = 0
        while True:
            adapter = ctypes.c_void_p()
            if enum(factory, i, ctypes.byref(adapter)) != 0 or not adapter:
                break
            i += 1
            desc = _AdapterDesc()
            get_desc_addr = ctypes.CFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_AdapterDesc)
            )(_vtable(adapter, 10))
            try:
                if get_desc_addr(adapter, ctypes.byref(desc)) != 0:
                    continue
                if desc.Flags & 0x2:            # DXGI_ADAPTER_FLAG_SOFTWARE
                    continue
                name = _clean_name(str(desc.Description or ""))
                dedicated = float(desc.DedicatedVideoMemory) / 1024 ** 3
                shared = float(desc.SharedSystemMemory) / 1024 ** 3
                # 独显按专用显存挑；纯核显（专用为 0）才看共享内存
                rank = dedicated if dedicated >= 0.25 else shared * 0.001
                if rank > best[2]:
                    best = (name, dedicated, rank)
            finally:
                ctypes.CFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
                    _vtable(adapter, 2))(adapter)
        return best[0], best[1]
    except Exception:
        return "", 0.0


def parse_memory_json(text: str) -> tuple[float, int]:
    """解析 Win32_PhysicalMemory 的 JSON，返回 (总容量 GB, 频率 MHz)。

    多根内存条时容量相加、频率取最高（混插时按跑得快的算）。
    """
    try:
        data = json.loads(text or "[]")
    except ValueError:
        return 0.0, 0
    if not isinstance(data, list):
        data = [data]
    total = 0
    speed = 0
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            total += int(item.get("Capacity") or 0)
        except (TypeError, ValueError):
            pass
        # ConfiguredClockSpeed 是实际跑着的频率，没填才退回标称 Speed
        try:
            configured = int(item.get("ConfiguredClockSpeed") or 0)
            nominal = int(item.get("Speed") or 0)
            speed = max(speed, configured or nominal)
        except (TypeError, ValueError):
            pass
    return total / 1024 ** 3, speed


def _ram() -> tuple[float, int]:
    """内存容量与频率：本机 SMBIOS 不一定填，走一次 CIM 查询更稳。"""
    if sys.platform != "win32":
        return 0.0, 0
    cmd = ("Get-CimInstance Win32_PhysicalMemory | "
           "Select-Object Capacity,Speed,ConfiguredClockSpeed | "
           "ConvertTo-Json -Compress")
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-Command", cmd],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=_TIMEOUT, creationflags=_CREATE_NO_WINDOW)
        if out.returncode == 0:
            return parse_memory_json(out.stdout)
    except (OSError, subprocess.SubprocessError):
        pass
    return 0.0, 0


def _vram_speed(has_nvidia: bool) -> int:
    """显存频率：NVIDIA 驱动自带 nvidia-smi，取最大显存时钟（不是当前值，
    空闲时显存会降到几百 MHz，那个数字当规格写会误导人）。"""
    if sys.platform != "win32" or not has_nvidia:
        return 0
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=clocks.max.mem",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=_TIMEOUT, creationflags=_CREATE_NO_WINDOW)
        if out.returncode != 0:
            return 0
        for line in out.stdout.splitlines():
            line = line.strip()
            if line.isdigit():
                return int(line)
    except (OSError, subprocess.SubprocessError):
        pass
    return 0


# ---------------- 汇总 ----------------

def _fast_probe() -> HardwareInfo:
    """只取不需要起子进程的部分：CPU 型号、显卡型号与显存容量。

    这几项都是毫秒级，先发一版出去，状态页的「显存 66%」就不必等
    下面的 PowerShell / nvidia-smi。
    """
    gpu, vram = _gpu()
    # 核显的「专用显存」只有几十兆（借系统内存），当规格写出来是误导
    return HardwareInfo(cpu_model=_cpu_model(), gpu_model=gpu,
                        vram_total=round(vram if vram >= 0.25 else 0.0, 1))


def read_hardware() -> HardwareInfo:
    """读一遍全部规格；任一项失败只影响那一项。"""
    base = _fast_probe()
    ram, ram_speed = _ram()
    if ram <= 0:
        try:
            import psutil
            ram = psutil.virtual_memory().total / 1024 ** 3
        except Exception:
            ram = 0.0
    nvidia = "nvidia" in base.gpu_model.lower()
    return replace(base, ram_total=round(ram, 1), ram_speed=ram_speed,
                   vram_speed=_vram_speed(nvidia))


class _Loader(QObject):
    ready = Signal(object)


_info: HardwareInfo | None = None
_loader: _Loader | None = None
_started = False
_lock = threading.Lock()


def _load(loader: _Loader):
    """两段式：先发快速版，再发补上内存与频率的完整版。"""
    global _info
    try:
        _info = _fast_probe()
    except Exception:
        _info = HardwareInfo()
    loader.ready.emit(_info)
    try:
        info = read_hardware()
    except Exception:
        info = _info
    _info = info
    loader.ready.emit(info)


def hardware_info() -> HardwareInfo | None:
    """已读好就返回；否则起一次后台读取并先返回 None（读完由 ready 通知重绘）。"""
    global _loader, _started
    if _info is not None:
        return _info
    with _lock:
        if not _started:
            _started = True
            _loader = _Loader()
            threading.Thread(target=_load, args=(_loader,), daemon=True).start()
    return None


def on_ready(callback):
    """规格读完后回调（在 GUI 线程）；已经读好则立即回调。

    快速版与完整版各回调一次，接收方只需重绘，重复调用无副作用。
    """
    if _info is not None:
        callback(_info)
        return
    hardware_info()
    if _loader is not None:
        _loader.ready.connect(callback)
