import unittest
from video_rip_studio.updater import parse_release,version_tuple,RELEASES_URL

class UpdateTests(unittest.TestCase):
    def data(self):
        return {'tag_name':'v0.3.2','html_url':RELEASES_URL+'/tag/v0.3.2',
                'assets':[{'name':'VideoRipStudio-Setup-0.3.2.exe'}]}

    def test_new_release(self):
        self.assertTrue(parse_release(self.data(),'0.3.1')['newer'])

    def test_current_release(self):
        self.assertFalse(parse_release(self.data(),'0.3.2')['newer'])

    def test_reject_foreign_url(self):
        data=self.data()
        data['html_url']='https://evil.example/file.exe'
        with self.assertRaises(ValueError):
            parse_release(data)

    def test_require_installer(self):
        data=self.data()
        data['assets']=[]
        with self.assertRaises(ValueError):
            parse_release(data)

    def test_reject_prerelease(self):
        data=self.data()
        data['prerelease']=True
        with self.assertRaises(ValueError):
            parse_release(data)
        with self.assertRaises(ValueError):
            version_tuple('0.3.3-rc1')
