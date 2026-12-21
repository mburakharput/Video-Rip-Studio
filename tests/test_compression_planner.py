"""Size estimates and simple compression presets must never be marketed as guarantees."""
import unittest
from pathlib import Path
from video_rip_studio.media_tasks import (
    MediaTask, COMPRESSION_PROFILES, estimate_target_bitrate, make_command
)

class CompressionPlannerTests(unittest.TestCase):
    def setUp(self):
        self.streams = [{'index':0,'codec_type':'video','codec_name':'h264'}]

    def test_profiles_monotonic(self):
        self.assertEqual(list(COMPRESSION_PROFILES), ['hafif','dengeli','guclu','maksimum'])
        self.assertEqual(sorted(COMPRESSION_PROFILES.values()), list(COMPRESSION_PROFILES.values()))

    def test_profile_replaces_crf(self):
        task = MediaTask(Path('s.mkv'),Path('o.mp4'),'convert_video',container='mp4',compression='maksimum')
        argv = make_command(task,self.streams,'ffmpeg',Path('temp.mp4'))
        self.assertEqual(argv[argv.index('-crf') + 1], '32')

    def test_target_mode_uses_bitrate_and_omits_crf(self):
        task = MediaTask(Path('s.mkv'),Path('o.mp4'),'convert_video',container='mp4',target_mib=150)
        bitrate = estimate_target_bitrate(120,150,128000)
        argv = make_command(task,self.streams,'ffmpeg',Path('temp.mp4'),bitrate)
        self.assertNotIn('-crf',argv)
        self.assertEqual(argv[argv.index('-b:v')+1],str(bitrate))

    def test_rejects_impossible_target(self):
        with self.assertRaises(ValueError):
            estimate_target_bitrate(3600,1,128000)
        with self.assertRaises(ValueError):
            MediaTask(Path('s.mkv'),Path('o.mp3'),'convert_audio',target_mib=50)

    def test_non_upscaling_resolution_filter(self):
        task = MediaTask(Path('s.mkv'),Path('o.mp4'),'convert_video',container='mp4',resolution='720p')
        argv = make_command(task,self.streams,'ffmpeg',Path('temp.mp4'))
        self.assertIn('min(1280,iw)',argv[argv.index('-vf')+1])
        self.assertIn('min(720,ih)',argv[argv.index('-vf')+1])

    def test_hdr_must_use_existing_hdr_pipeline(self):
        task = MediaTask(Path('s.mkv'),Path('o.mp4'),'convert_video',container='mp4')
        with self.assertRaisesRegex(ValueError, 'HDR'):
            make_command(task,[{'index':0,'codec_type':'video','codec_name':'hevc','color_transfer':'smpte2084'}],
                         'ffmpeg',Path('partial.mp4'))

if __name__=='__main__':
    unittest.main()
