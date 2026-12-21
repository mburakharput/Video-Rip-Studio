"""v41 component scan/install safety tests; no real installation/network traffic."""
import os
import unittest
from unittest.mock import patch
from video_rip_studio import component_maintenance as cm


class ComponentMaintenanceTests(unittest.TestCase):
    @patch.object(cm, 'find_tools', return_value=('C:/ffmpeg/ffmpeg.exe','C:/ffmpeg/ffprobe.exe'))
    @patch.object(cm, '_version', side_effect=['ffmpeg version 9.0.2','ffprobe version 9.0.2'])
    def test_read_only_inventory_lists_both_paths(self, version, tools):
        with patch.object(cm.shutil, 'which', return_value=None):
            text = cm.inventory()
        self.assertIn('C:/ffmpeg/ffmpeg.exe', text)
        self.assertIn('C:/ffmpeg/ffprobe.exe', text)
        self.assertIn('ffprobe version 9.0.2', text)

    def test_reject_unknown_component_without_subprocess(self):
        with patch.object(cm, '_run') as run:
            with self.assertRaises(ValueError):
                cm.install_component('not-allowed')
            run.assert_not_called()

    def test_pip_install_only_virtual_environment(self):
        with patch.object(cm.sys, 'frozen', False, create=True), patch.object(cm.sys, 'prefix', 'same'), patch.object(cm.sys, 'base_prefix', 'same'):
            with patch.object(cm, '_run') as run:
                with self.assertRaises(RuntimeError):
                    cm.install_component('whisper')
                run.assert_not_called()

    def test_pip_install_uses_fixed_index_without_shell(self):
        with patch.object(cm.sys, 'frozen', False, create=True), patch.object(cm.sys, 'prefix', 'venv'), patch.object(cm.sys, 'base_prefix', 'base'), patch.object(cm, '_run', return_value=(0, 'ok')) as run:
            result = cm.install_component('whisper')
        self.assertIn('faster-whisper', result)
        args = run.call_args.args[0]
        self.assertEqual(args[-1], 'faster-whisper>=1.1,<2')
        self.assertIn('https://pypi.org/simple', args)
        self.assertNotIn('shell', run.call_args.kwargs)

    def test_core_package_updates_follow_tested_requirements(self):
        self.assertEqual(cm._approved_requirement('pyside6'), 'PySide6==6.12.0')
        self.assertEqual(cm._approved_requirement('cryptography'), 'cryptography==46.0.4')

    def test_missing_dependency_constraints_refuse_installation(self):
        with patch.object(cm.sys, 'frozen', False, create=True), patch.object(cm.sys, 'prefix', 'venv'), patch.object(cm.sys, 'base_prefix', 'base'):
            with patch.object(cm, '_approved_requirement', side_effect=RuntimeError('Onaylı sürüm bulunamadı')):
                with patch.object(cm, '_run') as run:
                    with self.assertRaisesRegex(RuntimeError, 'Onaylı sürüm'):
                        cm.install_component('pyside6')
                    run.assert_not_called()

    @patch.object(cm.shutil, 'which', return_value=None)
    def test_missing_winget_does_not_install(self, winget):
        with patch.object(cm.os, 'name', 'nt'):
            with patch.object(cm, '_run') as run:
                with self.assertRaises(RuntimeError):
                    cm.install_component('ffmpeg')
                run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
