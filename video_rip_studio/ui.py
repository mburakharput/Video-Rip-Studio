import os
import sys
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QUrl, QTimer, QPoint
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QComboBox, QSpinBox, QLineEdit, QTextEdit,
    QProgressBar, QGroupBox, QFormLayout, QMessageBox, QScrollArea, QCheckBox, QTabWidget, QTabBar, QListWidget, QListWidgetItem, QFrame, QDialog, QStackedWidget, QStyle, QStyleOptionButton, QSizePolicy
)
from . import __version__
from .core import find_tools, probe, Encoder, Cancelled
from .profiles import PROFILES, GPU_PROFILE, GPU_PROFILES
from .encoders import check_gpu_encoder, GPUCapability, GPU_ENCODERS
from .settings import ProcessingOptions, save_preset, load_preset, save_media_preset, load_media_preset
from .jobs import Job, QueueRunner, comparison_report, recover_queue_report
from .media_tasks import MediaTask, suggest_available_output
from .history import list_history
from .hardware import detect_hardware, fallback_hardware, recommend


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
        # Match the native checkbox layout (including label, RTL and scaling).
        # super().paintEvent(event) has already painted the label and focus cue.
        # Only the indicator is overlaid, never the text.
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
            # A hand-drawn tick rather than a filled square / platform glyph.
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


STYLE = """
/* Soft slate / sea-glass design language. Legible on dark backgrounds. */
QWidget { background:#121d2a; color:#e5eef5; font:13px 'Segoe UI'; }
QMainWindow, QDialog { background:#121d2a; }
QLabel#title { font-size:21px; font-weight:700; background:transparent; color:#f0f7fb; }
QLabel#cornerBrand { font-size:13px; font-weight:700; background:transparent; color:#c6e5e1; }
QLabel#settingsHeading { font-size:20px; font-weight:700; color:#eff8fa; background:transparent; }
QLabel#eyebrow { color:#8cd6cf; font-size:11px; font-weight:650; background:transparent; }
QLabel#muted { color:#aebfcc; font-size:12px; background:transparent; }
QLabel#hardwareInfo { color:#b5cad6; font-size:12px; background:transparent; }
QLabel#metricValue { font-size:17px; font-weight:700; color:#edf6f9; background:transparent; border:0; }
QLabel#metricCaption { color:#aabfcf; font-size:12px; background:transparent; border:0; }
QLabel#operationStatus { color:#bce4df; font-weight:600; background:transparent; }
QFrame#metricCard { background:#1a2b39; border:1px solid #304959; border-radius:12px; }
QFrame#mediaTaskSummary { background:#192c3b; border:1px solid #345364; border-radius:12px; }
QFrame#actionDock { background:#1b2a39; border:1px solid #2c4152; border-radius:12px; }
QFrame#logPanel { background:#172735; border:1px solid #345364; border-radius:12px; }
QTabWidget::pane { background:#121d2a; border:none; margin-top:-3px; padding-top:0px; }
QTabBar { border:0; background:transparent; }
QStackedWidget#workspacePages { border:0; background:transparent; }
QTabBar::base { border:0; background:transparent; height:0px; }
QTabWidget#workspaceTabs::pane { border:0px; background:transparent; top:0px; }
QTabWidget#workspaceTabs::tab-bar { alignment:left; }
QTabBar::tab { background:#1a2c3b; color:#c6d8e4; padding:9px 14px; margin-right:5px; border:1px solid #23394a; border-radius:9px; font-weight:600; }
QTabBar::tab:hover { background:#274251; color:#f2f9fb; }
QTabBar::tab:selected { background:#346a6f; border-color:#467b80; color:#f3fffc; }
QGroupBox { border:1px solid #304658; border-radius:12px; margin-top:13px; padding:11px 11px 10px; font-weight:600; background:transparent; }
QGroupBox::title { subcontrol-origin:margin; left:13px; padding:0 7px; color:#b6d4e5; background:#121d2a; }
QPushButton { background:#253a4e; color:#e2edf5; border:1px solid #385269; border-radius:9px; padding:8px 13px; font-weight:600; }
QPushButton:hover { background:#335268; border-color:#577689; }
QPushButton:pressed { background:#294657; }
QPushButton:focus { border:1px solid #80c8c6; }
QPushButton#primary { background:#72d4c7; color:#133532; border:1px solid #72d4c7; }
QPushButton#primary:hover { background:#8be0d6; border-color:#8be0d6; }
QPushButton:disabled { background:#1c2b39; color:#728597; border-color:#283b4d; }
QLineEdit, QSpinBox, QComboBox, QTextEdit, QListWidget {
    background:#1a2a39; color:#e5eef5; border:1px solid #355064;
    border-radius:9px; padding:6px; selection-background-color:#427c7c;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QListWidget:focus { border-color:#73bfc1; }
QComboBox::drop-down { border:0; width:25px; }
QComboBox QAbstractItemView { background:#1c2d3c; color:#e4eef5; border:1px solid #405d70; selection-background-color:#356d70; }
QCheckBox { spacing:7px; background:transparent; }
QCheckBox::indicator { width:15px; height:15px; }
QProgressBar { background:#233647; border:0; border-radius:6px; text-align:center; min-height:14px; max-height:17px; color:#e7f2f5; }
QProgressBar::chunk { background:#5eb5a9; border-radius:6px; }
QTextEdit { font:12px 'Consolas'; }
/* Softer interactions across Windows: subtle hover/keyboard focus feedback. */
QToolTip { background:#223747; color:#eff8fa; border:1px solid #557587; border-radius:6px; padding:5px 8px; }
QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QTextEdit:hover, QListWidget:hover { border-color:#527184; }
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled { color:#8597a5; background:#182633; border-color:#2b3e4d; }
QComboBox::drop-down:hover { background:transparent; }
QSpinBox::up-button, QSpinBox::down-button { background:#233b4d; border:0; width:19px; }
QSpinBox::up-button { border-top-right-radius:7px; }
QSpinBox::down-button { border-bottom-right-radius:7px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#365b67; }
QTabBar::tab:focus { border-color:#8bd3cd; }
QScrollArea { background:transparent; border:0; }
QTextEdit:read-only { background:#172735; }

/* Slim and rounded scrollbars, no exposed arrow buttons or chunky track. */
QScrollBar:vertical { background:transparent; width:11px; margin:2px 1px 2px 1px; border:0; }
QScrollBar::handle:vertical { background:#466171; min-height:32px; border:2px solid #121d2a; border-radius:5px; }
QScrollBar::handle:vertical:hover { background:#75b1b4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; border:0; background:transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:11px; margin:1px 2px; border:0; }
QScrollBar::handle:horizontal { background:#466171; min-width:32px; border:2px solid #121d2a; border-radius:5px; }
QScrollBar::handle:horizontal:hover { background:#75b1b4; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; border:0; background:transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
"""

LIGHT_STYLE = """
/* Soft slate / sea-glass design language. Legible on dark backgrounds. */
QWidget { background:#f5f8fb; color:#223e50; font:13px 'Segoe UI'; }
QMainWindow, QDialog { background:#f5f8fb; }
QLabel#cornerBrand { font-size:13px; font-weight:700; background:transparent; color:#397b79; }
QLabel#settingsHeading { font-size:20px; font-weight:700; color:#173c4d; background:transparent; }
QLabel#title { font-size:21px; font-weight:700; background:transparent; color:#173b4e; }
QLabel#eyebrow { color:#237f7c; font-size:11px; font-weight:650; background:transparent; }
QLabel#muted { color:#536979; font-size:12px; background:transparent; }
QLabel#hardwareInfo { color:#455d70; font-size:12px; background:transparent; }
QLabel#metricValue { font-size:17px; font-weight:700; color:#173c4d; background:transparent; border:0; }
QLabel#metricCaption { color:#596e7e; font-size:12px; background:transparent; border:0; }
QLabel#operationStatus { color:#1e776f; font-weight:600; background:transparent; }
QFrame#metricCard { background:#ffffff; border:1px solid #d7e4eb; border-radius:12px; }
QFrame#mediaTaskSummary { background:#eff7f8; border:1px solid #b5d2d8; border-radius:12px; }
QFrame#actionDock { background:#edf3f8; border:1px solid #d8e5ed; border-radius:12px; }
QFrame#logPanel { background:#ffffff; border:1px solid #c7dce6; border-radius:12px; }
QTabWidget::pane { background:#f5f8fb; border:none; margin-top:-3px; padding-top:0px; }
QTabBar { border:0; background:transparent; }
QStackedWidget#workspacePages { border:0; background:transparent; }
QTabBar::base { border:0; background:transparent; height:0px; }
QTabWidget#workspaceTabs::pane { border:0px; background:transparent; top:0px; }
QTabWidget#workspaceTabs::tab-bar { alignment:left; }
QTabBar::tab { background:#e9f0f6; color:#385467; padding:9px 14px; margin-right:5px; border:1px solid #dce6ee; border-radius:9px; font-weight:600; }
QTabBar::tab:hover { background:#dceaf0; color:#173c4d; }
QTabBar::tab:selected { background:#c9e9e6; border-color:#b2dad7; color:#173c4d; }
QGroupBox { border:1px solid #d8e4ec; border-radius:12px; margin-top:13px; padding:11px 11px 10px; font-weight:600; background:transparent; }
QGroupBox::title { subcontrol-origin:margin; left:13px; padding:0 7px; color:#496c7e; background:#f5f8fb; }
QPushButton { background:#e8f0f6; color:#263f52; border:1px solid #cedee8; border-radius:9px; padding:8px 13px; font-weight:600; }
QPushButton:hover { background:#d6e8ef; border-color:#8bbbc9; }
QPushButton:pressed { background:#cde3e7; }
QPushButton:focus { border:1px solid #7bbcb8; }
QPushButton#primary { background:#73d1c4; color:#12413d; border:1px solid #73d1c4; }
QPushButton#primary:hover { background:#8be0d4; border-color:#8be0d4; }
QPushButton:disabled { background:#eef3f7; color:#8c9baa; border-color:#d8e2e9; }
QLineEdit, QSpinBox, QComboBox, QTextEdit, QListWidget {
    background:#ffffff; color:#223e50; border:1px solid #d2e0eb;
    border-radius:9px; padding:6px; selection-background-color:#b3dcd9;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QListWidget:focus { border-color:#70b8b6; }
QComboBox::drop-down { border:0; width:25px; }
QComboBox QAbstractItemView { background:#ffffff; color:#263f52; border:1px solid #c9dce7; selection-background-color:#c6e6e3; }
QCheckBox { spacing:7px; background:transparent; }
QCheckBox::indicator { width:15px; height:15px; }
QProgressBar { background:#e3edf3; border:0; border-radius:6px; text-align:center; min-height:14px; max-height:17px; color:#274357; }
QProgressBar::chunk { background:#5cb7ae; border-radius:6px; }
QTextEdit { font:12px 'Consolas'; }
/* Softer interactions across Windows: subtle hover/keyboard focus feedback. */
QToolTip { background:#ffffff; color:#25485a; border:1px solid #abc6d4; border-radius:6px; padding:5px 8px; }
QLineEdit:hover, QSpinBox:hover, QComboBox:hover, QTextEdit:hover, QListWidget:hover { border-color:#98becd; }
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled { color:#8f9da9; background:#edf3f8; border-color:#d8e2e9; }
QComboBox::drop-down:hover { background:#d9e9ef; border-top-right-radius:8px; border-bottom-right-radius:8px; }
QSpinBox::up-button, QSpinBox::down-button { background:#e6f0f6; border:0; width:19px; }
QSpinBox::up-button { border-top-right-radius:7px; }
QSpinBox::down-button { border-bottom-right-radius:7px; }
QSpinBox::up-button:hover, QSpinBox::down-button:hover { background:#d0e5ea; }
QTabBar::tab:focus { border-color:#66b6ac; }
QScrollArea { background:transparent; border:0; }
QTextEdit:read-only { background:#ffffff; }

/* Slim and rounded scrollbars, no exposed arrow buttons or chunky track. */
QScrollBar:vertical { background:transparent; width:11px; margin:2px 1px 2px 1px; border:0; }
QScrollBar::handle:vertical { background:#bdcdd9; min-height:32px; border:2px solid #f5f8fb; border-radius:5px; }
QScrollBar::handle:vertical:hover { background:#78b9b5; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; border:0; background:transparent; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QScrollBar:horizontal { background:transparent; height:11px; margin:1px 2px; border:0; }
QScrollBar::handle:horizontal { background:#bdcdd9; min-width:32px; border:2px solid #f5f8fb; border-radius:5px; }
QScrollBar::handle:horizontal:hover { background:#78b9b5; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width:0; border:0; background:transparent; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background:transparent; }
"""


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


