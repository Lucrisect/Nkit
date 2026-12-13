"""
环境页
包管理器的全局配置：目前为 pip 镜像源，选中即写盘生效。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..core import pipsrc, theme
from ..core.i18n import tr
from .segment import SegmentControl

_GREEN = QColor("#2fb95a")
_RED = QColor("#e5534b")
_ORANGE = QColor("#d99036")

_TITLE_PT, _SUB_PT = 18, 10
_LEFT = 30
_GROUP_TOP = 102           # 与「配置」页同一基线
_TITLE_H = 24              # 分组标题行
_SEG_GAP = 8               # 标题与分段胶囊之间
_ROW_H = 38                # 只读键值行
_LABEL_W = 104             # 键值行的标签列

_PUBLIC_INDEX = "https://pypi.org/simple"


class EnvPage(QWidget):
    """环境页：分组标题 + 右侧分段胶囊 + 键值行，沿用设置页的控件语言。

    不套边框卡片：一块「pip 镜像源」分组，右侧与设置页同一个分段胶囊，
    下面两行只读信息（当前地址、配置文件位置），提示写在末尾。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._key = pipsrc.DEFAULT_KEY
        self._url = ""
        self._notice: tuple[str, QColor] | None = None
        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._clear_notice)

        self.seg = SegmentControl(self)
        for item in pipsrc.MIRRORS:
            self.seg.add_segment(item.key, tr(item.label))
        self.seg.valueChanged.connect(self._apply)

    # ---------- 生命周期 ----------
    def showEvent(self, e):
        super().showEvent(e)
        self._load()
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place_segments()

    def apply_style(self):
        self.seg.update()
        self.update()

    def retranslate(self):
        self.seg.set_segments([(m.key, tr(m.label)) for m in pipsrc.MIRRORS])
        self._place_segments()
        self.update()

    # ---------- 布局 ----------
    def _content_w(self) -> float:
        return max(0.0, self.width() - 2 * _LEFT)

    def _seg_top(self) -> float:
        return _GROUP_TOP + _TITLE_H + _SEG_GAP

    def _place_segments(self):
        # 六个档位较宽，独占一行放在标题下方，避免与标题挤在同一行
        self.seg.move(_LEFT + 2, int(self._seg_top()))

    def _line_y(self) -> float:
        """分组细线：在分段胶囊下方留出 16px。"""
        return self._seg_top() + self.seg.height() + 16

    def _fact_rows(self) -> list[tuple[str, str, QRectF]]:
        y = self._line_y() + 12
        out = []
        for label, value in self._facts():
            out.append((label, value, QRectF(_LEFT, y, self._content_w(), _ROW_H)))
            y += _ROW_H
        return out

    def _facts(self) -> list[tuple[str, str]]:
        suffix = "" if self._url else tr("（官方默认）")
        return [
            (tr("当前 index-url"), (self._url or _PUBLIC_INDEX) + suffix),
            (tr("写入位置"), str(pipsrc.config_path())),
        ]

    # ---------- 绘制 ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = theme.is_dark(self)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        left, top, w = _LEFT, 28, self._content_w()
        f = QFont(self.font())
        f.setPointSize(_TITLE_PT)
        f.setBold(True)
        p.setFont(f)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(left, top, w, 30), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(f).elidedText(tr("环境"), Qt.ElideRight, int(w)))

        f.setPointSize(_SUB_PT)
        f.setBold(False)
        p.setFont(f)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(left, top + 34, w, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(f).elidedText(
                       tr("包管理器与开发工具的全局配置，选择后立即生效"),
                       Qt.ElideRight, int(w)))

        gf = QFont(self.font())
        gf.setPointSize(11)
        gf.setBold(True)
        p.setFont(gf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(left + 2, _GROUP_TOP, w - 2, _TITLE_H),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(gf).elidedText(tr("pip 镜像源"), Qt.ElideRight,
                                               int(w - 2)))

        line_y = self._line_y()
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(QPointF(left, line_y), QPointF(left + w, line_y))

        lf = QFont(self.font())
        lf.setPointSize(10)
        vf = QFont(lf)
        for label, value, rect in self._fact_rows():
            p.setFont(lf)
            p.setPen(theme.st("sub_text", dark))
            p.drawText(QRectF(rect.left() + 2, rect.top(), _LABEL_W, rect.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, label)
            p.setFont(vf)
            p.setPen(theme.st("title_text", dark))
            vr = QRectF(rect.left() + _LABEL_W + 10, rect.top(),
                        rect.width() - _LABEL_W - 10, rect.height())
            p.drawText(vr, Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(vf).elidedText(value, Qt.ElideMiddle,
                                                   int(vr.width())))

        hint, color = self._hint(dark)
        rows_bottom = line_y + 12 + _ROW_H * len(self._facts())
        hint_rect = QRectF(left + 2, rows_bottom + 6, w - 4, 20)
        hf = QFont(self.font())
        hf.setPointSize(9)
        p.setFont(hf)
        p.setPen(color)
        p.drawText(hint_rect, Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(hf).elidedText(hint, Qt.ElideRight,
                                               int(hint_rect.width())))
        p.end()

    def _hint(self, dark: bool) -> tuple[str, QColor]:
        if self._notice is not None:
            return self._notice
        if pipsrc.env_override():
            return (tr("环境变量 PIP_INDEX_URL 正在覆盖配置，切换不会生效"), _ORANGE)
        if not self._key:
            return (tr("当前是自定义源，未被内置选项覆盖"), theme.st("placeholder", dark))
        return (tr("选择后立即写入配置文件，新开的 pip 命令即刻生效"),
                theme.st("placeholder", dark))

    # ---------- pip 源 ----------
    def _load(self):
        """从 pip 配置文件读回当前源；不在内置列表里时清空选中。"""
        self._key = pipsrc.current()
        self._url = pipsrc.configured_url()
        self.seg.set_value(self._key, animate=False)

    def _apply(self, key: str):
        """选中即写盘：成功留着新档位，失败滑回原档位并提示。"""
        if key == self._key:
            return
        if not pipsrc.apply(key):
            self.seg.set_value(self._key, animate=False)
            self._show_notice(tr("写入失败，请检查配置文件是否可写"), _RED)
            return
        self._load()
        item = pipsrc.mirror(key)
        if item is not None and item.url:
            self._show_notice(
                tr("已切换到{label}源，新开的 pip 命令即刻生效", label=tr(item.label)),
                _GREEN)
        else:
            self._show_notice(tr("已恢复官方默认源"), _GREEN)

    def _show_notice(self, text: str, color: QColor):
        self._notice = (text, color)
        self._notice_timer.start(2600)
        self.update()

    def _clear_notice(self):
        self._notice = None
        self.update()
