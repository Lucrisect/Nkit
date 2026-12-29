"""
主窗口
侧栏导航、页面堆栈、窗口动画与托盘行为。
Copyright (c) 2026 Lucrisect.
Licensed under the GNU General Public License v3.0.
"""

import sys

from PySide6.QtCore import (
    Qt, QRectF, QRect, Signal, QPointF, QEasingCurve, QVariantAnimation,
    QAbstractAnimation, QTimer, QEvent,
)
from PySide6.QtGui import (
    QPainter, QColor, QPainterPath, QFont, QPen, QPalette, QGuiApplication, QLinearGradient,
    QCursor, QFontMetrics,
)
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QStackedWidget,
    QGraphicsOpacityEffect, QSpacerItem, QSystemTrayIcon, QMenu,
)

from ..core import autostart, credits, i18n, store, theme
from ..core.config import Config
from ..core.i18n import tr
from ..core.sysmon import monitor_service
from .scroll import SmoothScrollArea
from .repo_page import GitConfigPage, HomePage, RepoPage, SourcesPage, scan_service
from .repo_detail import RepoDetailPage
from .env_page import EnvPage
from .resource_grid import StatusPage
from .settings_page import SettingsPage, create_settings_pages
from .tcp_page import TcpBlockPage
from .toolbox_page import GithubDlPage, MsixIconPage, ToolboxPage
from .plugins_page import PluginDetailPage, PluginsPage

# 设置分类 id → 页面栈键：每个分类是一张独立页面，「设置」侧栏项对应常规页
SETTINGS_PAGE_KEYS = {
    "general": "settings",
    "personal": "settings_personal",
    "security": "settings_security",
    "about": "settings_about",
    "thanks": "settings_thanks",
}

ZOOM_MS = 240        # 最大化/还原展开收起动画时长
TITLE_BAR_H = 40       # macOS 顶栏高度（交通灯行）
_TITLE_BAR_WIN = 34    # Win11 顶栏高度（更窄，贴合系统标题栏）
_DEF_MIN_W, _DEF_MIN_H = 860, 580   # 应用默认最小客户区尺寸（macOS 全客户区）


def bar_h() -> int:
    """依当前风格返回顶栏高度（Win11 用更窄的标题栏）"""
    return _TITLE_BAR_WIN if theme.is_win() else TITLE_BAR_H

# 「导航」分栏上下留白：Win11 需留出整体顶栏分隔线下的呼吸空间
_SIDE_TOP_MAC, _SIDE_TOP_WIN = 4, 16
_SIDE_BOT_MAC, _SIDE_BOT_WIN = 6, 8
# 分栏之间的间距（「导航」与「Git」）
_SIDE_SEC_GAP = 10


def is_dark(widget=None) -> bool:
    """是否为深色主题；判断逻辑集中在 theme.is_dark，避免各页各写一份。"""
    return theme.is_dark(widget)


_WIN32 = sys.platform == "win32"
_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_DONOTROUND = 1
_DWMWCP_ROUND = 2


