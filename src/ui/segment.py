"""
分段胶囊控件
档位等分、焦点气泡滑动切换；设置页与环境页共用。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QRectF, Qt, QVariantAnimation, Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..core import theme


class SegmentControl(QWidget):
    """分段胶囊：档位等分，焦点气泡随选中档位滑动（220ms OutCubic）。

    取自 LANSyncBox 的投递模式切换控件：浅色下为白气泡 + 淡阴影，
    深色下为浅灰气泡；未选档位悬停时叠一层淡色作为反馈。
    """

    valueChanged = Signal(str)

    _MARGIN = 3
    _H = 26

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self._H)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self._keys, self._labels = [], []
        self._value = ""
        self._pos = 0.0
        self._hover_side = -1
        self._anim = None

    def add_segment(self, key: str, label: str):
        self._keys.append(key)
        self._labels.append(label)
        if len(self._keys) == 1:
            self._value = key
        self._fit_width()

    def set_segments(self, items: list[tuple[str, str]]):
        """热切换语言时整体替换档位文案，保留当前选中值。"""
        self._keys = [k for k, _ in items]
        self._labels = [l for _, l in items]
        if self._value not in self._keys:
            self._value = self._keys[0] if self._keys else ""
        self._pos = float(self._keys.index(self._value)) if self._value in self._keys else 0.0
        self._fit_width()
        self.update()

    def _fit_width(self):
        # 等分档位：宽度取最宽文字，各档一致，气泡位置 = 档位序号
        if not self._labels:
            return
        fm = QFontMetrics(self._seg_font())
        seg = max(fm.horizontalAdvance(t) for t in self._labels) + 30
        self.setFixedWidth(seg * len(self._labels))

    def value(self) -> str:
        return self._value

    def set_value(self, value: str, animate: bool = True):
        """切换档位；animate=False 时直接到位。

        传空串表示「没有档位匹配」，气泡隐藏（用于配置文件里被改成未知值的情况）。
        """
        if value and value not in self._keys:
            return
        self._value = value
        if not value:
            self._stop_anim()
            self._pos = 0.0
            self.update()
            return
        target = float(self._keys.index(value))
        if animate and abs(target - self._pos) > 1e-3:
            self._stop_anim()
            anim = QVariantAnimation(self)
            anim.setDuration(220)
            anim.setStartValue(self._pos)
            anim.setEndValue(target)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.valueChanged.connect(lambda v: self._set_pos(float(v)))
            anim.finished.connect(self._on_anim_finished)
            self._anim = anim
            anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        else:
            self._stop_anim()
            self._pos = target
            self.update()

    def _set_pos(self, v: float):
        self._pos = v
        self.update()

    def _stop_anim(self):
        # DeleteWhenStopped 会让动画在停止时被 Qt 删除，先摘掉引用再 stop
        anim = self._anim
        self._anim = None
        if anim is not None:
            anim.stop()

    def _on_anim_finished(self):
        self._anim = None

    def _seg_font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSize(10)
        f.setWeight(QFont.Weight.DemiBold)
        return f

    def _side_at(self, x: float) -> int:
        n = len(self._keys)
        if n == 0 or x < 0:
            return -1
        return min(int(x / (self.width() / float(n))), n - 1)

    def enterEvent(self, e):
        self._hover_side = self._side_at(e.position().x())
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover_side = -1
        self.update()
        super().leaveEvent(e)

    def mouseMoveEvent(self, e):
        self._hover_side = self._side_at(e.position().x())
        self.update()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            side = self._side_at(e.position().x())
            if side >= 0 and self._keys[side] != self._value:
                self.valueChanged.emit(self._keys[side])
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = theme.is_dark(self)
        w, h = self.width(), self.height()
        n = len(self._keys)
        if n == 0:
            p.end()
            return
        r = h / 2.0
        m = self._MARGIN
        seg_w = w / float(n)

        # 胶囊底板（中性玻璃）
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 26) if dark else QColor(15, 23, 42, 24))
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)

        active_i = self._keys.index(self._value) if self._value in self._keys else -1
        # 未选中档位的悬浮反馈
        if 0 <= self._hover_side != active_i:
            hover = QRectF(self._hover_side * seg_w + m, m,
                           seg_w - 2 * m, h - 2 * m)
            p.setBrush(QColor(255, 255, 255, 30) if dark else QColor(15, 23, 42, 32))
            p.drawRoundedRect(hover, (h - 2 * m) / 2.0, (h - 2 * m) / 2.0)

        # 焦点气泡：随 _pos 滑动，与档位中心严格对齐；无选中档位时不画
        radius = (h - 2 * m) / 2.0
        bubble = QRectF(m + self._pos * seg_w, m, seg_w - 2 * m, h - 2 * m)
        if active_i < 0:
            p.setPen(Qt.NoPen)
        elif not dark:
            # 浅色下加深色淡阴影 + 描边，避免白气泡与灰底板糊在一起
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(15, 23, 42, 22))
            p.drawRoundedRect(QRectF(bubble.x(), bubble.y() + 1,
                                     bubble.width(), bubble.height()), radius, radius)
            p.setPen(QPen(QColor(15, 23, 42, 18), 1))
        else:
            p.setPen(Qt.NoPen)
        if active_i >= 0:
            p.setBrush(QColor("#eceef2") if dark else QColor("#ffffff"))
            p.drawRoundedRect(bubble, radius, radius)

        # 档位文字
        p.setFont(self._seg_font())
        for i, label in enumerate(self._labels):
            if i == active_i:
                color = QColor("#1f2328")
            else:
                color = QColor("#a0a0a0") if dark else QColor("#6b7280")
            p.setPen(color)
            p.drawText(QRectF(i * seg_w, 0, seg_w, h),
                       Qt.AlignHCenter | Qt.AlignVCenter, label)
        p.end()
