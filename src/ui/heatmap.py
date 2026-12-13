"""
提交热力图
GitHub 风格的年历方格：一格一天，一列一周（周日起），格色按当天提交数分五档。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import calendar
import datetime as dt

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..core import theme
from ..core.i18n import is_english, tr

_WEEKS = 53                 # 一年 53 列，最后一列是本周
_GAP = 3.0                  # 格间距，格子 = 列距 − 间距
_LABEL_W = 24.0             # 左侧「一 / 三 / 五」标签列
_HEAD_H = 18.0              # 顶部摘要行
_MONTH_H = 13.0             # 月份标签行
_MAX_PITCH = 13.0           # 列距上限（宽窗口下不再把格子拉大）
_MIN_CELL = 4.0

_TIP_MAX_W = 360.0          # 浮层卡片宽度上限
_TIP_PAD = 9.0

_LEVELS = (0.26, 0.46, 0.70, 1.0)      # 四档强度，0 档是空格底色


def _blend(a: QColor, b: QColor, t: float) -> QColor:
    """a → b 按 t 线性混合（忽略 alpha，只在实色上用）。"""
    return QColor(round(a.red() + (b.red() - a.red()) * t),
                  round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def _last_sunday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=(day.weekday() + 1) % 7)


def window_start(today: dt.date | None = None) -> dt.date:
    """热力图第一格（53 周前那个周日），统计起点也用它。"""
    return _last_sunday(today or dt.date.today()) - dt.timedelta(weeks=_WEEKS - 1)


def _month_label(day: dt.date) -> str:
    return calendar.month_abbr[day.month] if is_english() else f"{day.month}月"


def _day_label(day: dt.date) -> str:
    if is_english():
        return f"{calendar.month_abbr[day.month]} {day.day}"
    return f"{day.month}月{day.day}日"


def bubble_rows(heat, day: dt.date) -> tuple[str, list[tuple[str, int]]]:
    """悬停气泡的内容：标题（日期与次数）+ 当天各仓库的（名称, 次数）。"""
    count = heat.count(day) if heat is not None else 0
    if count:
        title = _day_label(day) + " · " + tr("{count} 次提交", count=count)
    else:
        title = _day_label(day) + " · " + tr("无提交")
    return title, (heat.repos_on(day) if heat is not None else [])


def bubble_layout(heat, day: dt.date, room: float, line_h: float) -> tuple[str, list, int]:
    """按可用高度决定气泡显示哪些行：标题 + 若干仓库行 + 省略数。

    仓库一律竖排（一行一个），所以装不下必须裁：裁掉的行汇总成「+N」，
    而不是把名字硬挤成一行——挤成一行时后面几个根本看不见。
    """
    title, repos = bubble_rows(heat, day)
    max_rows = max(1, int((room - 7) // line_h))     # 含标题行
    rows = repos[:max_rows - 1]
    extra = len(repos) - len(rows)
    if extra > 0 and max_rows >= 2:
        # 末行留给「+N」，再少显示一个仓库
        rows = repos[:max_rows - 2]
        extra = len(repos) - len(rows)
    return title, rows, extra


class ContribTip(QWidget):
    """悬停详情卡：标题一行、仓库一行一个、次数右对齐。

    画在父级控件上而不是热力图里——热力图只有一百来像素高，
    仓库多的日子在它自己身上怎么排都会被裁掉。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # 卡片只是看的，别挡住鼠标，否则悬停会一直闪
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._title = ""
        self._rows: list[tuple[str, int]] = []
        self._extra = 0
        self.hide()

    def set_content(self, title: str, rows, extra: int):
        self._title = title
        self._rows = list(rows)
        self._extra = extra
        self.resize(self.size_for())
        self.update()

    def _font(self) -> QFont:
        f = QFont(self.font())
        f.setPointSize(8)
        return f

    def size_for(self) -> QSize:
        fm = QFontMetrics(self._font())
        line_h = fm.height() + 1
        texts = [self._title] + [name for name, _ in self._rows]
        if self._extra:
            texts.append(f"+{self._extra}")
        name_w = max(fm.horizontalAdvance(t) for t in texts)
        num_w = max([fm.horizontalAdvance(str(n)) for _, n in self._rows] or [0])
        w = name_w + 2 * _TIP_PAD + (8 + num_w if self._rows else 0)
        h = line_h * (1 + len(self._rows) + (1 if self._extra else 0)) + 7
        return QSize(int(min(_TIP_MAX_W, w)), int(h))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = theme.is_dark(self)
        body = QRectF(self.rect()).adjusted(0, 0, -1, -2)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40 if dark else 26))
        p.drawRoundedRect(body.adjusted(0, 1, 0, 2), 6, 6)

        outline = QColor(theme.st("accent", dark))
        outline.setAlpha(90)
        p.setPen(QPen(outline, 1))
        p.setBrush(QColor("#343841") if dark else QColor("#ffffff"))
        p.drawRoundedRect(body, 6, 6)

        f = self._font()
        fm = QFontMetrics(f)
        line_h = fm.height() + 1
        num_w = max([fm.horizontalAdvance(str(n)) for _, n in self._rows] or [0])
        sub_color = _blend(theme.st("sub_text", dark), theme.st("title_text", dark), 0.35)
        p.setFont(f)
        ty = 3.5
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(_TIP_PAD, ty, body.width() - 2 * _TIP_PAD, line_h),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(self._title, Qt.ElideRight,
                                 int(body.width() - 2 * _TIP_PAD)))
        ty += line_h
        name_box = body.width() - 2 * _TIP_PAD - num_w - 8
        for name, count in self._rows:
            p.setPen(sub_color)
            p.drawText(QRectF(_TIP_PAD, ty, name_box, line_h),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(name, Qt.ElideRight, int(name_box)))
            p.setPen(theme.st("placeholder", dark))
            p.drawText(QRectF(body.width() - _TIP_PAD - num_w, ty, num_w, line_h),
                       Qt.AlignRight | Qt.AlignVCenter, str(count))
            ty += line_h
        if self._extra:
            p.setPen(theme.st("placeholder", dark))
            p.drawText(QRectF(_TIP_PAD, ty, body.width() - 2 * _TIP_PAD, line_h),
                       Qt.AlignLeft | Qt.AlignVCenter, f"+{self._extra}")
        p.end()


