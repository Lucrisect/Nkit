"""
工具箱页
工具入口列表与 MSIX、TCP 压制子页。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor, QFont, QKeySequence, QPainter, QPainterPath, QPalette, QPen, QShortcut,
)
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..core import msix_icon, theme
from ..core.i18n import tr
from .repo_detail import MiniButton
from .tcp_page import _PillButton, _UnderlineInput

_PAD = 30
_HEADER_H = 72
_SECTION_TOP = 102     # 分组标题基线（与「配置」「环境」页一致）
_SECTION_H = 24        # 标题行高
_SECTION_GAP = 12      # 细线到首行的间距


def _is_dark(widget: QWidget) -> bool:
    """优先使用设置里的深浅色，跟随系统时看顶层窗口调色板。"""
    ov = theme.dark_override()
    if ov is not None:
        return ov
    top = widget.window() or widget
    return top.palette().color(QPalette.ColorRole.Window).lightness() < 128


def _panel_rect(widget: QWidget) -> QRectF:
    """内容面板：与其它内容页一致的标题区留白。"""
    return QRectF(_PAD, 100, max(0, widget.width() - _PAD * 2),
                  max(0, widget.height() - 128))


class _FeatureRow(QWidget):
    """工具箱里的一行功能入口：图标、名称、说明与右侧箭头。"""

    activated = Signal()
    H = 76

    def __init__(self, title: str, desc: str, icon: str = "image", parent=None):
        super().__init__(parent)
        self.title = title
        self.desc = desc
        self.icon = icon
        self._hover = False
        self.setFixedHeight(self.H)
        self.setCursor(Qt.PointingHandCursor)

    def retranslate(self, title: str, desc: str):
        self.title, self.desc = title, desc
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
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.activated.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        accent = theme.st("accent", dark)
        w, h = self.width(), self.height()

        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.st("nav_hover", dark))
            p.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)

        # 图标底：强调色的淡色方块，内部按工具类型画图形
        box = QRectF(2, (h - 34) / 2, 34, 34)
        bg = QColor(accent)
        bg.setAlpha(28 if dark else 20)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(box, 8, 8)

        cx, cy = box.center().x(), box.center().y()
        p.setPen(QPen(accent, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if self.icon == "block":
            # 圆圈加斜杠：压制/阻断
            p.drawEllipse(QPointF(cx, cy), 6.8, 6.8)
            p.drawLine(QPointF(cx - 4.8, cy - 4.8), QPointF(cx + 4.8, cy + 4.8))
        else:
            # 图片：用于 MSIX 图标生成的源图
            r = QRectF(cx - 8, cy - 6, 16, 12)
            p.drawRoundedRect(r, 2.5, 2.5)
            mountain = QPainterPath()
            mountain.moveTo(r.left() + 2.4, r.bottom() - 2.6)
            mountain.lineTo(cx - 2.0, cy - 1.0)
            mountain.lineTo(cx + 1.6, r.bottom() - 4.2)
            mountain.lineTo(cx + 4.2, r.bottom() - 6.0)
            p.drawPath(mountain)
            p.drawEllipse(QPointF(r.right() - 4.6, r.top() + 3.8), 1.4, 1.4)

        # 名称与说明
        tf = QFont(self.font())
        tf.setPointSize(11)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(50, 14, w - 96, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   self.title)
        df = QFont(self.font())
        df.setPointSize(9)
        p.setFont(df)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(50, 38, w - 96, 20), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.desc, Qt.ElideRight,
                                              int(w - 96)))

        # 右侧箭头
        cx, cy = w - 26, h / 2
        p.setPen(QPen(theme.st("sub_text", dark), 1.5,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QRectF(cx - 2, cy - 4, 0, 0).topLeft(),
                        QRectF(cx + 2, cy, 0, 0).topLeft(),
                        QRectF(cx - 2, cy + 4, 0, 0).topLeft()])
        p.end()


class ToolboxPage(QWidget):
    """工具箱：列出可用的小工具，点击进入对应功能页。"""

    feature_requested = Signal(str)
    ROW_GAP = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = tr("工具箱")
        self.subtitle = tr("拓展功能集合，选一个工具开始")
        self._rows = [
            _FeatureRow(tr("MSIX 图标生成"),
                        tr("拖入一张 PNG，一次生成 40 张 MSIX 打包图标"),
                        "image", self),
            _FeatureRow(tr("TCP 压制"),
                        tr("阻断指定设备经本机热点上网"), "block", self),
        ]
        self._rows[0].activated.connect(lambda: self.feature_requested.emit("msix"))
        self._rows[1].activated.connect(lambda: self.feature_requested.emit("tcp"))

    def resizeEvent(self, e):
        x = _PAD + 2
        y = _SECTION_TOP + _SECTION_H + _SECTION_GAP
        w = max(0, self.width() - 2 * _PAD - 4)
        for row in self._rows:
            row.setGeometry(x, y, w, _FeatureRow.H)
            y += _FeatureRow.H + self.ROW_GAP
        super().resizeEvent(e)

    def retranslate(self):
        self.title = tr("工具箱")
        self.subtitle = tr("拓展功能集合，选一个工具开始")
        self._rows[0].retranslate(
            tr("MSIX 图标生成"),
            tr("拖入一张 PNG，一次生成 40 张 MSIX 打包图标"))
        self._rows[1].retranslate(
            tr("TCP 压制"),
            tr("阻断指定设备经本机热点上网"))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        w = max(0, self.width() - 2 * _PAD)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(_PAD, 28, w, 30), Qt.AlignVCenter | Qt.AlignLeft,
                   self.title)
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(_PAD, 62, w, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   self.subtitle)

        # 分组标题 + 细分隔线，与「配置」「环境」页同一套版式
        gf = QFont(self.font())
        gf.setPointSize(11)
        gf.setBold(True)
        p.setFont(gf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(_PAD + 2, _SECTION_TOP, w - 2, _SECTION_H),
                   Qt.AlignLeft | Qt.AlignVCenter, tr("可用工具"))
        line_y = _SECTION_TOP + _SECTION_H
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(QPointF(_PAD, line_y), QPointF(_PAD + w, line_y))
        p.end()


class _DropArea(QWidget):
    """拖拽或点击选择 PNG 源图；虚线框随主题与悬停状态变化。"""

    selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image_path: str | None = None
        self._hover = False
        self._drop_hot = False
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(150)

    def reset(self):
        self.image_path = None
        self.update()

    def set_image(self, path: str) -> bool:
        """只接受 PNG；返回是否设置成功。"""
        if not path.lower().endswith(".png"):
            return False
        self.image_path = path
        self.update()
        self.selected.emit(path)
        return True

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if any(u.toLocalFile().lower().endswith(".png") for u in urls):
            e.acceptProposedAction()
            self._drop_hot = True
            self.update()

    def dragLeaveEvent(self, e):
        self._drop_hot = False
        self.update()

    def dropEvent(self, e):
        self._drop_hot = False
        for url in e.mimeData().urls():
            if self.set_image(url.toLocalFile()):
                e.acceptProposedAction()
                break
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
        if e.button() == Qt.LeftButton:
            path, _ = QFileDialog.getOpenFileName(
                self, tr("选择 PNG 图片"), "", "PNG (*.png)")
            if path:
                self.set_image(path)
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        accent = theme.st("accent", dark)
        hot = self._drop_hot or self._hover
        border = accent if hot else theme.st("panel_border", dark)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)

        if hot:
            bg = QColor(accent)
            bg.setAlpha(18 if dark else 12)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r, 8, 8)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(border, 1.4, Qt.DashLine))
        p.drawRoundedRect(r, 8, 8)

        if self.image_path:
            tf = QFont(self.font())
            tf.setPointSize(11)
            p.setFont(tf)
            p.setPen(accent)
            p.drawText(self.rect().adjusted(20, 0, -20, -12), Qt.AlignCenter,
                       tr("已选择: {name}", name=Path(self.image_path).name))
            sf = QFont(self.font())
            sf.setPointSize(9)
            p.setFont(sf)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(self.rect().adjusted(20, 24, -20, 0), Qt.AlignCenter,
                       tr("点击或拖入可更换图片"))
        else:
            tf = QFont(self.font())
            tf.setPointSize(11)
            p.setFont(tf)
            p.setPen(theme.st("title_text", dark))
            p.drawText(self.rect().adjusted(20, 0, -20, -12), Qt.AlignCenter,
                       tr("拖拽 PNG 图片到此处"))
            sf = QFont(self.font())
            sf.setPointSize(9)
            p.setFont(sf)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(self.rect().adjusted(20, 24, -20, 0), Qt.AlignCenter,
                       tr("也可以点击选择图片"))
        p.end()


class MsixIconPage(QWidget):
    """MSIX 图标生成：选图、填前缀、选目录，后台生成 40 张图标。"""

    back_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = tr("MSIX 图标生成")
        self.subtitle = tr("按商店打包规范生成全套尺寸图标")
        self._worker: msix_icon.IconWorker | None = None
        self._status_key = "等待中…"
        self._status_kw: dict = {}
        self._status_kind = "idle"

        self._back = MiniButton(tr("返回"), parent=self)
        self._back.clicked.connect(self.back_requested)

        self._host = QWidget(self)
        self._host.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(self._host)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(10)
        self._drop = _DropArea(self._host)
        self._drop.selected.connect(self._on_image_selected)
        self._clear = MiniButton(tr("清除"), parent=self._host)
        self._clear.clicked.connect(self._on_clear)
        top.addWidget(self._drop, 1)
        top.addWidget(self._clear, 0, Qt.AlignTop)
        lay.addLayout(top, 1)

        self._tip = QLabel(tr("提示：选择较大尺寸的源图片效果最佳"), self._host)
        self._tip.setAlignment(Qt.AlignCenter)
        lay.addWidget(self._tip)

        name_row = QHBoxLayout()
        name_row.setSpacing(10)
        self._name_label = QLabel(tr("文件名前缀"), self._host)
        self._name = _UnderlineInput(self._host)
        self._name.setPlaceholderText(tr("如: myapp"))
        self._name.textEdited.connect(self._on_name_edited)
        name_row.addWidget(self._name_label, 0)
        name_row.addWidget(self._name, 1)
        lay.addLayout(name_row)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        self._save = _PillButton(tr("选择保存位置并生成图标"), primary=True, parent=self._host)
        self._save.clicked.connect(self._choose_output)
        self._status = QLabel(self._host)
        self._status.setFixedHeight(20)
        bottom.addWidget(self._save, 0, Qt.AlignVCenter)
        bottom.addSpacing(8)
        bottom.addWidget(self._status, 1, Qt.AlignVCenter)
        lay.addLayout(bottom)

        self._esc = QShortcut(QKeySequence("Escape"), self)
        self._esc.setContext(Qt.WindowShortcut)
        self._esc.activated.connect(self.back_requested)

        self.apply_style()
        self._render_status()
        self._sync_save()

    # ---------------- 主题 / 布局 ----------------

    def apply_style(self):
        """把主题色写进标签与输入框；自绘部分在重绘时自动取色。"""
        dark = _is_dark(self)
        sub = theme.st("sub_text", dark).name()
        title = theme.st("title_text", dark).name()
        self._tip.setStyleSheet(
            f"QLabel {{ color: {sub}; font-size: 9pt; background: transparent; }}")
        self._name_label.setStyleSheet(
            f"QLabel {{ color: {title}; font-size: 10pt; background: transparent; }}")
        self._status.setStyleSheet("QLabel { font-size: 9pt; background: transparent; }")

        pal = self._name.palette()
        pal.setColor(QPalette.ColorRole.Text, theme.st("title_text", dark))
        pal.setColor(QPalette.ColorRole.PlaceholderText, theme.st("placeholder", dark))
        pal.setColor(QPalette.ColorRole.Highlight, theme.st("accent", dark))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        self._name.setPalette(pal)
        self._name.setStyleSheet(
            "QLineEdit { background: transparent; border: none; font-size: 10pt; }")
        self._render_status()
        self.update()

    def resizeEvent(self, e):
        pr = _panel_rect(self)
        self._back.move(_PAD, 30)
        self._host.setGeometry(int(pr.left()), int(pr.top()) + 10,
                               int(pr.width()), int(pr.height()) - 11)
        super().resizeEvent(e)

    def retranslate(self):
        self.title = tr("MSIX 图标生成")
        self.subtitle = tr("按商店打包规范生成全套尺寸图标")
        self._back.set_text(tr("返回"))
        self._clear.set_text(tr("清除"))
        self._tip.setText(tr("提示：选择较大尺寸的源图片效果最佳"))
        self._name_label.setText(tr("文件名前缀"))
        self._name.setPlaceholderText(tr("如: myapp"))
        self._save.set_text(tr("选择保存位置并生成图标"))
        self._render_status()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        pr = _panel_rect(self)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(self._back.x() + self._back.width() + 12, 28,
                          self.width() - _PAD * 2, 30),
                   Qt.AlignVCenter | Qt.AlignLeft, self.title)
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(_PAD, 62, self.width() - _PAD * 2, 22),
                   Qt.AlignVCenter | Qt.AlignLeft, self.subtitle)

        # 标题区与内容之间只留一条细线，不再套描边卡片
        line_y = pr.top()
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(QPointF(pr.left(), line_y), QPointF(pr.right(), line_y))
        p.end()

    # ---------------- 交互 ----------------

    def _on_image_selected(self, _path: str):
        self._sync_save()

    def _on_clear(self):
        self._drop.reset()
        self._sync_save()

    def _on_name_edited(self, text: str):
        """英文自动转大写；textEdited 不会因 setText 递归。"""
        upper = "".join(c.upper() if c.isalpha() and ord(c) < 128 else c
                        for c in text)
        if upper != text:
            pos = self._name.cursorPosition()
            self._name.setText(upper)
            self._name.setCursorPosition(pos)
        self._sync_save()

    def _sync_save(self):
        self._save.set_enabled(
            bool(self._drop.image_path) and bool(self._name.text().strip()))

    def _set_status(self, key: str, kind: str = "idle", **kw):
        self._status_key, self._status_kw, self._status_kind = key, kw, kind
        self._render_status()

    def _render_status(self):
        dark = _is_dark(self)
        colors = {
            "idle": theme.st("sub_text", dark),
            "busy": theme.st("accent", dark),
            "ok": QColor("#2f9e44" if not dark else "#51cf66"),
            "error": QColor("#e03131" if not dark else "#ff6b6b"),
        }
        self._status.setText(tr(self._status_key, **self._status_kw))
        self._status.setStyleSheet(
            "QLabel { color: %s; font-size: 9pt; background: transparent; }"
            % colors.get(self._status_kind, colors["idle"]).name())

    def _choose_output(self):
        if not self._drop.image_path:
            self._set_status("请先拖入 PNG 图片", "error")
            return
        prefix = self._name.text().strip()
        if not prefix:
            self._set_status("请输入文件名前缀", "error")
            return
        out = QFileDialog.getExistingDirectory(self, tr("选择保存位置并生成图标"))
        if not out:
            return
        self._save.set_enabled(False)
        self._set_status("转换中…", "busy")
        worker = msix_icon.IconWorker(self._drop.image_path, prefix, out)
        self._worker = worker
        worker.done.connect(self._on_done)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_worker_finished)
        worker.start()

    def _on_done(self, count: int, assets: str):
        self._set_status("成功生成 {count} 张图标 · 保存至: {path}",
                         "ok", count=count, path=assets)
        self._sync_save()

    def _on_failed(self, err: str):
        self._set_status("生成失败: {error}", "error", error=err)
        self._sync_save()

    def _on_worker_finished(self):
        self._worker = None

    def shutdown(self):
        """退出前等生成线程收尾，避免 QThread 运行中被销毁。"""
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.wait(4000)
