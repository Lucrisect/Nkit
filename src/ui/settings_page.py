"""
设置页
设置的分类外壳与各分类页面：常规 / 个性化 / 安全 / 关于 / 致谢。

结构沿用 AimPrint 的设置区：每个分类是一张独立页面（进入即换页），
左侧「设置」标题与分类导航由外壳绘制并保持静止；切换分类时由主窗口切入
对应页面，只对右侧内容区做局部滑动过渡。致谢与关于在左侧导航中同级，
排在关于下方。
Copyright (c) 2026 Lucrisect.
Licensed under the GNU General Public License v3.0.
"""

from __future__ import annotations

import os
import sys
import threading

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QPointF, QRectF, Qt, QTimer, QUrl,
    QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontMetrics, QIcon, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QWidget

from ..core import autostart, credits, i18n, store, theme
from ..core.config import Config
from ..core.i18n import tr
from ..core.update import fetch_manifest, is_newer
from .resource_grid import system_info
from .segment import SegmentControl
from .update_dialog import UpdateDialog

# (分类 id, 标题, 副标题)；顺序即左侧分类导航顺序，致谢排在关于下方
SECTIONS = (
    ("general", "常规", "语言、退出与开机自启"),
    ("personal", "个性化", "界面风格与深浅色模式"),
    ("security", "安全", "敏感操作二次校验"),
    ("about", "关于", "应用信息与运行环境"),
    ("thanks", "致谢", "开发者 · 合作者 · 赞助者"),
)
SECTION_INDEX = {cid: i for i, (cid, _title, _sub) in enumerate(SECTIONS)}

PAD_X = 30          # 左右留白，与 ContentArea.header_geometry 一致
NAV_W = 96          # 左侧分类导航宽度
NAV_GAP = 24        # 分类导航与内容区间距
TITLE_TOP = 28      # 标题顶（与其它内容页页头一致）
CONTENT_TOP = 100   # 正文起点（= TITLE_TOP + 72，与其它内容页面板顶对齐）
BOTTOM_PAD = 30     # 底部留白（与其它内容页面板底一致）

# 左侧分类导航的胶囊项（视觉沿用原分类菜单：高 38、间距 6）
_ITEM_H, _ITEM_GAP, _ITEM_TOP = 38, 6, 4


def is_dark(widget=None) -> bool:
    """是否为深色主题；判断逻辑集中在 theme.is_dark。"""
    return theme.is_dark(widget)


class SettingsPage(QWidget):
    """设置分类页外壳：左侧「设置」标题与分类导航，右侧内容区交给子类绘制。"""

    section_requested = Signal(str)        # 点击左栏其它分类
    option_picked = Signal(str, str)       # (分组id, 选项key)，仅行式页面使用

    def __init__(self, active: str, parent=None):
        super().__init__(parent)
        self._active = active
        self._hover = -1
        self.setMouseTracking(True)

    # ---------- 几何 ----------

    def content_rect(self) -> QRectF:
        """右侧内容区（含分类页自己的标题）；分类切换的局部过渡只作用于此区域。"""
        x = PAD_X + NAV_W + NAV_GAP
        return QRectF(x, TITLE_TOP, max(0.0, self.width() - x - PAD_X),
                      max(0.0, self.height() - TITLE_TOP))

    def body_rect(self) -> QRectF:
        """内容区中标题之下的正文区域。"""
        area = self.content_rect()
        return QRectF(area.left(), CONTENT_TOP, area.width(),
                      max(0.0, self.height() - CONTENT_TOP - BOTTOM_PAD))

    @staticmethod
    def item_rect(index: int) -> QRectF:
        y = CONTENT_TOP + _ITEM_TOP + index * (_ITEM_H + _ITEM_GAP)
        return QRectF(PAD_X, y, NAV_W, _ITEM_H)

    def _item_at(self, pos) -> int:
        for index in range(len(SECTIONS)):
            if self.item_rect(index).contains(QPointF(pos)):
                return index
        return -1

    # ---------- 交互 ----------

    def mouseMoveEvent(self, e):
        hover = self._item_at(e.position())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor
                           if hover >= 0 and SECTIONS[hover][0] != self._active
                           else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover != -1:
            self._hover = -1
            self.update()
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            index = self._item_at(e.position())
            if index >= 0:
                cid = SECTIONS[index][0]
                if cid != self._active:
                    self.section_requested.emit(cid)
                e.accept()
                return
        super().mousePressEvent(e)

    def resizeEvent(self, e):
        self._layout_content()
        super().resizeEvent(e)

    # ---------- 子类接口 ----------

    def _layout_content(self):
        """子类按需重排内容（默认无）。"""

    def select(self, section_id: str, key: str, animate: bool = True):
        """按分组 id 选中档位（行式页面覆盖）。"""

    def show_hint(self, section_id: str, text: str):
        """在分组行内显示临时提示（行式页面覆盖）。"""

    def retranslate(self):
        self.update()

    # ---------- 绘制 ----------

    def _paint_nav(self, p: QPainter, dark: bool):
        title_font = QFont(self.font())
        title_font.setPointSize(18)
        title_font.setBold(True)
        p.setFont(title_font)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(PAD_X, TITLE_TOP, NAV_W + NAV_GAP, 30),
                   Qt.AlignVCenter | Qt.AlignLeft, tr("设置"))

        accent = theme.st("accent", dark)
        f = QFont(self.font())
        f.setPointSize(10)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        fm = QFontMetrics(f)
        for i, (cid, title, _sub) in enumerate(SECTIONS):
            r = self.item_rect(i)
            if cid == self._active:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 42))
                p.drawRoundedRect(r, 8, 8)
                p.setPen(accent)
            elif i == self._hover:
                p.setPen(Qt.NoPen)
                p.setBrush(theme.st("nav_hover", dark))
                p.drawRoundedRect(r, 8, 8)
                p.setPen(theme.st("title_text", dark))
            else:
                p.setPen(theme.st("sub_text", dark))
            text = fm.elidedText(tr(title), Qt.ElideRight, int(r.width()) - 10)
            p.drawText(r, Qt.AlignCenter, text)

    def _paint_header(self, p: QPainter, area: QRectF, dark: bool):
        _cid, title, subtitle = SECTIONS[SECTION_INDEX[self._active]]
        title_font = QFont(self.font())
        title_font.setPointSize(18)
        title_font.setBold(True)
        sub_font = QFont(self.font())
        sub_font.setPointSize(10)

        p.setFont(title_font)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(area.left(), area.top(), area.width(), 30),
                   Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(title_font).elidedText(
                       tr(title), Qt.ElideRight, int(area.width())))
        p.setFont(sub_font)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(area.left(), area.top() + 34, area.width(), 22),
                   Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(sub_font).elidedText(
                       tr(subtitle), Qt.ElideRight, int(area.width())))

    def _paint_content(self, p: QPainter, area: QRectF, dark: bool):
        self._paint_header(p, area, dark)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("content_bg", dark))
        p.drawRect(self.rect())
        self._paint_nav(p, dark)
        self._paint_content(p, self.content_rect(), dark)
        p.end()