class ContributionMap(QWidget):
    """年历式提交热力图；只有悬停交互，数据由工作台推进来。"""

    hover = Signal(object)          # 悬停到某天（date）或移出（None）

    def __init__(self, parent=None):
        super().__init__(parent)
        self._heat = None
        self._hover: dt.date | None = None
        self._start = window_start()
        self.setMouseTracking(True)

    # ---------------- 数据与几何 ----------------

    def set_heat(self, heat):
        self._heat = heat
        self._start = window_start()
        self.update()

    def heat(self):
        return self._heat

    def start_date(self) -> dt.date:
        return window_start()

    def pitch(self) -> float:
        avail = max(0.0, self.width() - _LABEL_W - 2)
        return min(_MAX_PITCH, avail / _WEEKS) if avail else _MAX_PITCH

    def cell_size(self) -> float:
        return max(_MIN_CELL, self.pitch() - _GAP)

    def preferred_height(self, width: float | None = None) -> float:
        """给定宽度下的自然高度：摘要行 + 月份行 + 七行格子。"""
        w = self.width() if width is None else width
        avail = max(0.0, w - _LABEL_W - 2)
        pitch = min(_MAX_PITCH, avail / _WEEKS) if avail else _MAX_PITCH
        return _HEAD_H + _MONTH_H + 7 * pitch

    def _grid_top(self) -> float:
        return _HEAD_H + _MONTH_H

    def day_rect(self, day: dt.date) -> QRectF:
        """某天的格子；窗口外和未来的日子没有格子，返回空矩形。"""
        offset = (day - self._start).days
        if offset < 0 or day > dt.date.today():
            return QRectF()
        col, row = divmod(offset, 7)
        if col >= _WEEKS:
            return QRectF()
        pitch, cell = self.pitch(), self.cell_size()
        return QRectF(_LABEL_W + col * pitch, self._grid_top() + row * pitch,
                      cell, cell)

    def day_at(self, pos) -> dt.date | None:
        pitch, cell = self.pitch(), self.cell_size()
        if pos.x() < _LABEL_W or pos.y() < self._grid_top() or pitch <= 0:
            return None
        col = int((pos.x() - _LABEL_W) // pitch)
        row = int((pos.y() - self._grid_top()) // pitch)
        if not (0 <= col < _WEEKS and 0 <= row < 7):
            return None
        day = self._start + dt.timedelta(days=col * 7 + row)
        if day > dt.date.today():
            return None
        return day if self.day_rect(day).adjusted(-1, -1, 1, 1).contains(pos) else None

    # ---------------- 交互 ----------------

    def mouseMoveEvent(self, e):
        day = self.day_at(e.position())
        if day != self._hover:
            self._hover = day
            self.update()
            self.hover.emit(day)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.update()
            self.hover.emit(None)
        super().leaveEvent(e)

    # ---------------- 绘制 ----------------

    def _colors(self, dark: bool) -> list[QColor]:
        base = theme.st("content_bg", dark)
        # 空格子只是「底纹」，不能抢眼：往次要文字色偏一点点，浅深两套都成立
        empty = _blend(base, theme.st("sub_text", dark), 0.14)
        accent = theme.st("accent", dark)
        return [empty] + [_blend(empty, accent, t) for t in _LEVELS]

    def _level(self, count: int) -> int:
        if count <= 0:
            return 0
        if count == 1:
            return 1
        if count <= 3:
            return 2
        if count <= 6:
            return 3
        return 4

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = theme.is_dark(self)
        colors = self._colors(dark)
        pitch, cell = self.pitch(), self.cell_size()
        heat = self._heat
        today = dt.date.today()

        self._paint_summary(p, dark, 0, heat)

        # 月份标签：每列取周日那天，月份变了才写，贴右缘的省略
        mf = QFont(self.font())
        mf.setPointSize(8)
        p.setFont(mf)
        p.setPen(theme.st("placeholder", dark))
        fm = QFontMetrics(mf)
        last_right = -1e9
        prev_month = None
        for col in range(_WEEKS):
            sunday = self._start + dt.timedelta(days=col * 7)
            if sunday.month == prev_month:
                continue
            prev_month = sunday.month
            x = _LABEL_W + col * pitch
            label = _month_label(sunday)
            advance = fm.horizontalAdvance(label)
            if x - last_right < 6 or x + advance > self.width() - 2:
                continue
            p.drawText(QRectF(x, _HEAD_H - 2, advance + 4, 13),
                       Qt.AlignLeft | Qt.AlignVCenter, label)
            last_right = x + advance

        # 左侧周标签只标一/三/五，标满七天会挤
        wf = QFont(self.font())
        wf.setPointSize(8)
        p.setFont(wf)
        p.setPen(theme.st("placeholder", dark))
        wfm = QFontMetrics(wf)
        for row, text in ((1, "一"), (3, "三"), (5, "五")):
            label = ("Mon", "Wed", "Fri")[row // 2] if is_english() else text
            p.drawText(QRectF(0, self._grid_top() + row * pitch,
                              _LABEL_W - 6, cell + 2),
                       Qt.AlignRight | Qt.AlignVCenter, label)

        # 格子
        p.setPen(Qt.NoPen)
        for col in range(_WEEKS):
            for row in range(7):
                day = self._start + dt.timedelta(days=col * 7 + row)
                if day > today:                 # 未来还没发生的日子留空
                    continue
                count = heat.count(day) if heat is not None else 0
                p.setBrush(colors[self._level(count)])
                r = QRectF(_LABEL_W + col * pitch, self._grid_top() + row * pitch,
                           cell, cell)
                p.drawRoundedRect(r, 2, 2)

        # 悬停详情由工作台的浮层卡片绘制，热力图自己只负责报告「悬停到哪天」
        p.end()

    def _paint_summary(self, p: QPainter, dark: bool, _top: float, heat):
        """左「提交活动」+ 摘要，右「少 ▢▢▢▢ 多」。"""
        # 图例先量宽度，正文才知道自己能被挤到哪
        lf = QFont(self.font())
        lf.setPointSize(8)
        lfm = QFontMetrics(lf)
        swatch, gap = 8.0, 3.0
        head, tail = tr("少"), tr("多")
        legend_w = (lfm.horizontalAdvance(head) + lfm.horizontalAdvance(tail)
                    + 5 * swatch + 4 * gap + 12)

        tf = QFont(self.font())
        tf.setPointSize(9)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("section_text", dark))
        title = tr("提交活动")
        p.drawText(QRectF(0, 0, self.width(), _HEAD_H),
                   Qt.AlignLeft | Qt.AlignVCenter, title)

        sf = QFont(self.font())
        sf.setPointSize(9)
        x = QFontMetrics(tf).horizontalAdvance(title) + 10
        avail = self.width() - x - legend_w - 10
        if avail > 40:
            if heat is None:
                text = tr("正在统计提交…")
            else:
                text = tr("近一年 {total} 次提交 · {active} 天有提交",
                          total=heat.total, active=heat.active)
                if heat.streak > 0:
                    text += " · " + tr("连续 {days} 天", days=heat.streak)
            p.setFont(sf)
            p.setPen(theme.st("sub_text", dark))
            p.drawText(QRectF(x, 0, avail, _HEAD_H), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(sf).elidedText(text, Qt.ElideRight, int(avail)))

        x = self.width() - legend_w + 2
        colors = self._colors(dark)
        p.setFont(lf)
        p.setPen(theme.st("placeholder", dark))
        p.drawText(QRectF(x, 0, lfm.horizontalAdvance(head) + 2, _HEAD_H),
                   Qt.AlignLeft | Qt.AlignVCenter, head)
        x += lfm.horizontalAdvance(head) + 6
        p.setPen(Qt.NoPen)
        for i, color in enumerate(colors):
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x + i * (swatch + gap), (_HEAD_H - swatch) / 2,
                                     swatch, swatch), 1.5, 1.5)
        x += 5 * swatch + 4 * gap + 6
        p.setPen(theme.st("placeholder", dark))
        p.drawText(QRectF(x, 0, lfm.horizontalAdvance(tail) + 2, _HEAD_H),
                   Qt.AlignLeft | Qt.AlignVCenter, tail)

