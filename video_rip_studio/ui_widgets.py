"""Reusable Qt widgets, background worker, and asset path helpers."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QStackedWidget,
    QStyle,
    QStyleOptionButton,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from .core import Cancelled


class WorkspaceTabs(QWidget):
    """Independent tab strip + page stack, without QTabWidget's native base line.

    Preserve the small QTabWidget API used by existing pages and tests.
    """
    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self._header = QHBoxLayout()
        self._header.setContentsMargins(0, 0, 0, 0)
        self._header.setSpacing(0)
        self._bar = QTabBar(self)
        self._bar.setObjectName('workspaceTabBar')
        self._bar.setDrawBase(False)
        self._bar.setExpanding(False)
        self._bar.setFocusPolicy(Qt.TabFocus)
        self._header.addWidget(self._bar, 0, Qt.AlignBottom)
        self._header.addStretch(1)
        body.addLayout(self._header)
        self._pages = QStackedWidget(self)
        self._pages.setObjectName('workspacePages')
        body.addWidget(self._pages, 1)
        self._bar.currentChanged.connect(self._switch_page)

    def _switch_page(self, index):
        if 0 <= index < self._pages.count():
            self._pages.setCurrentIndex(index)
        self.currentChanged.emit(index)

    def setCornerWidget(self, widget, corner=Qt.TopRightCorner):
        # Logo resides in a plain layout, never in QTabWidget's corner machinery.
        self._header.addWidget(widget, 0, Qt.AlignRight | Qt.AlignVCenter)

    def addTab(self, page, label):
        return self.insertTab(self._pages.count(), page, label)

    def insertTab(self, index, page, label):
        index = max(0, min(index, self._pages.count()))
        self._pages.insertWidget(index, page)
        self._bar.insertTab(index, label)
        if self._pages.currentIndex() != self._bar.currentIndex():
            self._pages.setCurrentIndex(self._bar.currentIndex())
        return index

    def count(self):
        return self._pages.count()

    def widget(self, index):
        return self._pages.widget(index)

    def tabText(self, index):
        return self._bar.tabText(index)

    def setCurrentIndex(self, index):
        self._bar.setCurrentIndex(index)
        if self._pages.currentIndex() != index and 0 <= index < self._pages.count():
            self._pages.setCurrentIndex(index)

    def currentIndex(self):
        return self._bar.currentIndex()

    def tabBar(self):
        return self._bar


class SoftComboBox(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        try:
            base = self.palette().base().color()
            dark = base.lightness() < 140
        except Exception:
            dark = True
        pen = QPen(QColor('#dceff3' if dark else '#35586a'))
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        x = self.width() - 18
        y = self.height() / 2.0
        painter.drawLine(int(x - 4), int(y - 2), int(x), int(y + 2))
        painter.drawLine(int(x), int(y + 2), int(x + 4), int(y - 2))
        painter.end()


class SoftCheckBox(QCheckBox):
    """Clear check mark for both themes; stays a native, accessible checkbox."""

    def paintEvent(self, event):
        super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(QStyle.SE_CheckBoxIndicator, option, self)
        if not indicator.isValid():
            return
        theme = getattr(self.window(), '_theme', 'Koyu')
        light = theme == 'Açık'
        checked = self.isChecked()
        enabled = self.isEnabled()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        box = indicator.adjusted(1, 1, -1, -1)
        if checked and enabled:
            fill, edge = QColor('#55b7a9'), QColor('#55b7a9')
        elif checked:
            fill, edge = QColor('#a0c9c4'), QColor('#a0c9c4')
        elif light:
            fill, edge = QColor('#ffffff'), QColor('#93afbd')
        else:
            fill, edge = QColor('#192b39'), QColor('#7c9cad')
        painter.setBrush(fill)
        painter.setPen(QPen(edge, 1.2))
        painter.drawRoundedRect(box, 4, 4)
        if checked:
            cx, cy = box.center().x(), box.center().y()
            path = QPainterPath()
            path.moveTo(cx - 4.5, cy)
            path.lineTo(cx - 1.1, cy + 3.2)
            path.lineTo(cx + 5.0, cy - 3.6)
            pen = QPen(QColor('#103d3a') if enabled else QColor('#54716e'), 2.1)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        painter.end()


def asset_path(*parts):
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
    return base.joinpath('assets', *parts)


class Worker(QThread):
    progress = Signal(int, str, str)
    success = Signal(object)
    failure = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.success.emit(self.function(self.progress.emit))
        except Cancelled as e:
            self.failure.emit(str(e))
        except Exception as e:
            self.failure.emit(str(e))


class HomeLogHost(QWidget):
    """Flexible blank area; an inline journal overlays the same allotted space.

    The journal must not create a second row in the Home scroll layout;
    otherwise QScrollArea grows its content and introduces a scrollbar.
    """

    def resizeEvent(self, event):
        super().resizeEvent(event)
        panel = getattr(self, 'log_panel', None)
        if panel is not None:
            panel.setGeometry(self.rect())
