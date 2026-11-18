"""Validate packaged branding resources and Windows installer integration."""
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]

class BrandingTests(unittest.TestCase):
    def test_logo_files_are_present_and_valid(self):
        for name in ('logo.png', 'app-icon.png'):
            data = (ROOT / 'assets' / name).read_bytes()
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'), name)
            self.assertGreater(len(data), 1024)
        icon = (ROOT / 'assets' / 'app.ico').read_bytes()
        self.assertGreaterEqual(len(icon), 256)
        reserved, icon_type, count = struct.unpack_from('<HHH', icon)
        self.assertEqual((reserved, icon_type), (0, 1))
        self.assertGreaterEqual(count, 4)

    def test_logo_is_in_exe_and_installer_configuration(self):
        spec = (ROOT / 'VideoRipStudio.spec').read_text(encoding='utf-8')
        setup = (ROOT / 'installer' / 'VideoRipStudio.iss').read_text(encoding='utf-8')
        ui = (ROOT / 'video_rip_studio' / 'ui.py').read_text(encoding='utf-8')
        self.assertIn("icon='assets/app.ico'", spec)
        self.assertIn("assets/app.ico", spec)
        self.assertIn('SetupIconFile=..\\assets\\app.ico', setup)
        self.assertIn('self.setWindowIcon(QIcon(', ui)
        self.assertIn('Source: "..\\dist\\*";', setup)

    def test_self_contained_windows_test_script(self):
        script = (ROOT / 'test-windows.ps1').read_text(encoding='utf-8')
        self.assertIn('$PSScriptRoot', script)
        self.assertIn("'Test'", script)
        self.assertIn('build-windows.ps1', script)
        self.assertNotIn('ISCC.exe', script)

if __name__ == '__main__':
    unittest.main()
