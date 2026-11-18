"""Real PySide6 UI regression checks. Skips only if Qt is absent."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QTabWidget
    from video_rip_studio.ui import Window, SoftCheckBox, SoftComboBox
    from video_rip_studio.hardware import Hardware
    from video_rip_studio.encoders import GPUCapability, GPU_ENCODERS
    QT_READY = True
except ImportError:
    QT_READY = False


@unittest.skipUnless(QT_READY, 'PySide6 gerekli; Windows Test sanal ortamında çalıştırın.')
class WindowsUIRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        hardware = Hardware('UI test CPU', 6, 12, 16, (), False, True)
        capabilities = {name: GPUCapability(False, 'Test için GPU kapalı')
                        for name in GPU_ENCODERS}
        with patch.object(Window, 'detect_setup', return_value=(hardware, capabilities)):
            self.window = Window(persist=False)
            self.window.show()
            self.assertTrue(self.window.hardware_worker.wait(10000),
                            'Donanım denetimi zaman aşımı')
            self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_tabs_and_main_actions(self):
        tab = self.window.advanced
        names = [tab.tabText(i) for i in range(tab.count())]
        self.assertEqual(names, ['Ana ekran', 'Ses ve filtreler', 'İş kuyruğu',
                                 'İşlem geçmişi', 'Kesit karşılaştırması', 'Ayarlar'])
        for i in range(tab.count()):
            tab.setCurrentIndex(i)
            self.app.processEvents()
            self.assertEqual(self.window.action_controls.isVisible(), i == 0)
            self.assertTrue(self.window.bar.isVisible())

    def test_theme_switch_and_window_sizes(self):
        for theme in ('Açık', 'Koyu'):
            self.window.theme_picker.setCurrentText(theme)
            self.app.processEvents()
            self.assertEqual(self.window._theme, theme)
            self.assertIn('QWidget', self.window.styleSheet())
        self.window.window_preset.setCurrentIndex(1)
        self.app.processEvents()
        self.assertEqual((self.window.width(), self.window.height()), (900, 650))

    def test_checkbox_text_state_and_render(self):
        for widget in self.window.findChildren(SoftCheckBox):
            self.assertTrue(widget.text().strip(), 'Onay kutusu etiketi boş')
            original = widget.isChecked()
            widget.setChecked(not original)
            self.assertEqual(widget.isChecked(), not original)
            widget.setChecked(original)
            widget.show()
            self.app.processEvents()
            self.assertFalse(widget.grab().isNull(), 'Onay kutusu çizilemedi')

    def test_combo_open_and_choices(self):
        for combo in self.window.findChildren(SoftComboBox):
            self.assertGreater(combo.count(), 0)
            self.assertFalse(combo.grab().isNull(), 'Açılır kutu çizilemedi')
        self.assertIsInstance(self.window.engine, QComboBox)

    def test_log_window_does_not_resize_main_window(self):
        home = self.window.advanced
        home.setCurrentIndex(0)
        before = self.window.size()
        self.window.toggle_log.setChecked(True)
        self.app.processEvents()
        self.assertTrue(self.window.log_dialog.isVisible())
        self.assertEqual(self.window.size(), before)
        self.window.log_dialog.close()
        self.app.processEvents()
        self.assertFalse(self.window.toggle_log.isChecked())

    def test_capture_current_tab_layout(self):
        for i in (0, 1, 5):
            self.window.advanced.setCurrentIndex(i)
            self.app.processEvents()
            central = self.window.centralWidget()
            self.assertIsNotNone(central)
            self.assertFalse(central.grab().isNull())

if __name__ == '__main__':
    unittest.main()
