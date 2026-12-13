"""
系统资源采样
用 psutil 读取 CPU/内存/磁盘/网络，用 Windows PDH 计数器读取显卡与显存。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import ctypes
import sys
import time
from collections import deque
from dataclasses import dataclass

import psutil
from PySide6.QtCore import QObject, QThread, Signal

_MB = 1024.0 * 1024.0
_IDLE_MS = 1000          # 采样间隔

HIST_LEN = 60            # 折线保留的采样点数（约 1 分钟）
HIST_KEYS = ("cpu", "mem", "gpu", "vram", "disk_r", "disk_w", "net_d", "net_u")
_PDH_FMT_DOUBLE = 0x00000200
_PDH_MORE_DATA = 0x800007D2
_PDH_OK = 0x00000000


@dataclass
class Sample:
    """一次采样的结果；速率为秒级换算值，显存与内存容量为字节。"""

    cpu: float
    mem: float
    gpu: float | None
    vram: float | None
    disk_read: float
    disk_write: float
    net_up: float
    net_down: float
    # 内存的已用/总量：界面要在百分比后面写「7.8/16 GB」，
    # 用 psutil 的同一次读数，比「百分比 × 装机容量」更准（含系统保留扣减）
    mem_used: float = 0.0
    mem_total: float = 0.0


if sys.platform == "win32":
    from ctypes import wintypes

    class _FmtUnion(ctypes.Union):
        _fields_ = [("longValue", wintypes.LONG),
                    ("doubleValue", ctypes.c_double),
                    ("largeValue", ctypes.c_longlong),
                    ("AnsiStringValue", ctypes.c_char_p),
                    ("WideStringValue", ctypes.c_wchar_p)]

    class _FmtValue(ctypes.Structure):
        _fields_ = [("CStatus", wintypes.DWORD), ("u", _FmtUnion)]

    class _FmtItem(ctypes.Structure):
        _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _FmtValue)]


class GpuReader:
    """显卡利用率与显存：走 PDH，NVIDIA/AMD/核显共用同一套计数器。

    `\\GPU Engine(*)` 会按进程 × 引擎实例各给一条，整卡占用取「各引擎类型
    求和后的最大值」，与任务管理器一致；显存取各适配器 Dedicated Usage 的最大值。
    """

    def __init__(self):
        self._pdh = None
        self._query = None
        self._util = None
        self._dedicated = None
        self._shared = None
        if sys.platform == "win32":
            self._init()

    def _init(self):
        try:
            from ctypes import wintypes
            pdh = ctypes.WinDLL("pdh.dll")
        except (OSError, ImportError):
            return
        pdh.PdhOpenQueryW.argtypes = [wintypes.LPWSTR, ctypes.c_size_t,
                                      ctypes.POINTER(wintypes.HANDLE)]
        pdh.PdhOpenQueryW.restype = ctypes.c_ulong
        pdh.PdhAddEnglishCounterW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR,
                                              ctypes.c_size_t,
                                              ctypes.POINTER(wintypes.HANDLE)]
        pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong
        pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
        pdh.PdhCollectQueryData.restype = ctypes.c_ulong
        pdh.PdhGetFormattedCounterArrayW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_ulong
        pdh.PdhCloseQuery.argtypes = [wintypes.HANDLE]
        pdh.PdhCloseQuery.restype = ctypes.c_ulong

        query = wintypes.HANDLE()
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != _PDH_OK:
            return
        util = self._add(pdh, query, r"\GPU Engine(*)\Utilization Percentage")
        if util is None:
            pdh.PdhCloseQuery(query)
            return
        dedicated = self._add(pdh, query, r"\GPU Adapter Memory(*)\Dedicated Usage")
        shared = self._add(pdh, query, r"\GPU Adapter Memory(*)\Shared Usage")
        self._pdh, self._query, self._util = pdh, query, util
        self._dedicated, self._shared = dedicated, shared
        # 百分比计数器需要相邻两次采集才有效；先采一次作基准
        pdh.PdhCollectQueryData(query)

    @staticmethod
    def _add(pdh, query, path):
        from ctypes import wintypes
        handle = wintypes.HANDLE()
        if pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(handle)) != _PDH_OK:
            return None
        return handle

    def _items(self, counter) -> list[tuple[str, float]]:
        """读取通配实例计数器；实例在两次调用间会增删，按最新尺寸重试一次。"""
        if counter is None:
            return []
        from ctypes import wintypes
        size = wintypes.DWORD(0)
        count = wintypes.DWORD(0)
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            counter, _PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
        if rc != _PDH_MORE_DATA:
            return []
        for _ in range(3):
            buf = ctypes.create_string_buffer(size.value + 4096)
            size = wintypes.DWORD(len(buf))
            count = wintypes.DWORD(0)
            rc = self._pdh.PdhGetFormattedCounterArrayW(
                counter, _PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf)
            if rc == _PDH_MORE_DATA:
                continue
            if rc != _PDH_OK:
                return []
            items = ctypes.cast(buf, ctypes.POINTER(_FmtItem))
            result = []
            for i in range(count.value):
                item = items[i]
                if item.FmtValue.CStatus in (0, 1):
                    result.append((item.szName or "", float(item.FmtValue.u.doubleValue)))
            return result
        return []

    def read(self) -> tuple[float | None, float | None]:
        """(利用率百分比, 显存占用字节)；无计数器时返回 (None, None)。"""
        if self._pdh is None:
            return None, None
        if self._pdh.PdhCollectQueryData(self._query) != _PDH_OK:
            return None, None
        util = self._items(self._util)
        if not util:
            return None, None
        # 按引擎类型分组求和，再取最忙的引擎，避免多引擎叠加超过 100%
        groups: dict[str, float] = {}
        for name, value in util:
            kind = name.rsplit("_engtype_", 1)[-1] if "_engtype_" in name else name
            groups[kind] = groups.get(kind, 0.0) + value
        gpu = max((min(100.0, v) for v in groups.values()), default=0.0)
        dedicated = max((v for _, v in self._items(self._dedicated)), default=0.0)
        shared = max((v for _, v in self._items(self._shared)), default=0.0)
        vram = dedicated if dedicated > 0 else shared
        return gpu, float(vram)

    def close(self):
        if self._pdh is not None and self._query is not None:
            try:
                self._pdh.PdhCloseQuery(self._query)
            except OSError:
                pass
        self._pdh = None


class Sampler:
    """串行采样：CPU/内存取瞬时值，磁盘/网络用相邻计数差换算速率。"""

    def __init__(self, gpu: GpuReader | None = None):
        self._gpu = gpu if gpu is not None else GpuReader()
        self._prev = None
        self._prev_t = None
        psutil.cpu_percent(None)            # 预热，避免首次返回 0

    def prime(self):
        """建立计数基准：首帧不带零速率，也让 GPU 百分比有前一采样点。"""
        self.sample()

    def sample(self) -> Sample:
        now = time.monotonic()
        cpu = psutil.cpu_percent(None)
        vm = psutil.virtual_memory()
        mem = vm.percent
        mem_used = float(getattr(vm, "used", 0.0) or 0.0)
        mem_total = float(getattr(vm, "total", 0.0) or 0.0)
        try:
            dio = psutil.disk_io_counters()
            nio = psutil.net_io_counters()
        except (RuntimeError, OSError):
            dio = nio = None
        read = write = up = down = 0.0
        if dio is not None and nio is not None and self._prev and now > self._prev_t:
            dt = now - self._prev_t
            read = (dio.read_bytes - self._prev[0]) / dt / _MB
            write = (dio.write_bytes - self._prev[1]) / dt / _MB
            down = (nio.bytes_recv - self._prev[2]) / dt / _MB
            up = (nio.bytes_sent - self._prev[3]) / dt / _MB
        if dio is not None and nio is not None:
            self._prev = (dio.read_bytes, dio.write_bytes,
                          nio.bytes_recv, nio.bytes_sent)
            self._prev_t = now
        gpu, vram = self._gpu.read()
        return Sample(max(0.0, cpu), max(0.0, mem), gpu, vram,
                      max(0.0, read), max(0.0, write),
                      max(0.0, up), max(0.0, down),
                      mem_used, mem_total)

    def close(self):
        self._gpu.close()


class MonitorWorker(QThread):
    """后台采样线程：首次启动后常驻，供工作台与状态页共用。"""

    sampled = Signal(object)                # Sample

    def run(self):
        sampler = Sampler()
        try:
            sampler.prime()
            self.msleep(300)                # 让 GPU/IO 差值窗口有意义
            while not self.isInterruptionRequested():
                try:
                    self.sampled.emit(sampler.sample())
                except Exception:
                    pass
                for _ in range(_IDLE_MS // 100):
                    if self.isInterruptionRequested():
                        return
                    self.msleep(100)
        finally:
            sampler.close()

    def stop(self):
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)


class MonitorService(QObject):
    """全局资源采样：只起一个线程，两个页面订阅同一份数据与历史。

    历史窗口放在服务里，页面切换不会清空或重画，折线始终连续。
    """

    sampled = Signal(object)                # Sample

    def __init__(self, parent=None):
        super().__init__(parent)
        self._monitor: MonitorWorker | None = None
        self.last: Sample | None = None
        self.hist = {k: deque(maxlen=HIST_LEN) for k in HIST_KEYS}

    def running(self) -> bool:
        return self._monitor is not None

    def ensure_started(self):
        """首次调用时启动线程，之后复用；页面反复切换不会重启采样。"""
        if self._monitor is not None:
            return
        self._monitor = MonitorWorker(self)
        self._monitor.sampled.connect(self._on_sample)
        self._monitor.start()

    def _on_sample(self, sample: Sample):
        self.last = sample
        h = self.hist
        h["cpu"].append(sample.cpu)
        h["mem"].append(sample.mem)
        if sample.gpu is not None:
            h["gpu"].append(sample.gpu)
        if sample.vram is not None:
            h["vram"].append(sample.vram / (1024.0 ** 3))
        h["disk_r"].append(sample.disk_read)
        h["disk_w"].append(sample.disk_write)
        h["net_d"].append(sample.net_down)
        h["net_u"].append(sample.net_up)
        self.sampled.emit(sample)

    def shutdown(self):
        """退出程序时停止线程并清空历史，避免 QThread 运行中被销毁。"""
        worker, self._monitor = self._monitor, None
        if worker is not None:
            worker.sampled.disconnect(self._on_sample)
            worker.stop()
            worker.deleteLater()
        self.last = None
        for series in self.hist.values():
            series.clear()


_service: MonitorService | None = None


def monitor_service() -> MonitorService:
    global _service
    if _service is None:
        _service = MonitorService()
    return _service
