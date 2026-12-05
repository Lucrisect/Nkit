"""
插件页
展示远程插件清单与安装状态，详情页负责安装、更新与卸载。
Copyright (c) 2026 Lisselde_E <Lisselde.E@outlook.com>.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QFont, QKeySequence, QPainter, QPalette, QPen, QPixmap, QShortcut,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from ..core import plugins, theme
from ..core.i18n import tr
from ..core.plugins import PluginInfo
from .repo_detail import MiniButton
from .tcp_page import _PillButton

_PAD = 30
_ROW_H = 76
_BAR_H = 46


def _is_dark(widget: QWidget) -> bool:
    ov = theme.dark_override()
    if ov is not None:
        return ov
    top = widget.window() or widget
    return top.palette().color(QPalette.ColorRole.Window).lightness() < 128


def _panel_rect(widget: QWidget) -> QRectF:
    return QRectF(_PAD, 100, max(0, widget.width() - _PAD * 2),
                  max(0, widget.height() - 128))


def _entry_status(entry: dict) -> tuple[str, QColor]:
    """返回状态文案与颜色。"""
    if entry.get("update"):
        return tr("可更新"), QColor("#d99036")
    if entry.get("installed"):
        return tr("已安装"), QColor("#2fb95a")
    return tr("未安装"), QColor()


class _PluginRow(QWidget):
    """插件列表行：与推送列表一致的图标、名称、说明、版本与状态。"""

    activated = Signal(object)

    def __init__(self, entry: dict, index: int, parent=None):
        super().__init__(parent)
        self.entry = entry
        self.index = index
        self._hover = False
        self.setFixedHeight(_ROW_H)
        self.setCursor(Qt.PointingHandCursor)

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
            self.activated.emit(self.entry)
        super().mouseReleaseEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        info: PluginInfo = self.entry["info"]
        w, h = self.width(), self.height()
        text_w = w - 48 - 74

        if self._hover:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.st("nav_hover", dark))
            p.drawRoundedRect(QRectF(0, 0, w, h), 8, 8)

        # 行首序号，与工具箱条目一致
        f = QFont(self.font())
        f.setPointSize(9)
        p.setFont(f)
        p.setPen(theme.st("placeholder", dark))
        p.drawText(QRectF(14, h / 2 - 10, 26, 20), Qt.AlignCenter, str(self.index))

        f.setPointSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(48, 10, text_w, 20), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(info.name, Qt.ElideRight, int(text_w)))

        f.setPointSize(8)
        f.setBold(False)
        p.setFont(f)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(48, 31, text_w, 15), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(info.intro(), Qt.ElideRight,
                                              int(text_w)))

        # 版本胶囊与推送列表的分支胶囊一致
        chip_text = info.version or "—"
        chip_w = p.fontMetrics().horizontalAdvance(chip_text) + 16
        chip = QRectF(48, 51, chip_w, 18)
        accent = theme.st("accent", dark)
        bg = QColor(accent)
        bg.setAlpha(28)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(chip, 9, 9)
        p.setPen(accent)
        p.drawText(chip, Qt.AlignCenter, chip_text)

        text, status_color = _entry_status(self.entry)
        f.setPointSize(9)
        f.setBold(True)
        p.setFont(f)
        p.setPen(status_color if status_color.isValid()
                 else theme.st("placeholder", dark))
        p.drawText(QRectF(w - 200, 51, 136, 18), Qt.AlignVCenter | Qt.AlignRight, text)

        # 右侧箭头：与工具箱条目同款细线
        cx, cy = w - 26, h / 2
        p.setPen(QPen(theme.st("sub_text", dark), 1.5,
                      Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(cx - 2, cy - 4), QPointF(cx + 2, cy),
                        QPointF(cx - 2, cy + 4)])
        p.end()


class PluginsPage(QWidget):
    """插件列表：远程清单 + 本机安装状态。"""

    detail_requested = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = tr("插件")
        self.subtitle = tr("安装与更新扩展工具，安装状态保存在本机")
        self._entries: list[dict] = []
        self._infos: list[PluginInfo] | None = None
        self._loading = False
        self._error = ""
        self._loaded = False

        self._refresh = _PillButton(tr("刷新"), small=True, parent=self)
        self._refresh.clicked.connect(lambda: self.reload(force=True))

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll.viewport().setAutoFillBackground(False)
        self._content = QWidget()
        self._content.setStyleSheet("background: transparent;")
        self._lay = QVBoxLayout(self._content)
        self._lay.setContentsMargins(10, 6, 10, 12)
        self._lay.setSpacing(0)
        self._lay.addStretch(1)
        self._scroll.setWidget(self._content)

    # ---------------- 数据 ----------------

    def showEvent(self, e):
        super().showEvent(e)
        if not self._loaded and not self._loading:
            self.reload(force=True)

    def reload(self, force: bool = False):
        if self._loading:
            return
        infos = None if force else self._infos
        self._loading = True
        self._error = ""
        self.update()
        worker = plugins.PluginLoader(infos)
        worker.done.connect(self._on_loaded)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_loaded(self, entries: list, error: str):
        self._worker = None
        self._loading = False
        if error:
            self._error = error
            self.update()
            return
        self._entries = entries
        self._infos = [e["info"] for e in entries]
        self._loaded = True
        self._rebuild()

    def _rebuild(self):
        while self._lay.count() > 1:
            item = self._lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for i, entry in enumerate(self._entries, start=1):
            row = _PluginRow(entry, i, self._content)
            row.activated.connect(self.detail_requested)
            self._lay.insertWidget(self._lay.count() - 1, row)
        self._scroll.setVisible(True)
        self.update()

    # ---------------- 主题 / 布局 ----------------

    def apply_style(self):
        dark = _is_dark(self)
        handle = theme.st("sub_text", dark).name()
        self._scroll.setStyleSheet(f"""
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px 0; }}
            QScrollBar::handle:vertical {{ background: {handle}; border-radius: 4px;
                                          min-height: 28px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: transparent; }}
        """)
        for row in self._content.findChildren(_PluginRow):
            row.update()
        self.update()

    def resizeEvent(self, e):
        pr = _panel_rect(self)
        self._refresh.move(int(pr.right()) - self._refresh.width() - 14,
                           int(pr.top()) + 7)
        self._scroll.setGeometry(int(pr.left()) + 1, int(pr.top()) + _BAR_H,
                                 int(pr.width()) - 2, int(pr.height()) - _BAR_H - 1)
        super().resizeEvent(e)

    def retranslate(self):
        self.title = tr("插件")
        self.subtitle = tr("安装与更新扩展工具，安装状态保存在本机")
        self._refresh.set_text(tr("刷新"))
        self._rebuild()
        self.update()

    def shutdown(self):
        worker = getattr(self, "_worker", None)
        if worker is not None and worker.isRunning():
            worker.wait(2000)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        pr = _panel_rect(self)
        rad = theme.st("panel_radius", dark)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(_PAD, 28, self.width() - _PAD * 2, 30),
                   Qt.AlignVCenter | Qt.AlignLeft, self.title)
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(_PAD, 62, self.width() - _PAD * 2, 22),
                   Qt.AlignVCenter | Qt.AlignLeft, self.subtitle)

        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(pr, rad, rad)

        if self._entries and not self._loading:
            sf8 = QFont(self.font())
            sf8.setPointSize(8)
            p.setFont(sf8)
            p.setPen(theme.st("sub_text", dark))
            p.drawText(QRectF(pr.left() + 18, pr.top() + 5, pr.width() - 130,
                              _BAR_H - 10),
                       Qt.AlignVCenter | Qt.AlignLeft,
                       tr("共 {count} 个插件", count=len(self._entries)))
            p.setPen(theme.st("panel_border", dark))
            p.drawLine(int(pr.left()) + 1, int(pr.top()) + _BAR_H,
                       int(pr.right()) - 1, int(pr.top()) + _BAR_H)

        if self._loading:
            p.setFont(sf)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(pr, Qt.AlignCenter, tr("正在获取插件清单…"))
        elif self._error:
            p.setFont(sf)
            p.setPen(QColor("#e03131" if not dark else "#ff6b6b"))
            p.drawText(pr.adjusted(30, 0, -30, 0), Qt.AlignCenter, self._error)
        elif not self._entries:
            p.setFont(sf)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(pr, Qt.AlignCenter, tr("暂无可用插件"))
        p.end()


class _ImageBox(QWidget):
    """远程预览图：异步下载 webp，失败时显示占位文字。"""

    H = 168

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self.H)
        self._pixmap: QPixmap | None = None
        self._loading = False
        self._failed = False
        self._manager = QNetworkAccessManager(self)

    def load(self, url: str):
        self._pixmap = None
        self._failed = False
        self._loading = bool(url)
        self.update()
        if not url:
            return
        reply = self._manager.get(QNetworkRequest(QUrl(url)))
        reply.finished.connect(lambda r=reply: self._on_reply(r))

    def _on_reply(self, reply):
        data = reply.readAll()
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self._pixmap = pix
        else:
            self._failed = True
        self._loading = False
        reply.deleteLater()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        r = QRectF(self.rect()).adjusted(0, 0, 0, -6)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("nav_hover", dark))
        p.drawRoundedRect(r, 8, 8)
        if self._pixmap is not None:
            scaled = self._pixmap.scaled(
                r.size().toSize(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(r.center().x() - scaled.width() / 2),
                         int(r.center().y() - scaled.height() / 2), scaled)
        else:
            f = QFont(self.font())
            f.setPointSize(9)
            p.setFont(f)
            p.setPen(theme.st("placeholder", dark))
            text = tr("图片加载中…") if self._loading else (
                tr("暂无预览图") if not self._failed else tr("图片加载失败"))
            p.drawText(r, Qt.AlignCenter, text)
        p.end()


class _ProgressBar(QWidget):
    """自绘细进度条：未知总量时显示一段淡色块，已知时按百分比填充。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(6)
        self._percent: int | None = None

    def set_percent(self, percent: int):
        self._percent = max(0, min(100, int(percent)))
        self.update()

    def set_indeterminate(self):
        self._percent = None
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        r = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("panel_border", dark))
        p.drawRoundedRect(r, 3, 3)
        accent = QColor(theme.st("accent", dark))
        if self._percent is None:
            accent.setAlpha(150)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(0, 0, r.width() * 0.3, r.height()), 3, 3)
        elif self._percent > 0:
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(0, 0, r.width() * self._percent / 100,
                                     r.height()), 3, 3)
        p.end()