def set_native_round(window, round_on: bool):
    if not _WIN32:
        return
    import ctypes
    try:
        val = ctypes.c_int(_DWMWCP_ROUND if round_on else _DWMWCP_DONOTROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            int(window.winId()), _DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass  # 系统不支持时静默忽略


def _force_frame_recalc(window):
    """切换风格后强制 Windows 重算非客户区（重发 WM_NCCALCSIZE / WM_NCHITTEST）。

    用于 macOS（裁剪原生标题栏）与 Win11（展示原生标题栏）之间即时切换。
    非 Windows 下直接忽略。
    """
    if not _WIN32:
        return
    import ctypes
    try:
        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOZORDER = 0x0004
        SWP_NOACTIVATE = 0x0010
        SWP_FRAMECHANGED = 0x0020
        ctypes.windll.user32.SetWindowPos(
            int(window.winId()), 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
    except Exception:
        pass


# ---- macOS 自绘顶栏模式：WM_NCCALCSIZE 裁掉原生标题栏 + WM_NCHITTEST 边缘缩放 ----
_WM_NCCALCSIZE = 0x0083
_WM_NCHITTEST = 0x0084
# 命中区域常量（仅边缘缩放码；标题栏/控制键已由系统原生接管）
HT_LEFT, HT_RIGHT, HT_TOP, HT_TOPLEFT, HT_TOPRIGHT, HT_BOTTOM = 10, 11, 12, 13, 14, 15
HT_BOTTOMLEFT, HT_BOTTOMRIGHT = 16, 17
_RESIZE_EDGE = 6


def _edge_hit_test(window, lparam):
    """返回窗口边缘对应的边缘缩放命中码，内部区域返回 0。

    WM_NCHITTEST 的 lParam 是物理像素，而 Qt geometry() 是逻辑像素，
    高 DPI 缩放下二者不一致，需先按 devicePixelRatio 对齐。
    仅 macOS 自绘顶栏模式使用；Win11 走系统原生边框。
    """
    dpr = max(1.0, window.devicePixelRatioF())
    x = _low_word(lparam) / dpr
    y = _high_word(lparam) / dpr
    r = window.geometry()
    left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
    el, et = x >= left and x < left + _RESIZE_EDGE, y >= top and y < top + _RESIZE_EDGE
    er = x > right - _RESIZE_EDGE and x <= right
    eb = y > bottom - _RESIZE_EDGE and y <= bottom
    if et and el: return HT_TOPLEFT
    if et and er: return HT_TOPRIGHT
    if eb and el: return HT_BOTTOMLEFT
    if eb and er: return HT_BOTTOMRIGHT
    if el: return HT_LEFT
    if er: return HT_RIGHT
    if et: return HT_TOP
    if eb: return HT_BOTTOM
    return 0


def _low_word(v): return ctypes_int16(v & 0xFFFF)
def _high_word(v): return ctypes_int16((v >> 16) & 0xFFFF)


def ctypes_int16(u):
    return (u - 65536) if u >= 32768 else u


class TrafficLightButton(QWidget):
    """macOS 红黄绿灯窗口按钮：表浅渐变 + 描边环 + 悬浮符号"""

    clicked_signal = Signal(int)  # 0 close, 1 minimize, 2 maximize/restore

    _COLORS = {
        'red':    (0xFF5F57, 0xE1443C),
        'yellow': (0xFEBE2E, 0xDB9D0E),
        'green':  (0x28C840, 0x15A92E),
    }

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind  # 'red' / 'yellow' / 'green'
        self.host = None   # 指向所属 TrafficHeader，用于集群失焦/悬停
        self._hover = False
        self.setFixedSize(14, 14)
        self.setCursor(Qt.PointingHandCursor)

    def is_lit(self) -> bool:
        """点亮条件：窗口在焦点，或鼠标悬停在红绿灯集群上（macOS 失焦置灰）"""
        if self.host is None:
            return True
        return self.host.window_active or self.host.cluster_hover

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            idx = {'red': 0, 'yellow': 1, 'green': 2}[self.kind]
            self.clicked_signal.emit(idx)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)

        if self.is_lit():
            top, bottom = self._COLORS[self.kind]
            if self._hover:
                top = QColor(top).lighter(112)
                bottom = QColor(bottom).lighter(112)
            outline = QColor(0, 0, 0, 55)
        else:
            # 失焦置灰（macOS：窗口非焦点时三灯变灰，悬停时再亮起）
            top, bottom = (QColor(192, 195, 201), QColor(168, 172, 179)) if not dark \
                else (QColor(104, 108, 116), QColor(84, 88, 96))
            outline = QColor(0, 0, 0, 30)

        r = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)

        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor(top))
        g.setColorAt(1.0, QColor(bottom))
        p.setPen(QPen(outline, 0.7))
        p.setBrush(g)
        p.drawEllipse(r)

        hp = QPainterPath()
        hp.moveTo(r.center().x(), r.top() + r.height() * 0.18)
        hp.arcTo(QRectF(r.left() + 1, r.top() + 1, r.width() - 2, r.height() - 2), 180, 200)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 70 if self.is_lit() else 26))
        p.drawPath(hp)

        # 符号仅悬停时显示（hover 当前灯，或整个集群被悬停则三灯一起显示）
        show_symbol = self._hover or (self.host is not None and self.host.cluster_hover)
        if show_symbol:
            self._draw_symbol(p, r.center())
        p.end()

    def _draw_symbol(self, p: QPainter, c: QPointF):
        p.setPen(QPen(QColor(60, 20, 15, 210), 1.1, Qt.SolidLine, Qt.RoundCap))
        d = 2.6
        if self.kind == 'red':                                      # ×
            p.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
            p.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))
        elif self.kind == 'yellow':                                 # −
            p.drawLine(QPointF(c.x() - d, c.y()), QPointF(c.x() + d, c.y()))
        elif self.kind == 'green':                                  # 展开 ↑ 角箭头
            a, b, k = c.x(), c.y(), 1.3
            p.setPen(QPen(QColor(20, 60, 20, 210), 1.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(self._expand_arrow_path(a, b, k))

    @staticmethod
    def _expand_arrow_path(x: float, y: float, k: float) -> QPainterPath:
        pa = QPainterPath()
        pa.moveTo(x - k, y + k * 1.4)          # 右上箭头
        pa.lineTo(x + k * 1.4, y - k)
        pa.lineTo(x + k, y - k * 1.5)
        pa.lineTo(x + k * 1.5, y - k)
        pa.moveTo(x + k, y - k * 1.4)          # 左下箭头
        pa.lineTo(x - k * 1.4, y + k)
        pa.lineTo(x - k * 1.5, y + k)
        pa.moveTo(x - k, y + k * 1.5)
        return pa


class TrafficHeader(QWidget):
    """侧边栏顶部的红黄绿灯行：可拖拽移动、双击切换最大化"""

    traffic_signal = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(TITLE_BAR_H)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.window_active = True     # 窗口是否在焦点（macOS 失焦置灰）
        self.cluster_hover = False    # 鼠标是否悬停在红绿灯集群上
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(40)
        self._hover_timer.timeout.connect(self._poll_light_hover)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 0, 0, 0)
        lay.setSpacing(8)

        # macOS 左上角交通灯
        self.lights = []
        for kind in ('red', 'yellow', 'green'):
            b = TrafficLightButton(kind)
            b.host = self
            b.clicked_signal.connect(self.traffic_signal)
            self.lights.append(b)
            lay.addWidget(b)

        self.app_title = QLabel(Config.APP_NAME)
        self.app_title.setObjectName("TitleLabel")
        lay.addSpacing(4)
        lay.addWidget(self.app_title)
        lay.addStretch(1)

        self.apply_style()

    def apply_style(self):
        """按当前风格调整顶栏布局：macOS 显示交通灯（Win11 用系统原生标题栏）"""
        win = theme.is_win()
        for b in self.lights:
            b.setVisible(not win)
        # 轮询悬停：仅 macOS 红绿灯可见时运行
        if win:
            self.stop_polling()
        else:
            self.start_polling()

    def start_polling(self):
        """启动红绿灯悬停轮询（macOS 失焦唤起所需）"""
        self._hover_timer.start()

    def stop_polling(self):
        """暂停红绿灯悬停轮询并清掉悬停残留"""
        self._hover_timer.stop()
        self.cluster_hover = False
        for b in self.lights:
            b._hover = False
            b.update()

    def _poll_light_hover(self):
        """轮询光标位置更新集群/逐灯悬停状态（enter/leave 事件在快速移动时不可靠）。

        统一在全局坐标下比较：QCursor.pos() 与 mapToGlobal 派生的矩形都使用同一
        权威坐标系，避开自绘无边框窗口在 DPI 缩放下 widget 局部坐标转换的偏差，
        确保鼠标移开后悬停状态能被正确清除。
        """
        gpos = QCursor.pos()
        cluster = QRect()
        for b in self.lights:
            if b.isVisible():
                gr = QRect(b.mapToGlobal(b.rect().topLeft()), b.size())
                cluster = cluster.united(gr.adjusted(-3, -3, 3, 3))
        hover = cluster.contains(gpos)
        if hover != self.cluster_hover:
            self.cluster_hover = hover
            for b in self.lights:
                b.update()
        for b in self.lights:
            if not b.isVisible():
                continue
            gr = QRect(b.mapToGlobal(b.rect().topLeft()), b.size())
            h = gr.adjusted(-1, -1, 1, 1).contains(gpos)
            if h != b._hover:
                b._hover = h
                b.update()

    def set_window_active(self, active: bool):
        """窗口焦点变化时置灰/亮起红绿灯（macOS 行为）"""
        if active != self.window_active:
            self.window_active = active
            for b in self.lights:
                b.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = (e.globalPosition().toPoint()
                          - self.window().frameGeometry().topLeft())

    def mouseMoveEvent(self, e):
        # 最大化(全屏)状态禁止移动：否则 Qt 误以为无边框(setGeometry 会被 Windows 边框
        # 钳制)产生大量 "Unable to set geometry" 日志。macOS 全屏也不允许拖动窗口。
        if e.buttons() == Qt.LeftButton and hasattr(self, '_drag') \
                and not self.window().isMaximized():
            self.window().move(e.globalPosition().toPoint() - self._drag)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.traffic_signal.emit(2)


class TopDragBar(QWidget):
    """覆盖内容区顶部的透明拖拽条（macOS）：可移动窗口、双击最大化。

    Win11 不使用本控件，其标题栏由系统原生标题栏承载。
    """

    traffic_signal = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(bar_h())
        self.setAttribute(Qt.WA_TranslucentBackground)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = (e.globalPosition().toPoint()
                          - self.window().frameGeometry().topLeft())

    def mouseMoveEvent(self, e):
        # 最大化(全屏)状态禁止移动：否则 Qt 误以为无边框(setGeometry 会被 Windows 边框
        # 钳制)产生大量 "Unable to set geometry" 日志。macOS 全屏也不允许拖动窗口。
        if e.buttons() == Qt.LeftButton and hasattr(self, '_drag') \
                and not self.window().isMaximized():
            self.window().move(e.globalPosition().toPoint() - self._drag)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.traffic_signal.emit(2)


class NavButton(QWidget):
    """自绘侧边导航项：选中态高亮胶囊 + 简约线条图标"""

    clicked_signal = Signal(str)

    H = 40          # 导航区行高
    H_COMPACT = 34  # 底部固定区行高：同款式，但压矮一点少占竖向空间

    def __init__(self, key: str, label: str, icon_path=None, parent=None):
        super().__init__(parent)
        self.key = key
        self.label = label
        self.active = False
        self._hover = False
        self.icon_path = icon_path
        self.setFixedHeight(self.H)
        self.setCursor(Qt.PointingHandCursor)

    def set_compact(self, on: bool = True):
        """底部固定区用紧凑行高；图标与文字都是按 height() 居中的，压矮不用改绘制。"""
        self.setFixedHeight(self.H_COMPACT if on else self.H)

    def set_active(self, active: bool):
        if self.active != active:
            self.active = active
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
        if self.rect().contains(e.position().toPoint()):
            self.clicked_signal.emit(self.key)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)

        ICON_LEFT, TEXT_LEFT = 19.0, 46.0
        r = theme.st("pill_radius", dark)
        pill = QRectF(self.rect()).adjusted(8, 3, -8, -3)
        if self.active:
            p.setBrush(theme.st("nav_pill", dark))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(pill, r, r)
        elif self._hover:
            p.setBrush(theme.st("nav_hover", dark))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(pill, r, r)

        self._draw_icon(p, dark)

        # 文字行对齐图标、垂直居中、行高统一
        f = QFont(self.font())
        f.setPointSize(10)
        col = theme.st("nav_text_act", dark) if self.active else theme.st("nav_text", dark)
        if self.active:
            f.setBold(True)
        p.setFont(f)
        p.setPen(col)
        p.drawText(QRectF(TEXT_LEFT, 0, self.width() - TEXT_LEFT - 12, self.height()),
                   Qt.AlignVCenter | Qt.AlignLeft, self.label)
        p.end()

    def _draw_icon(self, p: QPainter, dark: bool):
        col = theme.st("icon", dark)
        p.setPen(QPen(col, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cw, x0, y0 = 9.0, 19.0, (self.height() - 9) / 2
        paths = {
            'pulse': lambda: (
                p.drawPolyline([
                    QPointF(x0, y0 + cw * 0.62),
                    QPointF(x0 + cw * 0.28, y0 + cw * 0.62),
                    QPointF(x0 + cw * 0.42, y0 + cw * 0.28),
                    QPointF(x0 + cw * 0.62, y0 + cw * 0.72),
                    QPointF(x0 + cw * 0.82, y0 + cw * 0.42),
                    QPointF(x0 + cw, y0 + cw * 0.42)]),
                p.drawLine(QPointF(x0, y0 + cw * 0.78), QPointF(x0 + cw, y0 + cw * 0.78)),
            ),
            'doc': lambda: p.drawPath(self._doc_path(cw, x0, y0)),
            'gear': lambda: (
                p.drawEllipse(QPointF(x0 + cw / 2, y0 + cw / 2), 3.0, 3.0),
                p.drawEllipse(QPointF(x0 + cw / 2, y0 + cw / 2), 5.7, 5.7),
            ),
            'info': lambda: (
                p.drawEllipse(QPointF(x0 + cw / 2, y0 + cw / 2), cw / 2 - 0.4, cw / 2 - 0.4),
                p.drawLine(QPointF(x0 + cw / 2, y0 + cw * 0.34),
                           QPointF(x0 + cw / 2, y0 + cw * 0.34)),
            ),
            'home': lambda: (
                p.drawPolyline([QPointF(x0, y0 + cw * 0.46),
                                QPointF(x0 + cw / 2, y0 + 0.6),
                                QPointF(x0 + cw, y0 + cw * 0.46)]),
                p.drawPolyline([QPointF(x0 + 1.4, y0 + cw * 0.46),
                                QPointF(x0 + 1.4, y0 + cw),
                                QPointF(x0 + cw - 1.4, y0 + cw),
                                QPointF(x0 + cw - 1.4, y0 + cw * 0.46)]),
            ),
            'sliders': lambda: (
                p.drawLine(QPointF(x0, y0 + cw * 0.2),
                           QPointF(x0 + cw, y0 + cw * 0.2)),
                p.drawLine(QPointF(x0, y0 + cw * 0.5),
                           QPointF(x0 + cw, y0 + cw * 0.5)),
                p.drawLine(QPointF(x0, y0 + cw * 0.8),
                           QPointF(x0 + cw, y0 + cw * 0.8)),
                p.drawLine(QPointF(x0 + cw * 0.3, y0 + cw * 0.08),
                           QPointF(x0 + cw * 0.3, y0 + cw * 0.32)),
                p.drawLine(QPointF(x0 + cw * 0.68, y0 + cw * 0.38),
                           QPointF(x0 + cw * 0.68, y0 + cw * 0.62)),
                p.drawLine(QPointF(x0 + cw * 0.45, y0 + cw * 0.68),
                           QPointF(x0 + cw * 0.45, y0 + cw * 0.92)),
            ),
            'folder': lambda: (
                p.drawPolyline([QPointF(x0, y0 + cw),
                                QPointF(x0, y0 + cw * 0.2),
                                QPointF(x0 + cw * 0.38, y0 + cw * 0.2),
                                QPointF(x0 + cw * 0.5, y0 + cw * 0.38),
                                QPointF(x0 + cw, y0 + cw * 0.38),
                                QPointF(x0 + cw, y0 + cw),
                                QPointF(x0, y0 + cw)]),
            ),
            'upload': lambda: (
                p.drawLine(QPointF(x0 + cw / 2, y0 + cw * 0.78),
                           QPointF(x0 + cw / 2, y0 + cw * 0.06)),
                p.drawPolyline([QPointF(x0 + cw * 0.2, y0 + cw * 0.32),
                                QPointF(x0 + cw / 2, y0 + cw * 0.06),
                                QPointF(x0 + cw * 0.8, y0 + cw * 0.32)]),
                p.drawLine(QPointF(x0, y0 + cw), QPointF(x0 + cw, y0 + cw)),
            ),
            'shield': lambda: p.drawPath(self._shield_path(cw, x0, y0)),
            'grid': lambda: (
                p.drawRoundedRect(QRectF(x0, y0, cw * 0.42, cw * 0.42), 1, 1),
                p.drawRoundedRect(QRectF(x0 + cw * 0.58, y0, cw * 0.42, cw * 0.42), 1, 1),
                p.drawRoundedRect(QRectF(x0, y0 + cw * 0.58, cw * 0.42, cw * 0.42), 1, 1),
                p.drawRoundedRect(QRectF(x0 + cw * 0.58, y0 + cw * 0.58,
                                         cw * 0.42, cw * 0.42), 1, 1),
            ),
            'terminal': lambda: (
                p.drawRoundedRect(QRectF(x0, y0 + cw * 0.06,
                                         cw, cw * 0.88), 1.6, 1.6),
                p.drawPolyline([QPointF(x0 + cw * 0.2, y0 + cw * 0.3),
                                QPointF(x0 + cw * 0.4, y0 + cw * 0.5),
                                QPointF(x0 + cw * 0.2, y0 + cw * 0.7)]),
                p.drawLine(QPointF(x0 + cw * 0.52, y0 + cw * 0.72),
                           QPointF(x0 + cw * 0.8, y0 + cw * 0.72)),
            ),
            'plug': lambda: (
                p.drawLine(QPointF(x0 + cw * 0.28, y0),
                           QPointF(x0 + cw * 0.28, y0 + cw * 0.22)),
                p.drawLine(QPointF(x0 + cw * 0.72, y0),
                           QPointF(x0 + cw * 0.72, y0 + cw * 0.22)),
                p.drawRoundedRect(QRectF(x0 + cw * 0.12, y0 + cw * 0.22,
                                         cw * 0.76, cw * 0.46), 1.5, 1.5),
                p.drawLine(QPointF(x0 + cw / 2, y0 + cw * 0.68),
                           QPointF(x0 + cw / 2, y0 + cw)),
            ),
        }
        paths.get(self.icon_path or 'doc', paths['doc'])()

    @staticmethod
    def _doc_path(cw, x0, y0):
        path = QPainterPath()
        path.moveTo(x0, y0 + cw)
        path.lineTo(x0, y0 + 3)
        path.lineTo(x0 + cw * 0.5, y0 + 3)
        path.lineTo(x0 + cw * 0.7, y0 + cw * 0.35)
        path.lineTo(x0 + cw, y0 + cw * 0.35)
        path.lineTo(x0 + cw, y0 + cw)
        path.closeSubpath()
        return path

    @staticmethod
    def _shield_path(cw, x0, y0):
        """盾牌轮廓：顶部平直、两侧内收、底部收成尖角。"""
        path = QPainterPath()
        path.moveTo(x0 + cw * 0.5, y0)
        path.lineTo(x0 + cw, y0 + cw * 0.2)
        path.lineTo(x0 + cw, y0 + cw * 0.52)
        path.cubicTo(x0 + cw, y0 + cw * 0.8, x0 + cw * 0.78, y0 + cw * 0.95,
                     x0 + cw * 0.5, y0 + cw)
        path.cubicTo(x0 + cw * 0.22, y0 + cw * 0.95, x0, y0 + cw * 0.8,
                     x0, y0 + cw * 0.52)
        path.lineTo(x0, y0 + cw * 0.2)
        path.closeSubpath()
        return path


class Sidebar(QWidget):
    """左侧导航栏：顶部红黄绿灯 + 可滚动导航区 + 底部固定的设置。"""

    traffic_signal = Signal(int)
    navigate_signal = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(210)
        self.setAttribute(Qt.WA_TranslucentBackground)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = TrafficHeader()
        self.header.traffic_signal.connect(self.traffic_signal)
        root.addWidget(self.header)

        # 导航区：窗口变矮或条目变多时可滚动；设置/关于不参与滚动
        self._scroll = SmoothScrollArea(self)
        self._scroll.setObjectName("SidebarScroll")
        self._scroll.setAttribute(Qt.WA_TranslucentBackground)
        self._vbar = self._scroll.attach_overlay(width=6)
        root.addWidget(self._scroll, 1)

        host = QWidget()
        host.setAutoFillBackground(False)
        self._nav_host = host
        self._scroll.setWidget(host)

        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 0, 2)
        lay.setSpacing(2)

        # 「导航」分栏的上下留白（Win11 需让分隔线）
        self._sec_top = QSpacerItem(1, _SIDE_TOP_MAC)
        lay.addItem(self._sec_top)

        section = QLabel(tr("导航"))
        section.setObjectName("SectionLabel")
        section.setContentsMargins(19, 0, 0, 0)   # 对齐下方导航项图标列
        lay.addWidget(section)
        self._section_label = section

        self._sec_bot = QSpacerItem(1, _SIDE_BOT_MAC)
        lay.addItem(self._sec_bot)

        self.nav_items: list[NavButton] = []
        nb = NavButton("home", tr("工作台"), "home")
        nb.clicked_signal.connect(self.navigate_signal)
        self.nav_items.append(nb)
        lay.addWidget(nb)

        # 「系统」分栏：资源状态等系统级信息
        self._sys_top = QSpacerItem(1, _SIDE_SEC_GAP)
        lay.addItem(self._sys_top)
        sys_section = QLabel(tr("系统"))
        sys_section.setObjectName("SectionLabel")
        sys_section.setContentsMargins(19, 0, 0, 0)
        lay.addWidget(sys_section)
        self._sys_label = sys_section
        self._sys_bot = QSpacerItem(1, _SIDE_BOT_MAC)
        lay.addItem(self._sys_bot)
        for key, label, ip in [("sysstatus", "状态", "pulse"),
                               ("env", "环境", "terminal")]:
            nb = NavButton(key, tr(label), ip)
            nb.clicked_signal.connect(self.navigate_signal)
            self.nav_items.append(nb)
            lay.addWidget(nb)

        # 「Git」分栏：仓库、推送归入独立分组
        self._git_top = QSpacerItem(1, _SIDE_SEC_GAP)
        lay.addItem(self._git_top)
        git_section = QLabel(tr("Git"))
        git_section.setObjectName("SectionLabel")
        git_section.setContentsMargins(19, 0, 0, 0)   # 与上方分栏标题对齐
        lay.addWidget(git_section)
        self._git_label = git_section
        self._git_bot = QSpacerItem(1, _SIDE_BOT_MAC)
        lay.addItem(self._git_bot)
        for key, label, ip in [("config", "配置", "sliders"),
                               ("sources", "仓库", "folder"),
                               ("repos", "推送", "upload")]:
            nb = NavButton(key, tr(label), ip)
            nb.clicked_signal.connect(self.navigate_signal)
            self.nav_items.append(nb)
            lay.addWidget(nb)

        # 「拓展」分栏：工具箱与插件等扩展功能
        self._ext_top = QSpacerItem(1, _SIDE_SEC_GAP)
        lay.addItem(self._ext_top)
        ext_section = QLabel(tr("拓展"))
        ext_section.setObjectName("SectionLabel")
        ext_section.setContentsMargins(19, 0, 0, 0)
        lay.addWidget(ext_section)
        self._ext_label = ext_section
        self._ext_bot = QSpacerItem(1, _SIDE_BOT_MAC)
        lay.addItem(self._ext_bot)
        for key, label, ip in [("toolbox", "工具箱", "grid"),
                               ("plugins", "插件", "plug")]:
            nb = NavButton(key, tr(label), ip)
            nb.clicked_signal.connect(self.navigate_signal)
            self.nav_items.append(nb)
            lay.addWidget(nb)

        lay.addStretch(1)

        root.addSpacing(6)

        # 底部固定区：设置（关于收进设置内）；上方细线由 paintEvent 画在导航区与这里之间
        self.bottom = QWidget(self)
        self.bottom.setAttribute(Qt.WA_TranslucentBackground)
        bl = QVBoxLayout(self.bottom)
        bl.setContentsMargins(0, 5, 0, 7)
        bl.setSpacing(0)
        self.settings_btn = NavButton("settings", tr("设置"), "gear")
        self.settings_btn.set_compact()
        self.settings_btn.clicked_signal.connect(self.navigate_signal)
        self.nav_items.append(self.settings_btn)
        bl.addWidget(self.settings_btn)
        root.addWidget(self.bottom)

        self.nav_items[0].set_active(True)
        self.apply_style()

    def retranslate(self):
        """热切换语言后刷新侧栏文案。"""
        self._section_label.setText(tr("导航"))
        self._git_label.setText(tr("Git"))
        self._sys_label.setText(tr("系统"))
        self._ext_label.setText(tr("拓展"))
        labels = {"home": "工作台", "config": "配置", "sources": "仓库",
                  "repos": "推送", "sysstatus": "状态", "env": "环境",
                  "toolbox": "工具箱",
                  "plugins": "插件", "settings": "设置"}
        for nb in self.nav_items:
            nb.label = tr(labels[nb.key])
            nb.update()

    def apply_style(self):
        """按当前风格调整侧栏：Win11 用系统原生标题栏（已自带应用名），
        隐藏侧栏顶部的虚拟标题行，但仍保留「导航」上方的顶部边距，避免导航标题贴顶；
        macOS 显示交通灯组并用自身留白。两种风格切换时窗口/侧栏尺寸不变。"""
        win = theme.is_win()
        self.header.setVisible(not win)
        self._sec_top.changeSize(1, _SIDE_TOP_WIN if win else _SIDE_TOP_MAC)
        self._sec_bot.changeSize(1, _SIDE_BOT_WIN if win else _SIDE_BOT_MAC)
        self._git_bot.changeSize(1, _SIDE_BOT_WIN if win else _SIDE_BOT_MAC)
        self._sys_bot.changeSize(1, _SIDE_BOT_WIN if win else _SIDE_BOT_MAC)
        self._ext_bot.changeSize(1, _SIDE_BOT_WIN if win else _SIDE_BOT_MAC)

        dark = is_dark(self)
        # 视口会用自己的底色铺一层，把它的 Base/Window 也刷成侧栏底色，
        # 否则滚动区会显出一块与侧栏不一致的方形深灰
        bg = theme.st("sidebar_bg", dark)
        for w in (self._scroll, self._scroll.viewport(), self._nav_host):
            pal = w.palette()
            pal.setColor(QPalette.ColorRole.Base, bg)
            pal.setColor(QPalette.ColorRole.Window, bg)
            w.setPalette(pal)
        self._scroll.setStyleSheet("""
            #SidebarScroll, #SidebarScroll > QWidget,
            #SidebarScroll > QWidget > QWidget {
                background: transparent; border: none; }
        """)
        self._vbar.apply_style()
        self.layout().activate()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)

        # Win11 顶栏由系统原生标题栏承载，这里侧栏统一为侧栏底色
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("sidebar_bg", dark))
        p.drawRect(self.rect())

        # 导航区与底部固定区之间的细线：说明上面可滚动、下面固定
        y = self.bottom.y() - 3
        if y > 0:
            p.setPen(QPen(theme.st("panel_border", dark), 1))
            p.drawLine(QPointF(14, y), QPointF(self.width() - 14, y))
        p.end()


