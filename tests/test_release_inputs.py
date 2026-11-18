import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from tools.verify_release_inputs import validate_local_release
from video_rip_studio.secure_update import UpdateSecurityError

class PublisherPreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.key = Ed25519PrivateKey.generate()
        self.pub = self.key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        self.exe = self.root/'Any-Safe-Installer.exe'
        self.exe.write_bytes(b'MZtest-installer')
        self.manifest = self.root/'release-manifest.json'
        self.sig = self.root/'release-manifest.json.sig'
        self.write_manifest()

    def write_manifest(self, **overrides):
        content = {'app_id':'VideoRipStudio','version':'0.4.0','tag':'VideoRipStudio-v0.4.0',
                   'name':self.exe.name,'size':self.exe.stat().st_size,
                   'sha256':hashlib.sha256(self.exe.read_bytes()).hexdigest()}
        content.update(overrides)
        raw = json.dumps(content,sort_keys=True).encode()
        self.manifest.write_bytes(raw)
        self.sig.write_bytes(base64.b64encode(self.key.sign(raw)))

    def verify(self):
        return validate_local_release(self.exe,self.manifest,self.sig,'0.4.0',self.pub)

    def test_signed_input_accepts_arbitrary_safe_exe_name(self):
        self.assertEqual(self.verify()['name'],self.exe.name)

    def test_wrong_size_and_hash_rejected(self):
        for change in ({'size':100000},{'sha256':'0'*64}):
            self.write_manifest(**change)
            with self.assertRaises(ValueError):
                self.verify()

    def test_invalid_signature_and_wrong_tag_rejected(self):
        self.sig.write_bytes(base64.b64encode(b'0'*64))
        with self.assertRaises(UpdateSecurityError):
            self.verify()
        self.write_manifest(tag='VideoRipStudio-v0.5.0')
        with self.assertRaises(UpdateSecurityError):
            self.verify()

    def test_wrong_executable_name_rejected(self):
        self.write_manifest(name='Other.exe')
        with self.assertRaises(UpdateSecurityError):
            self.verify()

if __name__=='__main__':
    unittest.main()
