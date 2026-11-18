import os
import sys
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QPixmap, QPainter, QPen, QColor, QPainterPath
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFileDialog, QComboBox, QSpinBox, QLineEdit, QTextEdit,
    QProgressBar, QGroupBox, QFormLayout, QMessageBox, QScrollArea, QCheckBox, QTabWidget, QListWidget, QListWidgetItem, QFrame, QDialog, QStyle, QStyleOptionButton
)
from . import __version__
from .core import find_tools, probe, Encoder, Cancelled
from .profiles import PROFILES, GPU_PROFILE, GPU_PROFILES
from .encoders import check_gpu_encoder, GPUCapability, GPU_ENCODERS
from .settings import ProcessingOptions, save_preset, load_preset
from .jobs import Job, QueueRunner, comparison_report, recover_queue_report
from .history import list_history
from .hardware import detect_hardware, fallback_hardware, recommend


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
QFrame#actionDock { background:#1b2a39; border:1px solid #2c4152; border-radius:12px; }
QTabWidget::pane { background:#121d2a; border:none; margin-top:-3px; padding-top:0px; }
QTabBar { border:0; background:transparent; }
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
QFrame#actionDock { background:#edf3f8; border:1px solid #d8e5ed; border-radius:12px; }
QTabWidget::pane { background:#f5f8fb; border:none; margin-top:-3px; padding-top:0px; }
QTabBar { border:0; background:transparent; }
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

class LogDialog(QDialog):
    """Independent log window; notify its owner when closed by the user."""
    closed = Signal()

    def closeEvent(self, event):
        super().closeEvent(event)
        if event.isAccepted():
            self.closed.emit()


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

class Window(QMainWindow):
    def __init__(self, persist=True):
        super().__init__()
        self.setWindowTitle(f'Video Rip Studio • v{__version__}')
        for candidate in (asset_path('app.ico'), asset_path('app-icon.png')):
            if candidate.exists():
                self.setWindowIcon(QIcon(str(candidate)))
                break
        self.setMinimumSize(820, 600)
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
        self.advanced = QTabWidget()
        self.advanced.setObjectName('workspaceTabs')
        shell.addWidget(self.advanced, 1)
        home_scroll = QScrollArea()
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
        help_button = QPushButton('Kurulum ve yardım')
        help_button.clicked.connect(self.help)
        top.addWidget(self.add)
        top.addStretch()
        top.addWidget(help_button)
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
        options.addWidget(profile_box, 3)
        options.addWidget(clip, 2)
        layout.addLayout(options)
        layout.addStretch(1)
        self.build_processing_tab()
        self.build_queue_tab()
        self.build_history_tab()
        self.build_comparison_tab()
        self.build_settings_tab()
        actions = QHBoxLayout()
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
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        # Fixed action dock, independent of which workspace page is selected.
        action_dock = QFrame()
        action_dock.setObjectName('actionDock')
        dock = QVBoxLayout(action_dock)
        dock.setContentsMargins(8, 4, 8, 4)
        dock.setSpacing(2)
        action_controls = QWidget()
        action_controls.setObjectName('actionControls')
        action_controls.setLayout(actions)
        dock.addWidget(action_controls)
        self.action_controls = action_controls
        self.bar = QProgressBar()
        self.bar.setValue(0)
        dock.addWidget(self.bar)
        self.progress_caption = QLabel('Hazır · %0')
        self.progress_caption.setObjectName('operationStatus')
        self.progress_caption.setVisible(False)
        dock.addWidget(self.progress_caption)
        self.status = QLabel('Hazır · Kaynak dosyanız korunur; her çıktı benzersiz adla kaydedilir.')
        self.status.setWordWrap(True)
        dock.addWidget(self.status)
        # Separate non-modal log window: opening it never changes the home layout.
        self.log_dialog = LogDialog(self)
        self.log_dialog.setStyleSheet(LIGHT_STYLE if self._theme == 'Açık' else STYLE)
        self.log_dialog.setWindowTitle('Video Rip Studio · İşlem günlüğü')
        self.log_dialog.resize(680, 320)
        self.log_dialog.setMinimumSize(420, 220)
        log_layout = QVBoxLayout(self.log_dialog)
        log_layout.setContentsMargins(12, 12, 12, 12)
        log_layout.setSpacing(8)
        log_toolbar = QHBoxLayout()
        log_toolbar.addWidget(QLabel('İşlem ayrıntıları'))
        log_toolbar.addStretch()
        self.copy_log = QPushButton('Metni kopyala')
        self.copy_log.setToolTip('Günlük penceresindeki metni panoya kopyalar; dosyayı değiştirmez.')
        self.copy_log.clicked.connect(self.copy_log_text)
        log_toolbar.addWidget(self.copy_log)
        self.clear_log = QPushButton('Ekranı temizle')
        self.clear_log.setToolTip('Yalnızca görünür metni temizler; FFmpeg günlük dosyasına dokunmaz.')
        log_toolbar.addWidget(self.clear_log)
        log_button = QPushButton('Günlük dosyasını aç')
        log_button.clicked.connect(self.open_log)
        log_toolbar.addWidget(log_button)
        log_layout.addLayout(log_toolbar)
        self.log = QTextEdit(self.log_dialog)
        self.log.setReadOnly(True)
        self.log.setPlaceholderText('Henüz işlem günlüğü oluşmadı.')
        self.clear_log.clicked.connect(self.log.clear)
        log_layout.addWidget(self.log, 1)
        self.toggle_log = QPushButton('Günlük')
        self.toggle_log.setCheckable(True)
        self.toggle_log.toggled.connect(self.toggle_log_visibility)
        self.log_dialog.closed.connect(self.log_dialog_closed)
        actions.insertWidget(3, self.toggle_log)
        shell.addWidget(action_dock, 0)
        self.advanced.insertTab(0, home_scroll, 'Ana ekran')
        self.advanced.setDocumentMode(True)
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
        parent_layout.addWidget(card, 1)
        return value

    def update_workspace(self, index):
        """Show encoding actions on Home; progress stays visible everywhere."""
        self.action_controls.setVisible(index == 0)
        self.progress_caption.setVisible(False)

    def toggle_log_visibility(self, visible):
        """Show log in a separate, non-modal window without resizing main UI."""
        self.toggle_log.setText('Günlüğü gizle' if visible else 'Günlük')
        if visible:
            self.log_dialog.show()
            self.log_dialog.raise_()
            self.log_dialog.activateWindow()
        else:
            self.log_dialog.hide()

    def log_dialog_closed(self):
        if self.toggle_log.isChecked():
            self.toggle_log.setChecked(False)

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
        if hasattr(self, 'log_dialog'):
            self.log_dialog.setStyleSheet(stylesheet)
        if self.settings:
            self.settings.setValue('ui/theme', theme)

    def build_settings_tab(self):
        page = QWidget()
        outer = QVBoxLayout(page)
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

        restore = QPushButton('Görünüm tercihlerini sıfırla')
        restore.clicked.connect(self.reset_visual_preferences)
        outer.addWidget(restore, 0, Qt.AlignLeft)
        self.advanced.addTab(page, 'Ayarlar')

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
            self.advanced.setCurrentIndex(2)  # İş kuyruğu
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
            self.queue_list.addItem(f"{labels.get(entry['status'],entry['status'])} • {job.source.name} • {job.profile.encoder}/{job.profile.preset} • {job.quality}")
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
        runner=QueueRunner(self.tuning)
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
            'Ayarları JSON olarak kaydedip yükleyebilirsiniz. Ses / filtreler sekmesi isteğe bağlıdır. Kuyruk işleri ayarlarıyla sırayla çalışır; karşılaştırma aynı kesitte süre ve boyut raporu üretir. Filtreler varsayılan kapalıdır. Ayrıntılar: KULLANIM.md.')

    def closeEvent(self, event):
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