class ContentArea(QWidget):
    """内容区页：macOS 风格留白与分区标题"""

    def __init__(self, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.title, self.subtitle = title, subtitle

    def header_geometry(self):
        """统一内容页页标题/副标题的布局起点与宽度。

        Win11 已采用系统原生标题栏，窗口不再占用客户区顶部的自绘顶栏，
        因此内容布局与 macOS 完全一致。
        """
        return False, 30, 28, self.width() - 60

    def set_header(self, title: str, subtitle: str):
        """热切换语言时更新页标题与副标题。"""
        self.title, self.subtitle = title, subtitle
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)
        pr = theme.st("panel_radius", dark)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        _, left, top, w = self.header_geometry()

        title_font = QFont(self.font())
        title_font.setPointSize(18)
        title_font.setBold(True)
        sub_font = QFont(self.font())
        sub_font.setPointSize(10)

        # macOS / Win11(原生窗口)：标题带 + 独立圆角占位面板
        p.setFont(title_font)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(left, top, w, 30), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(title_font).elidedText(self.title, Qt.ElideRight, int(w)))
        p.setFont(sub_font)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(left, top + 34, w, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(sub_font).elidedText(self.subtitle, Qt.ElideRight, int(w)))

        panel_r = QRectF(left, top + 72, w, self.height() - (top + 102))
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(panel_r, pr, pr)

        f = QFont(self.font())
        f.setPointSize(11)
        p.setFont(f)
        p.setPen(theme.st("placeholder", dark))
        p.drawText(panel_r, Qt.AlignCenter, tr("内容占位区 — 可在此放入自定义功能模块"))
        p.end()


