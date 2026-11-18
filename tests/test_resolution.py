"""Resolution settings stay constrained, backward compatible and non-upscaling."""
import json
import tempfile
import unittest
from pathlib import Path
from video_rip_studio.core import Encoder, command, probe, find_tools, capture
from video_rip_studio.profiles import PROFILES
from video_rip_studio.settings import ProcessingOptions, save_preset, load_preset


class ResolutionTests(unittest.TestCase):
    def test_reject_unsafe_or_unknown_values(self):
        for value in ('custom=movie=evil', '8k', '', None, 720, '../etc', '3840x2160'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ProcessingOptions(resolution=value)

    def test_filter_limits_and_no_arbitrary_expression(self):
        self.assertIn('min(1280,iw)', ProcessingOptions().filters())
        self.assertIn('min(1920,iw)', ProcessingOptions(resolution='1080p').filters())
        self.assertIn('min(854,iw)', ProcessingOptions(resolution='480p').filters())
        self.assertNotIn('min(1280,iw)', ProcessingOptions(resolution='source').filters())
        self.assertNotIn('force_original_aspect_ratio', ProcessingOptions(resolution='source').filters())

    def test_presets_are_backwards_compatible(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'preset.json'
            save_preset(path, PROFILES[0], 25, ProcessingOptions(resolution='source'))
            self.assertEqual(load_preset(path)[2].resolution, 'source')
            data = json.loads(path.read_text())
            del data['processing']['resolution']
            path.write_text(json.dumps(data))
            self.assertEqual(load_preset(path)[2].resolution, '720p')
            data['processing']['resolution'] = 'movie=bad'
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_preset(path)

    def test_real_encoding_preserves_source_and_downscales(self):
        ffmpeg, ffprobe = find_tools()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / 'clip.mkv'
            capture([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i',
                     'testsrc2=size=640x360:rate=24:duration=0.5', '-c:v', 'libx264', str(source)])
            media = probe(source, ffprobe)
            for resolution in ('source', '1080p', '720p', '480p'):
                with self.subTest(resolution=resolution):
                    target, _ = Encoder(options=ProcessingOptions(resolution=resolution)).encode(
                        media, root, ffmpeg, ffprobe, PROFILES[3], 25)
                    result = probe(target, ffprobe)
                    self.assertEqual((result.width, result.height), (640, 360))
                    self.assertIn('.' + resolution + '.', target.name)

if __name__ == '__main__':
    unittest.main()
