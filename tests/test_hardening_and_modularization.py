"""Tests for UTF-8 subprocess handling, updater hardening, and UI modularization."""
import io
import unittest

from video_rip_studio.secure_update import UpdateSecurityError, _read_limited
from video_rip_studio.ui import (
    LIGHT_STYLE,
    STYLE,
    HomeLogHost,
    SoftCheckBox,
    SoftComboBox,
    Worker,
    WorkspaceTabs,
    asset_path,
)
from video_rip_studio import ui_styles, ui_widgets


class FakeResponse(io.BytesIO):
    def __init__(self, data, url, headers=None):
        super().__init__(data)
        self._url = url
        self.headers = headers or {}

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class HardeningAndModularizationTests(unittest.TestCase):
    def test_read_limited_rejects_http_redirect(self):
        def opener(req, timeout=30):
            return FakeResponse(b'{}', 'http://insecure.example/manifest.json')

        with self.assertRaises(UpdateSecurityError):
            _read_limited('https://github.com/test', 1024, opener=opener)

    def test_read_limited_rejects_oversized_or_invalid_content_length(self):
        def oversized(req, timeout=30):
            return FakeResponse(b'x', 'https://github.com/test', {'Content-Length': '9999'})

        with self.assertRaises(UpdateSecurityError):
            _read_limited('https://github.com/test', 100, opener=oversized)

        def invalid(req, timeout=30):
            return FakeResponse(b'x', 'https://github.com/test', {'Content-Length': 'not-a-number'})

        with self.assertRaises(UpdateSecurityError):
            _read_limited('https://github.com/test', 100, opener=invalid)

    def test_read_limited_accepts_valid_https_response(self):
        def ok(req, timeout=30):
            return FakeResponse(b'hello', 'https://github.com/test', {'Content-Length': '5'})

        self.assertEqual(_read_limited('https://github.com/test', 100, opener=ok), b'hello')

    def test_ui_reexports_extracted_modules(self):
        self.assertIs(STYLE, ui_styles.STYLE)
        self.assertIs(LIGHT_STYLE, ui_styles.LIGHT_STYLE)
        self.assertIs(WorkspaceTabs, ui_widgets.WorkspaceTabs)
        self.assertIs(SoftComboBox, ui_widgets.SoftComboBox)
        self.assertIs(SoftCheckBox, ui_widgets.SoftCheckBox)
        self.assertIs(Worker, ui_widgets.Worker)
        self.assertIs(HomeLogHost, ui_widgets.HomeLogHost)
        self.assertIs(asset_path, ui_widgets.asset_path)
        self.assertTrue(asset_path('app-icon-256.png').is_file())


if __name__ == '__main__':
    unittest.main()