class SettingRow(QWidget):
    """设置行：左侧分组标题，右侧分段胶囊；只有一个选项时右侧显示取值文本"""

    valueChanged = Signal(str)

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.title = title
        self._value_text = ""
        self._base = (-99999, -99999, 1, 1)
        self._hint = ""
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self.clear_hint)
        self.seg = SegmentControl(self)
        self.seg.valueChanged.connect(self.valueChanged)

    def add_segment(self, key: str, label: str):
        self.seg.add_segment(key, label)

    def set_title(self, title: str):
        """热切换语言时更新行标题。"""
        self.title = title
        self.update()

    def set_segments(self, items: list[tuple[str, str]]):
        """热切换语言时替换右侧档位文案。"""
        self.seg.set_segments(items)
        self._value_text = ""
        self.seg.setVisible(True)
        self.seg.move(self.width() - self.seg.width() - 16,
                      (self.height() - self.seg.height()) // 2)
        self.update()

    def set_value_text(self, text: str):
        self._value_text = text
        self.seg.setVisible(not text)
        self.update()

    def set_value(self, key: str, animate: bool = True):
        self.seg.set_value(key, animate)

    def show_hint(self, text: str, ms: int = 2800):
        """在行内显示临时提示，避免弹窗打断操作。"""
        self._hint = text
        self.update()
        self._hint_timer.start(ms)

    def clear_hint(self):
        self._hint = ""
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.seg.move(self.width() - self.seg.width() - 16,
                      (self.height() - self.seg.height()) // 2)

    def paintEvent(self, e):
        # 行本身不画卡片底/描边，只画左侧标题；控件由子级胶囊负责
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = is_dark(self)

        cy = self.height() / 2
        tf = QFont(self.font())
        tf.setPointSize(11)
        tf.setBold(True)
        p.setFont(tf)
        p.setPen(theme.st("title_text", dark))
        # 为右侧胶囊留出空间，英文长标题按可用宽度省略
        limit = self.width() - 32
        if self.seg.isVisible() and self.seg.x() > 0:
            limit = min(limit, self.seg.x() - 32)
        limit = max(80, limit)
        title = QFontMetrics(tf).elidedText(self.title, Qt.ElideRight, int(limit))
        if self._hint:
            # 有行内提示时标题上移，提示写在下方，右侧胶囊不受影响
            p.drawText(QRectF(16, 8, limit, 26),
                       Qt.AlignLeft | Qt.AlignVCenter, title)
            hf = QFont(self.font())
            hf.setPointSize(9)
            p.setFont(hf)
            p.setPen(QColor("#e5534b"))
            txt = QFontMetrics(hf).elidedText(
                self._hint, Qt.ElideRight,
                max(80, self.width() - self.seg.width() - 48))
            p.drawText(QRectF(16, 34, self.width() - 32, 20),
                       Qt.AlignLeft | Qt.AlignVCenter, txt)
        else:
            p.drawText(QRectF(16, cy - 16, self.width() - 32, 32),
                       Qt.AlignLeft | Qt.AlignVCenter, title)
            if self._value_text:
                p.setFont(self.seg._seg_font())
                p.setPen(theme.st("sub_text", dark))
                p.drawText(QRectF(16, cy - 16, self.width() - 32, 32),
                           Qt.AlignRight | Qt.AlignVCenter, self._value_text)
        p.end()


def _app_icon_path() -> str:
    """icon.ico 路径：源码运行取项目根目录，打包后取可执行文件目录。"""
    bases = (os.path.dirname(os.path.abspath(sys.argv[0] or __file__)),
             os.path.dirname(os.path.dirname(os.path.dirname(
                 os.path.abspath(__file__)))))
    for base in bases:
        path = os.path.join(base, "icon.ico")
        if os.path.isfile(path):
            return path
    return ""


class SettingsRowsPage(SettingsPage):
    """常规 / 个性化 / 安全：分组设置行（SettingRow）构成的分类页。

    分组与选项按数据注册构建：add_section → add_option；内容超高时滚轮滚动。
    """

    CARD_H = 68
    ROW_GAP = 16

    def __init__(self, active: str, parent=None):
        super().__init__(active, parent)
        # [分组id, 标题, [(key, label)], SettingRow]
        self.sections = []
        self._scroll = 0
        self._content_h = 0

    def add_section(self, section_id: str, title: str):
        row = SettingRow(tr(title), self)
        row.valueChanged.connect(
            lambda k, sid=section_id: self.option_picked.emit(sid, k))
        row.hide()
        self.sections.append([section_id, title, [], row])

    def add_option(self, section_id: str, key: str, label: str):
        for sec in self.sections:
            if sec[0] == section_id:
                sec[2].append((key, label))
                sec[3].add_segment(key, tr(label))
                return
        raise KeyError(section_id)

    def row(self, section_id: str) -> SettingRow:
        return next(sec[3] for sec in self.sections if sec[0] == section_id)

    # ---------- 布局 ----------

    def _measure(self, width: float):
        y = 0
        for sec in self.sections:
            _sid, _title, items, row = sec
            if not items:
                row.setVisible(False)
                continue
            # 单选项的分组（如版本信息）不显示胶囊，右侧直接显示取值
            if len(items) == 1:
                key, label = items[0]
                if key == "version":
                    row.set_value_text(tr("应用 · {name}", name=Config.APP_NAME))
                else:
                    row.set_value_text(tr(label))
            else:
                row.set_value_text("")
            row._base = (0, y, width, self.CARD_H)
            y += self.CARD_H + self.ROW_GAP
        self._content_h = max(0, y - self.ROW_GAP)

    def _clamp_scroll(self):
        view_h = self.body_rect().height()
        self._scroll = int(max(0, min(self._scroll, self._content_h - view_h)))

    def _apply_scroll(self):
        body = self.body_rect()
        for sec in self.sections:
            row = sec[3]
            if not sec[2]:
                row.setVisible(False)
                continue
            x, y, w, h = row._base
            row.setGeometry(int(body.left() + x), int(CONTENT_TOP + y - self._scroll),
                            int(w), int(h))
            row.setVisible(True)

    def _layout_content(self):
        body = self.body_rect()
        self._measure(body.width())
        self._clamp_scroll()
        self._apply_scroll()

    # ---------- 对外操作 ----------

    def select(self, section_id: str, key: str, animate: bool = True):
        for sec in self.sections:
            if sec[0] == section_id:
                sec[3].set_value(key, animate)

    def show_hint(self, section_id: str, text: str):
        """在指定设置行的行内显示临时提示（用于验证失败等反馈）。"""
        for sec in self.sections:
            if sec[0] == section_id:
                sec[3].show_hint(text)

    def retranslate(self):
        """热切换语言后重建设置页文案并重新布局。"""
        for _sid, title, items, row in self.sections:
            row.set_title(tr(title))
            if len(items) > 1:
                row.set_segments([(k, tr(label)) for k, label in items])
        self._layout_content()
        self.update()

    def _paint_content(self, p: QPainter, area: QRectF, dark: bool):
        self._paint_header(p, area, dark)

    def wheelEvent(self, e):
        if self._content_h > self.body_rect().height():
            delta = e.angleDelta().y()
            self._scroll -= delta // 8
            self._clamp_scroll()
            self._apply_scroll()
            e.accept()
        else:
            super().wheelEvent(e)


class SettingsAboutPage(SettingsPage):
    """关于：应用信息、运行环境、检查更新与反馈入口。"""

    _PAD = 26
    update_checked = Signal(object, object)  # (UpdateInfo, 异常)

    def __init__(self, parent=None):
        super().__init__("about", parent)
        self._hits = []            # (键, 命中矩形)：绘制顺序即覆盖顺序
        self._hover = ""
        self._toast = ""
        self._pix = None
        self._checking = False
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._clear_toast)
        self.update_checked.connect(self._on_update_checked)
        # 启动时读一次系统信息，避免每次重绘都查注册表
        self._env = system_info(compact=True)

    def _hit_at(self, pos) -> str:
        for key, rect in self._hits:
            if rect.contains(QPointF(pos)):
                return key
        return ""

    def mouseMoveEvent(self, e):
        key = self._hit_at(e.position())
        if key != self._hover:
            self._hover = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key
                           else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover:
            self._hover = ""
            self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        key = self._hit_at(e.position())
        if key:
            self._activate(key)
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def _activate(self, key: str):
        if key == "check":
            self._start_update_check()
        elif key == "github":
            QDesktopServices.openUrl(QUrl(Config.APP_REPO_URL))

    def _start_update_check(self):
        if self._checking:
            return
        self._checking = True
        self.update()
        threading.Thread(target=self._check_worker, daemon=True,
                         name="nkit-update-check").start()

    def _check_worker(self):
        try:
            info = fetch_manifest()
        except Exception as e:
            self.update_checked.emit(None, e)
            return
        self.update_checked.emit(info, None)

    def _on_update_checked(self, info, error):
        self._checking = False
        self.update()
        if error is not None:
            self._show_toast(tr("检查更新失败：{err}", err=error), 4000)
            return
        if not is_newer(info.version, Config.APP_VERSION):
            self._show_toast(tr("已是最新版本（{version}）",
                                version=Config.APP_VERSION))
            return
        UpdateDialog(info, self.window()).exec()

    def _show_toast(self, text: str, msec: int = 1800):
        self._toast = text
        self._toast_timer.start(msec)
        self.update()

    def _clear_toast(self):
        self._toast = ""
        self.update()

    def _paint_content(self, p: QPainter, area: QRectF, dark: bool):
        self._paint_header(p, area, dark)
        self._hits = []

        body = self.body_rect()
        if body.width() < 100 or body.height() < 100:
            return
        radius = theme.st("panel_radius", dark)
        panel = QRectF(body.left() + 0.5, body.top() + 0.5,
                       body.width() - 1.0, body.height() - 1.0)
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.setBrush(theme.st("panel_bg", dark))
        p.drawRoundedRect(panel, radius, radius)

        pad = self._PAD
        x = panel.left() + pad
        outer_w = panel.width() - 2 * pad
        y = panel.top() + pad

        # 图标 + 名称/版本
        icon_r = QRectF(x, y, 56, 56)
        self._draw_icon(p, icon_r, dark)
        tx = icon_r.right() + 18
        name_font = QFont(self.font())
        name_font.setPointSize(18)
        name_font.setBold(True)
        p.setFont(name_font)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(tx, y + 2, panel.right() - pad - tx, 30),
                   Qt.AlignLeft | Qt.AlignVCenter, Config.APP_NAME)
        info_font = QFont(self.font())
        info_font.setPointSize(10)
        p.setFont(info_font)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(tx, y + 32, panel.right() - pad - tx, 20),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   tr("版本 {version}", version=Config.APP_VERSION))

        # 描述
        dy = icon_r.bottom() + 12
        p.setFont(info_font)
        fm_info = QFontMetrics(info_font)
        p.setPen(theme.st("title_text", dark))
        p.drawText(QRectF(x, dy, outer_w, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   fm_info.elidedText(
                       tr("开发者辅助管理工具，把日常开发事务集中到一处。"),
                       Qt.ElideRight, int(outer_w)))
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(x, dy + 20, outer_w, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   fm_info.elidedText(
                       tr("所有操作均在本机执行，不收集使用数据，支持后台常驻与资源监控。"),
                       Qt.ElideRight, int(outer_w)))

        # 分隔线
        sep_y = dy + 20 + 20 + 12
        p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawLine(QPointF(x, sep_y), QPointF(panel.right() - pad, sep_y))

        # 信息两列：仓库链接文字固定为「打开链接」
        col_w = outer_w / 2
        rows = [
            ((tr("作者"), Config.APP_AUTHOR, ""),
             (tr("开源协议"), "GNU GPL-3.0-or-later", "")),
            (("GitHub", tr("打开链接"), "github"),
             (tr("运行环境"), self._env, "")),
        ]
        fy = sep_y + 12
        for row in rows:
            self._draw_field(p, x, fy, col_w, *row[0], dark)
            self._draw_field(p, x + col_w, fy, col_w, *row[1], dark)
            fy += 27

        # 按钮贴近底部提示，避免大窗口下与信息区之间留出突兀空白；
        # 英文文案更宽，一行放不下时自动折成两行
        fm = QFontMetrics(info_font)
        items = [("check", tr("检查更新中…") if self._checking else tr("检查更新"))]
        widths = [fm.horizontalAdvance(t) + 34 for _, t in items]
        if sum(widths) + 10 * (len(items) - 1) <= outer_w:
            groups = [list(zip(items, widths))]
        else:
            groups = [list(zip(items[:2], widths[:2])),
                      list(zip(items[2:], widths[2:]))]
        btn_y = panel.bottom() - 20 - 18 - 8 - 42 * len(groups)
        for group in groups:
            bx = x
            for (key, text), bw in group:
                self._draw_button(p, QRectF(bx, btn_y, bw, 32), text, key, dark,
                                  primary=(key == "check"))
                bx += bw + 10
            btn_y += 42

        # 底部说明或临时提示
        hint_font = QFont(self.font())
        hint_font.setPointSize(9)
        p.setFont(hint_font)
        if self._toast:
            p.setPen(theme.st("accent", dark))
            hint = self._toast
        else:
            p.setPen(theme.st("placeholder", dark))
            hint = tr("点击打开链接可前往项目仓库")
        hint = QFontMetrics(hint_font).elidedText(hint, Qt.ElideRight, int(outer_w))
        p.drawText(QRectF(x, panel.bottom() - 38, outer_w, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, hint)

    def _draw_icon(self, p: QPainter, r: QRectF, dark: bool):
        pm = self._icon_pixmap()
        if pm is not None and not pm.isNull():
            p.drawPixmap(r, pm, QRectF(pm.rect()))
            return
        # 取不到图标时用主题色方块 + 首字母兜底
        p.setPen(Qt.NoPen)
        p.setBrush(theme.st("accent", dark))
        p.drawRoundedRect(r, 12, 12)
        f = QFont(self.font())
        f.setPointSize(24)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(r, Qt.AlignCenter, Config.APP_NAME[:1])

    def _icon_pixmap(self):
        if self._pix is None:
            path = _app_icon_path()
            if path:
                self._pix = QIcon(path).pixmap(128, 128)
        return self._pix

    def _draw_field(self, p: QPainter, x: float, y: float, w: float,
                    label: str, value: str, key: str, dark: bool):
        """画一行「标签 + 值」；key 非空时该值为可点击链接。"""
        font = QFont(self.font())
        font.setPointSize(10)
        p.setFont(font)
        p.setPen(theme.st("sub_text", dark))
        p.drawText(QRectF(x, y, 72, 24), Qt.AlignLeft | Qt.AlignVCenter, label)

        value_font = QFont(font)
        value_font.setBold(bool(key))
        p.setFont(value_font)
        fm = QFontMetrics(value_font)
        vw = max(40.0, w - 72)
        text = fm.elidedText(value, Qt.ElideRight, int(vw))
        accent = theme.st("accent", dark)
        hover = bool(key) and self._hover == key
        if key:
            p.setPen(QColor(accent).lighter(118) if hover else accent)
        else:
            p.setPen(theme.st("title_text", dark))
        vr = QRectF(x + 72, y, vw, 24)
        p.drawText(vr, Qt.AlignLeft | Qt.AlignVCenter, text)
        if key:
            tw = min(vw, fm.horizontalAdvance(text) + 4)
            self._hits.append((key, QRectF(vr.left(), vr.top(), tw, vr.height())))
            if hover:
                p.setPen(QPen(p.pen().color(), 1))
                p.drawLine(QPointF(vr.left(), vr.top() + 20),
                           QPointF(vr.left() + tw - 4, vr.top() + 20))

    def _draw_button(self, p: QPainter, r: QRectF, text: str, key: str, dark: bool,
                     primary: bool = False):
        accent = theme.st("accent", dark)
        hover = self._hover == key
        if primary:
            p.setBrush(accent.lighter(112) if hover else accent)
            p.setPen(Qt.NoPen)
        elif hover:
            p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 36))
            p.setPen(QPen(accent, 1))
        else:
            p.setBrush(QColor(255, 255, 255, 150) if not dark
                       else QColor(255, 255, 255, 16))
            p.setPen(QPen(theme.st("panel_border", dark), 1))
        p.drawRoundedRect(r, 8, 8)
        f = QFont(self.font())
        f.setPointSize(10)
        p.setFont(f)
        if primary:
            p.setPen(QColor("#ffffff"))
        else:
            p.setPen(QColor(accent).lighter(115) if hover
                     else theme.st("title_text", dark))
        p.drawText(r, Qt.AlignCenter, text)
        self._hits.append((key, r))


