"""Theme stylesheets for Video Rip Studio (dark & light slate/sea-glass)."""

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
/* Soft slate / sea-glass design language. Legible on light backgrounds. */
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
