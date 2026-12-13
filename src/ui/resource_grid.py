"""
资源指标网格
三列指标卡、悬浮读数与大头针固定，工作台与状态页共用。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPalette, QPen,
)
from PySide6.QtWidgets import QWidget

from ..core import store, theme
from ..core.hwinfo import hardware_info, on_ready
from ..core.i18n import tr
from ..core.sysmon import HIST_LEN, MonitorService, monitor_service

COLS = 3


def _gb_text(value: float) -> str:
    """容量文案：贴近整数就不带小数（11.83 → 12 GB，8.0 → 8 GB）。

    显卡/内存的实际可用容量总比标称少一点，写成 11.8 GB 反而让人以为
    买错了；差在 4% 以内就按标称显示。
    """
    if value <= 0:
        return ""
    nearest = round(value)
    if abs(value - nearest) <= max(0.15, value * 0.04):
        return f"{int(nearest)} GB"
    return f"{value:.1f} GB"


def _size_speed(size: float, speed: int) -> str:
    """「容量 · 频率」；缺哪项就少哪段，都缺返回空串。"""
    parts = [p for p in (_gb_text(size), f"{speed} MHz" if speed else "") if p]
    return " · ".join(parts)


def _gb_pair(used: float, total: float) -> str:
    """读数旁的小字「已用/总量」：7.8/16 GB。

    单位只写一次，分母跟 _gb_text 同一条规则——16 GB 装机不算成 15.9。
    任一侧取不到就返回空串，界面上少一段小字，不留占位符。
    """
    if used <= 0 or total <= 0:
        return ""
    whole = round(total)
    if abs(total - whole) <= max(0.15, total * 0.04):
        cap = f"{int(whole)}"
    else:
        cap = f"{total:.1f}"
    return f"{used:.1f}/{cap} GB"
PIN_KEY = "pinned_metrics"
METRIC_KEYS = ("cpu", "mem", "disk", "gpu", "vram", "net")
_ORANGE = QColor("#d99036")


def system_info(compact: bool = False) -> str:
    """实时系统信息：名称、版本与架构。

    例：「Windows 11 24H2 · 26100.8039 · x64」；compact 省略 build 号，
    供关于页的窄列使用。
    """
    import platform

    machine = (platform.machine() or "").lower()
    arch = {"amd64": "x64", "x86_64": "x64",
            "arm64": "ARM64", "aarch64": "ARM64"}.get(machine, machine or "—")

    build, ubr, display = 0, None, ""
    try:
        import winreg
        with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            build = int(winreg.QueryValueEx(key, "CurrentBuildNumber")[0])
            try:
                ubr = int(winreg.QueryValueEx(key, "UBR")[0])
            except OSError:
                pass
            for field in ("DisplayVersion", "ReleaseId"):
                try:
                    display = str(winreg.QueryValueEx(key, field)[0])
                    break
                except OSError:
                    continue
    except Exception:
        pass
    if not build and sys.platform == "win32":
        build = getattr(sys.getwindowsversion(), "build", 0)

    if sys.platform != "win32":
        head = f"{platform.system()} {platform.release()}".strip()
    else:
        # Win10/11 的主版本都是 10.0，只能靠 build 号区分
        head = "Windows 11" if build >= 22000 else "Windows 10"
    if display:
        head += f" {display}"
    ver = "" if compact else (f"{build}.{ubr}" if ubr else (str(build) if build else ""))
    return " · ".join(x for x in (head, ver, arch) if x)


def _is_dark(widget: QWidget) -> bool:
    """优先使用设置里的深浅色，跟随系统时看顶层窗口调色板。"""
    ov = theme.dark_override()
    if ov is not None:
        return ov
    top = widget.window() or widget
    return top.palette().color(QPalette.ColorRole.Window).lightness() < 128


def _nice_max(value: float) -> float:
    """把折线纵轴上限抬到 1/2/5×10^n，避免刻度出现 0.37 这类零碎值。"""
    if value <= 0:
        return 1.0
    base = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 5, 10):
        if value <= step * base:
            return step * base
    return value


def pinned_metrics() -> list[str]:
    """已固定到工作台的指标 id（有序）；丢弃非法或重复的旧值。"""
    raw = store.get(PIN_KEY, [])
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for key in raw:
        if isinstance(key, str) and key in METRIC_KEYS and key not in out:
            out.append(key)
    return out


def toggle_pinned(key: str) -> list[str]:
    """切换某个指标的固定状态并写回配置，返回新的有序列表。"""
    pins = pinned_metrics()
    if key in pins:
        pins.remove(key)
    elif key in METRIC_KEYS:
        pins.append(key)
    store.set_value(PIN_KEY, pins)
    return pins


# 格内竖向分区：名称 → 读数 → 趋势。顶部只留够读数的高度，
# 底部只留 22px 呼吸，剩下的全部给折线（原来底部空 60~64px，格子下半截是死的）
_PLOT_PAD = 22
_HEAD_SINGLE = 70     # 名称 9pt + 规格 8pt + 读数 14pt
_HEAD_DUAL = 70       # 名称 9pt + 两行读数（与单值格取齐，折线顶边在同一条线上）


def _readout_rect(r: QRectF) -> QRectF:
    """单值格的读数区：紧贴名称下方、靠左起排。

    不右对齐到格子右缘——那样读数右缘距隔壁格的名称只有 32px，
    扫描时会被读成隔壁格的数值。
    """
    return QRectF(r.left() + 16, r.top() + 40, r.width() - 32, 26)


def _spec_rect(r: QRectF) -> QRectF:
    """规格行：名称与读数之间，一行小字（型号、容量 + 频率）。"""
    return QRectF(r.left() + 16, r.top() + 25, r.width() - 32, 14)


def _legend_row_y(r: QRectF, i: int) -> float:
    """双值格第 i 行读数的顶边：两行共用固定行距，数值才会竖着对齐。"""
    return r.top() + 25 + i * 17


def _plot_rect(r: QRectF, dual: bool) -> QRectF:
    """折线区域：顶部给「名称 + 读数」留位，双值格要多一行。"""
    head = _HEAD_DUAL if dual else _HEAD_SINGLE
    return QRectF(r.left() + 16, r.top() + head,
                  r.width() - 32, max(0.0, r.height() - head - _PLOT_PAD))


def _cards(keys: list[str], dark: bool, rects: dict[str, QRectF],
           service: MonitorService) -> list[dict]:
    """按指标 id 生成卡片数据；绘制与悬浮读数共用，避免两处几何不一致。"""
    s = service.last
    h = service.hist
    accent = theme.st("accent", dark)
    gpu_ok = s is not None and s.gpu is not None
    vram_ok = s is not None and s.vram is not None
    hw = hardware_info()               # 后台读一次；还没好就这轮先不显示规格
    cpu_spec = hw.cpu_model if hw else ""
    gpu_spec = hw.gpu_model if hw else ""

    # 内存/显存读数统一成「百分比 + 已用/总量小字」
    mem_used = (s.mem_used if s else 0.0) / 1024 ** 3
    mem_total = (s.mem_total if s else 0.0) / 1024 ** 3
    mem_pair = _gb_pair(mem_used, mem_total)
    vram_total = hw.vram_total if hw else 0.0
    vram_used = (s.vram / 1024 ** 3) if vram_ok else 0.0
    vram_pair = _gb_pair(vram_used, vram_total) if vram_ok else ""
    vram_pct = None
    if vram_ok and vram_total > 0:
        # 分母可能是标称容量，占用偶尔略微超一点，钳在 100 内
        vram_pct = min(100.0, vram_used / vram_total * 100.0)
    if vram_pct is not None:
        # 有总量就按 0–100 画，和 CPU/显卡的纵轴同一套刻度
        vram_series = [(accent, [v / vram_total * 100.0 for v in h["vram"]])]
        vram_value = f"{vram_pct:.0f}%"
        vram_fmt = lambda v: f"{v:.0f}%"                       # noqa: E731
    else:
        vram_series = [(accent, h["vram"])]
        vram_value = f"{vram_used:.1f} GB" if vram_ok else ("—" if s is None else tr("不可用"))
        vram_fmt = lambda v: f"{v:.1f} GB"                     # noqa: E731

    # 容量已经写在读数旁的小字里了，规格行只留频率，别把 16 GB 说两遍
    mem_spec = (f"{hw.ram_speed} MHz" if hw else "") if mem_pair else (
        _size_speed(hw.ram_total, hw.ram_speed) if hw else "")
    vram_spec = (f"{hw.vram_speed} MHz" if hw else "") if vram_pair else (
        _size_speed(hw.vram_total, hw.vram_speed) if hw else "")

    defs = {
        "cpu": {"title": tr("CPU"), "dual": False, "spec": cpu_spec,
                "rows": [(accent, "", "—" if s is None else f"{s.cpu:.0f}%")],
                "series": [(accent, h["cpu"])], "vmax": 100.0,
                "fmt": lambda v: f"{v:.0f}%", "placeholder": False},
        "mem": {"title": tr("内存"), "dual": False, "spec": mem_spec,
                "rows": [(accent, "", "—" if s is None else f"{s.mem:.0f}%")],
                "sub": mem_pair,
                "series": [(accent, h["mem"])], "vmax": 100.0,
                "fmt": lambda v: f"{v:.0f}%", "placeholder": False},
        "disk": {"title": tr("磁盘"), "dual": True,
                 "rows": [(accent, tr("读"), "—" if s is None else f"{s.disk_read:.1f} MB/s"),
                          (_ORANGE, tr("写"),
                           "—" if s is None else f"{s.disk_write:.1f} MB/s")],
                 "series": [(accent, h["disk_r"]), (_ORANGE, h["disk_w"])], "vmax": None,
                 "fmt": lambda v: f"{v:.1f} MB/s", "placeholder": False},
        "gpu": {"title": tr("显卡"), "dual": False, "spec": gpu_spec,
                "rows": [(accent, "", f"{s.gpu:.0f}%" if gpu_ok
                          else ("—" if s is None else tr("不可用")))],
                "series": [(accent, h["gpu"])], "vmax": 100.0,
                "fmt": lambda v: f"{v:.0f}%", "placeholder": not gpu_ok},
        "vram": {"title": tr("显存"), "dual": False, "spec": vram_spec,
                 "rows": [(accent, "", vram_value)],
                 "sub": vram_pair,
                 "series": vram_series, "vmax": 100.0 if vram_pct is not None else None,
                 "fmt": vram_fmt, "placeholder": not vram_ok},
        "net": {"title": tr("网络"), "dual": True,
                "rows": [(accent, tr("下行"),
                          "—" if s is None else f"{s.net_down:.2f} MB/s"),
                         (_ORANGE, tr("上行"),
                          "—" if s is None else f"{s.net_up:.2f} MB/s")],
                "series": [(accent, h["net_d"]), (_ORANGE, h["net_u"])], "vmax": None,
                "fmt": lambda v: f"{v:.2f} MB/s", "placeholder": False},
    }
    return [{**defs[key], "key": key, "rect": rects[key]}
            for key in keys if key in defs]


class ResourceGrid(QWidget):
    """三列指标网格，行数随指标数量增长；每格右上角可固定/取消固定。"""

    pins_changed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._keys: list[str] = []
        self._row_h = 150.0
        self._hover = None            # (卡片键, 距最新点的索引)
        self._pin_hover: str | None = None
        self.setMouseTracking(True)
        self._service = monitor_service()
        self._service.sampled.connect(self._on_sample)
        on_ready(self._on_spec_ready)

    def _on_sample(self, _sample):
        self.update()

    def _on_spec_ready(self, _info):
        """硬件规格在后台读好了：重绘一次，规格行就出现了。"""
        self.update()

    def set_keys(self, keys):
        keys = list(keys)
        if keys != self._keys:
            self._keys = keys
            self._hover = None
            self.update()

    def set_row_height(self, h: float):
        if abs(h - self._row_h) > 0.5:
            self._row_h = float(h)
            self.update()

    def rows(self) -> int:
        return max(1, math.ceil(len(self._keys) / COLS))

    def _pin_rect(self, card: dict) -> QRectF:
        """大头针紧跟指标名称之后，点击区 16×16。"""
        r = card["rect"]
        tf = QFont(self.font())
        tf.setPointSize(9)
        tf.setBold(True)
        tw = QFontMetrics(tf).horizontalAdvance(card["title"])
        return QRectF(r.left() + 16 + tw + 6, r.top() + 8, 16, 16)

    def _cards(self) -> list[dict]:
        cw = self.width() / COLS
        ch = self._row_h
        rects = {key: QRectF((i % COLS) * cw, (i // COLS) * ch, cw, ch)
                 for i, key in enumerate(self._keys)}
        return _cards(self._keys, _is_dark(self), rects, self._service)

    # ---------------- 交互 ----------------

    def _hit_pin(self, pos) -> str | None:
        for card in self._cards():
            if self._pin_rect(card).adjusted(-2, -2, 2, 2).contains(pos):
                return card["key"]
        return None

    def _hit_card(self, pos):
        """定位折线区域内的最近采样点，供绘制竖线与读数使用。"""
        for card in self._cards():
            plot = _plot_rect(card["rect"], card["dual"])
            if not plot.adjusted(-4, -4, 4, 4).contains(pos):
                continue
            count = max((len(vals) for _, vals in card["series"]), default=0)
            if count >= 2:
                step = plot.width() / max(1, HIST_LEN - 1)
                idx = int(round((plot.right() - pos.x()) / step))
                return card["key"], max(0, min(count - 1, idx))
            return None
        return None

    def mouseMoveEvent(self, e):
        pos = e.position()
        pin = self._hit_pin(pos)
        hover = None if pin else self._hit_card(pos)
        if pin != self._pin_hover or hover != self._hover:
            self._pin_hover = pin
            self._hover = hover
            self.setCursor(Qt.PointingHandCursor if pin
                           else (Qt.CrossCursor if hover else Qt.ArrowCursor))
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover is not None or self._pin_hover is not None:
            self._hover = None
            self._pin_hover = None
            self.setCursor(Qt.ArrowCursor)
            self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            key = self._hit_pin(e.position())
            if key is not None:
                pins = toggle_pinned(key)
                self._pin_hover = None
                self.update()
                self.pins_changed.emit(pins)
                return
        super().mousePressEvent(e)

    # ---------------- 绘制 ----------------

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        cards = self._cards()
        if not cards:
            p.end()
            return
        rows = self.rows()
        ch = self._row_h
        w = self.width()

        # 无框网格：只保留横竖细线
        p.setPen(theme.st("panel_border", dark))
        for i in range(rows + 1):
            y = i * ch
            p.drawLine(QPointF(0, y), QPointF(w, y))
        for k in (1, 2):
            x = w * k / COLS
            p.drawLine(QPointF(x, 0), QPointF(x, rows * ch))

        for card in cards:
            r = card["rect"]
            if card["dual"]:
                self._paint_dual(p, dark, r, card["title"], card["rows"], card["series"])
            else:
                self._paint_stat(p, dark, r, card["title"], card["rows"][0][2],
                                 card["series"], card["vmax"], card["placeholder"],
                                 card.get("spec", ""), card.get("sub", ""))
            self._paint_pin(p, dark, card)
        if self._hover is not None:
            self._paint_hover(p, dark, cards)
        p.end()

    def _paint_pin(self, p: QPainter, dark: bool, card: dict):
        """指标名称后的小大头针：默认只描边，固定后填充强调色，悬停才淡底。"""
        box = self._pin_rect(card)
        key = card["key"]
        pinned = key in pinned_metrics()
        hot = self._pin_hover == key
        accent = theme.st("accent", dark)
        col = accent if (pinned or hot) else theme.st("placeholder", dark)
        if hot:
            bg = QColor(accent)
            bg.setAlpha(14)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(box, 5, 5)

        cx, cy = box.center().x(), box.center().y()
        p.setPen(QPen(col, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        # 圆头
        p.setBrush(col if pinned else Qt.NoBrush)
        p.drawEllipse(QRectF(cx - 2.4, cy - 4.8, 4.8, 4.8))
        # 收窄的身与针尖
        body = QPainterPath()
        body.moveTo(cx - 2.0, cy - 0.9)
        body.lineTo(cx + 2.0, cy - 0.9)
        body.lineTo(cx, cy + 1.6)
        body.closeSubpath()
        p.setBrush(col if pinned else Qt.NoBrush)
        p.drawPath(body)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(cx, cy + 1.6), QPointF(cx, cy + 4.4))

    def _paint_hover(self, p: QPainter, dark: bool, cards: list[dict]):
        """悬浮读数：竖线 + 各曲线圆点 + 数值气泡。"""
        key, idx = self._hover
        card = next((c for c in cards if c["key"] == key), None)
        if card is None:
            return
        plot = _plot_rect(card["rect"], card["dual"])
        vmax = self._resolve_vmax(card["series"], card["vmax"])
        step = plot.width() / max(1, HIST_LEN - 1)
        x = plot.right() - idx * step

        p.setPen(QPen(theme.st("sub_text", dark), 1, Qt.DashLine))
        p.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        entries = []
        for (color, label, _), (_color, vals) in zip(card["rows"], card["series"]):
            if idx >= len(vals):
                continue
            value = vals[-1 - idx]
            y = plot.bottom() - min(1.0, max(0.0, value / vmax)) * plot.height()
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(x, y), 2.6, 2.6)
            prefix = f"{label} " if label else ""
            entries.append((color, prefix + card["fmt"](value)))
        if not entries:
            return

        font = QFont(self.font())
        font.setPointSize(8)
        p.setFont(font)
        fm = QFontMetrics(font)
        tw = max(fm.horizontalAdvance(text) for _, text in entries) + 26
        th = 14 * len(entries) + 8
        tx = max(plot.left() + 2, min(x + 10, plot.right() - tw - 2))
        ty = plot.top() + 2
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(QRectF(tx, ty, tw, th), 6, 6)
        for i, (color, text) in enumerate(entries):
            cy = ty + 11 + i * 14
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(tx + 8, cy), 2.0, 2.0)
            p.setPen(theme.st("title_text", dark))
            p.drawText(QRectF(tx + 14, cy - 7, tw - 18, 14),
                       Qt.AlignLeft | Qt.AlignVCenter, text)

    def _paint_stat(self, p: QPainter, dark: bool, r: QRectF, title: str, value: str,
                    series, vmax: float | None, placeholder: bool = False,
                    spec: str = "", sub: str = ""):
        """单值格：名称（后跟大头针）→ 规格 → 读数 → 折线。

        读数靠左贴着自己的名称，而不是右对齐到格子右缘——右对齐时
        它会紧挨隔壁格的名称（只隔 32px），一眼看过去像是隔壁的读数。
        规格行是型号 / 容量 + 频率，取不到就不画，读数位置不动（各格对齐）。
        内存/显存在主值后跟一句小字「已用/总量」，共用同一条基线。
        """
        tf = QFont(self.font())
        tf.setPointSize(9)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("section_text", dark))
        p.drawText(QRectF(r.left() + 16, r.top() + 8, r.width() - 32, 16),
                   Qt.AlignLeft | Qt.AlignVCenter, title)
        if spec:
            sf = QFont(self.font())
            sf.setPointSize(8)
            p.setFont(sf)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(_spec_rect(r), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(sf).elidedText(spec, Qt.ElideRight,
                                                   int(r.width() - 32)))
        self._paint_readout(p, dark, r, value, sub, placeholder)
        self._paint_lines(p, _plot_rect(r, False), series, vmax, fill=True)

    def _paint_readout(self, p: QPainter, dark: bool, r: QRectF, value: str,
                       sub: str = "", placeholder: bool = False):
        """主读数 14pt；sub 是 8pt 的副文本，按基线对齐挂在主值后面。

        基线对齐而不是「底对齐」：8pt 的降部比 14pt 短，底对齐会浮高一两像素。
        """
        box = _readout_rect(r)
        vf = QFont(self.font())
        vf.setPointSize(14)
        vf.setBold(True)
        p.setFont(vf)
        p.setPen(theme.st("placeholder", dark) if placeholder
                 else theme.st("title_text", dark))
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, value)
        if not sub or placeholder:
            return

        sf = QFont(self.font())
        sf.setPointSize(8)
        fmv, fms = QFontMetrics(vf), QFontMetrics(sf)
        x = box.left() + fmv.horizontalAdvance(value) + 7
        room = box.right() - x
        if room < 26:                       # 副文本读不全就不画，别留半个数字
            return
        baseline = box.center().y() + (fmv.ascent() - fmv.descent()) / 2.0
        p.setFont(sf)
        # 用 sub_text 而不是 placeholder：这是真实读数，8pt 下的对比度得撑住
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(x, baseline - fms.ascent(), room, fms.height()),
                   Qt.AlignLeft | Qt.AlignTop,
                   fms.elidedText(sub, Qt.ElideRight, int(room)))

    def _paint_dual(self, p: QPainter, dark: bool, r: QRectF, title: str,
                    rows: list[tuple[QColor, str, str]], series):
        """双值格：名称在上，其下两行读数，色点／名称／数值三列左对齐。

        原来是右上角右对齐的两行，两组数值按各自宽度贴边，左缘参差；
        改成固定列宽左对齐后，两行数字竖向成列，和单值格的「名称→读数→趋势」
        是同一个竖读顺序。
        """
        tf = QFont(self.font())
        tf.setPointSize(9)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("section_text", dark))
        p.drawText(QRectF(r.left() + 16, r.top() + 8, r.width() - 32, 16),
                   Qt.AlignLeft | Qt.AlignVCenter, title)

        vf = QFont(self.font())
        vf.setPointSizeF(9.5)
        vf.setBold(True)
        lf = QFont(self.font())
        lf.setPointSize(8)
        fv, fl = QFontMetrics(vf), QFontMetrics(lf)
        # 名称列宽度按最宽的标签一次算好，两行共用，数值才会成一条竖线
        label_w = max((fl.horizontalAdvance(lbl) for _, lbl, _ in rows), default=0)
        dot_x = r.left() + 19
        label_x = r.left() + 26
        value_x = label_x + label_w + 10
        for i, (color, label, value) in enumerate(rows):
            ry = _legend_row_y(r, i)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(dot_x, ry + 8), 2.2, 2.2)
            p.setFont(lf)
            p.setPen(theme.st("sub_text", dark))
            p.drawText(QRectF(label_x, ry, label_w + 1, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, label)
            p.setFont(vf)
            p.setPen(theme.st("title_text", dark))
            p.drawText(QRectF(value_x, ry, r.right() - 16 - value_x, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, value)
        self._paint_lines(p, _plot_rect(r, True), series, None)

    @staticmethod
    def _resolve_vmax(series, vmax: float | None) -> float:
        """百分比卡固定 0–100；速率/显存按窗口峰值取整到 1/2/5×10^n。"""
        if vmax is None:
            peak = max((max(vals) for _, vals in series if vals), default=0.0)
            vmax = _nice_max(peak)
        return max(vmax, 1e-6)

    def _paint_lines(self, p: QPainter, plot: QRectF, series, vmax: float | None,
                     fill: bool = False):
        """把采样点画成折线；新点贴右，不足 60 点时从右侧向左生长。"""
        if plot.width() <= 2 or plot.height() <= 2:
            return
        vmax = self._resolve_vmax(series, vmax)
        step = plot.width() / max(1, HIST_LEN - 1)
        for color, vals in series:
            if len(vals) < 2:
                continue
            pts = []
            for i, v in enumerate(vals):
                x = plot.right() - (len(vals) - 1 - i) * step
                y = plot.bottom() - min(1.0, max(0.0, v / vmax)) * plot.height()
                pts.append((x, y))
            path = QPainterPath()
            path.moveTo(*pts[0])
            for x, y in pts[1:]:
                path.lineTo(x, y)
            if fill:
                area = QPainterPath()
                area.moveTo(pts[0][0], plot.bottom())
                for x, y in pts:
                    area.lineTo(x, y)
                area.lineTo(pts[-1][0], plot.bottom())
                area.closeSubpath()
                tint = QColor(color)
                tint.setAlpha(26)
                p.fillPath(area, tint)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)


class StatusPage(QWidget):
    """「系统 → 状态」：六项资源全量展示，右上角大头针固定到工作台。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = tr("状态")
        self.subtitle = tr("系统资源实时占用，点右上角大头针固定到工作台")
        self._sysinfo = system_info()
        self._grid = ResourceGrid(self)
        self._grid.set_keys(METRIC_KEYS)
        self._grid.pins_changed.connect(lambda _pins: self._grid.update())

    def showEvent(self, e):
        super().showEvent(e)
        monitor_service().ensure_started()
        self._relayout()

    def resizeEvent(self, e):
        self._relayout()
        super().resizeEvent(e)

    def _relayout(self):
        left, top, w = 30, 28, self.width() - 60
        grid_top = top + 114
        avail = max(120, self.height() - grid_top - 34)
        # 高度都给折线用，所以上限比之前放宽：200 时高窗口底部会空出一截
        ch = max(96.0, min(260.0, avail / 2))
        self._grid.set_row_height(ch)
        self._grid.setGeometry(left, grid_top, int(w), int(2 * ch))

    def retranslate(self):
        self.title = tr("状态")
        self.subtitle = tr("系统资源实时占用，点右上角大头针固定到工作台")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        left, top, w = 30, 28, self.width() - 60
        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(left, top, w, 30), Qt.AlignVCenter | Qt.AlignLeft, self.title)
        # 标题右侧：系统名称、版本与架构
        inf = QFont(self.font())
        inf.setPointSize(9)
        p.setFont(inf)
        p.setPen(theme.st("placeholder", dark))
        info_w = w - 72
        p.drawText(QRectF(left + 72, top, info_w, 30), Qt.AlignVCenter | Qt.AlignRight,
                   QFontMetrics(inf).elidedText(self._sysinfo, Qt.ElideRight,
                                                int(info_w)))
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(left, top + 34, w, 22),
                   Qt.AlignVCenter | Qt.AlignLeft, self.subtitle)

        p.setPen(theme.st("panel_border", dark))
        p.drawLine(QPointF(left, top + 78), QPointF(left + w, top + 78))

        lf = QFont(self.font())
        lf.setPointSize(9)
        lf.setBold(True)
        p.setFont(lf)
        p.setPen(theme.st("section_text", dark))
        p.drawText(QRectF(left, top + 86, 120, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, tr("系统资源"))
        pf = QFont(self.font())
        pf.setPointSize(8)
        p.setFont(pf)
        p.setPen(theme.st("placeholder", dark))
        p.drawText(QRectF(left, top + 86, w, 18),
                   Qt.AlignRight | Qt.AlignVCenter, tr("过去 60 秒"))
        p.end()