class _RegionTransition(QWidget):
    """局部过渡：只对页面中一块区域做滑出滑入，其余部分露出新页面原样。

    复用 AimPrint 的设置内切换动效：旧画面滑出淡出、新画面从另一侧滑入淡入，
    左侧菜单保持静止不参与动画。
    """

    finished = Signal()
    SHIFT = 30
    DURATION = 200

    def __init__(self, region, old_shot, new_shot, dx, bg, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._old = old_shot
        self._new = new_shot
        self._dx = dx
        self._bg = bg
        self._value = 0.0
        self.setGeometry(QRectF(region).toRect())
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(2.0)
        self._anim.setDuration(self.DURATION * 2)
        self._anim.setEasingCurve(QEasingCurve.Type.Linear)
        self._anim.valueChanged.connect(self._on_value)
        self._anim.finished.connect(self.finished.emit)

    def start(self):
        self._anim.start()

    def stop(self):
        self._anim.stop()

    def _on_value(self, value):
        self._value = float(value)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), self._bg)
        value = self._value
        dx = self._dx
        if value <= 1.0:
            t = 1.0 - (1.0 - value) ** 3
            p.setOpacity(1.0 - t)
            p.drawPixmap(QPointF(dx * self.SHIFT * t, 0.0), self._old)
        else:
            t = 1.0 - (1.0 - (value - 1.0)) ** 3
            p.setOpacity(t)
            p.drawPixmap(QPointF(-dx * self.SHIFT * (1.0 - t), 0.0), self._new)
        p.end()


