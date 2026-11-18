"""Additional fail-closed regression checks: queue recovery and signed release files."""
import base64
import hashlib
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from video_rip_studio.jobs import recover_queue_report
from video_rip_studio.secure_update import (
    APP_ID, REPOSITORY, TAG_PREFIX, UpdateSecurityError,
    download_verified_installer, verify_manifest,
)


class RecoveryEdgeCases(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'Türkçe kaynak.mkv'
        self.source.write_bytes(b'test')
        self.report = self.root / 'queue.json'

    def record(self, **changes):
        row = dict(id='abc123', source=str(self.source), status='running',
                   encoder='libx265', preset='medium', quality=25,
                   processing={'audio_tracks': 'all', 'audio_codec': 'copy',
                               'subtitles': True, 'denoise': 'none',
                               'sharpen': False, 'deinterlace': False},
                   start=None, length=None)
        row.update(changes)
        return row

    def recover(self, records):
        self.report.write_text(json.dumps({'schema_version': 1, 'jobs': records},
                                          ensure_ascii=False), encoding='utf-8')
        return recover_queue_report(self.report, 'ffmpeg', 'ffprobe')

    def test_completed_jobs_never_repeat(self):
        recovered = self.recover([self.record(id='done', status='completed'),
                                  self.record(id='again', status='failed'),
                                  self.record(id='waiting', status='pending')])
        self.assertEqual([x.id for x in recovered], ['again', 'waiting'])
        self.assertTrue(all(x.source == self.source for x in recovered))

    def test_reject_unsafe_identifiers_and_nonfinite_timestamps(self):
        for changes in ({'id': '../escape'}, {'id': 'abc123\n'},
                        {'id': 'çalış'}, {'id': ''}, {'start': float('inf'), 'length': 1},
                        {'start': 0, 'length': float('nan')},
                        {'start': None, 'length': 3}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.recover([self.record(**changes)])

    def test_malformed_or_oversized_job_list_is_refused(self):
        for records in ('not a list', [False], [self.record() for _ in range(1001)]):
            with self.subTest(kind=type(records).__name__), self.assertRaises(ValueError):
                self.recover(records)


class SignedUpdateEdgeCases(unittest.TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.public = self.private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.payload = b'MZ'+b'edge-case-installer'
        self.tag = TAG_PREFIX + '0.3.2'
        self.name = 'VideoRipStudio-0.3.2.exe'

    def fixture(self, **changes):
        manifest = dict(app_id=APP_ID, version='0.3.2', tag=self.tag, name=self.name,
                        size=len(self.payload), sha256=hashlib.sha256(self.payload).hexdigest())
        manifest.update(changes)
        raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode('utf-8')
        sig = base64.b64encode(self.private.sign(raw))
        release = dict(tag_name=self.tag, assets=[{'name': self.name,
                        'browser_download_url':
                        f'https://github.com/{REPOSITORY}/releases/download/{self.tag}/{self.name}'}])
        return release, raw, sig

    def test_tag_size_hash_and_filename_validation(self):
        for change in ({'tag': TAG_PREFIX + '9.9.9'}, {'size': True},
                       {'size': 0}, {'sha256': 'x'*64}, {'name': '..\\bad.exe'},
                       {'name': 'folder/file.exe'}):
            with self.subTest(change=change), self.assertRaises(UpdateSecurityError):
                verify_manifest(*self.fixture(**change), self.public)

    def test_bad_release_flags_and_mismatching_download_url(self):
        for key in ('draft', 'prerelease'):
            release, raw, sig = self.fixture()
            release[key] = True
            with self.subTest(key=key), self.assertRaises(UpdateSecurityError):
                verify_manifest(release, raw, sig, self.public)
        release, raw, sig = self.fixture()
        release['assets'][0]['browser_download_url'] = 'https://example.com/setup.exe'
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release, raw, sig, self.public)

    def test_partial_and_oversized_download_leave_no_installer(self):
        release, raw, sig = self.fixture()
        details = verify_manifest(release, raw, sig, self.public)
        for payload in (self.payload[:-1], self.payload + b'extra'):
            with self.subTest(payload_size=len(payload)), tempfile.TemporaryDirectory() as td:
                with self.assertRaises(UpdateSecurityError):
                    download_verified_installer(details, td, lambda request, timeout: BytesIO(payload))
                self.assertEqual(list(Path(td).iterdir()), [])

    def test_signature_cannot_be_reused_for_modified_metadata(self):
        release, raw, sig = self.fixture()
        altered = json.loads(raw)
        altered['name'] = 'Another-Installer.exe'
        tampered_raw = json.dumps(altered).encode('utf-8')
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release, tampered_raw, sig, self.public)


if __name__ == '__main__':
    unittest.main()
