"""
TCP 压制页
实时列出热点下挂设备，勾选或手动填 MAC 后开始压制；压制线程常驻，切页只影响显示。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import datetime
import html

from PySide6.QtCore import (
    QByteArray, QEasingCurve, QPointF, QPropertyAnimation, Property, QRectF, Qt,
    QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPalette, QPen, QShortcut,
)
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from ..core import oui, store, tcp_block, theme
from ..core.i18n import tr
from .repo_detail import MiniButton

NOTIFY_ON, NOTIFY_OFF = "on", "off"
MANUAL_KEY = "tcp_manual_macs"
NOTIFY_KEY = "tcp_device_notify"

_PANEL_GAP = 20      # 左右两栏间距
_LIST_MIN_H = 106    # 设备清单最小高度
_LEFT_RATIO = 0.62   # 左栏（设备与控制）占面板内宽的比例
_LOG_CAP = 2000      # 日志保留条数，与日志控件的 maximumBlockCount 一致


def _is_dark(widget) -> bool:
    """与其它页面一致：优先设置中的深浅色，跟随系统时看窗口调色板。"""
    ov = theme.dark_override()
    if ov is not None:
        return ov
    return widget.palette().color(QPalette.ColorRole.Window).lightness() < 128


def _mono_font(size: int = 9) -> QFont:
    """等宽字体（IP / MAC / 日志），直接构造避免被全局 QSS 覆盖。"""
    f = QFont("Consolas")
    f.setStyleHint(QFont.Monospace)
    f.setPointSize(size)
    return f


class _PillButton(QWidget):
    """自绘按钮：主按钮填强调色，次按钮描边，禁用态整体减淡。"""

    clicked = Signal()

    def __init__(self, text: str, primary: bool = False, small: bool = False, parent=None):
        super().__init__(parent)
        self.text = text
        self.primary = primary
        self._small = small
        self.enabled = True
        self._hover = False
        f = QFont(self.font())
        f.setPointSize(9 if small else 10)
        self.setFont(f)
        self.setFixedSize(QFontMetrics(f).horizontalAdvance(text) + (22 if small else 34),
                          26 if small else 32)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.ClickFocus)

    def set_text(self, text: str):
        """换文案并按新文案重算宽度（按钮是定宽自绘）。"""
        if text == self.text:
            return
        self.text = text
        self.setFixedSize(QFontMetrics(self.font()).horizontalAdvance(text)
                          + (22 if self._small else 34),
                          26 if self._small else 32)
        self.update()

    def set_enabled(self, on: bool):
        on = bool(on)
        if on != self.enabled:
            self.enabled = on
            self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
            self.update()

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.enabled and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        r = 7.0
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        accent = theme.st("accent", dark)

        if self.primary:
            bg = QColor(accent)
            if not self.enabled:
                bg.setAlpha(64)
            elif self._hover:
                bg = bg.lighter(112)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(box, r, r)
            col = QColor(255, 255, 255)
            if not self.enabled:
                col.setAlpha(140)
        else:
            if self.enabled and self._hover:
                p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 130), 1.1))
            else:
                p.setPen(QPen(theme.st("panel_border", dark), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, r, r)
            col = theme.st("title_text", dark) if self.enabled else theme.st("placeholder", dark)

        p.setFont(self.font())
        p.setPen(col)
        p.drawText(box, Qt.AlignCenter, self.text)
        p.end()


class _SegToggle(QWidget):
    """两档分段胶囊：选中块滑动到目标档位并回调；选中值由外部回写。"""

    picked = Signal(str)
    H = 26
    ANIM_MS = 220                     # 与设置页分段胶囊保持一致

    def __init__(self, options, width: int = 84, parent=None):
        super().__init__(parent)
        self._options = list(options)
        self._value = self._options[0][0] if self._options else None
        self._pos = float(self._index(self._value) or 0)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self.ANIM_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._set_pos)
        self.setFixedSize(width, self.H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.ClickFocus)

    def value(self) -> str:
        return self._value

    def _index(self, key):
        for i, (k, _label) in enumerate(self._options):
            if k == key:
                return i
        return None

    def _set_pos(self, v):
        self._pos = float(v)
        self.update()

    def set_value(self, key: str):
        """外部回写选中档位；与当前不同则把滑块动画滑过去。"""
        if key == self._value:
            return
        new = self._index(key)
        old = self._index(self._value)
        self._value = key
        if new is None:
            return
        if old is None:
            self._pos = float(new)
        else:
            self._anim.stop()
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(float(new))
            self._anim.start()
        self.update()

    def set_options(self, options):
        self._options = list(options)
        self._pos = float(self._index(self._value) or 0)
        self.update()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()) and self._options:
            idx = min(len(self._options) - 1, int(e.position().x() * len(self._options)
                                                   / max(1, self.width())))
            key = self._options[idx][0]
            self.picked.emit(key)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = box.height() / 2
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("nav_hover", dark))
        p.drawRoundedRect(box, rad, rad)

        if not self._options:
            p.end()
            return
        seg = box.width() / len(self._options)
        # 选中块按动画位置绘制，切换时从左/右滑向目标档位
        fill = QRectF(box.left() + 2 + self._pos * seg, box.top() + 2,
                      max(0.0, seg - 4), box.height() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("accent", dark))
        p.drawRoundedRect(fill, fill.height() / 2, fill.height() / 2)

        for i, (key, label) in enumerate(self._options):
            cell = QRectF(box.left() + i * seg, box.top(), seg, box.height())
            p.setFont(self.font())
            p.setPen(QColor(255, 255, 255) if key == self._value
                     else theme.st("sub_text", dark))
            p.drawText(cell, Qt.AlignCenter, label)
        p.end()


class _UnderlineInput(QLineEdit):
    """下划线输入框：透明底，聚焦时强调色底线由中间向两侧展开。"""

    ANIM_MS = 240

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrame(False)
        self._progress = 0.0
        self._anim = QPropertyAnimation(self, QByteArray(b"underlineProgress"), self)
        self._anim.setDuration(self.ANIM_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setTextMargins(2, 6, 2, 10)
        self.setMinimumHeight(34)
        self.setFont(_mono_font(10))

    def get_underline_progress(self) -> float:
        return self._progress

    def set_underline_progress(self, v: float):
        self._progress = v
        self.update()

    underlineProgress = Property(float, get_underline_progress, set_underline_progress)

    def focusInEvent(self, e):
        self._anim.stop()
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self._anim.stop()
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().focusOutEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        y = self.height() - 2
        p.setPen(QPen(theme.st("panel_border", dark), 1.0))
        p.drawLine(0, y, self.width(), y)
        if self._progress > 0:
            half = int(self.width() / 2.0 * self._progress)
            p.setPen(QPen(theme.st("accent", dark), 2.0))
            p.drawLine(self.width() // 2 - half, y, self.width() // 2 + half + 1, y)
        p.end()


class _MacTags(QWidget):
    """手动指定的目标 MAC：可逐个移除的标签，超宽自动换行。"""

    removed = Signal(str)
    ROW_H, GAP = 22, 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self._rects = []
        self._hover = -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)

    def set_items(self, macs):
        self.items = list(macs)
        self.update()

    def _tag_width(self, mac: str) -> int:
        return QFontMetrics(_mono_font(9)).horizontalAdvance(mac) + 34

    def _wrap(self, width: int):
        rows, cur, used = [], [], 0
        for mac in self.items:
            tw = self._tag_width(mac)
            if cur and used + self.GAP + tw > width:
                rows.append(cur)
                cur, used = [], 0
            used += (self.GAP if cur else 0) + tw
            cur.append(mac)
        if cur:
            rows.append(cur)
        return rows

    def preferred_height(self, width: int) -> int:
        rows = len(self._wrap(width)) if self.items else 1
        return rows * (self.ROW_H + 4)

    def _hit(self, pos) -> int:
        for i, (r, _mac) in enumerate(self._rects):
            if QRectF(r.right() - 20, r.top(), 20, r.height()).contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._hit(e.position())
        if i != self._hover:
            self._hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        if i >= 0:
            self.removed.emit(self._rects[i][1])
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        self._rects = []
        if not self.items:
            p.setPen(theme.st("placeholder", dark))
            p.drawText(QRectF(0, 0, self.width(), self.ROW_H),
                       Qt.AlignVCenter | Qt.AlignLeft, tr("手动指定目标（可选，可添加多个 MAC）"))
            p.end()
            return

        p.setFont(_mono_font(9))
        y, idx = 0, 0
        for row in self._wrap(self.width()):
            x = 0
            for mac in row:
                tw = self._tag_width(mac)
                r = QRectF(x, y, tw, self.ROW_H)
                self._rects.append((r, mac))
                p.setPen(QPen(theme.st("accent", dark) if idx == self._hover
                              else theme.st("panel_border", dark), 1))
                p.setBrush(theme.st("nav_hover", dark))
                p.drawRoundedRect(r, 4, 4)
                p.setPen(theme.st("title_text", dark))
                p.drawText(QRectF(x + 8, y, tw - 24, self.ROW_H),
                           Qt.AlignVCenter | Qt.AlignLeft, mac)
                cx, cy = x + tw - 12, y + self.ROW_H / 2
                p.setPen(QPen(theme.st("sub_text", dark), 1.2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(cx - 3, cy - 3), QPointF(cx + 3, cy + 3))
                p.drawLine(QPointF(cx - 3, cy + 3), QPointF(cx + 3, cy - 3))
                x += tw + self.GAP
                idx += 1
            y += self.ROW_H + 4
        p.end()


class _DeviceList(QWidget):
    """下挂设备清单：自绘表头 + 行，行首复选框，点击整行切换勾选。"""

    changed = Signal()
    ROW_H, HEAD_H = 40, 26
    TOP_H = 21
    NO_W, STATUS_W, PAD_X = 26, 46, 10
    BOX_GAP = 20

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.checked = set()      # 勾选设备的真实 MAC（跨刷新保留）
        self._scroll = 0
        self._hover = -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)

    def _columns(self):
        x_no = self.PAD_X + self.BOX_GAP
        x_dev = x_no + self.NO_W
        return x_no, x_dev, max(60, self.width() - x_dev - self.STATUS_W - self.PAD_X)

    @staticmethod
    def _device_label(row) -> str:
        name, vendor = row.get("name", ""), row.get("vendor", "")
        if name and vendor:
            return "%s · %s" % (name, vendor)
        if name:
            return name
        if vendor:
            return vendor
        return tr("随机 MAC" if oui.is_random(row.get("mac", "")) else "未知设备")

    def set_rows(self, rows):
        self.rows = list(rows)
        self._clamp()
        self.update()

    def _content_h(self) -> int:
        return len(self.rows) * self.ROW_H

    def _view_h(self) -> int:
        return max(0, self.height() - self.HEAD_H)

    def _clamp(self):
        self._scroll = max(0, min(self._scroll, self._content_h() - self._view_h()))

    def _row_at(self, y) -> int:
        if y < self.HEAD_H:
            return -1
        i = int((y - self.HEAD_H + self._scroll) // self.ROW_H)
        return i if 0 <= i < len(self.rows) else -1

    def wheelEvent(self, e):
        if self._content_h() > self._view_h():
            self._scroll = max(0, min(self._scroll - e.angleDelta().y() // 6,
                                      self._content_h() - self._view_h()))
            self.update()
            e.accept()
        else:
            super().wheelEvent(e)

    def mouseMoveEvent(self, e):
        i = self._row_at(e.position().y())
        if i != self._hover:
            self._hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        i = self._row_at(e.position().y())
        if i >= 0:
            mac = self.rows[i]["mac"]
            self.checked.discard(mac) if mac in self.checked else self.checked.add(mac)
            self.changed.emit()
            self.update()
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        w, h = self.width(), self.height()
        hy = self.HEAD_H
        x_no, x_dev, dev_w = self._columns()

        hf = QFont(self.font())
        hf.setPointSize(9)
        p.setFont(hf)
        p.setPen(theme.st("section_text", dark))
        p.drawText(QRectF(x_no, 0, self.NO_W, hy), Qt.AlignVCenter | Qt.AlignLeft,
                   tr("序号"))
        p.drawText(QRectF(x_dev, 0, dev_w, hy), Qt.AlignVCenter | Qt.AlignLeft,
                   tr("设备"))
        p.drawText(QRectF(0, 0, w - self.PAD_X, hy), Qt.AlignVCenter | Qt.AlignRight,
                   tr("状态"))
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(0, hy, w, hy)

        p.save()
        p.setClipRect(QRectF(0, hy, w, h - hy))
        nf = QFont(self.font())
        nf.setPointSize(9)
        nfm = QFontMetrics(nf)
        af = _mono_font(8)
        for i, row in enumerate(self.rows):
            y = hy + i * self.ROW_H - self._scroll
            if y + self.ROW_H < hy or y > h:
                continue
            if i == self._hover:
                p.setPen(Qt.NoPen)
                p.setBrush(theme.st("nav_hover", dark))
                p.drawRoundedRect(QRectF(4, y + 1, w - 8, self.ROW_H - 2), 5, 5)
            cy = y + self.ROW_H / 2
            box = QRectF(self.PAD_X, cy - 7, 14, 14)
            if row["mac"] in self.checked:
                p.setPen(Qt.NoPen)
                p.setBrush(theme.st("accent", dark))
                p.drawRoundedRect(box, 3, 3)
                p.setPen(QPen(QColor(255, 255, 255), 1.5, Qt.SolidLine, Qt.RoundCap,
                              Qt.RoundJoin))
                p.drawPolyline([QPointF(box.left() + 3.4, cy - 0.2),
                                QPointF(box.left() + 6.0, cy + 2.6),
                                QPointF(box.left() + 10.6, cy - 3.2)])
            else:
                p.setPen(QPen(theme.st("panel_border", dark), 1.3))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, 3, 3)

            p.setFont(nf)
            p.setPen(theme.st("title_text", dark))
            p.drawText(QRectF(x_no, y, self.NO_W, self.ROW_H),
                       Qt.AlignVCenter | Qt.AlignLeft, str(i + 1))
            p.drawText(QRectF(x_dev, y, dev_w, self.TOP_H), Qt.AlignVCenter | Qt.AlignLeft,
                       nfm.elidedText(self._device_label(row), Qt.ElideRight, int(dev_w)))
            if row["blocked"]:
                p.setPen(theme.st("accent", dark))
                label = tr("压制中")
            else:
                p.setPen(theme.st("placeholder", dark))
                label = tr("正常")
            p.drawText(QRectF(0, y, w - self.PAD_X, self.TOP_H),
                       Qt.AlignVCenter | Qt.AlignRight, label)
            p.setFont(af)
            p.setPen(theme.st("section_text", dark))
            p.drawText(QRectF(x_dev, y + self.TOP_H, dev_w, self.ROW_H - self.TOP_H),
                       Qt.AlignVCenter | Qt.AlignLeft, "%s · %s" % (row["ip"], row["mac"]))
        p.restore()

        if not self.rows:
            p.setFont(self.font())
            p.setPen(theme.st("placeholder", dark))
            p.drawText(QRectF(0, hy, w, h - hy), Qt.AlignCenter, tr("未发现在线设备"))

        if self._content_h() > self._view_h():
            track = h - hy
            th = max(24, int(track * self._view_h() / self._content_h()))
            ty = hy + int((track - th) * self._scroll
                          / max(1, self._content_h() - self._view_h()))
            p.setPen(Qt.NoPen)
            p.setBrush(theme.st("nav_hover", dark))
            p.drawRoundedRect(QRectF(w - 5, ty, 3, th), 1.5, 1.5)
        p.end()


class TcpBlockPage(QWidget):
    """TCP 压制页：作为工具箱子页使用，返回时回到工具箱。"""

    back_requested = Signal()

    PAD = 20
    GAP = _PANEL_GAP
    LIST_MIN_H = _LIST_MIN_H
    LEFT_RATIO = _LEFT_RATIO
    LOG_CAP = _LOG_CAP

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = tr("TCP 压制")
        self.subtitle = tr("阻断指定设备经本机热点上网")
        self._manual = self._load_manual()
        self._running = False
        self._status = tr("已停止")
        self._log_entries = []   # [(时间, 级别, i18n 键, 参数)]，渲染时才取文案
        self._list_title_y = self._mac_label_y = 0
        self._ctrl_y = self._log_title_y = self._tags_y = 0
        self._vdiv_x = self._top = self._bottom = 0.0
        self._lx = self._left_w = self._rx = self._right_w = 0.0
        self._notify_label_r = QRectF()
        self.setFocusPolicy(Qt.ClickFocus)

        self._back = MiniButton(tr("返回"), parent=self)
        self._back.clicked.connect(self.back_requested)
        self._esc = QShortcut(QKeySequence("Escape"), self)
        self._esc.setContext(Qt.WindowShortcut)
        self._esc.activated.connect(self.back_requested)

        self._list = _DeviceList(self)
        self._list.changed.connect(self._sync_targets)
        self._refresh_btn = _PillButton(tr("刷新"), small=True, parent=self)
        self._refresh_btn.clicked.connect(self._refresh_now)
        self._input = _UnderlineInput(self)
        self._input.setPlaceholderText("a0-02-a5-50-d3-7c")
        self._input.returnPressed.connect(self._add_manual)
        self._add_btn = _PillButton(tr("添加"), parent=self)
        self._add_btn.clicked.connect(self._add_manual)
        self._tags = _MacTags(self)
        self._tags.removed.connect(self._remove_manual)
        self._tags.set_items(self._manual)
        self._start_btn = _PillButton(tr("开始压制"), primary=True, parent=self)
        self._start_btn.clicked.connect(self._start)
        self._stop_btn = _PillButton(tr("停止压制"), parent=self)
        self._stop_btn.clicked.connect(self._stop)
        self._stop_btn.set_enabled(False)

        self._notify_ctl = _SegToggle([(NOTIFY_ON, tr("开")), (NOTIFY_OFF, tr("关"))],
                                      width=84, parent=self)
        self._notify_ctl.set_value(store.get(NOTIFY_KEY, NOTIFY_ON))
        self._notify_ctl.picked.connect(self._on_notify_picked)

        self._log_view = QPlainTextEdit(self)
        self._log_view.setObjectName("TcpLog")
        self._log_view.setReadOnly(True)
        self._log_view.setMaximumBlockCount(self.LOG_CAP)
        self._log_view.setFont(_mono_font(9))

        self._worker = tcp_block.BlockWorker(parent=self)
        self._worker.devices_ready.connect(self._on_devices)
        self._worker.log.connect(self._on_worker_log)
        self._worker.released.connect(self._on_released)
        self._worker.suppression_failed.connect(self._on_suppression_failed)
        self._worker.start()

        self.apply_style()
        self._log("info", "就绪：勾选下方在线设备，或手动填写目标 MAC，然后开始压制。")

    @property
    def worker(self):
        """压制线程：首页概览复用它作为数据源，避免再起一套扫描。"""
        return self._worker

    # ---------------- 主题 / 布局 ----------------

    def apply_style(self):
        """把当前主题色写进 QSS 控件（日志区、MAC 输入框）；自绘部分随重绘自动适配。"""
        dark = _is_dark(self)
        txt = theme.st("title_text", dark).name()
        acc = theme.st("accent", dark)
        dim = theme.st("section_text", dark)
        handle = "rgba(%d,%d,%d,90)" % (dim.red(), dim.green(), dim.blue())

        self._log_view.setStyleSheet(
            "QPlainTextEdit { background: transparent; border: none; padding: 0;"
            " color: %s; selection-background-color: %s;"
            " font-family: Consolas, \"Cascadia Mono\", monospace; font-size: 9pt; }"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
            "QScrollBar::handle:vertical { background: %s; border-radius: 3px;"
            " min-height: 24px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }"
            % (txt, acc.name(), handle))

        pal = self._input.palette()
        pal.setColor(QPalette.ColorRole.Text, theme.st("title_text", dark))
        pal.setColor(QPalette.ColorRole.PlaceholderText, theme.st("placeholder", dark))
        pal.setColor(QPalette.ColorRole.Highlight, theme.st("accent", dark))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        self._input.setPalette(pal)
        self._input.setStyleSheet(
            "QLineEdit { background: transparent; border: none;"
            " font-family: Consolas, \"Cascadia Mono\", monospace; font-size: 10pt; }")
        self.update()

    def header_geometry(self):
        """标题区起点与宽度：与其它内容页一致。"""
        return False, 30, 28, self.width() - 60

    def _panel_rect(self) -> QRectF:
        _, left, top, w = self.header_geometry()
        return QRectF(left, top + 72, w, self.height() - (top + 102))

    def _layout(self):
        """左右两栏：左栏设备清单 + 目标输入 + 控制按钮，右栏终端日志独占整列高度。"""
        _, hleft, htop, hw = self.header_geometry()
        ctl = self._notify_ctl
        ctl.move(int(hleft + hw - ctl.width()), int(htop + (30 - ctl.height()) / 2))
        lf = QFont(self.font())
        lf.setPointSize(10)
        lw = QFontMetrics(lf).horizontalAdvance(tr("设备变更通知"))
        self._notify_label_r = QRectF(ctl.x() - 10 - lw, htop, lw, 30)

        pr = self._panel_rect()
        pad = self.PAD
        self._top = pr.top() + pad
        self._bottom = pr.bottom() - pad
        inner_x = pr.left() + pad
        inner_w = pr.width() - 2 * pad
        h = max(160.0, self._bottom - self._top)

        left_w = int((inner_w - self.GAP) * self.LEFT_RATIO)
        right_w = inner_w - self.GAP - left_w
        self._lx, self._left_w = inner_x, left_w
        self._rx, self._right_w = inner_x + left_w + self.GAP, right_w
        self._vdiv_x = self._rx - self.GAP / 2.0

        tags_h = self._tags.preferred_height(int(left_w))
        fixed = 26 + 24 + 34 + 10 + tags_h + 20 + 32
        list_h = max(self.LIST_MIN_H, h - fixed)

        lx, y = int(self._lx), self._top
        self._list_title_y = y
        self._refresh_btn.move(int(lx + left_w - self._refresh_btn.width()),
                               int(y + (26 - self._refresh_btn.height()) / 2))
        y += 26
        self._list.setGeometry(lx, int(y), int(left_w), int(list_h))
        y += list_h + 24

        self._mac_label_y = y
        label_w = 88
        btn_w = self._add_btn.width()
        self._input.setGeometry(int(lx + label_w), int(y),
                                max(80, int(left_w - label_w - btn_w - 12)), 34)
        self._add_btn.move(int(lx + left_w - btn_w), int(y + 1))
        y += 34 + 10

        self._tags_y = y
        self._tags.setGeometry(lx, int(y), int(left_w), tags_h)
        y += tags_h + 20

        self._ctrl_y = y
        self._start_btn.move(lx, int(y))
        self._stop_btn.move(int(lx + self._start_btn.width() + 10), int(y))

        self._log_title_y = self._top
        self._log_view.setGeometry(int(self._rx), int(self._top + 20 + 12),
                                   int(right_w), max(60, int(h - 32)))

    def resizeEvent(self, e):
        self._back.move(30, 30)
        self._layout()
        super().resizeEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        self._worker.set_visible(True, "tcp")
        self._worker.poke()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._worker.set_visible(False, "tcp")

    def retranslate(self):
        """刷新标题、按钮、列头与状态文案；按钮宽度随文字变化，需重排一次。"""
        self.title = tr("TCP 压制")
        self.subtitle = tr("阻断指定设备经本机热点上网")
        self._back.set_text(tr("返回"))
        self._refresh_btn.set_text(tr("刷新"))
        self._add_btn.set_text(tr("添加"))
        self._start_btn.set_text(tr("开始压制"))
        self._stop_btn.set_text(tr("停止压制"))
        self._notify_ctl.set_options([(NOTIFY_ON, tr("开")), (NOTIFY_OFF, tr("关"))])
        self._update_status()
        self._render_log()
        self._layout()
        self.update()

    def shutdown(self):
        """退出程序前停止线程并恢复所有被压制的邻居记录。"""
        self._worker.shutdown()

    # ---------------- 目标与压制 ----------------

    def _targets(self):
        return set(self._list.checked) | set(self._manual)

    @staticmethod
    def _load_manual():
        """读回上次手动添加的目标 MAC，顺带丢掉格式已不合法的条目。"""
        saved = store.get(MANUAL_KEY, [])
        if not isinstance(saved, list):
            return []
        out = []
        for raw in saved:
            mac = tcp_block.normalize_mac(raw) if isinstance(raw, str) else None
            if mac and mac not in out:
                out.append(mac)
        return out

    def _save_manual(self):
        store.set_value(MANUAL_KEY, list(self._manual))

    def _sync_targets(self):
        self._worker.set_targets(self._targets())
        self._update_status()

    def _update_status(self):
        n = sum(1 for r in self._list.rows if r["blocked"])
        self._status = tr("压制中 · {n} 台生效", n=n) if self._running else tr("已停止")
        self.update()

    def _on_notify_picked(self, key: str):
        store.set_value(NOTIFY_KEY, key)
        self._notify_ctl.set_value(key)

    def _add_manual(self):
        mac = tcp_block.normalize_mac(self._input.text())
        if mac is None:
            self._log("warn", "MAC 格式不正确：应为 12 位十六进制，如 a0-02-a5-50-d3-7c。")
            return
        if mac in self._manual:
            self._log("warn", "{mac} 已在手动目标中。", mac=mac)
            return
        self._manual.append(mac)
        self._input.clear()
        self._tags.set_items(self._manual)
        self._layout()
        self._save_manual()
        self._sync_targets()
        self._log("info", "已手动加入目标 {mac}。", mac=mac)

    def _remove_manual(self, mac: str):
        if mac in self._manual:
            self._manual.remove(mac)
            self._tags.set_items(self._manual)
            self._layout()
            self._save_manual()
            self._sync_targets()
            self._log("info", "已移除手动目标 {mac}。", mac=mac)

    def _refresh_now(self):
        self._worker.poke()
        self._log("info", "正在重新扫描热点下挂设备…")

    def _start(self) -> bool:
        if self._running:
            return False
        if not self._targets():
            self._log("warn", "没有目标：请先勾选下挂设备，或手动添加要压制的 MAC。")
            return False
        self._worker.set_targets(self._targets())
        self._worker.start_suppression()
        self._running = True
        self._start_btn.set_enabled(False)
        self._stop_btn.set_enabled(True)
        self._log("ok", "开始压制，共 {n} 个目标 MAC。", n=len(self._targets()))
        self._update_status()
        return True

    def _stop(self):
        if not self._running:
            return
        self._running = False
        self._worker.stop_suppression()
        self._start_btn.set_enabled(True)
        self._stop_btn.set_enabled(False)
        self._log("info", "正在停止压制，恢复被压制的设备…")
        self._update_status()

    # ---------------- 线程回调 ----------------

    def _on_devices(self, rows):
        self._list.set_rows(rows)
        self._update_status()

    def _on_released(self, n: int):
        self._log("info", "已停止压制，恢复 {n} 条邻居记录。", n=n)
        self._update_status()

    def _on_suppression_failed(self):
        """助手没能启动（常见于取消 UAC）：退出压制状态，按钮回到可再次开始。"""
        if not self._running:
            return
        self._running = False
        self._worker.stop_suppression()
        self._start_btn.set_enabled(True)
        self._stop_btn.set_enabled(False)
        self._update_status()

    def _on_worker_log(self, level: str, key: str, kw: dict):
        self._log(level, key, **kw)

    def _log(self, level: str, key: str, **kw):
        """只存时间、级别、键与参数，成品文案渲染时才取，切换语言后历史日志一并更新。"""
        entry = (datetime.datetime.now().strftime("%H:%M:%S"), level, key, kw)
        self._log_entries.append(entry)
        del self._log_entries[:-self.LOG_CAP]
        self._write_log(entry)

    def _render_log(self):
        self._log_view.clear()
        for entry in self._log_entries:
            self._write_log(entry)

    def _write_log(self, entry):
        ts, level, key, kw = entry
        dark = _is_dark(self)
        colors = {
            "info": theme.st("sub_text", dark).name(),
            "ok": "#2f9e44" if not dark else "#51cf66",
            "warn": "#e8590c" if not dark else "#ffa94d",
            "error": "#e03131" if not dark else "#ff6b6b",
        }
        self._log_view.appendHtml(
            '<span style="color:%s">[%s]</span> <span style="color:%s">%s</span>'
            % (theme.st("placeholder", dark).name(), ts,
               colors.get(level, colors["info"]), html.escape(tr(key, **kw))))
        bar = self._log_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    # ---------------- 绘制 ----------------

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        pr = self._panel_rect()
        rad = theme.st("panel_radius", dark)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        _, left, top, w = self.header_geometry()
        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(self._back.x() + self._back.width() + 12, top, w, 30),
                   Qt.AlignVCenter | Qt.AlignLeft, self.title)
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(left, top + 34, w, 22), Qt.AlignVCenter | Qt.AlignLeft, self.subtitle)

        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(self._notify_label_r, Qt.AlignVCenter | Qt.AlignRight, tr("设备变更通知"))

        # 单层面板：整页只有这一层底色，栏内不再套边框容器
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(pr, rad, rad)

        lf = QFont(self.font())
        lf.setPointSize(10)
        lf.setBold(True)
        p.setFont(lf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(self._lx, self._list_title_y,
                          self._left_w - self._refresh_btn.width() - 12, 26),
                   Qt.AlignVCenter | Qt.AlignLeft, tr("下挂实时设备"))
        p.drawText(QRectF(self._rx, self._log_title_y, self._right_w, 20),
                   Qt.AlignVCenter | Qt.AlignLeft, tr("终端日志"))

        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(QPointF(self._vdiv_x, self._top), QPointF(self._vdiv_x, self._bottom))

        nf = QFont(self.font())
        nf.setPointSize(10)
        p.setFont(nf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(self._lx, self._mac_label_y, 88, 34),
                   Qt.AlignVCenter | Qt.AlignLeft, tr("目标设备 MAC"))

        bx = self._start_btn.width() + 20 + self._stop_btn.width()
        p.setPen(theme.st("accent", dark) if self._running else theme.st("sub_text", dark))
        p.drawText(QRectF(self._lx + bx, self._ctrl_y, max(0.0, self._left_w - bx), 32),
                   Qt.AlignVCenter | Qt.AlignRight, self._status)
        p.end()