class PageStack(QStackedWidget):
    """页面容器：以当前内容区底色填充自身背景。

    默认的 QStackedWidget 背景透明，页面在切换动画中滑出/淡出后，露出的
    底层会呈现深色（浅色主题下即为黑色断层）。这里像各内容页一样用指定
    主题色绘制底色，保证浅色模式下过渡为白色、深色模式下为深色。
    """

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", is_dark(self)))
        p.drawRect(self.rect())
        p.end()
        super().paintEvent(e)


class AppWindow(QWidget):
    """主窗口：系统原生圆角(DWM) + 原生展开/收起/最小化动画 + 左侧导航"""

    def __init__(self):
        super().__init__()
        # 保留系统原生外壳(Win11 自带圆角/阴影)，标题栏内容用
        # WM_NCCALCSIZE 裁掉，从而获得原生最大化/最小化/贴边动画
        self.setMinimumSize(_DEF_MIN_W, _DEF_MIN_H)
        self.setWindowTitle(Config.APP_NAME)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.traffic_signal.connect(self._on_traffic)
        self.sidebar.navigate_signal.connect(self._switch_page)
        root.addWidget(self.sidebar)

        self.stack = PageStack()
        self.pages = {}
        root.addWidget(self.stack, 1)

        # 注册内容页
        self.settings_page = None
        self.settings_views = {}       # 设置分类 id → 分类页（AimPrint 式：每个分类一张页面）
        self.repo_page = None
        self.sources_page = None
        self.config_page = None
        self.home_page = None
        self.status_page = None
        self.env_page = None
        self.tcp_page = None
        self.toolbox_page = None
        self.msix_page = None
        self.ghdl_page = None
        self.plugins_page = None
        self.plugin_detail = None
        self._sensitive_busy = False   # 关闭二次校验的验证进行中，防止重复触发
        for item in self.sidebar.nav_items:
            if item.key == "settings":
                self.settings_views = create_settings_pages()
                for cid, view in self.settings_views.items():
                    view.section_requested.connect(self._open_settings_section)
                    view.option_picked.connect(self._on_settings_option)
                    self.add_page(SETTINGS_PAGE_KEYS[cid], view)
                self.settings_page = self.settings_views["general"]
                # 致谢页：后台拉取名单与头像，完成后刷新页面
                self._credits_service = credits.credits_service()
                thanks_view = self.settings_views.get("thanks")
                if thanks_view is not None:
                    self._credits_service.loaded.connect(
                        thanks_view.set_collaborators)
                    self._credits_service.avatars.connect(
                        thanks_view.refresh_avatars)
                continue
            elif item.key == "home":
                p = HomePage()
                self.home_page = p
            elif item.key == "sysstatus":
                p = StatusPage()
                self.status_page = p
            elif item.key == "env":
                p = EnvPage()
                self.env_page = p
            elif item.key == "config":
                p = GitConfigPage()
                self.config_page = p
            elif item.key == "sources":
                p = SourcesPage()
                self.sources_page = p
            elif item.key == "repos":
                p = RepoPage()
                self.repo_page = p
            elif item.key == "toolbox":
                p = ToolboxPage()
                self.toolbox_page = p
                p.feature_requested.connect(self._open_tool_feature)
            elif item.key == "plugins":
                p = PluginsPage()
                self.plugins_page = p
                p.detail_requested.connect(self._open_plugin_detail)
            else:
                p = ContentArea(item.label, tr("自定义功能待填充"))
            self.add_page(item.key, p)

        # 仓库详情：不在侧栏出现，由「仓库」页的条目点开，返回时回到仓库页
        self.repo_detail = RepoDetailPage()
        self.add_page("repo_detail", self.repo_detail)
        self.repo_detail.back_requested.connect(lambda: self._switch_page("sources"))
        if self.sources_page is not None:
            self.sources_page.open_repo_requested.connect(self._open_repo_detail)

        # 工具箱子功能：MSIX 与 TCP 压制，返回时回到工具箱
        self.msix_page = MsixIconPage()
        self.add_page("toolbox_msix", self.msix_page)
        self.msix_page.back_requested.connect(
            lambda: self._switch_page("toolbox", back=True))

        self.tcp_page = TcpBlockPage()
        self.add_page("toolbox_tcp", self.tcp_page)
        self.tcp_page.back_requested.connect(
            lambda: self._switch_page("toolbox", back=True))

        self.ghdl_page = GithubDlPage()
        self.add_page("toolbox_github", self.ghdl_page)
        self.ghdl_page.back_requested.connect(
            lambda: self._switch_page("toolbox", back=True))
        # 工作台复用压制线程，仅用于展示运行中的 TCP 状态行
        if self.home_page is not None:
            self.home_page.attach_tcp_worker(self.tcp_page.worker)
        self.tcp_page.worker.device_event.connect(self._on_device_event)

        # 插件详情：由插件列表点入，返回时回到插件列表
        self.plugin_detail = PluginDetailPage()
        self.add_page("plugins_detail", self.plugin_detail)
        self.plugin_detail.back_requested.connect(
            lambda: self._switch_page("plugins", back=True))
        if self.plugins_page is not None:
            self.plugin_detail.changed.connect(
                lambda: self.plugins_page.reload(force=False))

        # 内容区顶部透明拖拽条（仅 macOS 自绘顶栏使用）
        self._topdrag = TopDragBar(self)
        self._topdrag.traffic_signal.connect(self._on_traffic)
        self._topdrag.setVisible(theme.is_mac())
        self._topdrag.raise_()

        self._opened = False
        self._zoomed = False
        self._normal_geom = None
        self._zoom_anim = None
        self._switch_anim = None
        self._switch_widgets = None
        self._region_overlay = None
        self._exit_to_tray = store.get("exit_behavior", "quit") == "tray"
        self._tray = None
        self._tray_hinted = False
        self._quitting = False
        self._autostart_worker = None
        # 缩到托盘时最后一个可见窗口被隐藏，不能让 Qt 顺手退掉进程；真正退出统一走 closeEvent
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)

    def paintEvent(self, e):
        """整窗底色：高 DPI 下侧栏与内容区之间会留下半像素缝隙，
        不铺底色时缝隙会露出系统深色背景，在浅色下表现为一条黑线。"""
        p = QPainter(self)
        dark = is_dark(self)
        p.fillRect(self.rect(), theme.st("content_bg", dark))
        p.fillRect(QRect(0, 0, self.sidebar.width(), self.height()),
                   theme.st("sidebar_bg", dark))
        p.end()

    def showEvent(self, e):
        super().showEvent(e)
        if not self._opened:
            self._opened = True
            QTimer.singleShot(0, lambda: set_native_round(self, True))
            QTimer.singleShot(0, self._ensure_tray)
        # 用 QWindow::activeChanged 可靠跟踪窗口焦点（Windows 上比 changeEvent 稳定）
        handle = self.windowHandle()
        if handle is not None and not getattr(self, '_active_connected', False):
            handle.activeChanged.connect(self._on_window_active_changed)
            self._active_connected = True

    def _on_window_active_changed(self):
        if self.windowHandle() is not None:
            self.sidebar.header.set_window_active(self.windowHandle().isActive())

    def nativeEvent(self, eventType, message):
        """Windows 原生事件：macOS 自绘顶栏模式裁掉原生标题栏，并在 WM_NCHITTEST
        中把窗口边缘伪装成对应缩放码，从而由系统接管边缘缩放（Win11 用系统原生标题栏，
        此路径不进入）。Windows 原生最大化/最小化动画均由 DWM 提供、不闪烁。
        """
        # Win11 采用系统原生标题栏，不做任何裁剪/命中伪装，全部由系统接管；
        # 仅 macOS 自绘顶栏才需要裁剪原生标题栏并伪装命中码。
        if not _WIN32 or theme.is_win():
            return super().nativeEvent(eventType, message)
        try:
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            m = msg.message
            if m == _WM_NCCALCSIZE:                 # 裁掉原生标题栏/边框
                return True, 0
            if m == _WM_NCHITTEST and not self.isMaximized():
                ht = _edge_hit_test(self, msg.lParam)
                if ht:
                    return True, ht
        except Exception:
            pass
        return super().nativeEvent(eventType, message)

    def add_page(self, key: str, widget: QWidget):
        self.pages[key] = widget
        self.stack.addWidget(widget)
        if len(self.pages) == 1:
            self.stack.setCurrentWidget(widget)

    def _reset_switch_widgets(self):
        """动画被中止后复位受影响页面：清除透明效果与位移，避免残留/错位。"""
        ws = self._switch_widgets or ()
        for w in ws:
            if w is not None:
                w.setGraphicsEffect(None)
                w.move(0, 0)
        self._switch_widgets = None

    def _switch_page(self, key: str, back: bool = False):
        for item in self.sidebar.nav_items:
            item.set_active(item.key == key)
        self._show_page(key, back=back)

    def _open_repo_detail(self, target):
        """从仓库页进入详情：侧栏高亮仍留在「仓库」。"""
        self.repo_detail.open_repo(target)
        for item in self.sidebar.nav_items:
            item.set_active(item.key == "sources")
        self._show_page("repo_detail")

    def _open_tool_feature(self, key: str):
        """从工具箱进入子功能：侧栏高亮仍留在「工具箱」。"""
        target = {"msix": "toolbox_msix", "tcp": "toolbox_tcp",
                  "github": "toolbox_github"}.get(key)
        if target is None:
            return
        for item in self.sidebar.nav_items:
            item.set_active(item.key == "toolbox")
        self._show_page(target)

    def _open_plugin_detail(self, entry: dict):
        """从插件列表进入详情：侧栏高亮仍留在「插件」。"""
        if self.plugin_detail is None:
            return
        self.plugin_detail.open(entry)
        for item in self.sidebar.nav_items:
            item.set_active(item.key == "plugins")
        self._show_page("plugins_detail")

    def _open_settings_section(self, cid: str):
        """从设置左栏进入某个分类：切到对应分类页，只对右侧内容区做局部过渡。

        与 AimPrint 的 set_page(page, region=...) 一致：每个分类是一张独立页面，
        左栏保持静止，右侧内容区整体滑出/滑入；侧栏高亮始终留在「设置」。
        """
        key = SETTINGS_PAGE_KEYS.get(cid)
        view = self.settings_views.get(cid)
        if key is None or view is None:
            return
        for item in self.sidebar.nav_items:
            item.set_active(item.key == "settings")
        if cid == "thanks":
            # 只在进入致谢页时才拉取贡献者名单与头像
            credits.start_fetch()
        self._show_page(key, region=view.content_rect)

    def _settings_select(self, section_id: str, key: str, animate: bool = True):
        for view in self.settings_views.values():
            view.select(section_id, key, animate)

    def _settings_hint(self, section_id: str, text: str):
        for view in self.settings_views.values():
            view.show_hint(section_id, text)

    def _show_page(self, key: str, back: bool = False, region=None):
        if key not in self.pages or self.stack.currentWidget() is self.pages[key]:
            return
        # 防抖：上一轮过渡仍在播放时（并非因中途停止而残留透明效果/位移），
        # 先中止并复位，再重新开启本轮过渡。
        if self._switch_anim is not None:
            self._switch_anim.stop()
            self._switch_anim = None
            self._reset_switch_widgets()
        if self._region_overlay is not None:
            self._drop_region_overlay(self._region_overlay)

        old = self.stack.currentWidget()
        new = self.pages[key]
        if region is not None:
            self._switch_region(old, new, region)
            return
        self._switch_widgets = [old, new]
        SHIFT = 30          # 滑移距离(px)，对齐 github.io 的温和幅度
        MS = 200            # 单段动画时长
        # 进入下一级时旧页左移、新页自右滑入；返回上级时方向相反
        dx = 1 if back else -1

        # ---- 阶段1：旧页向退出方向滑出并淡出 ----
        old_eff = QGraphicsOpacityEffect(old)
        old.setGraphicsEffect(old_eff)
        a1 = QVariantAnimation(old)
        a1.setDuration(MS)
        a1.setStartValue(0.0)
        a1.setEndValue(1.0)
        a1.setEasingCurve(QEasingCurve.OutCubic)

        def f1(t):
            old.move(int(dx * SHIFT * t), 0)
            old_eff.setOpacity(1.0 - t)
        a1.valueChanged.connect(f1)

        # ---- 阶段2：新页自另一侧滑入并淡入（旧页退场完成后开始）----
        def _play_in():
            new_eff = QGraphicsOpacityEffect(new)
            new.setGraphicsEffect(new_eff)
            new.move(-dx * SHIFT, 0)
            new_eff.setOpacity(0.0)
            self.stack.setCurrentWidget(new)
            a2 = QVariantAnimation(new)
            a2.setDuration(MS)
            a2.setStartValue(0.0)
            a2.setEndValue(1.0)
            a2.setEasingCurve(QEasingCurve.OutCubic)

            def f2(t):
                new.move(int(-dx * SHIFT * (1 - t)), 0)
                new_eff.setOpacity(t)

            def finish_a2():
                new.setGraphicsEffect(None)
                new.move(0, 0)
                if self._switch_anim is a2:
                    self._switch_anim = None
                    self._switch_widgets = None
            a2.valueChanged.connect(f2)
            a2.finished.connect(finish_a2)
            a2.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
            self._switch_anim = a2

        def finish_a1():
            old.setGraphicsEffect(None)
            old.move(0, 0)
            _play_in()
        a1.finished.connect(finish_a1)
        a1.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
        self._switch_anim = a1

    def _switch_region(self, current: QWidget, widget: QWidget, region):
        """局部过渡（AimPrint 同款）：只对 region 区域滑出滑入，其余部分直接换新页面。"""
        size = self.stack.size()
        if widget.size() != size:
            widget.resize(size)
        if current.size() != size:
            current.resize(size)
        # region 可调用对象依赖页面自身尺寸，必须在 resize 之后再取，
        # 否则新页仍停留在默认 640×480，过渡只盖住左上角一小块、底部被割裂。
        if callable(region):
            region = region()
        region = QRectF(region)
        if region.width() <= 0 or region.height() <= 0 or not self.isVisible():
            self.stack.setCurrentWidget(widget)
            return
        rect = region.toRect()
        old_shot = current.grab(rect)
        self.stack.setCurrentWidget(widget)
        widget.resize(size)
        new_shot = widget.grab(rect)
        overlay = _RegionTransition(
            region, old_shot, new_shot, -1,
            theme.st("content_bg", is_dark(self.stack)), self.stack)
        overlay.finished.connect(lambda ov=overlay: self._drop_region_overlay(ov))
        self._region_overlay = overlay
        overlay.show()
        overlay.raise_()
        overlay.start()

    def _drop_region_overlay(self, overlay):
        if self._region_overlay is overlay:
            self._region_overlay = None
        overlay.stop()
        overlay.hide()
        overlay.deleteLater()

    def set_style(self, key: str):
        # 状态与校验由 theme 模块负责，这里只执行 UI 层刷新
        if not theme.set_style(key):
            return
        QApplication.instance().setStyleSheet(apply_style())
        # 顶栏随风格切换：Win11 由系统原生标题栏承载，仅 macOS 使用自绘顶栏
        self._topdrag.setVisible(theme.is_mac())
        self.sidebar.apply_style()
        self.sidebar.header.apply_style()
        self._relayout_overlays()
        # 强制 Windows 重算非客户区，让原生标题栏在 mac 裁剪与 win 展示间即时切换
        _force_frame_recalc(self)
        # 最小尺寸贴合当前风格的实际客户区，见 _adapt_min_size 注释。
        # 必须等 frame 重算事件流处理完（geometry 还原为真实客户区）后再同步。
        QTimer.singleShot(0, self._adapt_min_size)
        # 全量重绘：侧栏、各内容页、红绿灯、设置卡
        for w in [self, self.sidebar, self.settings_page, self.stack] + list(self.pages.values()):
            w.update()
        if self.repo_page is not None:
            self.repo_page.apply_style()
        if self.sources_page is not None:
            self.sources_page.apply_style()
        if self.repo_detail is not None:
            self.repo_detail.apply_style()
        if self.tcp_page is not None:
            self.tcp_page.apply_style()
        if self.toolbox_page is not None:
            self.toolbox_page.update()
        if self.msix_page is not None:
            self.msix_page.apply_style()
        if self.ghdl_page is not None:
            self.ghdl_page.apply_style()
        if self.plugins_page is not None:
            self.plugins_page.apply_style()
        if self.plugin_detail is not None:
            self.plugin_detail.apply_style()
        if self.env_page is not None:
            self.env_page.apply_style()
        for b in self.sidebar.header.findChildren(TrafficLightButton):
            b.update()
        self._settings_select("style", key)

    def _on_settings_option(self, sid: str, key: str):
        # 外观偏好即时写回配置文件（键名与 theme 模块的模式名一致）
        if sid == "style":
            self.set_style(key)
            store.set_value("style", theme.style_name())
        elif sid == "theme":
            self.set_theme(key)
            store.set_value("theme", theme.theme_mode_name())
        elif sid == "sensitive":
            if self._sensitive_busy:
                return
            if key == "on":
                store.set_value("sensitive_verify", True)
                self._settings_select("sensitive", "on")
            else:
                self._disable_sensitive_guard()
        elif sid == "language":
            self.set_language(key)
        elif sid == "exit":
            store.set_value("exit_behavior", key)
            self._exit_to_tray = key == "tray"
            self._settings_select("exit", key)
        elif sid == "autostart":
            if self._autostart_worker is not None and self._autostart_worker.isRunning():
                return
            # 先把胶囊滑到点击档位；UAC 与 schtasks 交给后台线程，避免界面卡顿
            self._settings_select("autostart", key)
            worker = autostart.SetEnabledWorker(key == "on")
            self._autostart_worker = worker
            worker.done.connect(self._on_autostart_done)
            worker.finished.connect(self._on_autostart_finished)
            worker.start()

    def _on_autostart_done(self, ok: bool, actual_on: bool):
        """后台开关完成：按实际状态回写档位，失败时滑回并给行内提示。"""
        self._settings_select("autostart", "on" if actual_on else "off")
        if not ok:
            self._settings_hint(
                "autostart", tr("开机自启设置失败，请检查计划任务。"))

    def _on_autostart_finished(self):
        self._autostart_worker = None

    def set_language(self, key: str):
        """切换界面语言并立即刷新全部页面文案。"""
        i18n.set_language(key)
        self._retranslate()

    def _retranslate(self):
        self.sidebar.retranslate()
        for view in self.settings_views.values():
            view.retranslate()
        self._settings_select("language", i18n.mode())
        if self.home_page is not None:
            self.home_page.retranslate()
        if self.status_page is not None:
            self.status_page.retranslate()
        if self.env_page is not None:
            self.env_page.retranslate()
        if self.tcp_page is not None:
            self.tcp_page.retranslate()
        if self.toolbox_page is not None:
            self.toolbox_page.retranslate()
        if self.msix_page is not None:
            self.msix_page.retranslate()
        if self.ghdl_page is not None:
            self.ghdl_page.retranslate()
        if self.plugins_page is not None:
            self.plugins_page.retranslate()
        if self.plugin_detail is not None:
            self.plugin_detail.retranslate()
        if self._tray is not None:
            self._tray_show_action.setText(tr("显示主界面"))
            self._tray_quit_action.setText(tr("退出程序"))
        if self.repo_page is not None:
            self.repo_page.retranslate()
        if self.sources_page is not None:
            self.sources_page.retranslate()
        if self.repo_detail is not None:
            self.repo_detail.retranslate()
        self.stack.update()
        self.update()

    def _disable_sensitive_guard(self):
        """关闭敏感操作二次校验本身需要验证身份；不通过则保持开启。

        失败提示写在设置行内，不弹窗，避免再让用户点一次确认。
        """
        self._sensitive_busy = True

        def done(result):
            self._sensitive_busy = False
            if not result.ok:
                self._settings_hint(
                    "sensitive", tr("{msg}，保护保持开启", msg=result.message))
                return
            store.set_value("sensitive_verify", False)
            self._settings_select("sensitive", "off")

        self.repo_page.confirm(tr("Nkit：关闭敏感操作二次校验需要验证身份"), done)

    def set_theme(self, key: str):
        if not theme.set_theme(key):
            return
        QApplication.instance().setStyleSheet(apply_style())
        # 全量重绘：侧栏、各内容页、红绿灯、设置卡；深浅色不影响窗口框架，无须重算非客户区
        for w in [self, self.sidebar, self.settings_page, self.stack] + list(self.pages.values()):
            w.update()
        if self.repo_page is not None:
            self.repo_page.apply_style()
        if self.sources_page is not None:
            self.sources_page.apply_style()
        if self.repo_detail is not None:
            self.repo_detail.apply_style()
        if self.tcp_page is not None:
            self.tcp_page.apply_style()
        if self.toolbox_page is not None:
            self.toolbox_page.update()
        if self.msix_page is not None:
            self.msix_page.apply_style()
        if self.ghdl_page is not None:
            self.ghdl_page.apply_style()
        if self.plugins_page is not None:
            self.plugins_page.apply_style()
        if self.plugin_detail is not None:
            self.plugin_detail.apply_style()
        if self.env_page is not None:
            self.env_page.apply_style()
        for b in self.sidebar.header.findChildren(TrafficLightButton):
            b.update()
        self._settings_select("theme", key)

    def changeEvent(self, e):
        # 窗口失焦/回焦时同步红绿灯亮灰状态（macOS 行为）
        if e.type() == QEvent.WindowDeactivate:
            self.sidebar.header.set_window_active(False)
        elif e.type() == QEvent.WindowActivate:
            self.sidebar.header.set_window_active(True)
        elif e.type() == QEvent.WindowStateChange:
            self._sync_light_poll()
        elif (e.type() == QEvent.LocaleChange
              and i18n.mode() == i18n.LANG_SYSTEM
              and i18n.resolve(i18n.LANG_SYSTEM) != i18n.language()):
            # 跟随系统模式下，系统语言变化时立即热切换
            i18n.set_language(i18n.LANG_SYSTEM)
            self._retranslate()
        super().changeEvent(e)

    def _sync_light_poll(self):
        """最小化时暂停红绿灯悬停轮询、还原后恢复（仅 macOS 风格，最小化不可见无须轮询）"""
        if theme.is_win():
            return
        header = self.sidebar.header
        if self.isMinimized():
            header.stop_polling()
        else:
            header.start_polling()

    # ---------------- 托盘 / 通知 ----------------

    def _ensure_tray(self):
        """建立托盘图标（启动时即创建，设备通知与缩到托盘都靠它）；系统无托盘时返回 None。"""
        if self._tray is not None:
            return self._tray
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        icon = self.windowIcon()
        if icon.isNull():
            icon = QApplication.instance().windowIcon()
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(Config.APP_NAME)
        menu = QMenu()
        self._tray_show_action = menu.addAction(tr("显示主界面"))
        self._tray_show_action.triggered.connect(self.restore_from_tray)
        menu.addSeparator()
        self._tray_quit_action = menu.addAction(tr("退出程序"))
        self._tray_quit_action.triggered.connect(self._quit_app)
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self._tray = tray
        return tray

    def _on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.restore_from_tray()

    def _on_device_event(self, kind: str, info: dict):
        """下挂设备上下线：弹系统通知，标题写明方向，正文带设备名与 MAC。"""
        if store.get("tcp_device_notify", "on") != "on":
            return
        tray = self._ensure_tray()
        if tray is None:
            return
        name = info.get("name") or info.get("vendor") or tr("未知设备")
        tray.showMessage(tr("设备上线" if kind == "online" else "设备下线"),
                         " · ".join(p for p in (name, info.get("mac", "")) if p),
                         QSystemTrayIcon.Information, 6000)

    def start_in_tray(self):
        """开机自启时只驻留托盘、不弹主窗口；系统无托盘则退回显示窗口。"""
        if self._ensure_tray() is None:
            self.show()

    def restore_from_tray(self):
        """把主窗口调回前台；托盘单击与「重复启动本程序」都走这里。"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self):
        """从托盘菜单真正退出；压制线程会先恢复被压制的邻居记录。"""
        self._quitting = True
        self.close()

    def _on_traffic(self, idx: int):
        if idx == 0:
            self.close()                     # 原生关闭
        elif idx == 1:
            if self._zoom_anim:
                self._zoom_anim.stop()
            self.showMinimized()             # 原生最小化到任务栏动画
        else:
            self._toggle_zoom()              # 几何展开/收起动画

    def _toggle_zoom(self):
        if _WIN32:
            # 保留原生外壳 → 由 DWM 播放原生的最大化/还原动画
            if self.isMaximized():
                self.showNormal()
            else:
                self.showMaximized()
            return
        # 非 Windows 回退：自绘几何动画
        if self._zoomed:
            target = QRect(self._normal_geom) if self._normal_geom else self._fallback_rect()
            self._run_zoom(target, end_zoomed=False)
        else:
            self._normal_geom = self.frameGeometry()
            screen = QGuiApplication.screenAt(self._normal_geom.center()) or self.screen()
            self._run_zoom(screen.availableGeometry(), end_zoomed=True)

    def _fallback_rect(self):
        screen = self.screen()
        sg = screen.availableGeometry()
        w, h = min(1000, sg.width() - 60), min(680, sg.height() - 60)
        return QRect(sg.center().x() - w // 2, sg.center().y() - h // 2, w, h)

    def _run_zoom(self, target: QRect, end_zoomed: bool):
        if self._zoom_anim:
            self._zoom_anim.stop()
        # 最大化铺屏时去圆角，还原时恢复圆角
        set_native_round(self, not end_zoomed)
        anim = QVariantAnimation(self)
        anim.setDuration(ZOOM_MS)
        anim.setStartValue(self.geometry())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.valueChanged.connect(self.setGeometry)
        anim.finished.connect(lambda: self._finish_zoom(anim, end_zoomed, target))
        anim.start()
        self._zoom_anim = anim

    def _finish_zoom(self, anim, end_zoomed: bool, target: QRect):
        if anim is not self._zoom_anim:
            return
        self.setGeometry(target)
        self._zoomed = end_zoomed
        QTimer.singleShot(0, lambda: set_native_round(self, not self._zoomed))

    def resizeEvent(self, e):
        self._relayout_overlays()
        super().resizeEvent(e)

    def _relayout_overlays(self):
        """按当前风格摆放顶层覆盖控件（仅 macOS 拖拽条；Win11 用系统原生标题栏）"""
        if theme.is_mac():
            self._topdrag.setGeometry(
                self.sidebar.width(), 0, self.width() - self.sidebar.width(), bar_h())
            self._topdrag.raise_()

    def _adapt_min_size(self):
        """随风格把最小尺寸同步到当前实际客户区。

        保持外框不变时，Win11 原生标题栏/边框会占去一部分客户区；若仍按 macOS
        的全尺寸下限，Qt 会在拖拽/移动时把窗口按旧的最小尺寸重新撑大，导致底部
        多出一截。因此切换到带原生标题栏的风格后，按 Qt 已还原的真实客户区重申
        下限；切回 macOS 再恢复默认。
        """
        if theme.is_win():
            g = self.normalGeometry() if self.isMaximized() else self.geometry()
            self.setMinimumSize(max(1, g.width()), max(1, g.height()))
        else:
            self.setMinimumSize(_DEF_MIN_W, _DEF_MIN_H)

    def closeEvent(self, e):
        # 按「退出时行为」处理关闭键：缩到托盘时只隐藏窗口，压制继续在后台跑
        if self._exit_to_tray and not self._quitting and self._ensure_tray() is not None:
            e.ignore()
            self.hide()
            if not self._tray_hinted:
                self._tray_hinted = True
                self._tray.showMessage(Config.APP_NAME,
                                       tr("程序已最小化到托盘，压制仍在后台运行。"))
            return
        # 退出前收敛后台扫描/验证/压制线程，避免 QThread 在运行中被销毁
        if self._autostart_worker is not None:
            self._autostart_worker.wait(2000)
        if self.tcp_page is not None:
            self.tcp_page.shutdown()
        if self.msix_page is not None:
            self.msix_page.shutdown()
        if self.plugins_page is not None:
            self.plugins_page.shutdown()
        if self.plugin_detail is not None:
            self.plugin_detail.shutdown()
        if self.repo_page is not None:
            self.repo_page.shutdown()
        monitor_service().shutdown()
        self.repo_detail.shutdown()
        scan_service().shutdown()
        if self._tray is not None:
            self._tray.hide()
        super().closeEvent(e)
        app = QApplication.instance()
        if app is not None:
            app.quit()


def apply_style(dark: bool = None):
    """应用当前界面风格的 QSS（文字颜色取自风格注册表 + 系统主题）"""
    if dark is None:
        ov = theme.dark_override()
        if ov is not None:
            dark = ov
        else:
            app = QApplication.instance()
            dark = app.palette().color(QPalette.ColorRole.Window).lightness() < 128
    title_col = theme.st("title_text", dark).name()
    sub_col = theme.st("sub_text", dark).name()
    section_col = theme.st("section_text", dark).name()
    return f"""
    QWidget {{ font-family: "Microsoft YaHei UI"; color: {title_col}; }}
    #TitleLabel {{ font-size: 12px; color: {sub_col}; background: transparent; border: none; }}
    #SectionLabel {{ font-size: 10px; color: {section_col}; background: transparent; }}
    """