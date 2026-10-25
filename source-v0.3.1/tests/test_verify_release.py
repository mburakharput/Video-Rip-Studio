import tempfile
from pathlib import Path
import unittest
from nacl.signing import SigningKey
from tools.sign_release import sign
from tools.verify_release import verify_package
from video_rip_studio.signed_release import ReleaseSignatureError

class PublishedPackageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        key=SigningKey.generate()
        self.public=key.verify_key.encode().hex()
        self.private=root/"release.key"
        self.private.write_text(key.encode().hex(),encoding="ascii")
        self.installer=root/"VideoRipStudio-Setup-0.3.1.exe"
        self.installer.write_bytes(b"test installer fixture")
        self.manifest,self.signature=sign(self.installer,self.private,self.public)

    def test_valid_signed_installer(self):
        self.assertTrue(verify_package(self.installer,self.manifest,self.signature,self.public))

    def test_modified_installer_rejected(self):
        self.installer.write_bytes(b"modified installer fixture")
        with self.assertRaises(ReleaseSignatureError):
            verify_package(self.installer,self.manifest,self.signature,self.public)

    def test_wrong_publisher_key_rejected(self):
        other=SigningKey.generate().verify_key.encode().hex()
        with self.assertRaises(ReleaseSignatureError):
            verify_package(self.installer,self.manifest,self.signature,other)

if __name__=="__main__":
    unittest.main()
