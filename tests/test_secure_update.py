import base64
import hashlib
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from video_rip_studio.secure_update import (
    UpdateSecurityError, verify_manifest, download_verified_installer,
    REPOSITORY, TAG_PREFIX, MANIFEST_NAME, SIGNATURE_NAME,
)

class SignedUpdateTests(unittest.TestCase):
    def setUp(self):
        self.secret = Ed25519PrivateKey.generate()
        self.public = self.secret.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw)
        self.tag = TAG_PREFIX+'0.3.2'
        self.payload = b'MZ'+b'synthetic-installer-data'

    def fixture(self, name='VideoRipStudio.Setup-0.3.2.exe'):
        data = {'app_id':'VideoRipStudio','version':'0.3.2','tag':self.tag,
                'name':name,'size':len(self.payload),'sha256':hashlib.sha256(self.payload).hexdigest()}
        raw = json.dumps(data,separators=(',',':'),sort_keys=True).encode()
        sig = base64.b64encode(self.secret.sign(raw))
        assets = [{'name':n,'browser_download_url':f'https://github.com/{REPOSITORY}/releases/download/{self.tag}/{n}'}
                  for n in [name,MANIFEST_NAME,SIGNATURE_NAME]]
        return {'tag_name':self.tag,'assets':assets},raw,sig

    def test_two_valid_installer_names_for_same_version(self):
        for name in ('VideoRipStudio.Setup-0.3.2.exe','Tamamen-Farkli-Kurulum.exe'):
            release, raw, sig = self.fixture(name)
            details = verify_manifest(release,raw,sig,self.public)
            self.assertEqual(details['name'],name)
            with tempfile.TemporaryDirectory() as temp:
                saved = download_verified_installer(details,temp,lambda request,timeout:BytesIO(self.payload))
                self.assertEqual(saved.name,name)
                self.assertEqual(saved.read_bytes(),self.payload)

    def test_bad_signature(self):
        release,raw,sig=self.fixture()
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release,raw,base64.b64encode(b'0'*64),self.public)

    def test_wrong_sha256_rejected_after_download(self):
        release,raw,sig=self.fixture()
        details=verify_manifest(release,raw,sig,self.public)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(UpdateSecurityError):
                download_verified_installer(details,temp,lambda request,timeout:BytesIO(b'MZ'+b'x'*(len(self.payload)-2)))
            self.assertFalse(list(Path(temp).iterdir()))

    def test_folder_path_and_double_match_rejected(self):
        for name in ('../Setup.exe','folder/Setup.exe','C:\\Setup.exe','https://site/Setup.exe'):
            release,raw,sig=self.fixture(name)
            with self.assertRaises(UpdateSecurityError):
                verify_manifest(release,raw,sig,self.public)
        release,raw,sig=self.fixture()
        release['assets'].append(release['assets'][0].copy())
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release,raw,sig,self.public)

    def test_mismatch_app_id(self):
        release,raw,sig=self.fixture()
        data=json.loads(raw)
        data['app_id']='OtherApp'
        raw=json.dumps(data).encode()
        sig=base64.b64encode(self.secret.sign(raw))
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release,raw,sig,self.public)

    def test_missing_trusted_key_rejected(self):
        release,raw,sig=self.fixture()
        with self.assertRaises(UpdateSecurityError):
            verify_manifest(release,raw,sig,b'')
