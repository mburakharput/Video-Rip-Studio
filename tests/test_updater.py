import unittest
from unittest.mock import patch
from io import BytesIO
import json
from video_rip_studio.updater import (
    parse_release,version_tuple,RELEASES_URL,latest_from_releases,check_latest,API_URL,
    MANIFEST_NAME,SIGNATURE_NAME,UpdateSecurityError)

class UpdateTests(unittest.TestCase):
    def data(self,version='0.3.2'):
        tag='VideoRipStudio-v'+version
        return {'tag_name':tag,'html_url':RELEASES_URL+'/tag/'+tag,
                'assets':[{'name':MANIFEST_NAME},{'name':SIGNATURE_NAME}]}

    def test_new_release(self):
        self.assertTrue(parse_release(self.data(),'0.3.1')['newer'])

    def test_current_release(self):
        self.assertFalse(parse_release(self.data(),'0.3.2')['newer'])

    def test_reject_foreign_url(self):
        data=self.data();data['html_url']='https://evil.example/file.exe'
        with self.assertRaises(ValueError):parse_release(data)

    def test_require_signed_manifest_not_guessed_installer(self):
        data=self.data();data['assets']=[]
        with self.assertRaises(ValueError):parse_release(data)

    def test_reject_prerelease(self):
        data=self.data();data['prerelease']=True
        with self.assertRaises(ValueError):parse_release(data)
        with self.assertRaises(ValueError):version_tuple('0.3.3-rc1')

    def test_filter_other_app_and_pick_highest_version(self):
        other={'tag_name':'MediAsist-v2026.10.25.2','html_url':RELEASES_URL+'/tag/MediAsist-v2026.10.25.2'}
        result=latest_from_releases([other,self.data('0.3.3'),self.data('0.3.2')],'0.3.1')
        self.assertEqual(result['version'],'0.3.3')

    def test_reject_other_product(self):
        data=self.data();data['tag_name']='OtherProduct-v0.3.2'
        with self.assertRaises(ValueError):parse_release(data)

    def test_no_matching_release(self):
        with self.assertRaises(ValueError):latest_from_releases([{'tag_name':'Other-v1.0.0'}])

    def test_network_checks_shared_repo_list_not_latest(self):
        payload=json.dumps([self.data('0.3.4')]).encode()
        seen=[]
        def fake_open(request,timeout=10):
            seen.append(request.full_url)
            return BytesIO(payload)
        with patch('video_rip_studio.updater.urlopen',fake_open), \
             patch('video_rip_studio.updater.trusted_public_key',return_value=b'1'*32), \
             patch('video_rip_studio.updater.verify_release_assets',return_value={'version':'0.3.4','name':'DifferentSetup.exe'}):
            result=check_latest()
        self.assertEqual(result['version'],'0.3.4')
        self.assertEqual(result['installer']['name'],'DifferentSetup.exe')
        self.assertTrue(seen[0].startswith(API_URL))
        self.assertNotIn('/latest',seen[0])

    def test_missing_key_fails_closed(self):
        with self.assertRaises(UpdateSecurityError):check_latest()
