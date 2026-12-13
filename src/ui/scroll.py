"""
滚动区：平滑滚轮 + 浮层淡入淡出滚动条。

原生 QScrollArea 的两个老问题：
1. 滚动条占布局宽度，一出现就把条目挤窄，它在浅底上还是一块实心灰；
2. 滚轮是整格跳变，短列表一滚到底，长列表一顿一顿。
这里的替代实现：
- OverlayScrollBar：浮在右侧不占宽度，半透明中性色，滚动时淡入、静止后淡出；
- SmoothScrollArea：滚轮走缓动动画，连续滚动会把目标值累加，手感接近 macOS。

Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QEvent, QPropertyAnimation, QTimer, Qt,
    QVariantAnimation,
)
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QScrollArea, QScrollBar,
)

from ..core import theme

_WHEEL_STEP = 88     # 一格滚轮滚动的像素（系统默认 3 行 ≈ 60，偏小）
_FADE_IN = 110
_FADE_OUT = 130      # 淡出要快：收得太慢会让人觉得这根本就是常驻滚动条
_IDLE_MS = 420       # 静止多久后开始收（原来 900，停手后太久不动显得拖）


class OverlayScrollBar(QScrollBar):
    """浮在滚动区右侧的细滚动条：不吃布局宽度，随滚动淡入、静止淡出。

    自身不参与布局，只做「投影响子」：范围与值始终跟着所属滚动区的原生滚动条走，
    拖拽/点击仍由 QScrollBar 自己处理，省得重写一套把手命中判定。
    """

    def __init__(self, area: QScrollArea, width: int = 8):
        super().__init__(Qt.Vertical, area)
        self._area = area
        self.setFixedWidth(width)
        self.setCursor(Qt.ArrowCursor)

        # 用透明度做淡入淡出：QSS 里的实心色块换成 effect 的 alpha，才有"渐现"而不是"啪一下"
        self._fx = QGraphicsOpacityEffect(self)
        self._fx.setOpacity(0.0)
        self.setGraphicsEffect(self._fx)
        self._fade = QPropertyAnimation(self._fx, b"opacity", self)
        self._fade.finished.connect(self._on_fade_done)

        self._idle = QTimer(self)
        self._idle.setSingleShot(True)
        self._idle.setInterval(_IDLE_MS)
        self._idle.timeout.connect(self._fade_out)

        src = area.verticalScrollBar()
        src.rangeChanged.connect(self._sync)
        src.valueChanged.connect(self._from_area)
        self.valueChanged.connect(self._to_area)
        self.sliderPressed.connect(self._hold)
        self.sliderReleased.connect(self._release)

        self.apply_style()
        self.hide()

    # ---------- 与滚动区同步 ----------
    def resize_to_area(self):
        """贴在滚动区右边缘；调用方在滚动区尺寸变化时重新摆位。"""
        a = self._area
        self.setGeometry(a.width() - self.width() - 6, 6,
                         self.width(), max(24, a.height() - 12))
        self.raise_()

    def _sync(self, lo: int, hi: int):
        src = self._area.verticalScrollBar()
        self.setRange(lo, hi)
        self.setPageStep(src.pageStep())
        self.setSingleStep(src.singleStep())
        self.resize_to_area()
        if hi > lo:
            # 内容刚好超出时先露一下，让用户知道还能滚
            self._flash()
        else:
            self._idle.stop()
            self._fade_out()

    def _from_area(self, value: int):
        if self.value() != value:
            self.setValue(value)
        # 滚动时保持可见并顺延淡出：停手 _IDLE_MS 后开始收
        src = self._area.verticalScrollBar()
        if src.maximum() > src.minimum():
            self._flash()

    def _to_area(self, value: int):
        src = self._area.verticalScrollBar()
        if src.value() != value:
            src.setValue(value)

    # ---------- 淡入淡出 ----------
    def _animate_to(self, target: float):
        """只有目标变了才重新起动画；否则滚动中每帧重启，把手永远亮不起来。"""
        if self._fade.state() == QAbstractAnimation.Running:
            if abs(self._fade.endValue() - target) < 0.01:
                return
        elif abs(self._fx.opacity() - target) < 0.01:
            return
        out = target < self._fx.opacity()
        dur = _FADE_OUT if out else _FADE_IN
        self._fade.stop()
        self._fade.setStartValue(float(self._fx.opacity()))
        self._fade.setEndValue(float(target))
        self._fade.setDuration(dur)
        # 淡出用 OutCubic：一开始就走，尾巴轻，不会先顿一下再消失
        self._fade.setEasingCurve(
            QEasingCurve.OutCubic if out else QEasingCurve.InOutCubic)
        self._fade.start()

    def _flash(self):
        """短暂显示：滚动时刷新计时，停手后再淡出。"""
        if not self.isVisible():
            self.show()
        self.raise_()
        self._animate_to(1.0)
        self._idle.start()

    def _hold(self):
        self._idle.stop()
        self._flash()

    def _release(self):
        if not self.underMouse():
            self._idle.start()

    def _fade_out(self):
        if self.underMouse() or self.isSliderDown():
            return
        self._animate_to(0.0)

    def _on_fade_done(self):
        if self._fx.opacity() <= 0.01:
            self.hide()

    # ---------- 交互 ----------
    def enterEvent(self, e):
        self._idle.stop()
        self._animate_to(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        if not self.isSliderDown():
            self._idle.start()
        super().leaveEvent(e)

    def wheelEvent(self, e):
        # 指针压在滚动条上时，把滚轮交回滚动区，避免出现两套滚动行为
        e.ignore()

    def event(self, ev):
        if ev.type() == QEvent.Hide:
            self._idle.stop()
        return super().event(ev)

    # ---------- 样式 ----------
    def apply_style(self):
        """半透明中性色：浅底上不显脏，深底上不刺眼。"""
        sub = theme.st("sub_text", theme.is_dark(self))
        r, g, b = sub.red(), sub.green(), sub.blue()
        w = self.width()
        self.setStyleSheet(f"""
            QScrollBar:vertical {{
                background: transparent; width: {w}px; margin: 0; }}
            QScrollBar::handle:vertical {{
                background: rgba({r}, {g}, {b}, 96); border-radius: {w // 2}px;
                min-height: 26px; }}
            QScrollBar::handle:vertical:hover {{
                background: rgba({r}, {g}, {b}, 165); }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent; }}
        """)


class SmoothScrollArea(QScrollArea):
    """滚轮滚动带缓动；可选接管纵向滚动条，换成浮层细条。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWidgetResizable(True)
        self.viewport().setAutoFillBackground(False)

        self.overlay: OverlayScrollBar | None = None

        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._apply)
        self._target = 0.0
        self._scrolling = False
        self._anim.finished.connect(self._on_anim_done)

    # ---------- 滚动条 ----------
    def attach_overlay(self, width: int = 8) -> OverlayScrollBar:
        """换成浮层滚动条：不占布局宽度，内容变多时也不会把条目挤窄。"""
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.overlay = OverlayScrollBar(self, width)
        self.overlay.sliderPressed.connect(self.stop_scroll)
        return self.overlay

    # ---------- 滚轮 ----------
    def wheelEvent(self, e):
        bar = self.verticalScrollBar()
        span = bar.maximum() - bar.minimum()
        if span <= 0:
            super().wheelEvent(e)
            return

        # 方向约定与原生一致：angleDelta 为正 = 向前滚 = 内容上移 = 值变小
        # 触控板/精触给的是像素增量，直接跟随手指，加缓动反而拖泥带水
        px = e.pixelDelta().y()
        if px:
            bar.setValue(_clamp(bar.value() - px, bar.minimum(), bar.maximum()))
            e.accept()
            return

        dy = e.angleDelta().y()
        if not dy:
            super().wheelEvent(e)
            return

        # 连续滚动时在上一段的目标值上累加，避免每次都从头缓动、出现顿挫
        base = self._target if self._scrolling else float(bar.value())
        self._target = _clamp(base - dy / 120.0 * _WHEEL_STEP,
                              bar.minimum(), bar.maximum())
        if abs(self._target - bar.value()) < 0.5:
            e.accept()
            return

        dist = abs(self._target - bar.value())
        self._anim.stop()
        self._anim.setStartValue(float(bar.value()))
        self._anim.setEndValue(self._target)
        self._anim.setDuration(min(320, int(140 + dist * 0.7)))
        self._scrolling = True
        self._anim.start()
        e.accept()

    def stop_scroll(self):
        """用户上手拖拽时立刻停掉滚轮动画，别和手动操作抢。"""
        if self._scrolling:
            self._anim.stop()
            self._scrolling = False
            self._target = float(self.verticalScrollBar().value())

    def _apply(self, value):
        self.verticalScrollBar().setValue(int(round(float(value))))

    def _on_anim_done(self):
        self._scrolling = False
        self._target = float(self.verticalScrollBar().value())

    # ---------- 尺寸 ----------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.overlay is not None:
            self.overlay.resize_to_area()

    def showEvent(self, e):
        super().showEvent(e)
        if self.overlay is not None:
            self.overlay.resize_to_area()


def _clamp(v: float, lo: int, hi: int) -> float:
    return float(max(lo, min(hi, v)))
