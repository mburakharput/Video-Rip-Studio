"""HDR->SDR is strictly opt-in, with checked metadata and real FFmpeg coverage."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from video_rip_studio.core import Encoder, command, probe, capture, find_tools
from video_rip_studio.profiles import PROFILES
from video_rip_studio.settings import ProcessingOptions, save_preset, load_preset


class HDRToneMapTests(unittest.TestCase):
    def test_reject_unknown_modes(self):
        for value in ('preserve', 'hdr', 'false', '', None, '../sdr'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ProcessingOptions(hdr_mode=value)

    def test_sdr_default_is_unchanged(self):
        normal = ProcessingOptions()
        self.assertEqual(normal.hdr_mode, 'reject')
        self.assertNotIn('tonemap', normal.filters())
        with self.assertRaises(ValueError):
            normal.filters(hdr=True)
        self.assertIn('tonemap=mobius', ProcessingOptions(hdr_mode='sdr').filters(hdr=True))

    def test_preset_roundtrip_and_legacy_default(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'settings.json'
            save_preset(path, PROFILES[0], 25, ProcessingOptions(hdr_mode='sdr'))
            self.assertEqual(load_preset(path)[2].hdr_mode, 'sdr')
            data = json.loads(path.read_text())
            del data['processing']['hdr_mode']
            path.write_text(json.dumps(data))
            self.assertEqual(load_preset(path)[2].hdr_mode, 'reject')

    def test_hdr_requires_explicit_option_and_valid_color_metadata(self):
        ffmpeg, ffprobe = find_tools()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'hdr.mp4'
            capture([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i',
                     'testsrc2=size=320x180:rate=24:duration=0.25',
                     '-c:v', 'libx265', '-preset', 'ultrafast',
                     '-pix_fmt', 'yuv420p10le', '-x265-params',
                     'log-level=error:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc',
                     str(source)], timeout=90)
            media = probe(source, ffprobe)
            self.assertTrue(media.hdr)
            with self.assertRaises(ValueError):
                command(ffmpeg, media, root/'blocked.mkv', PROFILES[0], 28)
            with self.assertRaises(ValueError):
                Encoder().encode(media, root, ffmpeg, ffprobe, PROFILES[0], 28)
            bad_raw = dict(media.raw)
            bad_raw['streams'] = [dict(s) for s in media.raw['streams']]
            bad_raw['streams'][0]['color_primaries'] = 'unknown'
            with self.assertRaises(ValueError):
                command(ffmpeg, replace(media, raw=bad_raw), root/'blocked.mkv',
                        PROFILES[0], 28, options=ProcessingOptions(hdr_mode='sdr'))
            target, _ = Encoder(options=ProcessingOptions(hdr_mode='sdr')).encode(
                media, root, ffmpeg, ffprobe, PROFILES[0], 28)
            actual = probe(target, ffprobe)
            stream = next(s for s in actual.raw['streams'] if s.get('codec_type') == 'video')
            self.assertFalse(actual.hdr)
            self.assertEqual(stream.get('color_transfer'), 'bt709')
            self.assertEqual(stream.get('color_primaries'), 'bt709')
            self.assertEqual((actual.width, actual.height), (320, 180))

if __name__ == '__main__':
    unittest.main()
