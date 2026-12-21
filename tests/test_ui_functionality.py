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
            # wait() only joins the worker thread. Qt's queued success/finished
            # signals can still be pending on the GUI thread at this point.
            # Until hardware_detected() runs, profile_note has its initial
            # one-line text; afterwards it becomes three lines (~40px taller).
            # Stabilize that asynchronous layout before measuring card heights.
            from PySide6.QtCore import QCoreApplication, QEventLoop
            for _ in range(100):
                QCoreApplication.processEvents(QEventLoop.AllEvents)
                if not self.window.hardware_busy:
                    break
            self.assertFalse(self.window.hardware_busy,
                             'Donanım sinyali arayüze ulaşmadı')
            self.window.home_scroll.widget().layout().activate()
            self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.app.processEvents()

    def test_tabs_and_main_actions(self):
        tab = self.window.advanced
        names = [tab.tabText(i) for i in range(tab.count())]
        self.assertEqual(names, ['Ana ekran', 'Ses ve filtreler', 'Medya işlemleri',
                                 'İş kuyruğu', 'İşlem geçmişi', 'Kesit karşılaştırması', 'Ayarlar'])
        for i in range(tab.count()):
            tab.setCurrentIndex(i)
            self.app.processEvents()
            self.assertEqual(self.window.action_controls.isVisible(), i == 0)
            self.assertFalse(self.window.bar.isVisible())  # Idle progress stays hidden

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
        # Widgets on inactive QTabWidget pages are intentionally invisible.
        # QComboBox.grab() can return a null pixmap in that state on Windows.
        # Render only widgets actually visible on each selected page.
        combos = self.window.findChildren(SoftComboBox)
        self.assertTrue(combos, 'Açılır kutu bulunamadı')
        for combo in combos:
            self.assertGreater(combo.count(), 0)

        tabs = self.window.advanced
        initial = tabs.currentIndex()
        rendered = set()
        try:
            for index in range(tabs.count()):
                tabs.setCurrentIndex(index)
                self.window.show()
                self.app.processEvents()
                for combo in combos:
                    if not combo.isVisible():
                        continue  # Inactive page / intentionally hidden control.
                    self.assertGreater(combo.width(), 0)
                    self.assertGreater(combo.height(), 0)
                    pixmap = combo.grab()
                    self.assertFalse(pixmap.isNull(),
                                     f'Açılır kutu çizilemedi (sekme {index}: {combo.objectName()})')
                    rendered.add(combo)
        finally:
            tabs.setCurrentIndex(initial)
            self.app.processEvents()

        self.assertTrue(rendered, 'Görünür açılır kutu bulunamadı')
        self.assertIsInstance(self.window.engine, QComboBox)

    def test_inline_log_fills_home_lower_area_and_keeps_progress_visible(self):
        from PySide6.QtCore import QPoint
        self.window.advanced.setCurrentIndex(0)
        before = self.window.size()
        self.assertFalse(self.window.log_panel.isVisible())
        self.assertTrue(self.window.home_fill.isVisible())
        self.assertTrue(self.window.toggle_log.isVisible())
        self.assertIs(self.window.toggle_log.parentWidget(), self.window.home_fill)
        # Take the baseline only after the profile note and layout have settled.
        self.window.home_scroll.widget().layout().activate()
        self.app.processEvents()
        metric_height = self.window.metric_source.parentWidget().height()
        profile_height = self.window.home_profile_card.height()
        profile_note_before = self.window.profile_note.text()
        self.window.toggle_log.setChecked(True)
        self.app.processEvents()
        self.assertTrue(self.window.log_panel.isVisible())
        self.assertFalse(self.window.toggle_log.isVisible())
        self.assertTrue(self.window.close_log.isVisible())
        self.assertEqual(self.window.profile_note.text(), profile_note_before,
                         'Günlük açılırken profil açıklaması beklenmedik biçimde değişti')
        self.assertLessEqual(self.window.metric_source.parentWidget().height(), metric_height + 2)
        self.assertLessEqual(self.window.home_profile_card.height(), profile_height + 2)
        self.assertTrue(self.window.home_fill.isVisible())
        self.assertEqual(self.window.size(), before)
        self.assertGreaterEqual(self.window.log_panel.height(), 40)
        self.assertFalse(self.window.bar.isVisible())  # Idle progress stays hidden
        self.assertIs(self.window.bar.parentWidget(), self.window.log_panel)
        # The controls are at the top of Home and the log remains in Home.
        self.assertIs(self.window.log_panel.parentWidget(), self.window.home_fill)
        log_top = self.window.log_panel.mapToGlobal(QPoint(0, 0)).y()
        buttons_bottom = self.window.encode_button.mapToGlobal(
            QPoint(0, self.window.encode_button.height())).y()
        self.assertGreater(log_top, buttons_bottom)
        # Journal uses the remaining viewport without scrolling at the standard size.
        self.window.resize(1120, 750)
        self.app.processEvents()
        self.window.fit_home_log_height()
        self.app.processEvents()
        self.assertLessEqual(self.window.home_scroll.verticalScrollBar().maximum(), 1)
        self.assertEqual(self.window.log_panel.geometry(), self.window.home_fill.rect())
        self.assertGreaterEqual(self.window.log.height(), 40)
        self.window.log.append('Deneme log satiri')
        self.window.copy_log.click()
        self.assertIn('Deneme log satiri', self.app.clipboard().text())
        self.window.close_log.click()
        self.app.processEvents()
        self.assertFalse(self.window.toggle_log.isChecked())
        self.assertFalse(self.window.log_panel.isVisible())
        self.assertTrue(self.window.toggle_log.isVisible())
        self.assertTrue(self.window.home_fill.isVisible())
        self.assertIs(self.window.bar.parentWidget(), self.window.progress_footer_frame)

    def test_progress_only_while_task_runs(self):
        self.assertFalse(self.window.bar.isVisible())
        self.window.toggle_log.setChecked(True)
        self.app.processEvents()
        self.window.set_busy(True)
        self.app.processEvents()
        self.assertTrue(self.window.bar.isVisible())
        self.assertIs(self.window.bar.parentWidget(), self.window.log_panel)
        self.window.set_busy(False)
        self.app.processEvents()
        self.assertFalse(self.window.bar.isVisible())

    def test_media_task_requires_explicit_queue_start(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / 'source.mkv'
            source.write_bytes(b'fixture')
            self.window.media_task_source.setText(str(source))
            self.window.media_task_kind.setCurrentIndex(2)  # extract audio
            self.window.suggest_media_task_target()
            self.window.enqueue_media_task()
            self.assertEqual(len(self.window.queued), 1)
            job = self.window.queued[0]['job']
            self.assertEqual(job.kind, 'extract_audio')
            self.assertFalse(job.output.exists())
            self.assertEqual(self.window.queued[0]['status'], 'pending')
            self.assertEqual(self.window.advanced.tabText(self.window.advanced.currentIndex()), 'İş kuyruğu')

    def test_media_fields_follow_operation_and_summary(self):
        import tempfile
        from pathlib import Path
        tab = self.window.advanced
        tab.setCurrentIndex(next(i for i in range(tab.count())
                                 if tab.tabText(i) == 'Medya işlemleri'))
        self.app.processEvents()
        expected = {
            'convert_video': (True, True, False, False),
            'remux': (True, False, False, False),
            'remove_audio': (True, False, False, False),
            'extract_audio': (True, False, True, False),
            'convert_audio': (True, False, True, False),
            'transcribe': (False, False, False, True),
        }
        for kind, flags in expected.items():
            self.window.media_task_kind.setCurrentIndex(
                self.window.media_task_kind.findData(kind))
            self.app.processEvents()
            format_visible, quality_visible, audio_visible, whisper_visible = flags
            self.assertEqual(self.window.media_task_format_row.isVisible(), format_visible, kind)
            self.assertEqual(self.window.media_task_quality_row.isVisible(), quality_visible, kind)
            self.assertEqual(self.window.media_task_audio_row.isVisible(), audio_visible, kind)
            self.assertEqual(self.window.transcription_panel.isVisible(), whisper_visible, kind)
            if kind == 'remux':
                self.assertTrue(self.window.media_task_container.isVisible())
                self.assertFalse(self.window.media_task_codec.isVisible())
            if kind == 'extract_audio':
                self.assertTrue(self.window.media_task_audio.isVisible())
                self.assertFalse(self.window.media_task_container.isVisible())
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / 'kaynak.mkv'
            source.write_bytes(b'fixture')
            self.window.media_task_source.setText(str(source))
            self.window.media_task_target.setText(str(Path(temp) / 'cikti.mp4'))
            self.app.processEvents()
            self.assertIn('kaynak.mkv', self.window.media_task_summary_source.text())
            self.assertIn('cikti.mp4', self.window.media_task_summary_target.text())
        self.assertEqual(len(self.window.queued), 0)

    def test_capture_current_tab_layout(self):
        for i in (0, 1, 5):
            self.window.advanced.setCurrentIndex(i)
            self.app.processEvents()
            central = self.window.centralWidget()
            self.assertIsNotNone(central)
            self.assertFalse(central.grab().isNull())

if __name__ == '__main__':
    unittest.main()
