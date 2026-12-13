"""
胶囊按钮：主操作填强调色，次操作描边，禁用态整体减淡。

原先长在 TCP 页里，仓库页与插件页也要同一款按钮，抽出来避免跨页循环导入。

Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPalette, QPen
from PySide6.QtWidgets import QWidget

from ..core import theme


def _is_dark(widget) -> bool:
    """与其它页面一致：优先设置中的深浅色，跟随系统时看窗口调色板。"""
    ov = theme.dark_override()
    if ov is not None:
        return ov
    return widget.palette().color(QPalette.ColorRole.Window).lightness() < 128


class CapsuleButton(QWidget):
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