class Window(QMainWindow):
    def __init__(self, persist=True):
        super().__init__()
        self.setWindowTitle(f'Video Rip Studio • v{__version__}')
        for candidate in (asset_path('app.ico'), asset_path('app-icon.png')):
            if candidate.exists():
                self.setWindowIcon(QIcon(str(candidate)))
                break
        self.setMinimumSize(820, 600)
        self.setAcceptDrops(True)
        self.settings = QSettings('VideoRipStudio', 'Studio') if persist else None
        self._theme = str(self.settings.value('ui/theme', 'Koyu')) if self.settings else 'Koyu'
        if self._theme not in ('Koyu', 'Açık'):
            self._theme = 'Koyu'
        self._remember_size = self.settings.value('ui/remember_size', True, type=bool) if self.settings else False
        self._remember_tab = self.settings.value('ui/remember_tab', False, type=bool) if self.settings else False
        self.resize(1120, 750)
        if self.settings and self._remember_size:
            saved = self.settings.value('ui/window_size')
            if saved is not None and hasattr(saved, 'width') and hasattr(saved, 'height'):
                if saved.width() >= 820 and saved.height() >= 600:
                    self.resize(saved)
        self.apply_theme(self._theme)
        self.media = None
        self.worker = None
        self.encoder = None
        self.tools = None
        self.log_path = None
        self.close_pending = False
        self.busy = False
        self.hardware_busy = True
        self.hardware = fallback_hardware()
        self.tuning = recommend(self.hardware)
        self.applying_profile = False
        self.gpu = GPUCapability(False, 'GPU desteği kontrol ediliyor…')
        self.gpu_capabilities = {name: self.gpu for name in GPU_ENCODERS}
        self.queued = []
        self.last_report = None
        self.history_entries = []
        # Workspace navigation is separate from the permanent action/status dock.
        # Only the Home page scrolls; action buttons never disappear below the fold.
        root = QWidget()
        self.setCentralWidget(root)
        shell = QVBoxLayout(root)
        shell.setContentsMargins(12, 8, 12, 8)
        shell.setSpacing(6)
        self.advanced = WorkspaceTabs()
        self.advanced.setObjectName('workspaceTabs')
        shell.addWidget(self.advanced, 1)
        home_scroll = QScrollArea()
        self.home_scroll = home_scroll
        home_scroll.setWidgetResizable(True)
        home_scroll.setFrameShape(QScrollArea.NoFrame)
        home = QWidget()
        home_scroll.setWidget(home)
        layout = QVBoxLayout(home)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)
        # Compact brand in the upper-right corner, independent of Home scrolling.
        brand = QWidget()
        brand_line = QHBoxLayout(brand)
        brand_line.setContentsMargins(7, 3, 8, 1)
        brand_line.setSpacing(7)
        logo_file = asset_path('app-icon.png')
        if logo_file.is_file():
            logo = QPixmap(str(logo_file))
            if not logo.isNull():
                brand_icon = QLabel()
                brand_icon.setPixmap(logo.scaled(25, 25, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                brand_line.addWidget(brand_icon)
        brand_name = QLabel('Video Rip Studio')
        brand_name.setObjectName('cornerBrand')
        brand_name.setToolTip(f'Video Rip Studio · v{__version__}')
        brand_line.addWidget(brand_name)
        self.advanced.setCornerWidget(brand, Qt.TopRightCorner)
        top = QHBoxLayout()
        self.add = QPushButton('+  Video ekle')
        self.add.setObjectName('primary')
        self.add.clicked.connect(self.choose_video)
        top.addWidget(self.add)
        # Start and cancel actions belong beside the source-selection control,
        # not in the bottom footer reserved for progress and the activity log.
        self.action_controls = QWidget(home)
        self.action_controls.setObjectName('actionControls')
        actions = QHBoxLayout(self.action_controls)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(6)
        self.test_button = QPushButton('Test kesiti oluştur')
        self.encode_button = QPushButton('Tüm videoyu kodla')
        self.encode_button.setObjectName('primary')
        self.cancel_button = QPushButton('İptal et')
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel)
        self.test_button.clicked.connect(lambda: self.encode(True))
        self.encode_button.clicked.connect(lambda: self.encode(False))
        actions.addWidget(self.test_button)
        actions.addWidget(self.encode_button)
        actions.addWidget(self.cancel_button)
        top.addWidget(self.action_controls)
        top.addStretch()
        layout.addLayout(top)
        self.tool_status = QLabel('Araçlar: PATH veya uygulama yanındaki ffmpeg klasörü kullanılır.')
        self.tool_status.setObjectName('muted')
        self.tool_status.setMaximumHeight(22)
        self.tool_status.setVisible(False)  # Araç bilgisi yardım ekranında / durum mesajlarında bulunur.
        self.hardware_label = QLabel('Donanım algılanıyor…')
        self.hardware_label.setWordWrap(False)
        self.hardware_label.setObjectName('hardwareInfo')
        self.hardware_label.setMinimumHeight(32)
        self.hardware_label.setMaximumHeight(38)
        layout.addWidget(self.hardware_label)
        summary = QHBoxLayout()
        self.metric_source = self.make_metric(summary, 'Kaynak', 'Video seçilmedi')
        self.metric_queue = self.make_metric(summary, 'İş kuyruğu', '0 bekliyor')
        self.metric_progress = self.make_metric(summary, 'İşlem', 'Hazır')
        layout.addLayout(summary)
        source = QGroupBox('01  /  KAYNAK VE ANALİZ')
        source_layout = QVBoxLayout(source)
        self.file_label = QLabel('Henüz video eklenmedi')
        self.file_label.setWordWrap(True)
        self.details = QLabel('MKV, MP4, MOV, AVI, WebM, M4V veya TS dosyası seçin.')
        self.details.setWordWrap(True)
        self.details.setObjectName('muted')
        source_layout.addWidget(self.file_label)
        source_layout.addWidget(self.details)
        output_box = QGroupBox('02  /  GÜVENLİ ÇIKTI')
        output_layout = QHBoxLayout(output_box)
        default_output = str(Path.home() / 'Videos' / 'Video Rip Studio')
        self.output = QLineEdit(self.settings.value('output', default_output) if self.settings else default_output)
        self.browse_output = QPushButton('Klasör seç')
        self.browse_output.clicked.connect(self.choose_output)
        self.open_output = QPushButton('Çıktıyı aç')
        self.open_output.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.output.text())))
        output_layout.addWidget(self.output, 1)
        output_layout.addWidget(self.browse_output)
        output_layout.addWidget(self.open_output)
        # Keep the upper forms at natural height; the log (or empty spacer)
        # alone receives additional vertical space in the Home viewport.
        source.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        output_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        source_and_output = QHBoxLayout()
        source_and_output.setSpacing(8)
        source_and_output.addWidget(source, 3)
        source_and_output.addWidget(output_box, 4)
        layout.addLayout(source_and_output)
        options = QHBoxLayout()
        profile_box = QGroupBox('03  /  KODLAMA PROFİLİ')
        form = QFormLayout(profile_box)
        form.setVerticalSpacing(5)
        self.engine = SoftComboBox()
        self.engine.addItems(['CPU kalite · x265', 'GPU hız · NVIDIA NVENC',
                              'GPU hız · Intel QSV', 'GPU hız · AMD AMF'])
        for index in range(1, 4):
            self.engine.model().item(index).setEnabled(False)
        self.engine.currentIndexChanged.connect(self.mode_changed)
        form.addRow('Kodlama yöntemi', self.engine)
        self.profile = SoftComboBox()
        self.profile.addItems([p.label for p in PROFILES])
        self.crf = QSpinBox()
        self.crf.setRange(16,35)
        self.crf.setValue(25)
        self.profile.currentIndexChanged.connect(self.profile_changed)
        self.crf.valueChanged.connect(self.manual_changed)
        self.auto_profile = SoftCheckBox('Donanıma göre otomatik profil')
        self.auto_profile.setChecked(True)
        self.auto_profile.toggled.connect(self.auto_changed)
        form.addRow(self.auto_profile)
        form.addRow('CPU profili · 720p / 10-bit', self.profile)
        self.quality_label = QLabel('CRF · düşük = daha yüksek kalite')
        form.addRow(self.quality_label, self.crf)
        self.profile_note = QLabel('Donanım bilgisi bekleniyor…')
        self.profile_note.setWordWrap(True)
        self.profile_note.setObjectName('muted')
        self.profile_note.setMinimumHeight(0)
        form.addRow(self.profile_note)
        preset_row = QHBoxLayout()
        self.save_settings = QPushButton('Ayarları kaydet')
        self.load_settings = QPushButton('Ayarları yükle')
        self.save_settings.clicked.connect(self.export_preset)
        self.load_settings.clicked.connect(self.import_preset)
        preset_row.addWidget(self.save_settings)
        preset_row.addWidget(self.load_settings)
        form.addRow(preset_row)
        clip = QGroupBox('04  /  KISA TEST KESİTİ')
        clip_form = QFormLayout(clip)
        clip_form.setVerticalSpacing(7)
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setSuffix(' sn')
        self.length = QSpinBox()
        self.length.setRange(1,300)
        self.length.setValue(30)
        self.length.setSuffix(' sn')
        clip_form.addRow('Başlangıç', self.start)
        clip_form.addRow('Süre', self.length)
        clip_note = QLabel('Öneri: hareketli veya karanlık bir sahne seç.\nCRF dosya boyutu garantisi vermez.')
        clip_note.setWordWrap(True)
        clip_note.setObjectName('muted')
        clip_form.addRow(clip_note)
        # Give both cards the same height; keep the controls aligned at the top.
        profile_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        clip.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self.home_profile_card = profile_box
        options.addWidget(profile_box, 3)
        options.addWidget(clip, 2)
        layout.addLayout(options)
        # When the log is closed, this spacer absorbs the empty lower area.
        # When opened, the inline log replaces the spacer without covering cards.
        self.home_fill = HomeLogHost(home)
        self.home_fill.setObjectName('homeEmptySpace')
        self.home_fill.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        fill_layout = QVBoxLayout(self.home_fill)
        fill_layout.setContentsMargins(0, 0, 0, 0)
        fill_layout.setSpacing(0)
        fill_layout.addStretch(1)
        fill_buttons = QHBoxLayout()
        fill_buttons.setContentsMargins(0, 0, 0, 0)
        fill_buttons.addStretch(1)
        self.toggle_log = QPushButton('Günlük', self.home_fill)
        self.toggle_log.setCheckable(True)
        self.toggle_log.setToolTip('İşlem günlüğünü ana ekranın alt bölümünde göster.')
        self.toggle_log.toggled.connect(self.toggle_log_visibility)
        fill_buttons.addWidget(self.toggle_log)
        fill_layout.addLayout(fill_buttons)
        layout.addWidget(self.home_fill, 1)
        self.build_processing_tab()
        self.build_queue_tab()
        self.build_history_tab()
        self.build_comparison_tab()
        self.build_settings_tab()
        self.build_media_tab()
        # Keep only progress and status in the permanent footer.
        action_dock = QFrame()
        action_dock.setObjectName('actionDock')
        dock = QVBoxLayout(action_dock)
        dock.setContentsMargins(8, 4, 8, 4)
        dock.setSpacing(2)
        self.progress_footer_layout = dock
        self.progress_footer_frame = action_dock
        self.bar = QProgressBar()
        self.bar.setValue(0)
        self.bar.setVisible(False)  # Percent is meaningful only while a task runs.
        dock.addWidget(self.bar)
        self.progress_caption = QLabel('Hazır · %0')
        self.progress_caption.setObjectName('operationStatus')
        self.progress_caption.setVisible(False)
        dock.addWidget(self.progress_caption)
        self.status = QLabel('Hazır · Kaynak dosyanız korunur; her çıktı benzersiz adla kaydedilir.')
        self.status.setWordWrap(True)
        dock.addWidget(self.status)
        # Expandable log inside the main window; the permanent action dock stays below.
        self.log_panel = QFrame(self.home_fill)
        self.log_panel.setObjectName('logPanel')
        # Overlay the already allocated flexible space; never add a new
        # layout row when the journal opens (v38-v43 scroll regression).
        self.log_panel.setMinimumHeight(0)
        self.log_panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        log_layout = QVBoxLayout(self.log_panel)
        log_layout.setContentsMargins(10, 6, 10, 8)
        log_layout.setSpacing(4)
        self.log_panel_layout = log_layout
        log_toolbar = QHBoxLayout()
        log_toolbar.setSpacing(6)
        log_toolbar.addWidget(QLabel('İşlem ayrıntıları'))
        log_toolbar.addStretch()
        self.copy_log = QPushButton('Metni kopyala')
        self.copy_log.setToolTip('Görünen günlük metnini kopyalar; günlük dosyasını değiştirmez.')
        self.copy_log.clicked.connect(self.copy_log_text)
        log_toolbar.addWidget(self.copy_log)
        self.clear_log = QPushButton('Ekranı temizle')
        self.clear_log.setToolTip('Yalnızca görünür metni temizler; FFmpeg günlük dosyasını değiştirmez.')
        log_toolbar.addWidget(self.clear_log)
        log_file_button = QPushButton('Günlük dosyasını aç')
        log_file_button.clicked.connect(self.open_log)
        log_toolbar.addWidget(log_file_button)
        self.close_log = QPushButton('Günlüğü kapat', self.log_panel)
        self.close_log.setToolTip('Günlüğü gizler; kayıtları silmez.')
        self.close_log.clicked.connect(lambda: self.toggle_log.setChecked(False))
        log_toolbar.addWidget(self.close_log)
        log_layout.addLayout(log_toolbar)
        self.log = QTextEdit(self.log_panel)
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(0)
        self.log.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.log.setPlaceholderText('Henüz işlem günlüğü oluşmadı.')
        self.clear_log.clicked.connect(self.log.clear)
        log_layout.addWidget(self.log, 1)
        self.log_panel.setVisible(False)
        # The log is a child of HomeLogHost, not a second QVBoxLayout row.
        # Its size is exactly the space that Qt has already given the host.
        self.home_fill.log_panel = self.log_panel
        self.log_panel.setGeometry(self.home_fill.rect())
        shell.addWidget(action_dock, 0)
        self.advanced.insertTab(0, home_scroll, 'Ana ekran')
        initial_tab = 0
        if self.settings and self._remember_tab:
            try:
                initial_tab = int(self.settings.value('ui/last_tab', 0))
            except (ValueError, TypeError):
                initial_tab = 0
        self.advanced.setCurrentIndex(max(0, min(initial_tab, self.advanced.count() - 1)))
        self.advanced.currentChanged.connect(self.update_workspace)
        self.update_workspace(self.advanced.currentIndex())
        self.output.editingFinished.connect(self.refresh_history)
        self.refresh_history()
        self.folder = ''
        self.update_worker = None
        self.set_busy(False)
        self.message('Video Rip Studio hazır. İlk adım: Video ekle.')
        self.hardware_worker = Worker(lambda progress: self.detect_setup(), self)
        self.hardware_worker.success.connect(self.hardware_detected)
        self.hardware_worker.failure.connect(self.hardware_failed)
        self.hardware_worker.finished.connect(self.hardware_finished)
        self.hardware_worker.start()

    @staticmethod
    def make_metric(parent_layout, caption, initial):
        card = QFrame()
        card.setObjectName('metricCard')
        box = QVBoxLayout(card)
        box.setContentsMargins(11, 6, 11, 6)
        box.setSpacing(2)
        name = QLabel(caption)
        name.setObjectName('metricCaption')
        value = QLabel(initial)
        value.setObjectName('metricValue')
        value.setWordWrap(True)
        box.addWidget(name)
        box.addWidget(value)
        card.setFixedHeight(55)
        parent_layout.addWidget(card, 1)
        return value

    def update_workspace(self, index):
        """Show encoding actions on Home; progress stays visible everywhere."""
        self.action_controls.setVisible(index == 0)
        self.progress_caption.setVisible(False)
        if index == 0 and self.toggle_log.isChecked():
            QTimer.singleShot(0, self.fit_home_log_height)

    def fit_home_log_height(self):
        """Fill the existing lower Home space without enlarging scroll content."""
        if not self.toggle_log.isChecked() or not self.log_panel.isVisible():
            return
        self.home_scroll.widget().layout().activate()
        self.log_panel.setGeometry(self.home_fill.rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'log_panel') and self.log_panel.isVisible():
            QTimer.singleShot(0, self.fit_home_log_height)

    def toggle_log_visibility(self, visible):
        """Use the free lower Home area; leave cards and progress dock separate."""
        # The host must remain in the layout in both states. Only its toggle
        # button changes visibility; the journal paints in the very same area.
        self.toggle_log.setVisible(not visible)
        # Keep the progress bar in the same panel as the journal when open.
        # When closed, it returns to the small permanent status footer.
        if visible:
            self.progress_footer_layout.removeWidget(self.bar)
            self.log_panel_layout.addWidget(self.bar, 0)
        else:
            self.log_panel_layout.removeWidget(self.bar)
            self.progress_footer_layout.insertWidget(0, self.bar)
        self.bar.setVisible(bool(self.busy))
        self.log_panel.setVisible(visible)
        if visible:
            self.log_panel.setGeometry(self.home_fill.rect())
            self.log_panel.raise_()
        self.home_scroll.widget().layout().activate()
        if visible:
            QTimer.singleShot(0, self.fit_home_log_height)

    def copy_log_text(self):
        text = self.log.toPlainText()
        if text:
            QApplication.clipboard().setText(text)

    def update_queue_metric(self):
        counts = {status: sum(e['status'] == status for e in self.queued)
                  for status in ('pending', 'completed', 'failed', 'cancelled')}
        self.metric_queue.setText(
            f"{counts['pending']} bekliyor · {counts['completed']} tamamlandı"
            + (f" · {counts['failed']} hata" if counts['failed'] else ''))

    def update_history_actions(self, *args):
        selected = 0 <= self.history_list.currentRow() < len(self.history_entries)
        self.history_open.setEnabled(selected)
        self.history_retry.setEnabled(selected and not self.busy and not self.hardware_busy)

    def apply_theme(self, theme):
        """Apply styles instantly; persist only for normal sessions."""
        if theme not in ('Koyu', 'Açık'):
            theme = 'Koyu'
        self._theme = theme
        stylesheet = LIGHT_STYLE if theme == 'Açık' else STYLE
        self.setStyleSheet(stylesheet)
        if self.settings:
            self.settings.setValue('ui/theme', theme)

    def build_media_tab(self):
        """Additional opt-in tasks, driven by the existing queue and cancel button."""
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(22, 16, 22, 12)
        outer.setSpacing(10)
        outer.setAlignment(Qt.AlignTop)
        heading = QLabel('Video ve ses işlemleri')
        heading.setObjectName('settingsHeading')
        outer.addWidget(heading)
        note = QLabel('Yalnızca kuyruğa eklenir; siz İş kuyruğu sekmesinde Başlat demeden işlem yapılmaz. Kaynak dosya korunur.')
        note.setWordWrap(True)
        note.setObjectName('muted')
        outer.addWidget(note)
        source_row = QHBoxLayout()
        self.media_task_source = QLineEdit()
        self.media_task_source.setPlaceholderText('Video veya ses dosyasını seçin ya da sürükleyin…')
        self.media_task_source.setAcceptDrops(False)
        source_row.addWidget(self.media_task_source, 1)
        choose = QPushButton('Dosya seç')
        choose.clicked.connect(self.choose_media_task_source)
        source_row.addWidget(choose)
        outer.addLayout(source_row)
        self.media_task_suggestions = QLabel('Bir kaynak seçildiğinde uygun işlem önerileri gösterilir.')
        self.media_task_suggestions.setObjectName('muted')
        self.media_task_suggestions.setWordWrap(True)
        outer.addWidget(self.media_task_suggestions)
        self.media_task_kind = SoftComboBox()
        for title, kind in (
                ('Video dönüştür', 'convert_video'),
                ('Kapsayıcı değiştir (remux)', 'remux'),
                ('Ses çıkar', 'extract_audio'),
                ('Ses dosyasını dönüştür', 'convert_audio'),
                ('Videodan sesi kaldır', 'remove_audio'),
                ('Otomatik altyazı (yerel Whisper)', 'transcribe')):
            self.media_task_kind.addItem(title, kind)
        self.media_task_kind.currentIndexChanged.connect(self.update_media_task_fields)
        self.media_task_source.textChanged.connect(self.update_media_task_suggestions)
        self.media_task_source.textChanged.connect(self.update_media_task_summary)
        row = QHBoxLayout()
        row.addWidget(QLabel('İşlem'))
        row.addWidget(self.media_task_kind, 1)
        outer.addLayout(row)
        codecs = QHBoxLayout()
        self.media_task_container = SoftComboBox()
        for x in ('mkv', 'mp4', 'mov', 'webm', 'avi'):
            self.media_task_container.addItem(x.upper(), x)
        self.media_task_container.currentIndexChanged.connect(self.update_media_task_fields)
        self.media_task_codec = SoftComboBox()
        for x, label in (('h264','H.264'),('hevc','H.265 / HEVC'),('av1','AV1'),('vp9','VP9')):
            self.media_task_codec.addItem(label, x)
        self.media_task_audio = SoftComboBox()
        for x in ('mp3','aac','m4a','flac','wav','opus','ogg'):
            self.media_task_audio.addItem(x.upper(),x)
        self.media_task_audio.currentIndexChanged.connect(self.update_media_task_fields)
        self.media_task_container_label = QLabel('Kapsayıcı')
        codecs.addWidget(self.media_task_container_label)
        codecs.addWidget(self.media_task_container, 1)
        self.media_task_codec_label = QLabel('Video codec')
        codecs.addWidget(self.media_task_codec_label)
        codecs.addWidget(self.media_task_codec, 1)
        self.media_task_audio_label = QLabel('Ses biçimi')
        codecs.addWidget(self.media_task_audio_label)
        codecs.addWidget(self.media_task_audio, 1)
        self.media_task_format_row = QWidget()
        self.media_task_format_row.setLayout(codecs)
        outer.addWidget(self.media_task_format_row)
        compression = QHBoxLayout()
        self.media_task_compression = SoftComboBox()
        for name, value in (('Mevcut kalite (CRF 23)', None),
                            ('Hafif', 'hafif'), ('Dengeli', 'dengeli'),
                            ('Güçlü', 'guclu'), ('Maksimum', 'maksimum')):
            self.media_task_compression.addItem(name, value)
        self.media_task_resolution = SoftComboBox()
        for value in ('source', '1080p', '720p', '480p'):
            self.media_task_resolution.addItem('Kaynak' if value == 'source' else value, value)
        self.media_task_size = QSpinBox()
        self.media_task_size.setRange(0, 1048576)
        self.media_task_size.setSpecialValueText('Hedef yok')
        self.media_task_size.setSuffix(' MiB')
        self.media_task_size.setToolTip('Hedef dosya boyutu yaklaşık hesaplanır; kesin sonuç garanti değildir.')
        compression.addWidget(QLabel('Sıkıştırma'))
        compression.addWidget(self.media_task_compression, 1)
        compression.addWidget(QLabel('Çözünürlük'))
        compression.addWidget(self.media_task_resolution, 1)
        compression.addWidget(QLabel('Hedef boyut'))
        compression.addWidget(self.media_task_size, 1)
        self.media_task_quality_row = QWidget()
        self.media_task_quality_row.setLayout(compression)
        outer.addWidget(self.media_task_quality_row)
        audio_row = QHBoxLayout()
        self.media_task_audio_bitrate = SoftComboBox()
        for label, value in (('Varsayılan', None), ('128 kbps', 128), ('192 kbps', 192),
                             ('256 kbps', 256), ('320 kbps', 320)):
            self.media_task_audio_bitrate.addItem(label, value)
        self.media_task_channels = SoftComboBox()
        for label, value in (('Kaynak kanalları', None), ('Mono', 1), ('Stereo', 2)):
            self.media_task_channels.addItem(label, value)
        self.media_task_sample_rate = SoftComboBox()
        for label, value in (('Kaynak örnekleme', None), ('44.1 kHz', 44100), ('48 kHz', 48000)):
            self.media_task_sample_rate.addItem(label, value)
        self.media_task_audio_stream = QSpinBox()
        self.media_task_audio_stream.setRange(-1, 4095)
        self.media_task_audio_stream.setSpecialValueText('İlk ses')
        self.media_task_audio_stream.setValue(-1)
        self.media_task_audio_stream.setToolTip('Seçilen ffprobe akış indeksi; -1 ilk ses akışıdır.')
        for title, widget in (('Ses bit hızı', self.media_task_audio_bitrate),
                              ('Kanallar', self.media_task_channels),
                              ('Örnekleme', self.media_task_sample_rate),
                              ('Akış', self.media_task_audio_stream)):
            audio_row.addWidget(QLabel(title))
            audio_row.addWidget(widget, 1)
        self.media_task_audio_row = QWidget()
        self.media_task_audio_row.setLayout(audio_row)
        outer.addWidget(self.media_task_audio_row)
        self.transcription_panel = QGroupBox('Yerel Whisper altyazısı')
        transcription_layout = QVBoxLayout(self.transcription_panel)
        model_row = QHBoxLayout()
        self.media_task_model = QLineEdit()
        self.media_task_model.setPlaceholderText('Yerel faster-whisper / CTranslate2 model klasörü…')
        self.media_task_model.setToolTip('Model otomatik indirilmez. Önceden kurulmuş yerel model klasörünü seçin.')
        pick_model = QPushButton('Model klasörü')
        pick_model.clicked.connect(self.choose_transcription_model)
        model_row.addWidget(self.media_task_model, 1)
        model_row.addWidget(pick_model)
        self.media_task_pick_model = pick_model
        transcription_layout.addLayout(model_row)
        subtitle_row = QHBoxLayout()
        self.media_task_subformat = SoftComboBox()
        for fmt in ('srt', 'vtt', 'txt'):
            self.media_task_subformat.addItem(fmt.upper(), fmt)
        self.media_task_subformat.currentIndexChanged.connect(self.suggest_media_task_target)
        self.media_task_language = SoftComboBox()
        for label, code in (('Otomatik', 'auto'), ('Türkçe', 'tr'), ('İngilizce', 'en'), ('Almanca', 'de'), ('Fransızca', 'fr'), ('İspanyolca', 'es'), ('İtalyanca', 'it'), ('Arapça', 'ar'), ('Rusça', 'ru'), ('Japonca', 'ja'), ('Korece', 'ko')):
            self.media_task_language.addItem(label, code)
        subtitle_row.addWidget(QLabel('Altyazı çıktısı'))
        subtitle_row.addWidget(self.media_task_subformat, 1)
        subtitle_row.addWidget(QLabel('Dil'))
        subtitle_row.addWidget(self.media_task_language, 1)
        transcription_layout.addLayout(subtitle_row)
        outer.addWidget(self.transcription_panel)
        self.media_task_target = QLineEdit()
        self.media_task_target.setPlaceholderText('Çıktı dosyası yolu…')
        outer.addWidget(self.media_task_target)
        row = QHBoxLayout()
        suggested = QPushButton('Hedef adını öner')
        suggested.clicked.connect(self.suggest_media_task_target)
        row.addWidget(suggested)
        enqueue = QPushButton('Kuyruğa ekle')
        enqueue.setObjectName('primary')
        enqueue.clicked.connect(self.enqueue_media_task)
        row.addWidget(enqueue)
        save_profile = QPushButton('Profili kaydet')
        save_profile.clicked.connect(self.save_media_profile)
        row.addWidget(save_profile)
        load_profile = QPushButton('Profili yükle')
        load_profile.clicked.connect(self.load_media_profile)
        row.addWidget(load_profile)
        outer.addLayout(row)
        warning = QLabel('Kaynak korunur, işlem yalnızca kuyruktan başlatılır. Whisper modeli otomatik indirilmez; uyumsuz akışlar sessizce atılmaz.')
        warning.setObjectName('muted')
        warning.setWordWrap(True)
        outer.addWidget(warning)
        self.media_task_summary_card = QFrame()
        self.media_task_summary_card.setObjectName('mediaTaskSummary')
        summary_layout = QVBoxLayout(self.media_task_summary_card)
        summary_layout.setContentsMargins(14, 12, 14, 12)
        summary_layout.setSpacing(7)
        summary_title = QLabel('İŞLEM ÖZETİ')
        summary_title.setObjectName('eyebrow')
        summary_layout.addWidget(summary_title)
        self.media_task_summary_source = QLabel('Kaynak: Henüz dosya seçilmedi')
        self.media_task_summary_source.setWordWrap(True)
        summary_layout.addWidget(self.media_task_summary_source)
        self.media_task_summary_operation = QLabel('İşlem: Video dönüştür')
        self.media_task_summary_operation.setWordWrap(True)
        summary_layout.addWidget(self.media_task_summary_operation)
        self.media_task_summary_target = QLabel('Çıktı: Henüz belirlenmedi')
        self.media_task_summary_target.setWordWrap(True)
        self.media_task_summary_target.setObjectName('muted')
        summary_layout.addWidget(self.media_task_summary_target)
        outer.addWidget(self.media_task_summary_card)
        self.media_task_target.textChanged.connect(self.update_media_task_summary)
        for control in (self.media_task_codec, self.media_task_compression,
                        self.media_task_resolution, self.media_task_size,
                        self.media_task_audio_bitrate, self.media_task_channels):
            if isinstance(control, QSpinBox):
                control.valueChanged.connect(self.update_media_task_summary)
            else:
                control.currentIndexChanged.connect(self.update_media_task_summary)
        outer.addStretch()
        # Home is inserted at index 0 later: insert here at 1 -> final index 2.
        self.advanced.insertTab(1, page, 'Medya işlemleri')
        self.update_media_task_fields()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        supported = {'.mkv', '.mp4', '.mov', '.webm', '.avi', '.mp3', '.aac',
                     '.m4a', '.flac', '.wav', '.opus', '.ogg'}
        source = next((p for p in paths if p.is_file() and p.suffix.lower() in supported), None)
        if source is None:
            event.ignore()
            return
        self.advanced.setCurrentIndex(next(i for i in range(self.advanced.count())
                                            if self.advanced.tabText(i) == 'Medya işlemleri'))
        self.media_task_source.setText(str(source))
        self.suggest_media_task_target()
        event.acceptProposedAction()

    def update_media_task_suggestions(self):
        suffix = Path(self.media_task_source.text()).suffix.lower()
        if suffix in ('.mp3', '.aac', '.m4a', '.flac', '.wav', '.opus', '.ogg'):
            message = 'Ses kaynağı: ses dönüştürme ve konuşmayı yazıya dökme kullanılabilir.'
            # Suggest an applicable task; never start or enqueue automatically.
            index = self.media_task_kind.findData('convert_audio')
            if index >= 0 and self.media_task_kind.currentData() not in ('convert_audio', 'transcribe'):
                self.media_task_kind.setCurrentIndex(index)
        elif suffix in ('.mkv', '.mp4', '.mov', '.webm', '.avi'):
            message = 'Video kaynağı: dönüştürme, remux, ses çıkarma, sesi kaldırma ve altyazı önerilir.'
        else:
            message = 'Desteklenen video veya ses dosyasını seçin.'
        self.media_task_suggestions.setText(message)

    def save_media_profile(self):
        try:
            if not self.media_task_source.text().strip():
                raise ValueError('Önce profil seçeneklerini ve kaynak türünü belirleyin.')
            task = self.create_media_task(validate_paths=False)
            name = self.media_task_kind.currentText()
            path, _ = QFileDialog.getSaveFileName(self, 'Medya profili kaydet', '', 'JSON (*.json)')
            if path:
                save_media_preset(path, name, task)
                self.message('Medya profili kaydedildi.')
        except (ValueError, OSError) as exc:
            self.failed(str(exc))

    def load_media_profile(self):
        try:
            path, _ = QFileDialog.getOpenFileName(self, 'Medya profili yükle', '', 'JSON (*.json)')
            if not path:
                return
            name, options = load_media_preset(path)
            mapping = {
                'kind': self.media_task_kind,
                'container': self.media_task_container,
                'video_codec': self.media_task_codec,
                'audio_format': self.media_task_audio,
                'compression': self.media_task_compression,
                'resolution': self.media_task_resolution,
                'audio_bitrate_kbps': self.media_task_audio_bitrate,
                'audio_channels': self.media_task_channels,
                'audio_sample_rate': self.media_task_sample_rate,
                'language': self.media_task_language,
                'subtitle_format': self.media_task_subformat,
            }
            for key, widget in mapping.items():
                index = widget.findData(options[key])
                if index < 0:
                    raise ValueError('Profildeki seçenek uygulamada bulunamadı: ' + key)
                widget.setCurrentIndex(index)
            self.media_task_size.setValue(options['target_mib'] or 0)
            self.media_task_audio_stream.setValue(options['audio_stream'] if options['audio_stream'] is not None else -1)
            self.message('Medya profili yüklendi: ' + name)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            self.failed(str(exc))

    def choose_transcription_model(self):
        path = QFileDialog.getExistingDirectory(self, 'Yerel Whisper model klasörü seç')
        if path:
            self.media_task_model.setText(path)

    def choose_media_task_source(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Video veya ses seç', '', 'Medya dosyaları (*.mkv *.mp4 *.mov *.webm *.avi *.mp3 *.aac *.m4a *.flac *.wav *.opus *.ogg);;Tüm dosyalar (*)')
        if path:
            self.media_task_source.setText(path)
            self.suggest_media_task_target()

    def update_media_task_fields(self, *args):
        """Show only controls relevant to the chosen operation; never discard choices."""
        kind = self.media_task_kind.currentData()
        audio = kind in ('convert_audio', 'extract_audio')
        video = kind == 'convert_video'
        container = kind in ('convert_video', 'remux', 'remove_audio')
        self.media_task_format_row.setVisible(not (kind == 'transcribe'))
        for widget in (self.media_task_container_label, self.media_task_container):
            widget.setVisible(container)
        for widget in (self.media_task_codec_label, self.media_task_codec):
            widget.setVisible(video)
        for widget in (self.media_task_audio_label, self.media_task_audio):
            widget.setVisible(audio)
        self.media_task_quality_row.setVisible(video)
        self.media_task_audio_row.setVisible(audio)
        self.transcription_panel.setVisible(kind == 'transcribe')
        self.update_media_task_summary()
        # User-entered paths and previously selected options are never reset.

    def update_media_task_summary(self, *args):
        """Lightweight UI summary; no FFprobe or FFmpeg run when choosing a file."""
        if not hasattr(self, 'media_task_summary_source'):
            return
        path_text = self.media_task_source.text().strip()
        if not path_text:
            source_line = 'Kaynak: Henüz dosya seçilmedi'
        else:
            source = Path(path_text)
            source_line = 'Kaynak: ' + source.name
            try:
                if source.is_file():
                    count = source.stat().st_size
                    source_line += f'  ·  {count / (1024 * 1024):.1f} MiB  ·  {source.suffix.lower() or "uzantısız"}'
                else:
                    source_line += '  ·  Dosya bulunamadı'
            except OSError:
                source_line += '  ·  Dosya bilgisi okunamadı'
        self.media_task_summary_source.setText(source_line)
        kind = self.media_task_kind.currentData()
        details = self.media_task_kind.currentText()
        if kind == 'convert_video':
            details += ('  ·  ' + self.media_task_codec.currentText() +
                        '  ·  ' + self.media_task_container.currentText() +
                        '  ·  ' + self.media_task_compression.currentText() +
                        '  ·  ' + self.media_task_resolution.currentText())
            if self.media_task_size.value():
                details += f'  ·  Hedef yaklaşık {self.media_task_size.value()} MiB'
        elif kind in ('remux', 'remove_audio'):
            details += '  ·  ' + self.media_task_container.currentText()
        elif kind in ('convert_audio', 'extract_audio'):
            details += '  ·  ' + self.media_task_audio.currentText()
            if self.media_task_audio_bitrate.currentData():
                details += '  ·  ' + self.media_task_audio_bitrate.currentText()
        elif kind == 'transcribe':
            details += '  ·  ' + self.media_task_subformat.currentText()
        self.media_task_summary_operation.setText('İşlem: ' + details)
        target = self.media_task_target.text().strip() if hasattr(self, 'media_task_target') else ''
        self.media_task_summary_target.setText('Çıktı: ' + (target or 'Henüz belirlenmedi'))

    def suggest_media_task_target(self):
        source = Path(self.media_task_source.text().strip())
        if not self.media_task_source.text().strip():
            return
        kind = self.media_task_kind.currentData()
        suffix = (self.media_task_subformat.currentData() if kind == 'transcribe' else
                  self.media_task_audio.currentData() if kind in ('extract_audio', 'convert_audio') else
                  self.media_task_container.currentData())
        target = source.with_name(source.stem + '.' + kind + '.' + suffix)
        reserved = [e['job'].output for e in self.queued if isinstance(e['job'], MediaTask)]
        target = suggest_available_output(target, reserved)
        self.media_task_target.setText(str(target))

    def create_media_task(self, validate_paths=True):
        source = Path(self.media_task_source.text().strip() or 'source')
        output = Path(self.media_task_target.text().strip() or 'output.' + (self.media_task_audio.currentData() or 'mp3'))
        if validate_paths and (not self.media_task_source.text().strip() or not source.is_file()):
            raise ValueError('Önce geçerli bir kaynak dosya seçin.')
        return MediaTask(source, output, self.media_task_kind.currentData(),
            container=self.media_task_container.currentData(), video_codec=self.media_task_codec.currentData(),
            audio_format=self.media_task_audio.currentData(),
            audio_stream=(self.media_task_audio_stream.value() if self.media_task_audio_stream.value() >= 0 else None) if self.media_task_kind.currentData() in ('convert_audio', 'extract_audio') else None,
            audio_bitrate_kbps=self.media_task_audio_bitrate.currentData() if self.media_task_kind.currentData() in ('convert_audio', 'extract_audio') else None,
            audio_channels=self.media_task_channels.currentData() if self.media_task_kind.currentData() in ('convert_audio', 'extract_audio') else None,
            audio_sample_rate=self.media_task_sample_rate.currentData() if self.media_task_kind.currentData() in ('convert_audio', 'extract_audio') else None,
            compression=self.media_task_compression.currentData() if self.media_task_kind.currentData() == 'convert_video' else None,
            resolution=self.media_task_resolution.currentData() if self.media_task_kind.currentData() == 'convert_video' else 'source',
            target_mib=(self.media_task_size.value() or None) if self.media_task_kind.currentData() == 'convert_video' else None,
            model_dir=(self.media_task_model.text().strip() or None) if self.media_task_kind.currentData() == 'transcribe' else None,
            language=self.media_task_language.currentData(),
            subtitle_format=self.media_task_subformat.currentData())

    def enqueue_media_task(self):
        try:
            source = Path(self.media_task_source.text().strip())
            output = Path(self.media_task_target.text().strip())
            if not self.media_task_source.text().strip() or not source.is_file():
                raise ValueError('Önce geçerli bir kaynak dosya seçin.')
            if not self.media_task_target.text().strip():
                raise ValueError('Önce hedef dosya adını belirleyin.')
            if source.resolve() == output.resolve():
                raise ValueError('Kaynak dosyanın üzerine yazılamaz.')
            if output.exists():
                raise FileExistsError('Hedef dosya zaten mevcut.')
            task = self.create_media_task()
            if any(str(e['job'].output.resolve()).casefold() == str(task.output.resolve()).casefold() for e in self.queued if isinstance(e['job'], MediaTask)):
                raise ValueError('Bu hedef çıktı zaten kuyrukta.')
            self.queued.append({'job': task, 'status': 'pending'})
            self.refresh_queue()
            self.set_busy(self.busy)
            self.message('Medya görevi kuyruğa eklendi; kendiliğinden başlamaz: ' + task.kind)
            self.advanced.setCurrentIndex(next(i for i in range(self.advanced.count()) if self.advanced.tabText(i) == 'İş kuyruğu'))
        except (ValueError, OSError, TypeError) as exc:
            self.failed(str(exc))

    def build_settings_tab(self):
        page = QScrollArea()
        page.setWidgetResizable(True)
        page.setFrameShape(QScrollArea.NoFrame)
        container = QWidget()
        page.setWidget(container)
        outer = QVBoxLayout(container)
        outer.setContentsMargins(22, 16, 22, 12)
        outer.setSpacing(10)
        outer.setAlignment(Qt.AlignTop)
        title = QLabel('Uygulama ayarları')
        title.setObjectName('settingsHeading')
        outer.addWidget(title)
        hint = QLabel('Görünüm değişiklikleri anında uygulanır. Tercihler yalnızca bu bilgisayarda saklanır.')
        hint.setObjectName('muted')
        hint.setWordWrap(True)
        outer.addWidget(hint)

        appearance = QGroupBox('GÖRÜNÜM')
        appearance_form = QFormLayout(appearance)
        appearance_form.setVerticalSpacing(11)
        self.theme_picker = SoftComboBox()
        self.theme_picker.addItems(['Koyu', 'Açık'])
        self.theme_picker.setCurrentText(self._theme)
        self.theme_picker.currentTextChanged.connect(self.apply_theme)
        appearance_form.addRow('Tema', self.theme_picker)
        outer.addWidget(appearance)

        window_box = QGroupBox('PENCERE VE BAŞLANGIÇ')
        window_form = QFormLayout(window_box)
        window_form.setVerticalSpacing(11)
        self.window_preset = SoftComboBox()
        self.window_preset.addItem('Pencere boyutu seçin…', None)
        for label, size in (('Kompakt · 900 × 650', (900, 650)),
                            ('Standart · 1120 × 750', (1120, 750)),
                            ('Geniş · 1280 × 850', (1280, 850)),
                            ('Büyük · 1440 × 900', (1440, 900))):
            self.window_preset.addItem(label, size)
        self.window_preset.currentIndexChanged.connect(self.apply_window_preset)
        window_form.addRow('Pencere boyutu', self.window_preset)
        self.remember_size = SoftCheckBox('Kapatırken pencere boyutunu hatırla')
        self.remember_size.setChecked(self._remember_size)
        self.remember_size.toggled.connect(self.save_window_preference)
        window_form.addRow(self.remember_size)
        self.remember_tab = SoftCheckBox('Açılışta son kullanılan sekmeyi aç')
        self.remember_tab.setChecked(self._remember_tab)
        self.remember_tab.toggled.connect(self.save_tab_preference)
        window_form.addRow(self.remember_tab)
        outer.addWidget(window_box)

        updates = QGroupBox('GÜNCELLEME VE BİLGİ')
        updates_form = QVBoxLayout(updates)
        self.update_button = QPushButton('Güncellemeleri denetle')
        self.update_button.clicked.connect(self.check_updates)
        self.update_button.setToolTip('Mevcut doğrulanmış güncelleme denetimini kullanır.')
        updates_form.addWidget(self.update_button, 0, Qt.AlignLeft)
        version_info = QLabel(f'Video Rip Studio v{__version__} · Güncellemeler kullanıcı onayı olmadan kurulmaz.')
        version_info.setObjectName('muted')
        version_info.setWordWrap(True)
        updates_form.addWidget(version_info)
        outer.addWidget(updates)

        maintenance = QGroupBox('BİLEŞENLER VE BAKIM')
        maintenance_layout = QVBoxLayout(maintenance)
        maintenance_layout.setSpacing(7)
        self.component_summary = QLabel('Bileşenler kontrol ediliyor…')
        self.component_summary.setObjectName('muted')
        self.component_summary.setWordWrap(True)
        maintenance_layout.addWidget(self.component_summary)

        controls = QHBoxLayout()
        self.component_scan_button = QPushButton('Yeniden tara')
        self.component_scan_button.clicked.connect(self.scan_components)
        self.component_updates_button = QPushButton('Sürümleri kontrol et')
        self.component_updates_button.clicked.connect(self.check_component_updates)
        self.component_details_button = QPushButton('Ayrıntılar ve bakım seçenekleri ▾')
        self.component_details_button.setCheckable(True)
        self.component_details_button.toggled.connect(self.toggle_component_details)
        controls.addWidget(self.component_scan_button)
        controls.addWidget(self.component_updates_button)
        controls.addStretch()
        controls.addWidget(self.component_details_button)
        maintenance_layout.addLayout(controls)

        # Technical output and installation actions are intentionally collapsed.
        # No installation is triggered by scanning, checking or expanding details.
        self.component_details = QWidget(maintenance)
        detail_layout = QVBoxLayout(self.component_details)
        detail_layout.setContentsMargins(0, 3, 0, 0)
        detail_layout.setSpacing(7)
        self.component_status = QTextEdit()
        self.component_status.setReadOnly(True)
        self.component_status.setMinimumHeight(92)
        self.component_status.setMaximumHeight(135)
        self.component_status.setPlaceholderText('Tarama ayrıntıları burada gösterilir.')
        detail_layout.addWidget(self.component_status)

        install_row = QHBoxLayout()
        self.component_choice = SoftComboBox()
        self.component_choice.addItem('Bileşen seçin…', None)
        self.component_choice.addItem('FFmpeg (sistem)', 'ffmpeg')
        self.component_choice.addItem('Python 3.12 (sistem)', 'python')
        self.component_choice.addItem('PySide6 (test ortamı)', 'pyside6')
        self.component_choice.addItem('Whisper (isteğe bağlı)', 'whisper')
        self.component_choice.addItem('Kriptografi (test ortamı)', 'cryptography')
        self.component_install_button = QPushButton('Kur / Güncelle')
        self.component_install_button.setEnabled(False)
        self.component_choice.currentIndexChanged.connect(
            lambda _: self.component_install_button.setEnabled(
                self.component_choice.currentData() is not None and not self._component_in_progress()))
        self.component_install_button.clicked.connect(
            lambda: self.install_requested_component(self.component_choice.currentData()))
        install_row.addWidget(self.component_choice, 1)
        install_row.addWidget(self.component_install_button)
        detail_layout.addLayout(install_row)
        detail_note = QLabel('Kurulum yalnızca açık onayla yapılır. Paket içindeki bileşenler PackPilot ile güncellenir.')
        detail_note.setObjectName('muted')
        detail_note.setWordWrap(True)
        detail_layout.addWidget(detail_note)
        help_button = QPushButton('Kurulum ve kullanım yardımı')
        help_button.clicked.connect(self.help)
        detail_layout.addWidget(help_button, 0, Qt.AlignLeft)
        self.component_details.setVisible(False)
        maintenance_layout.addWidget(self.component_details)
        outer.addWidget(maintenance)
        self.component_worker = None
        self.component_install_worker = None
        QTimer.singleShot(0, self.scan_components)

        restore = QPushButton('Görünüm tercihlerini sıfırla')
        restore.clicked.connect(self.reset_visual_preferences)
        outer.addWidget(restore, 0, Qt.AlignLeft)
        self.advanced.addTab(page, 'Ayarlar')

    def toggle_component_details(self, shown):
        self.component_details.setVisible(bool(shown))
        self.component_details_button.setText(
            'Ayrıntıları gizle ▴' if shown else 'Ayrıntılar ve bakım seçenekleri ▾')

    def _component_in_progress(self):
        return bool((self.component_worker and self.component_worker.isRunning()) or
                    (self.component_install_worker and self.component_install_worker.isRunning()))

    def _component_controls(self, enabled):
        self.component_scan_button.setEnabled(enabled)
        self.component_updates_button.setEnabled(enabled)
        self.component_install_button.setEnabled(
            enabled and self.component_choice.currentData() is not None)

    def _component_job(self, task, started_message, on_success):
        if self._component_in_progress():
            return
        self._component_controls(False)
        self.component_summary.setText(started_message)
        self.component_status.setPlainText(started_message)
        worker = Worker(lambda progress: task(), self)
        self.component_worker = worker
        worker.success.connect(on_success)
        worker.failure.connect(lambda error: self._component_job_failed(error))
        worker.finished.connect(lambda: self._component_controls(True))
        worker.start()

    def _component_job_failed(self, error):
        self.component_summary.setText('Kontrol başarısız. Ayrıntıları açarak nedeni görebilirsiniz.')
        self.component_status.setPlainText('İşlem başarısız: ' + error)

    def scan_components(self):
        from .component_maintenance import inventory
        folder = getattr(self, 'folder', '')
        self._component_job(lambda: inventory(folder), 'Bileşenler kontrol ediliyor…',
                            self.show_component_scan)

    def show_component_scan(self, report):
        lowered = report.casefold()
        essentials_ok = ('ffmpeg / ffprobe: eksik' not in lowered and
                         'ffmpeg.exe:' in lowered and 'ffprobe.exe:' in lowered)
        whisper_missing = 'faster-whisper (isteğe bağlı): kurulu değil' in lowered
        if essentials_ok:
            summary = 'Temel medya araçları hazır: FFmpeg ve FFprobe bulundu.'
        else:
            summary = 'Temel medya araçları eksik veya denetlenemedi; ayrıntıları inceleyin.'
        if whisper_missing:
            summary += '  ·  Whisper isteğe bağlı (kurulu değil).'
        else:
            summary += '  ·  Whisper durumu ayrıntılarda.'
        self.component_summary.setText(summary)
        lines = [report]
        if not self.hardware_busy:
            lines.append('\nGPU kodlayıcıları (uygulamanın gerçek kısa testi):')
            for name, item in self.gpu_capabilities.items():
                state = 'Kullanılabilir' if item.available else 'Kullanılamıyor'
                lines.append(f'{name}: {state} — {item.reason}')
        else:
            lines.append('\nGPU testi devam ediyor; tamamlanınca yeniden tarayın.')
        self.component_status.setPlainText('\n'.join(lines))

    def check_component_updates(self):
        from .component_maintenance import check_available_updates
        self._component_job(check_available_updates, 'Sürüm bilgileri kontrol ediliyor…',
                            self._component_updates_ready)

    def _component_updates_ready(self, report):
        self.component_summary.setText('Sürüm kontrolü tamamlandı. Sonuçlar için ayrıntıları açın.')
        self.component_status.setPlainText(report)

    def install_requested_component(self, component):
        from .component_maintenance import install_component
        names = {'ffmpeg': 'Sistem FFmpeg (winget: Gyan.FFmpeg)',
                 'python': 'Python 3.12 (winget: Python.Python.3.12)',
                 'pyside6': 'PySide6 (yalnız mevcut venv)',
                 'whisper': 'faster-whisper (yalnız mevcut venv; MODEL İNDİRİLMEZ)',
                 'cryptography': 'cryptography imza denetimi (yalnız mevcut venv)'}
        if component not in names:
            return
        if getattr(self, 'busy', False) or self._component_in_progress():
            self.message('İşlem sürerken bileşen kurulumu başlatılamaz.')
            return
        details = (f'{names[component]} kurulsun veya güncellensin mi?\n\n'
                   'İndirme ağ bağlantısı ve paket yöneticisi gerektirir; yönetici izni istenebilir.\n'
                   'Paketli FFmpeg/FFprobe ve kurulu Video Rip Studio değiştirilmez.\n'
                   'Whisper modelleri ayrıca kullanıcı tarafından seçilmelidir.')
        if QMessageBox.question(self, 'Bileşen kurulumu onayı', details,
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self._component_controls(False)
        self.component_summary.setText('Seçilen bileşen için onaylı kurulum yürütülüyor…')
        self.component_status.setPlainText(names[component] + ' için yükleme başlatıldı…')
        worker = Worker(lambda progress: install_component(component), self)
        self.component_install_worker = worker
        worker.success.connect(self._component_install_success)
        worker.failure.connect(lambda error: self._component_job_failed('Kurulum: ' + error))
        worker.finished.connect(self._component_install_finished)
        worker.start()

    def _component_install_success(self, result):
        self.component_summary.setText('Bakım işlemi tamamlandı. Durumu doğrulamak için Yeniden tara seçin.')
        self.component_status.setPlainText(result)

    def _component_install_finished(self):
        self._component_controls(True)
        self.message('Bileşen bakım işlemi bitti. Durumu görmek için Yeniden tara seçin.')

    def apply_window_preset(self, index):
        size = self.window_preset.itemData(index)
        if size is not None:
            self.resize(*size)
            if self.settings and self._remember_size:
                self.settings.setValue('ui/window_size', self.size())

    def save_window_preference(self, enabled):
        self._remember_size = bool(enabled)
        if self.settings:
            self.settings.setValue('ui/remember_size', enabled)
            if enabled:
                self.settings.setValue('ui/window_size', self.size())

    def save_tab_preference(self, enabled):
        self._remember_tab = bool(enabled)
        if self.settings:
            self.settings.setValue('ui/remember_tab', enabled)
            if enabled:
                self.settings.setValue('ui/last_tab', self.advanced.currentIndex())

    def reset_visual_preferences(self):
        answer = QMessageBox.question(self, 'Görünüm tercihleri',
            'Tema ve pencere tercihleri varsayılana sıfırlansın mı? Çıktı klasörü ve iş kayıtları korunur.')
        if answer != QMessageBox.Yes:
            return
        self.theme_picker.setCurrentText('Koyu')
        self.remember_size.setChecked(True)
        self.remember_tab.setChecked(False)
        self.resize(1120, 750)
        self.window_preset.setCurrentIndex(0)
        if self.settings:
            self.settings.setValue('ui/window_size', self.size())
            self.settings.setValue('ui/last_tab', 0)

    def build_processing_tab(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(14, 14, 14, 10)
        row.setSpacing(14)
        row.setAlignment(Qt.AlignTop)
        audio_panel = QWidget(page)
        audio = QFormLayout(audio_panel)
        audio.setContentsMargins(0, 0, 0, 0)
        audio.setVerticalSpacing(8)
        self.audio_tracks = SoftComboBox()
        self.audio_tracks.addItem('Tüm sesler','all')
        self.audio_tracks.addItem('Yalnız ilk ses','first')
        self.audio_tracks.addItem('Sessiz çıktı','none')
        self.audio_codec = SoftComboBox()
        self.audio_codec.addItem('Orijinali kopyala','copy')
        self.audio_codec.addItem('AAC · 128 kb/s · stereo','aac')
        self.audio_codec.addItem('Opus · 96 kb/s · stereo','opus')
        self.subtitles = SoftCheckBox('Altyazıları koru (ekler her zaman korunur)')
        self.subtitles.setChecked(True)
        audio.addRow('Ses akışları',self.audio_tracks)
        audio.addRow('Ses biçimi',self.audio_codec)
        audio.addRow(self.subtitles)
        self.stream_audio = QListWidget()
        self.stream_subs = QListWidget()
        for w in (self.stream_audio, self.stream_subs):
            w.setMinimumHeight(72)
            w.setMaximumHeight(94)
        audio.addRow('Sesleri tek tek seç', self.stream_audio)
        audio.addRow('Altyazıları tek tek seç', self.stream_subs)
        self.audio_tracks.currentIndexChanged.connect(self.update_stream_availability)
        self.subtitles.toggled.connect(self.update_stream_availability)
        filter_panel = QWidget(page)
        filters = QFormLayout(filter_panel)
        filters.setContentsMargins(0, 0, 0, 0)
        filters.setVerticalSpacing(8)
        self.resolution = SoftComboBox()
        self.resolution.addItem('720p · varsayılan (en fazla 1280×720)', '720p')
        self.resolution.addItem('Kaynak çözünürlüğü · büyütme yok', 'source')
        self.resolution.addItem('1080p · en fazla 1920×1080', '1080p')
        self.resolution.addItem('480p · en fazla 854×480', '480p')
        filters.addRow('Çıktı çözünürlüğü', self.resolution)
        self.hdr_mode = SoftComboBox()
        self.hdr_mode.addItem('HDR kaynağı işleme (varsayılan güvenli)', 'reject')
        self.hdr_mode.addItem('HDR → SDR · Rec.709 ton eşleme (deneysel)', 'sdr')
        self.hdr_mode.currentIndexChanged.connect(lambda _: self.set_busy(self.busy))
        filters.addRow('HDR kaynak', self.hdr_mode)
        self.denoise = SoftComboBox()
        self.denoise.addItem('Kapalı','none')
        self.denoise.addItem('Hafif gürültü azaltma','light')
        self.denoise.addItem('Orta gürültü azaltma','medium')
        self.sharpen = SoftCheckBox('Hafif keskinleştirme')
        self.deinterlace = SoftCheckBox('İşaretli geçmeli kareleri düzelt (BWDIF)')
        filters.addRow('Görüntü filtresi',self.denoise)
        filters.addRow(self.sharpen)
        filters.addRow(self.deinterlace)
        note = QLabel('Filtreler görüntüyü değiştirir ve yavaşlatabilir. Varsayılan kapalıdır; önce test edin.')
        note.setWordWrap(True)
        filters.addRow(note)
        row.addWidget(audio_panel, 1, Qt.AlignTop)
        row.addWidget(filter_panel, 1, Qt.AlignTop)
        self.advanced.addTab(page,'Ses ve filtreler')

    def build_queue_tab(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 16, 18, 16)
        self.queue_list = QListWidget()
        self.queue_list.setMinimumHeight(125)
        self.queue_list.setMaximumHeight(260)
        self.queue_list.currentRowChanged.connect(lambda _: self.update_queue_actions())
        box.addWidget(self.queue_list)
        self.queue_summary = QLabel('Kuyruk boş')
        self.queue_summary.setObjectName('muted')
        box.addWidget(self.queue_summary)
        self.queue_empty = QLabel('Kuyruk henüz boş. Çoklu video ekle ile yeni işler hazırlayabilirsiniz.')
        self.queue_empty.setObjectName('muted')
        self.queue_empty.setWordWrap(True)
        box.addWidget(self.queue_empty)
        row = QHBoxLayout()
        self.queue_add = QPushButton('Kaynağı kuyruğa ekle')
        self.queue_many = QPushButton('Çoklu video ekle')
        self.queue_restore = QPushButton('Kuyruk raporunu aç')
        self.queue_remove = QPushButton('Seçileni çıkar')
        self.queue_start = QPushButton('Kuyruğu başlat')
        self.queue_start.setObjectName('primary')
        self.queue_add.clicked.connect(lambda:self.enqueue_paths())
        self.queue_many.clicked.connect(self.choose_batch)
        self.queue_remove.clicked.connect(self.remove_queue_item)
        self.queue_restore.clicked.connect(self.restore_queue)
        self.queue_start.clicked.connect(self.run_queue)
        for w in (self.queue_add,self.queue_many,self.queue_restore,self.queue_remove,self.queue_start):
            row.addWidget(w)
        box.addLayout(row)
        self.queue_remove.setEnabled(False)
        self.queue_stop_error = SoftCheckBox('Hata olursa kalan işleri durdur')
        box.addWidget(self.queue_stop_error)
        note=QLabel('İşler sırayla çalışır. Her iş eklenirken ayarlar sabitlenir. İptal bekleyenleri başlatmaz.')
        note.setWordWrap(True)
        box.addWidget(note)
        box.addStretch(1)
        self.advanced.addTab(page,'İş kuyruğu')

    def build_history_tab(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(18, 16, 18, 16)
        header = QHBoxLayout()
        self.history_filter = SoftComboBox()
        for label, value in (('Tümü', 'all'), ('Tamamlanan', 'completed'),
                             ('Hatalı', 'failed'), ('İptal', 'cancelled'),
                             ('Yarım kalan', 'unfinished')):
            self.history_filter.addItem(label, value)
        self.history_filter.currentIndexChanged.connect(self.refresh_history)
        self.history_refresh = QPushButton('Geçmişi yenile')
        self.history_refresh.clicked.connect(self.refresh_history)
        header.addWidget(QLabel('Durum'))
        header.addWidget(self.history_filter)
        header.addStretch()
        header.addWidget(self.history_refresh)
        box.addLayout(header)
        self.history_list = QListWidget()
        self.history_list.setMinimumHeight(125)
        self.history_list.setMaximumHeight(260)
        self.history_list.currentRowChanged.connect(self.show_history_selection)
        box.addWidget(self.history_list)
        self.history_summary = QLabel('Henüz kayıt seçilmedi')
        self.history_summary.setObjectName('muted')
        self.history_summary.setWordWrap(True)
        box.addWidget(self.history_summary)
        self.history_empty = QLabel('Bu klasörde henüz işlem kaydı yok. Tamamlanan işler burada görüntülenir.')
        self.history_empty.setObjectName('muted')
        self.history_empty.setWordWrap(True)
        box.addWidget(self.history_empty)
        actions = QHBoxLayout()
        self.history_open = QPushButton('Seçili raporu aç')
        self.history_retry = QPushButton('Yarım kalan / hatalı işleri kuyruğa ekle')
        self.history_open.setEnabled(False)
        self.history_retry.setEnabled(False)
        self.history_open.clicked.connect(self.open_history_report)
        self.history_retry.clicked.connect(self.retry_history_report)
        actions.addWidget(self.history_open)
        actions.addWidget(self.history_retry)
        box.addLayout(actions)
        note = QLabel('Geçmiş yalnız seçili çıktı klasöründe aranır. Yeniden eklenen işler kendiliğinden başlamaz.')
        note.setWordWrap(True)
        box.addWidget(note)
        box.addStretch(1)
        self.advanced.addTab(page, 'İşlem geçmişi')

    def refresh_history(self, *args):
        if not hasattr(self, 'history_list'):
            return
        self.history_entries = list_history(self.output.text(), self.history_filter.currentData())
        self.history_list.clear()
        labels = {'completed':'Tamamlandı', 'failed':'Hatalı',
                  'cancelled':'İptal', 'unfinished':'Yarım kaldı'}
        for entry in self.history_entries:
            date = datetime.fromtimestamp(entry.timestamp).strftime('%d.%m.%Y %H:%M')
            self.history_list.addItem(
                f'{date} · {labels[entry.status]} · {entry.total} iş · '
                f'{entry.completed} tamamlandı, {entry.failed} hata, '
                f'{entry.unfinished} bekliyor · {entry.path.name}')
        self.history_summary.setText(f'{len(self.history_entries)} rapor listelendi · Kayıt seçerek ayrıntıları açabilirsiniz.')
        self.history_empty.setVisible(not self.history_entries)
        self.update_history_actions()

    def show_history_selection(self, *args):
        index = self.history_list.currentRow()
        if 0 <= index < len(self.history_entries):
            entry = self.history_entries[index]
            self.history_summary.setText(
                f'{entry.total} iş · {entry.completed} tamamlandı · {entry.failed} hata · '
                f'{entry.unfinished} bekliyor · Rapor: {entry.path.name}')
        self.update_history_actions()

    def selected_history(self):
        index = self.history_list.currentRow()
        if index < 0 or index >= len(self.history_entries):
            self.message('Önce işlem geçmişinden bir rapor seçin.')
            return None
        return self.history_entries[index]

    def open_history_report(self):
        entry = self.selected_history()
        if entry:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(entry.path)))

    def retry_history_report(self):
        if self.busy or self.hardware_busy:
            return
        entry = self.selected_history()
        if not entry:
            return
        try:
            if not self.tools:
                raise ValueError('FFmpeg araçları henüz hazır değil.')
            jobs = recover_queue_report(entry.path, *self.tools)
            existing = {item['job'].id for item in self.queued}
            added = [job for job in jobs if job.id not in existing]
            self.queued.extend({'job':job,'status':'pending'} for job in added)
            self.refresh_queue()
            self.set_busy(self.busy)
            self.advanced.setCurrentIndex(next(i for i in range(self.advanced.count())
                                                    if self.advanced.tabText(i) == 'İş kuyruğu'))
            self.message(f'{len(added)} iş kuyruğa eklendi. Çalıştırmak için Kuyruğu başlat seçin.')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.message('Geçmiş geri yüklenemedi: ' + str(exc))

    def build_comparison_tab(self):
        page=QWidget()
        layout=QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        panel=QWidget()
        panel.setMaximumWidth(760)
        form=QFormLayout(panel)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        layout.addWidget(panel, 0, Qt.AlignTop)
        layout.addStretch(1)
        note=QLabel('Aynı kesitte CPU Medium, CPU Slow ve doğrulanan GPU kodlayıcılarının denemeleri. '
            'Aynı ses / filtreler kullanılır. Rapor süre ve boyutu ölçer; görsel kalite puanı değildir.')
        note.setWordWrap(True)
        form.addRow(note)
        self.compare_cpu_quality=QSpinBox()
        self.compare_gpu_quality=QSpinBox()
        for w in (self.compare_cpu_quality,self.compare_gpu_quality):
            w.setRange(16,35)
            w.setValue(25)
        form.addRow('CPU CRF',self.compare_cpu_quality)
        form.addRow('GPU CQ · CRF ile eşdeğer değil',self.compare_gpu_quality)
        row=QHBoxLayout()
        self.compare_button=QPushButton('Aynı kesiti karşılaştır')
        self.report_button=QPushButton('Son raporu aç')
        self.compare_button.clicked.connect(self.compare_samples)
        self.report_button.clicked.connect(self.open_report)
        row.addWidget(self.compare_button)
        row.addWidget(self.report_button)
        form.addRow(row)
        self.advanced.addTab(page,'Kesit karşılaştırması')

    @staticmethod
    def _selected_streams(widget):
        return tuple(widget.item(i).data(Qt.UserRole) for i in range(widget.count())
                     if widget.item(i).checkState() == Qt.Checked)

    def update_stream_availability(self, *args):
        if hasattr(self, 'stream_audio'):
            self.stream_audio.setEnabled(self.audio_tracks.currentData() == 'all' and self.stream_audio.count() > 0)
            self.stream_subs.setEnabled(self.subtitles.isChecked() and self.stream_subs.count() > 0)

    def populate_streams(self, media):
        for widget, kind in ((self.stream_audio, 'audio'), (self.stream_subs, 'subtitle')):
            widget.clear()
            for s in media.raw.get('streams', []):
                if s.get('codec_type') != kind:
                    continue
                idx = s['index']
                tags = s.get('tags') or {}
                language = tags.get('language', 'und')
                title = tags.get('title', '')
                info = f'#{idx} · {language} · {s.get("codec_name", "?")}'
                if title:
                    info += ' · ' + title[:70]
                item = QListWidgetItem(info)
                item.setData(Qt.UserRole, idx)
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked)
                widget.addItem(item)
        self.update_stream_availability()

    def processing_options(self):
        return ProcessingOptions(self.audio_tracks.currentData(),self.audio_codec.currentData(),
            self.subtitles.isChecked(),self.denoise.currentData(),self.sharpen.isChecked(),self.deinterlace.isChecked(),self.resolution.currentData(),
            self._selected_streams(self.stream_audio) if self.media is not None and self.audio_tracks.currentData() == 'all' else None,
            self._selected_streams(self.stream_subs) if self.media is not None else None, self.hdr_mode.currentData())

    def apply_options(self,options):
        for widget,value in ((self.audio_tracks,options.audio_tracks),(self.audio_codec,options.audio_codec),
                             (self.denoise,options.denoise),(self.resolution,options.resolution),(self.hdr_mode,options.hdr_mode)):
            widget.setCurrentIndex(widget.findData(value))
        self.subtitles.setChecked(options.subtitles)
        self.sharpen.setChecked(options.sharpen)
        self.deinterlace.setChecked(options.deinterlace)
        for widget, selection in ((self.stream_audio, options.audio_stream_indices),
                                  (self.stream_subs, options.subtitle_stream_indices)):
            if selection is not None:
                for i in range(widget.count()):
                    item = widget.item(i)
                    item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in selection else Qt.Unchecked)
        self.update_stream_availability()

    def export_preset(self):
        path,_=QFileDialog.getSaveFileName(self,'Kodlama ayarlarını kaydet','','Video Rip Studio ayarı (*.json)')
        if path:
            try:
                save_preset(path,self.current_profile(),self.crf.value(),self.processing_options(),
                            self.auto_profile.isChecked() and self.engine.currentIndex()==0)
                self.message('Ayarlar kaydedildi: '+path)
            except Exception as exc:
                self.failed(str(exc))

    def apply_preset(self,path):
        profile,quality,options,automatic=load_preset(path)
        if profile.encoder in GPU_ENCODERS and not self.gpu_capabilities[profile.encoder].available:
            raise ValueError('Bu GPU kodlayıcısı bu bilgisayarda doğrulanmadı.')
        self.auto_profile.setChecked(False)
        self.engine.setCurrentIndex(0 if profile.encoder=='libx265' else 1 + GPU_ENCODERS.index(profile.encoder))
        if profile.encoder=='libx265':
            self.profile.setCurrentIndex(next(i for i,p in enumerate(PROFILES) if p.preset==profile.preset))
        self.crf.setValue(quality)
        self.apply_options(options)
        self.auto_profile.setChecked(automatic and profile.encoder=='libx265')

    def import_preset(self):
        path,_=QFileDialog.getOpenFileName(self,'Kodlama ayarlarını yükle','','Video Rip Studio ayarı (*.json)')
        if path:
            try:
                self.apply_preset(path)
                self.message('Ayarlar yüklendi: '+path)
            except Exception as exc:
                self.failed(str(exc))

    def create_job(self,source,profile=None,quality=None,start=None,length=None):
        if not self.output.text().strip():
            raise ValueError('Bir çıktı klasörü seçin.')
        tools=find_tools(self.folder)
        options = self.processing_options()
        # A batch may contain other files with different stream indexes: do not
        # reuse an unrelated source's explicit selections by accident.
        if self.media is None or Path(source).absolute() != self.media.path:
            options = replace(options, audio_stream_indices=None, subtitle_stream_indices=None)
        return Job(Path(source).absolute(),Path(self.output.text().strip()).absolute(),*tools,
                   profile or self.current_profile(),self.crf.value() if quality is None else quality,
                   options,start,length)

    def enqueue_paths(self,paths=None):
        try:
            if paths is None:
                if not self.media:
                    return
                paths=[self.media.path]
            jobs=[self.create_job(path) for path in paths]
            self.queued.extend({'job':job,'status':'pending'} for job in jobs)
            self.refresh_queue()
            self.set_busy(self.busy)
            self.message(f'{len(jobs)} iş ayarlarıyla kuyruğa eklendi.')
        except Exception as exc:
            self.failed(str(exc))

    def choose_batch(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Kuyruğa video ekle','','Videolar (*.mkv *.mp4 *.mov *.avi *.webm *.m4v *.ts *.mts);;Tüm dosyalar (*)')
        if paths:
            self.enqueue_paths(paths)

    def refresh_queue(self):
        self.queue_list.clear()
        labels={'pending':'Bekliyor','completed':'Tamamlandı','failed':'Hata','cancelled':'İptal'}
        for entry in self.queued:
            job=entry['job']
            summary = (f'{job.kind} / {job.container if job.kind not in ("extract_audio", "convert_audio") else job.audio_format}'
                       if isinstance(job, MediaTask) else f'{job.profile.encoder}/{job.profile.preset} • {job.quality}')
            self.queue_list.addItem(f"{labels.get(entry['status'],entry['status'])} • {job.source.name} • {summary}")
        pending = sum(entry['status'] == 'pending' for entry in self.queued)
        self.queue_summary.setText(f'{len(self.queued)} iş · {pending} bekliyor · İşler kullanıcı başlatmadan çalışmaz')
        self.queue_empty.setVisible(not self.queued)
        self.update_queue_metric()
        self.update_queue_actions()

    def update_queue_actions(self):
        self.queue_remove.setEnabled(not self.busy and self.queue_list.currentRow() >= 0)

    def remove_queue_item(self):
        index=self.queue_list.currentRow()
        if index>=0:
            self.queued.pop(index)
            self.refresh_queue()
            self.set_busy(self.busy)

    def restore_queue(self):
        if self.busy or self.hardware_busy:
            return
        path, _ = QFileDialog.getOpenFileName(self,'Kuyruk raporunu seç','','Kuyruk raporu (*.json)')
        if not path:
            return
        try:
            if self.tools is None:
                raise ValueError('FFmpeg araçları henüz hazır değil.')
            jobs = recover_queue_report(path, *self.tools)
            existing = {entry['job'].id for entry in self.queued}
            added = [job for job in jobs if job.id not in existing]
            self.queued.extend({'job':job,'status':'pending'} for job in added)
            self.refresh_queue()
            self.set_busy(self.busy)
            self.message(f'{len(added)} tamamlanmamış iş geri yüklendi. Başlatmadan önce listeyi kontrol edin.')
        except (OSError, ValueError, TypeError, KeyError) as exc:
            self.message('Kuyruk raporu açılamadı: ' + str(exc))

    def run_queue(self):
        jobs=[entry['job'] for entry in self.queued if entry['status']=='pending']
        if not jobs or self.busy or self.hardware_busy:
            return
        tools = self.tools or find_tools(self.folder)
        runner=QueueRunner(self.tuning, *tools)
        self.encoder=runner
        stop=self.queue_stop_error.isChecked()
        self.launch(lambda progress:runner.run(jobs,progress,stop),self.queue_done)

    def queue_done(self,result):
        states={record['id']:record['status'] for record in result['records']}
        for entry in self.queued:
            entry['status']=states.get(entry['job'].id,entry['status'])
        self.refresh_queue()
        self.last_report=result['report']
        self.refresh_history()
        completed=sum(r['status']=='completed' for r in result['records'])
        failed=sum(r['status']=='failed' for r in result['records'])
        self.status.setText(('İptal edildi • ' if result['cancelled'] else '')+f'Kuyruk: {completed} tamamlandı, {failed} hata. Rapor: {self.last_report}')
        self.metric_progress.setText('İptal' if result['cancelled'] else f'{completed} tamamlandı')
        self.message(self.status.text())
        if completed==len(result['records']):
            self.bar.setValue(100)

    def compare_samples(self):
        if not self.media or self.busy or self.hardware_busy:
            return
        try:
            start,length=self.start.value(),self.length.value()
            jobs=[self.create_job(self.media.path,PROFILES[i],self.compare_cpu_quality.value(),start,length) for i in (0,1)]
            for gpu_profile in GPU_PROFILES:
                if self.gpu_capabilities[gpu_profile.encoder].available:
                    jobs.append(self.create_job(self.media.path,gpu_profile,self.compare_gpu_quality.value(),start,length))
            runner=QueueRunner(self.tuning)
            self.encoder=runner
            def run(progress):
                result=runner.run(jobs,progress)
                result['comparison']=comparison_report(result)
                return result
            self.launch(run,self.comparison_done)
        except Exception as exc:
            self.failed(str(exc))

    def comparison_done(self,result):
        self.last_report=result['comparison']
        done=sum(r['status']=='completed' for r in result['records'])
        failed = [r for r in result['records'] if r['status'] != 'completed']
        self.status.setText(('İptal edildi • ' if result['cancelled'] else '')+f'Karşılaştırma: {done}/{len(result["records"])} çıktı, {len(failed)} tamamlanmadı. Rapor: {self.last_report}')
        self.message(self.status.text())
        for record in failed:
            self.message(f"Karşılaştırma sorunu ({record['encoder']}): {record.get('error') or record['status']}")
        if done==len(result['records']):
            self.bar.setValue(100)

    def open_report(self):
        if self.last_report and Path(self.last_report).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.last_report))
        else:
            self.message('Henüz rapor oluşmadı.')

    def detect_setup(self):
        hardware = detect_hardware()
        try:
            tools = find_tools(self.folder)
            gpu = {name: check_gpu_encoder(tools[0], name) for name in GPU_ENCODERS}
        except Exception as exc:
            gpu = {name: GPUCapability(False, str(exc)) for name in GPU_ENCODERS}
        return hardware, gpu

    def hardware_detected(self, result):
        hardware, self.gpu_capabilities = result
        self.gpu = self.gpu_capabilities['hevc_nvenc']
        for index, name in enumerate(GPU_ENCODERS, 1):
            capability = self.gpu_capabilities[name]
            self.engine.model().item(index).setEnabled(capability.available)
            self.engine.setItemData(index, capability.reason, Qt.ToolTipRole)
        if self.engine.currentIndex() > 0 and not self.gpu_capabilities[GPU_ENCODERS[self.engine.currentIndex()-1]].available:
            self.engine.setCurrentIndex(0)
        self.hardware = hardware
        self.tuning = recommend(hardware)
        cores = f'{hardware.physical_cores} çekirdek / ' if hardware.physical_cores else ''
        ram = f'{hardware.ram_gb:.0f} GB RAM' if hardware.ram_gb else 'RAM bilinmiyor'
        gpu = ', '.join(hardware.gpus) or 'GPU bilgisi alınamadı'
        self.hardware_label.setText(f'{hardware.cpu} • {cores}{hardware.logical_cores} mantıksal işlemci • {ram}\nGPU: {gpu}')
        self.auto_changed(self.auto_profile.isChecked())
        self.message('Donanım: ' + self.hardware_label.text())
        self.message(self.tuning.reason)
        for name in GPU_ENCODERS:
            self.message(self.gpu_capabilities[name].reason)
        if hardware.warning:
            self.message(hardware.warning)

    def hardware_failed(self, text):
        self.hardware_detected((fallback_hardware(),
            {name: GPUCapability(False, 'GPU denetimi yapılamadı.') for name in GPU_ENCODERS}))

    def hardware_finished(self):
        self.hardware_busy = False
        self.set_busy(self.busy)
        if self.close_pending and not self.busy:
            self.close()

    def current_profile(self):
        return GPU_PROFILES[self.engine.currentIndex()-1] if self.engine.currentIndex() > 0 else PROFILES[self.profile.currentIndex()]

    def mode_changed(self, *args):
        self.applying_profile = True
        self.crf.setValue(self.current_profile().crf)
        self.applying_profile = False
        if self.engine.currentIndex() == 0:
            self.auto_changed(self.auto_profile.isChecked())
        self.set_busy(self.busy)
        self.update_profile_note()

    def profile_changed(self, index):
        applying = self.applying_profile
        self.applying_profile = True
        self.crf.setValue(PROFILES[index].crf)
        self.applying_profile = applying
        self.manual_changed()
        self.update_profile_note()

    def manual_changed(self, *args):
        if not self.applying_profile:
            self.auto_profile.setChecked(False)

    def auto_changed(self, enabled):
        if enabled and self.engine.currentIndex() == 0:
            self.applying_profile = True
            self.profile.setCurrentIndex(self.tuning.profile_index)
            self.crf.setValue(PROFILES[self.tuning.profile_index].crf)
            self.applying_profile = False
        self.update_profile_note()

    def update_profile_note(self):
        if self.engine.currentIndex() > 0:
            name = GPU_ENCODERS[self.engine.currentIndex()-1]
            quality_type = 'CQ' if name == 'hevc_nvenc' else 'global_quality' if name == 'hevc_qsv' else 'CQP'
            self.quality_label.setText(quality_type + ' · CRF ile eşdeğer değildir')
            self.profile_note.setText('GPU HEVC 10-bit • ' + name + ' / ' + quality_type + '.\n'
                'CPU ile aynı sayı aynı kalite veya boyut demek değildir.\n'
                'Önce test kesitini izleyin. Çözme ve filtreler CPU üzerinde.')
        else:
            self.quality_label.setText('CRF · düşük = daha yüksek kalite')
            mode = 'Otomatik' if self.auto_profile.isChecked() else 'Elle seçim'
            self.profile_note.setText(f'{mode} • Donanım önerisi: {self.tuning.reason}\n'
                f'CPU: {self.tuning.pools} çalışan / {self.tuning.frame_threads} kare iş parçacığı.\n'
                'Seçilen çözünürlük / 10-bit; ses ve altyazı ayarları gelişmiş sekmede.')

    def message(self, text):
        self.log.append(datetime.now().strftime('%H:%M:%S') + '  ' + text.replace('&', '&amp;').replace('<', '&lt;'))

    def set_busy(self, busy):
        self.busy = busy
        # No idle 0% bar: show it only for an executing task.
        self.bar.setVisible(bool(busy))
        if hasattr(self, 'log_panel') and self.log_panel.isVisible():
            QTimer.singleShot(0, self.fit_home_log_height)
        for w in (self.add, self.profile, self.crf, self.start, self.length,
                  self.output, self.browse_output, self.auto_profile, self.engine):
            w.setEnabled(not busy)
        # Keep navigation available while encoding; edits to secondary pages
        # must remain locked until the job is finished.
        for index in range(1, self.advanced.count()):
            self.advanced.widget(index).setEnabled(not busy)
        self.save_settings.setEnabled(not busy and not self.hardware_busy)
        self.load_settings.setEnabled(not busy and not self.hardware_busy)
        self.queue_add.setEnabled(not busy and not self.hardware_busy and self.media is not None)
        self.queue_many.setEnabled(not busy and not self.hardware_busy)
        self.queue_start.setEnabled(not busy and not self.hardware_busy and any(e['status']=='pending' for e in self.queued))
        self.queue_restore.setEnabled(not busy and not self.hardware_busy)
        if hasattr(self, 'history_retry'):
            self.history_retry.setEnabled(not busy and not self.hardware_busy and bool(self.history_entries))
        self.compare_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and (not self.media.hdr or self.hdr_mode.currentData() == 'sdr'))
        self.engine.setEnabled(not busy and not self.hardware_busy)
        self.profile.setEnabled(not busy and self.engine.currentIndex() == 0)
        self.auto_profile.setEnabled(not busy and self.engine.currentIndex() == 0)
        self.test_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and (not self.media.hdr or self.hdr_mode.currentData() == 'sdr'))
        self.encode_button.setEnabled(not busy and not self.hardware_busy and self.media is not None and (not self.media.hdr or self.hdr_mode.currentData() == 'sdr'))
        self.cancel_button.setEnabled(busy and self.encoder is not None)
        if hasattr(self, 'queue_remove'):
            self.update_queue_actions()
        if hasattr(self, 'history_open'):
            self.update_history_actions()

    def launch(self, function, success):
        self.set_busy(True)
        self.worker = Worker(function, self)
        self.worker.progress.connect(self.on_progress)
        self.worker.success.connect(success)
        self.worker.failure.connect(self.failed)
        self.worker.finished.connect(self.finished)
        self.worker.start()

    def finished(self):
        self.encoder = None
        self.set_busy(False)
        if self.close_pending:
            self.close()

    def failed(self, text):
        self.bar.setRange(0,100)
        self.status.setText(text)
        self.metric_progress.setText('Hata')
        self.progress_caption.setText('İşlem başarısız')
        self.message(text)

    def on_progress(self, value, text, log):
        self.bar.setRange(0, 100)
        self.bar.setValue(value)
        self.progress_caption.setText(f'İlerleme: %{value}')
        self.metric_progress.setText(f'%{value} · Çalışıyor')
        self.status.setText(text)
        self.log_path = log

    def check_updates(self):
        from .updater import check_latest
        self.update_button.setEnabled(False)
        self.update_worker = Worker(lambda progress:check_latest(),self)
        self.update_worker.success.connect(self.update_result)
        self.update_worker.failure.connect(lambda text:self.message('Güncelleme denetlenemedi: '+text))
        self.update_worker.finished.connect(self.update_finished)
        self.update_worker.start()

    def update_result(self,result):
        if self.close_pending:
            return
        if result['newer']:
            details = result['installer']
            answer=QMessageBox.question(self,'Doğrulanmış güncelleme',
                f"Yeni sürüm: {result['version']}\n"
                f"Kurulum dosyası: {details['name']}\n"
                "İmzalı manifest doğrulandı. Kurulum dosyası indirilip doğrulansın mı?")
            if answer==QMessageBox.Yes:
                from .secure_update import download_verified_installer
                self.update_button.setEnabled(False)
                self.update_worker=Worker(lambda progress: download_verified_installer(
                    details,tempfile.mkdtemp(prefix='video-rip-studio-update-')),self)
                self.update_worker.success.connect(self.update_downloaded)
                self.update_worker.failure.connect(lambda text:self.message('Güncelleme indirilemedi: '+text))
                self.update_worker.finished.connect(self.update_finished)
                self.update_worker.start()
        else:
            self.message('En güncel kararlı sürüm kullanılıyor.')

    def update_downloaded(self, installer):
        if self.close_pending:
            return
        answer=QMessageBox.question(self,'Kurulum onayı',
            f"Boyut ve SHA-256 doğrulandı.\n{installer.name}\nKurulumu başlatmak istiyor musunuz?")
        if answer==QMessageBox.Yes:
            try:
                subprocess.Popen([str(installer)],shell=False,close_fds=True)
            except OSError as exc:
                self.message('Kurulum başlatılamadı: '+str(exc))

    def update_finished(self):
        self.update_button.setEnabled(True)
        if self.close_pending:
            self.close()

    def choose_video(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Video ekle', '', 'Videolar (*.mkv *.mp4 *.mov *.avi *.webm *.m4v *.ts *.mts);;Tüm dosyalar (*)')
        if path:
            self.load_video(path)

    def load_video(self, path):
        self.media = None
        self.stream_audio.clear()
        self.stream_subs.clear()
        self.encoder = None
        self.bar.setRange(0,0)
        self.status.setText('ffprobe ile video analiz ediliyor…')
        self.file_label.setText(path)
        self.details.setText('Analiz bekleniyor…')
        def analyze(progress):
            tools = find_tools(self.folder)
            return probe(path, tools[1]), tools
        self.launch(analyze, self.analyzed)

    def analyzed(self, result):
        self.media, self.tools = result
        m = self.media
        self.metric_source.setText(m.path.name)
        self.metric_source.setToolTip(str(m.path))
        self.populate_streams(m)
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        self.tool_status.setText('FFmpeg hazır · ' + self.tools[0])
        self.details.setText(f'{m.width} × {m.height}  •  {m.codec.upper()} / {m.pixel_format}  •  {m.duration/60:.1f} dk  •  FPS {m.fps}\n'
                             f'{m.path.stat().st_size / 1024**2:.1f} MiB  •  {m.audio_count} ses / {m.subtitle_count} altyazı  •  ' + ('HDR: yalnız isteğe bağlı SDR ton eşleme' if m.hdr else 'SDR'))
        self.start.setMaximum(max(0, int(m.duration)-1))
        self.start.setValue(min(60, int(m.duration * .1)))
        self.status.setText('HDR algılandı: işlemeden önce SDR ton eşleme seçeneğini açın.' if m.hdr else 'Analiz tamamlandı. Profil seçerek kısa test oluşturabilirsiniz.')
        self.set_busy(self.busy)
        self.message('Analiz tamamlandı: ' + str(m.path))

    def choose_output(self):
        folder = QFileDialog.getExistingDirectory(self, 'Ayrı çıktı klasörü seç', self.output.text())
        if folder:
            self.output.setText(folder)

    def encode(self, test):
        if not self.media:
            return
        if not self.output.text().strip():
            self.failed('Bir çıktı klasörü seçin.')
            return
        if self.hardware_busy or (self.engine.currentIndex() > 0 and not self.gpu_capabilities[GPU_ENCODERS[self.engine.currentIndex()-1]].available):
            self.failed('Seçilen GPU henüz doğrulanmadı; CPU kalite seçeneğini kullanın.')
            return
        self.encoder = Encoder(self.tuning,self.processing_options())
        encoder = self.encoder
        media = self.media
        folder = self.output.text().strip()
        profile = self.current_profile()
        crf = self.crf.value()
        start = self.start.value() if test else None
        length = self.length.value() if test else None
        self.log_path = None
        self.bar.setValue(0)
        if self.settings:
            self.settings.setValue('output', folder)
        self.message(f'CPU ayarı: pools={self.tuning.pools}, frame-threads={self.tuning.frame_threads}, threads={self.tuning.threads}')
        self.message(('Test kesiti' if test else 'Tam video') + f' başlatıldı · {profile.encoder} / {profile.preset} · kalite {crf}')
        def run(progress):
            tools = find_tools(self.folder)
            return encoder.encode(media, folder, *tools, profile, crf, start, length, progress)
        self.launch(run, self.encoded)

    def encoded(self, result):
        output, log = result
        self.log_path = str(log)
        self.status.setText('Tamamlandı · ' + str(output))
        self.metric_progress.setText('Tamamlandı')
        self.progress_caption.setText('İlerleme: %100')
        self.message('Doğrulandı: ' + str(output))
        self.message(f'Çıktı boyutu: {output.stat().st_size / 1024**2:.2f} MiB')

    def cancel(self):
        if self.encoder:
            self.encoder.cancel()
            self.cancel_button.setEnabled(False)
            self.status.setText('İptal ediliyor; yarım çıktı temizlenecek…')

    def open_log(self):
        if self.log_path and Path(self.log_path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.log_path))
        else:
            self.message('Henüz bir FFmpeg günlüğü oluşmadı.')

    def help(self):
        QMessageBox.information(self, 'Kurulum ve kullanım',
            'Video Rip Studio v0.3.1\n\n'
            'FFmpeg ve ffprobe taşınabilir pakete dahildir; ayrıca kurulum gerekmez.\n'
            'CPU kalite: donanıma göre Fast / Medium / Slow x265 profili seçilir.\n'
            'GPU hız: NVIDIA NVENC, Intel QSV ve AMD AMF yalnız gerçek HEVC 10-bit kısa kodlama testi başarılıysa açılır. '
            'Güncel ve uyumlu grafik sürücüsü gerekir.\n\n'
            'Video ekleyin, çıktı klasörünü seçin ve önce 30 saniyelik test üretin. '
            'GPU CQ ve CPU CRF aynı ölçek değildir; kalite ve boyutu karşılaştırın. '
            'GPU modunda çözme ve filtreler CPU üzerinde çalışır.\n\n'
            'Çıktı MKV / HEVC 10-bit; ses ve altyazılar kopyalanır. Kaynak korunur. '
            'HDR için deneysel SDR ton eşleme seçilebilir; HDR koruma desteklenmez. Hata halinde loga bakın; sessizce CPU moduna geçilmez.\n'
            'Ayarları JSON olarak kaydedip yükleyebilirsiniz. Ses / filtreler sekmesi isteğe bağlıdır. Kuyruk işleri ayarlarıyla sırayla çalışır; karşılaştırma aynı kesitte süre ve boyut raporu üretir. Filtreler varsayılan kapalıdır. Ayrıntılar: docs/KULLANIM.md.')

    def closeEvent(self, event):
        if ((getattr(self, 'component_worker', None) and self.component_worker.isRunning()) or
                (getattr(self, 'component_install_worker', None) and self.component_install_worker.isRunning())):
            self.status.setText('Bileşen bakımı sürüyor; tamamlandığında kapatabilirsiniz.')
            event.ignore()
            return
        if self.update_worker and self.update_worker.isRunning():
            self.close_pending = True
            event.ignore()
            return
        if self.hardware_worker.isRunning():
            self.close_pending = True
            event.ignore()
            return
        if self.worker and self.worker.isRunning():
            if self.encoder:
                answer = QMessageBox.question(self, 'Devam eden işlem', 'Kodlamayı iptal edip uygulamayı kapatmak istiyor musunuz?')
                if answer == QMessageBox.Yes:
                    self.close_pending = True
                    self.cancel()
            else:
                self.status.setText('Analiz sürüyor; tamamlandığında kapatabilirsiniz.')
            event.ignore()
        else:
            if self.settings:
                if self._remember_size:
                    self.settings.setValue('ui/window_size', self.size())
                if self._remember_tab:
                    self.settings.setValue('ui/last_tab', self.advanced.currentIndex())
            event.accept()

def load_fonts():
    # Explicit font loading also works in Windows environments without font registry access.
    fonts = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    for name in ('segoeui.ttf', 'segoeuib.ttf', 'consola.ttf'):
        font = fonts / name
        if font.is_file():
            QFontDatabase.addApplicationFont(str(font))

def main():
    app = QApplication(sys.argv)
    load_fonts()
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    sys.exit(app.exec())