class PluginDetailPage(QWidget):
    """插件详情与安装/更新/卸载。"""

    back_requested = Signal()
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entry: dict | None = None
        self._worker = None
        self._arm = False
        self._arm_timer = QTimer(self)
        self._arm_timer.setSingleShot(True)
        self._arm_timer.setInterval(2600)
        self._arm_timer.timeout.connect(self._disarm)

        self._back = MiniButton(tr("返回"), parent=self)
        self._back.clicked.connect(self.back_requested)
        self._esc = QShortcut(QKeySequence("Escape"), self)
        self._esc.setContext(Qt.WindowShortcut)
        self._esc.activated.connect(self.back_requested)

        self._host = QWidget(self)
        self._host.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(self._host)
        lay.setContentsMargins(22, 16, 22, 16)
        lay.setSpacing(10)

        self._image = _ImageBox(self._host)
        lay.addWidget(self._image)

        self._intro = QLabel(self._host)
        self._intro.setWordWrap(True)
        lay.addWidget(self._intro)

        self._meta = QLabel(self._host)
        self._meta.setWordWrap(True)
        lay.addWidget(self._meta)

        lay.addStretch(1)
        self._bar = _ProgressBar(self._host)
        self._bar.hide()
        lay.addWidget(self._bar)

        self._actions = QWidget(self._host)
        al = QHBoxLayout(self._actions)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(8)
        al.addStretch(1)
        self._install = _PillButton(tr("安装"), primary=True, parent=self._actions)
        self._install.clicked.connect(lambda: self._start("install"))
        self._uninstall = MiniButton(tr("卸载"), danger=True, parent=self._actions)
        self._uninstall.clicked.connect(self._on_uninstall)
        al.addWidget(self._uninstall)
        al.addWidget(self._install)
        self._status = QLabel(self._host)
        self._status.setFixedHeight(20)
        lay.addWidget(self._status)
        lay.addWidget(self._actions)

        self.apply_style()

    # ---------------- 打开 ----------------

    def open(self, entry: dict):
        self._entry = entry
        self._arm = False
        self._arm_timer.stop()
        info: PluginInfo = entry["info"]
        self._image.load(info.webp)
        self._render()
        self._bar.hide()
        self._set_status("", "idle")

    def _render(self):
        if self._entry is None:
            return
        info: PluginInfo = self._entry["info"]
        installed = self._entry["installed"]
        update = self._entry["update"]
        text, color = _entry_status(self._entry)
        self._intro.setText(info.intro())
        record = self._entry.get("record") or {}
        path = record.get("path") or str(info.target_path())
        self._meta.setText(
            tr("版本 {version} · {status}", version=info.version or "—", status=text)
            + "\n" + tr("安装位置: {path}", path=path))
        self._install.setVisible(not installed or update)
        self._install.set_text(tr("更新到 {version}", version=info.version) if update
                               else tr("安装"))
        self._install.set_enabled(True)
        self._uninstall.setVisible(installed)
        self._uninstall.set_text(tr("卸载"))
        self.update()

    # ---------------- 操作 ----------------

    def _start(self, action: str):
        if self._entry is None or self._worker is not None:
            return
        info: PluginInfo = self._entry["info"]
        self._install.set_enabled(False)
        self._uninstall.set_enabled(False)
        self._bar.show()
        self._bar.set_indeterminate()
        self._set_status(tr("正在下载…") if action != "uninstall"
                         else tr("正在卸载…"), "busy")
        worker = plugins.PluginInstallWorker(info, action)
        self._worker = worker
        worker.progress.connect(self._on_progress)
        worker.phase.connect(self._on_phase)
        worker.done.connect(self._on_done)
        worker.finished.connect(self._on_finished)
        worker.start()

    def _on_progress(self, done: int, total: int):
        if total <= 0:
            self._bar.set_indeterminate()
            self._set_status(tr("正在下载…"), "busy")
            return
        percent = max(0, min(100, int(done * 100 / total)))
        self._bar.set_percent(percent)
        self._set_status(tr("正在下载 {percent}%", percent=percent), "busy")

    def _on_phase(self, phase: str):
        """下载结束进入校验/落盘阶段：进度条转为不确定，提示管理员授权。"""
        if phase == "download":
            self._bar.set_indeterminate()
        elif phase == "install":
            self._bar.set_indeterminate()
            self._set_status(tr("正在安装…（如弹出提示请允许管理员权限）"), "busy")
        elif phase == "remove":
            self._bar.set_indeterminate()
            self._set_status(tr("正在卸载…（如弹出提示请允许管理员权限）"), "busy")

    def _on_uninstall(self):
        if not self._arm:
            self._arm = True
            self._arm_timer.start()
            self._uninstall.set_text(tr("再次点击确认卸载"))
            self._uninstall.set_armed(True)
            return
        self._disarm()
        self._start("uninstall")

    def _disarm(self):
        self._arm = False
        self._arm_timer.stop()
        self._uninstall.set_text(tr("卸载"))
        self._uninstall.set_armed(False)

    def _on_done(self, ok: bool, error: str):
        self._install.set_enabled(True)
        self._uninstall.set_enabled(True)
        self._bar.hide()
        if not ok:
            self._set_status(tr("操作失败: {err}", err=error), "error")
            return
        if self._entry is not None:
            info: PluginInfo = self._entry["info"]
            record = plugins.record_of(info.name)
            self._entry = {
                "info": info,
                "record": record,
                "installed": record is not None,
                "update": False,
            }
        self._set_status(tr("操作成功"), "ok")
        self._render()
        self.changed.emit()

    def _on_finished(self):
        self._worker = None

    def _set_status(self, text: str, kind: str = "idle"):
        dark = _is_dark(self)
        colors = {
            "idle": theme.st("sub_text", dark),
            "busy": theme.st("accent", dark),
            "ok": QColor("#2f9e44" if not dark else "#51cf66"),
            "error": QColor("#e03131" if not dark else "#ff6b6b"),
        }
        self._status.setText(text)
        self._status.setStyleSheet(
            "QLabel { color: %s; font-size: 9pt; background: transparent; }"
            % colors.get(kind, colors["idle"]).name())

    def shutdown(self):
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.wait(3000)

    # ---------------- 主题 / 布局 ----------------

    def apply_style(self):
        dark = _is_dark(self)
        sub = theme.st("sub_text", dark).name()
        title = theme.st("title_text", dark).name()
        self._intro.setStyleSheet(
            f"QLabel {{ color: {title}; font-size: 10pt; background: transparent; }}")
        self._meta.setStyleSheet(
            f"QLabel {{ color: {sub}; font-size: 9pt; background: transparent; }}")
        self._bar.update()
        self.update()

    def resizeEvent(self, e):
        pr = _panel_rect(self)
        self._back.move(_PAD, 30)
        self._host.setGeometry(int(pr.left()) + 1, int(pr.top()) + 12,
                               int(pr.width()) - 2, int(pr.height()) - 13)
        super().resizeEvent(e)

    def retranslate(self):
        self._back.set_text(tr("返回"))
        self._disarm()
        self._render()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = _is_dark(self)
        pr = _panel_rect(self)
        rad = theme.st("panel_radius", dark)

        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())

        name = self._entry["info"].name if self._entry else ""
        tf = QFont(self.font())
        tf.setPointSize(18)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(self._back.x() + self._back.width() + 12, 28,
                          self.width() - _PAD * 2, 30),
                   Qt.AlignVCenter | Qt.AlignLeft, name)
        sf = QFont(self.font())
        sf.setPointSize(10)
        p.setFont(sf)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(_PAD, 62, self.width() - _PAD * 2, 22),
                   Qt.AlignVCenter | Qt.AlignLeft, tr("插件详情"))

        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(pr, rad, rad)
        p.end()
