import json
from pathlib import Path
import tempfile
import unittest

from nacl.signing import SigningKey
from tools.sign_release import sign
from video_rip_studio.signed_release import verify_release

class ReleaseSigningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.key = SigningKey.generate()
        self.public = self.key.verify_key.encode().hex()
        self.keyfile = root / "release.key"
        self.keyfile.write_text(self.key.encode().hex() + "\n", encoding="ascii")
        self.setup = root / "VideoRipStudio-Setup-0.3.1.exe"
        self.setup.write_bytes(b"local test payload")

    def test_sign_and_verify(self):
        manifest, signature = sign(self.setup, self.keyfile, self.public)
        data = manifest.read_bytes()
        record = json.loads(data)
        self.assertTrue(verify_release(
            self.public, data, signature.read_text(encoding="ascii"),
            version="0.3.1", name=self.setup.name,
            sha256=record["sha256"], size=record["size"]))

    def test_wrong_private_key_rejected(self):
        other = SigningKey.generate()
        self.keyfile.write_text(other.encode().hex(), encoding="ascii")
        with self.assertRaises(ValueError):
            sign(self.setup, self.keyfile, self.public)
        self.assertFalse(self.setup.with_name("VideoRipStudio-0.3.1-manifest.json").exists())

    def test_no_silent_overwrite(self):
        sign(self.setup, self.keyfile, self.public)
        with self.assertRaises(FileExistsError):
            sign(self.setup, self.keyfile, self.public)

    def test_wrong_installer_name_rejected(self):
        bad = self.setup.with_name("not-a-release.exe")
        bad.write_bytes(b"test")
        with self.assertRaises(ValueError):
            sign(bad, self.keyfile, self.public)

if __name__ == "__main__":
    unittest.main()
