import json
import unittest
from nacl.signing import SigningKey
from video_rip_studio.signed_release import verify_release, ReleaseSignatureError

class SignedUpdateTests(unittest.TestCase):
    def setUp(self):
        self.key = SigningKey.generate()
        self.pub = self.key.verify_key.encode().hex()
        self.record = dict(schema=1,app="VideoRipStudio",version="0.3.2",
            tag="v0.3.2",name="VideoRipStudio-Setup-0.3.2.exe",
            size=1234,sha256="a"*64)

    def verify(self, raw=None, sig=None, **overrides):
        raw = raw if raw is not None else json.dumps(self.record,sort_keys=True).encode("ascii")
        sig = sig if sig is not None else self.key.sign(raw).signature.hex()
        fields = dict(version="0.3.2",name=self.record["name"],size=1234,sha256="a"*64)
        fields.update(overrides)
        return verify_release(self.pub,raw,sig,**fields)

    def test_valid_signature(self):
        self.assertTrue(self.verify())

    def test_reject_corrupted_signature(self):
        with self.assertRaises(ReleaseSignatureError):
            self.verify(sig="0"*128)

    def test_reject_wrong_installer_hash(self):
        with self.assertRaises(ReleaseSignatureError):
            self.verify(sha256="b"*64)

    def test_reject_duplicate_json_fields(self):
        raw=b'{"schema":1,"schema":1}'
        with self.assertRaises(ReleaseSignatureError):
            self.verify(raw=raw)

    def test_reject_extra_signed_fields(self):
        self.record["extra"]="unexpected"
        with self.assertRaises(ReleaseSignatureError):
            self.verify()

    def test_reject_signed_installer_name_from_other_application(self):
        self.record["name"] = "OtherApp-Setup-0.3.2.exe"
        with self.assertRaises(ReleaseSignatureError):
            self.verify(name="OtherApp-Setup-0.3.2.exe")

    def test_reject_signed_oversized_installer(self):
        self.record["size"] = 2 * 1024**3 + 1
        with self.assertRaises(ReleaseSignatureError):
            self.verify(size=self.record["size"])

    def test_reject_signed_schema_as_boolean(self):
        self.record["schema"] = True
        with self.assertRaises(ReleaseSignatureError):
            self.verify()

    def test_reject_mismatched_version(self):
        with self.assertRaises(ReleaseSignatureError):
            self.verify(version="0.3.3")

if __name__ == "__main__":
    unittest.main()
