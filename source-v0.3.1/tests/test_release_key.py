import tempfile
from pathlib import Path
import unittest
from nacl.signing import SigningKey
from tools.create_release_key import create_key

class ReleaseKeyTests(unittest.TestCase):
    def test_local_key_matches_reported_public_key(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "release.key"
            public = create_key(private)
            self.assertEqual(len(public), 64)
            self.assertEqual(SigningKey(bytes.fromhex(private.read_text().strip())).verify_key.encode().hex(), public)

    def test_existing_key_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            private = Path(folder) / "release.key"
            private.write_text("existing private material", encoding="ascii")
            with self.assertRaises(FileExistsError):
                create_key(private)
            self.assertEqual(private.read_text(encoding="ascii"), "existing private material")

if __name__ == "__main__":
    unittest.main()