class SettingsThanksPage(SettingsPage):
    """致谢：只展示名单里实际存在的分组（名单来自 src/core/credits.py）。

    与 AimPrint 的致谢页一致：空分组不占位、没有顶部说明与底部装饰；
    人多时滚轮带缓动动画，右侧出现细滚动条。
    """

    _TILE_H = 52.0
    _TILE_GAP_X = 12.0
    _TILE_GAP_Y = 8.0
    _TILE_MIN_W = 190.0
    _AVATAR_PX = 36.0
    _GROUP_TITLE_H = 14.0
    _GROUP_TITLE_GAP = 12.0
    _GROUP_GAP = 24.0
    _SCROLL_STEP = 64.0

    def __init__(self, parent=None):
        super().__init__("thanks", parent)
        self._people = credits.load()
        self._flat = []
        self._avatar_cache = {}
        self._scroll = 0.0
        self._scroll_target = 0.0
        self._scroll_anim = None
        self._max_scroll = 0.0
        self._hits = []
        self._hover_person = -1

    # ---------- 数据 ----------

    def set_collaborators(self, people):
        """后台拉取名单完成后替换展示内容。"""
        people = list(people or [])
        if people == self._people:
            return
        self._people = people
        self._hover_person = -1
        self._avatar_cache.clear()
        self._scroll = self._scroll_target = 0.0
        self._max_scroll = 0.0
        self._stop_scroll()
        self.update()

    def refresh_avatars(self):
        """后台头像下载完成后重新读取缓存。"""
        self._avatar_cache.clear()
        self.update()

    def _buckets(self):
        buckets = {g: [] for g, _ in credits.GROUPS}
        for person in self._people:
            if isinstance(person, dict) and person.get("name"):
                group = credits.CLASSIFY_GROUP.get(person.get("classify"))
                if group in buckets:
                    buckets[group].append(person)
        return buckets

    def _font(self, pt: int, bold: bool = False, weight=None):
        f = QFont(self.font())
        f.setPointSize(pt)
        if weight is not None:
            f.setWeight(weight)
        else:
            f.setBold(bold)
        return f

    # ---------- 布局 ----------

    def _layout(self, width):
        inner_w = max(120, width)
        cols = max(1, int((inner_w + self._TILE_GAP_X) //
                          (self._TILE_MIN_W + self._TILE_GAP_X)))
        tile_w = (inner_w - self._TILE_GAP_X * (cols - 1)) / cols
        buckets = self._buckets()
        flat = [person for g, _ in credits.GROUPS
                for person in buckets.get(g, [])]
        self._flat = flat
        flat_index = {id(person): i for i, person in enumerate(flat)}
        y = 0.0
        groups = []
        for key, label in credits.GROUPS:
            members = buckets.get(key) or []
            if not members:
                continue
            top = y
            tiles_top = top + self._GROUP_TITLE_H + self._GROUP_TITLE_GAP
            tiles = []
            for i, person in enumerate(members):
                row, col = divmod(i, cols)
                tiles.append({
                    "person": person,
                    "idx": flat_index[id(person)],
                    "rect": QRectF(col * (tile_w + self._TILE_GAP_X),
                                   tiles_top + row * (self._TILE_H + self._TILE_GAP_Y),
                                   tile_w, self._TILE_H),
                })
            rows = (len(members) + cols - 1) // cols
            height = (self._GROUP_TITLE_H + self._GROUP_TITLE_GAP
                      + rows * self._TILE_H + (rows - 1) * self._TILE_GAP_Y)
            groups.append({"key": key, "label": label, "people": members,
                           "top": top, "tiles_top": tiles_top,
                           "tiles": tiles, "height": height})
            y += height + self._GROUP_GAP
        total = max(0.0, y - self._GROUP_GAP) if groups else 0.0
        return {
            "inner_w": inner_w, "tile_w": tile_w, "cols": cols,
            "groups": groups, "height": total,
        }

    def _update_scroll_bounds(self):
        body = self.body_rect()
        if body.width() < 100 or body.height() <= 0:
            return
        layout = self._layout(int(body.width()))
        self._max_scroll = max(0.0, layout["height"] - body.height())
        if self._scroll > self._max_scroll:
            self._scroll = self._scroll_target = self._max_scroll
            self._stop_scroll()

    def _layout_content(self):
        self._update_scroll_bounds()

    # ---------- 滚动 ----------

    def _stop_scroll(self):
        if self._scroll_anim is not None:
            self._scroll_anim.stop()
            self._scroll_anim = None

    def _scroll_to(self, target):
        target = max(0.0, min(float(target), self._max_scroll))
        self._scroll_target = target
        self._stop_scroll()
        start = self._scroll
        if abs(target - start) < 0.25:
            self._scroll = target
            self.update()
            return
        anim = QVariantAnimation(self)
        anim.setStartValue(start)
        anim.setEndValue(target)
        anim.setDuration(int(min(420, max(110, abs(target - start) * 1.2))))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(self._on_scroll_value)
        anim.finished.connect(self._on_scroll_finished)
        self._scroll_anim = anim
        anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)

    def _on_scroll_value(self, value):
        self._scroll = float(value)
        self.update()

    def _on_scroll_finished(self):
        self._scroll_anim = None
        self._scroll = self._scroll_target

    # ---------- 交互 ----------

    def _person_at(self, pos):
        for rect, index in self._hits:
            if rect.contains(QPointF(pos)):
                return index
        return -1

    def mouseMoveEvent(self, e):
        index = self._person_at(e.position())
        if index != self._hover_person:
            self._hover_person = index
            self.setCursor(Qt.CursorShape.PointingHandCursor if index >= 0
                           else Qt.CursorShape.ArrowCursor)
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self._hover_person != -1:
            self._hover_person = -1
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        index = self._person_at(e.position())
        if index >= 0 and index < len(self._flat):
            url = self._flat[index].get("url") or ""
            if url:
                QDesktopServices.openUrl(QUrl(url))
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def wheelEvent(self, e):
        delta = e.angleDelta().y()
        if self._max_scroll > 0.0 and delta:
            step = delta / 120.0 * self._SCROLL_STEP
            target = max(0.0, min(self._scroll_target - step, self._max_scroll))
            self._scroll_to(target)
            e.accept()
            return
        super().wheelEvent(e)

    # ---------- 绘制 ----------

    def _paint_content(self, p: QPainter, area: QRectF, dark: bool):
        self._paint_header(p, area, dark)
        self._hits = []
        body = self.body_rect()
        if body.width() < 100 or body.height() <= 0:
            self._max_scroll = 0.0
            return
        layout = self._layout(int(body.width()))
        view_h = body.height()
        max_scroll = max(0.0, layout["height"] - view_h)
        if self._scroll > max_scroll:
            self._scroll = self._scroll_target = max_scroll
            self._stop_scroll()
        self._max_scroll = max_scroll
        if max_scroll <= 0.0:
            self._scroll = self._scroll_target = 0.0

        accent = theme.st("accent", dark)
        x0 = body.left()
        inner_w = layout["inner_w"]
        oy = body.top() - self._scroll

        p.save()
        p.setClipRect(body)
        p.translate(0.0, oy)

        group_font = self._font(11, weight=QFont.Weight.DemiBold)
        count_font = self._font(9)
        for group in layout["groups"]:
            top = group["top"]
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(x0, top + 1, 2.5, self._GROUP_TITLE_H - 1),
                              1.2, 1.2)
            label = tr(group["label"])
            p.setFont(group_font)
            p.setPen(accent)
            p.drawText(QRectF(x0 + 12, top, inner_w - 12, self._GROUP_TITLE_H),
                       Qt.AlignLeft | Qt.AlignVCenter, label)
            label_w = QFontMetrics(group_font).horizontalAdvance(label)
            p.setFont(count_font)
            p.setPen(theme.st("placeholder", dark))
            p.drawText(QPointF(x0 + 12 + label_w + 8, top + 11),
                       str(len(group["people"])))
            for tile in group["tiles"]:
                r = tile["rect"].translated(x0, 0)
                self._paint_person(p, r, tile["idx"], tile["person"],
                                   dark, accent)
                view_rect = r.translated(0.0, oy).intersected(body)
                if view_rect.width() > 0 and view_rect.height() > 0:
                    self._hits.append((view_rect, tile["idx"]))
        p.restore()

        if max_scroll > 0.0:
            self._paint_scrollbar(p, body, layout, view_h, max_scroll, dark)

    def _paint_person(self, p, rect, index, person, dark, accent):
        hover = index == self._hover_person
        if hover:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.st("nav_hover", dark))
            p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        cx = rect.left() + 8 + self._AVATAR_PX / 2
        cy = rect.center().y()
        circle = QRectF(cx - self._AVATAR_PX / 2, cy - self._AVATAR_PX / 2,
                        self._AVATAR_PX, self._AVATAR_PX)

        pixmap = self._avatar_pixmap(person)
        if pixmap is not None:
            clip = QPainterPath()
            clip.addEllipse(circle)
            p.save()
            p.setClipPath(clip, Qt.ClipOperation.IntersectClip)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(circle, pixmap, QRectF(pixmap.rect()))
            p.restore()
            if hover:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(accent, 1.2))
                p.drawEllipse(circle.adjusted(0.6, 0.6, -0.6, -0.6))
        else:
            p.setPen(QPen(accent if hover else theme.st("panel_border", dark), 1))
            p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 36))
            p.drawEllipse(circle)
            initial = str(person.get("name", "?") or "?")[:1].upper()
            p.setFont(self._font(12, weight=QFont.Weight.DemiBold))
            p.setPen(QColor(accent))
            p.drawText(circle, Qt.AlignCenter, initial)

        text_left = rect.left() + 8 + self._AVATAR_PX + 10
        text_w = max(0.0, rect.right() - 8 - text_left)
        name = str(person.get("name", ""))
        login = credits.github_login(person.get("url"))
        if login:
            sub = f"@{login}"
        else:
            sub = str(person.get("note")
                      or (person.get("url") or "").split("://", 1)[-1])
        name_font = self._font(11, weight=QFont.Weight.Medium)
        p.setFont(name_font)
        p.setPen(QColor(accent) if hover else theme.st("title_text", dark))
        name_text = QFontMetrics(name_font).elidedText(
            name, Qt.ElideRight, int(max(1, text_w)))
        if sub:
            p.drawText(QPointF(text_left, cy - 1), name_text)
            sub_font = self._font(9)
            p.setFont(sub_font)
            p.setPen(QColor(accent) if hover else theme.st("sub_text", dark))
            sub_text = QFontMetrics(sub_font).elidedText(
                sub, Qt.ElideRight, int(max(1, text_w)))
            p.drawText(QPointF(text_left, cy + 14), sub_text)
        else:
            p.drawText(QPointF(text_left, cy + 4.5), name_text)

    def _paint_scrollbar(self, p, viewport, layout, view_h, max_scroll, dark):
        thumb_h = max(36.0, view_h * view_h / layout["height"])
        travel = view_h - thumb_h
        thumb_top = viewport.top() + travel * self._scroll / max_scroll
        x = viewport.right() - 8.0
        sub = theme.st("sub_text", dark)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 12) if not dark else QColor(255, 255, 255, 12))
        p.drawRoundedRect(QRectF(x, viewport.top(), 4, view_h), 2, 2)
        p.setBrush(QColor(sub.red(), sub.green(), sub.blue(), 120))
        p.drawRoundedRect(QRectF(x, thumb_top, 4, thumb_h), 2, 2)

    def _avatar_pixmap(self, person):
        """本地缓存的 GitHub 头像；未下载或不是 GitHub 链接返回 None。"""
        login = credits.github_login(person.get("url"))
        if not login:
            return None
        key = login.lower()
        if key in self._avatar_cache:
            return self._avatar_cache[key]
        path = credits.avatar_path(person.get("url"))
        pixmap = QPixmap(str(path)) if path is not None and path.exists() else None
        if pixmap is None or pixmap.isNull():
            self._avatar_cache[key] = None
            return None
        pixmap = pixmap.scaled(
            int(self._AVATAR_PX * 2), int(self._AVATAR_PX * 2),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation)
        self._avatar_cache[key] = pixmap
        return pixmap


def create_settings_pages() -> dict[str, SettingsPage]:
    """构建全部设置分类页面，键为分类 id，顺序：常规 / 个性化 / 安全 / 关于 / 致谢。"""
    pages: dict[str, SettingsPage] = {}

    specific = SettingsRowsPage("general")
    specific.add_section("about", "通用")
    specific.add_option("about", "version", "应用 · {name}")
    specific.add_section("language", "显示语言")
    # 「跟随系统」放在最左：默认档位对应滑块起始位置
    for key, label in ((i18n.LANG_SYSTEM, "跟随系统"),
                       (i18n.LANG_ZH, "简体中文"),
                       (i18n.LANG_EN, "English")):
        specific.add_option("language", key, label)
    # 退出时行为：点关闭键是退出程序还是缩到托盘（压制不受影响）
    specific.add_section("exit", "退出时行为")
    specific.add_option("exit", "quit", "退出程序")
    specific.add_option("exit", "tray", "缩到托盘")
    # 开机自启：以计划任务方式在登录时启动，实际状态以计划任务为准
    specific.add_section("autostart", "开机自启")
    specific.add_option("autostart", "off", "关闭")
    specific.add_option("autostart", "on", "开启")
    pages["general"] = specific

    personal = SettingsRowsPage("personal")
    personal.add_section("style", "界面风格")
    for key in theme.STYLE_KEYS:
        personal.add_option("style", key, theme.STYLE_LABEL[key])
    personal.add_section("theme", "深浅色模式")
    for key in theme.THEMES:
        personal.add_option("theme", key, theme.THEME_LABEL[key])
    pages["personal"] = personal

    security = SettingsRowsPage("security")
    security.add_section("sensitive", "敏感操作二次校验（Beta）")
    security.add_option("sensitive", "off", "关闭")
    security.add_option("sensitive", "on", "开启")
    pages["security"] = security

    pages["about"] = SettingsAboutPage()
    pages["thanks"] = SettingsThanksPage()

    # 初始档位与界面当前实际状态对齐
    initial = (
        ("style", theme.style_name()),
        ("theme", theme.theme_mode_name()),
        ("sensitive", "on" if store.sensitive_verify_required() else "off"),
        ("language", i18n.mode()),
        ("exit", store.get("exit_behavior", "quit")),
        ("autostart", "on" if autostart.is_enabled() else "off"),
    )
    for page in pages.values():
        for section_id, key in initial:
            page.select(section_id, key, animate=False)
    return pages
