"""Intel/AMD support must be gated by a real runtime encoding test."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from video_rip_studio.core import command
from video_rip_studio.encoders import check_gpu_encoder, gpu_options, GPU_ENCODERS
from video_rip_studio.profiles import QSV_PROFILE, AMF_PROFILE
from video_rip_studio.settings import ProcessingOptions, save_preset, load_preset


class ExpandedGPUEncodingTests(unittest.TestCase):
    def test_commands_use_distinct_quality_controls_and_10bit(self):
        media = SimpleNamespace(path=Path('input.mkv'), hdr=False, raw={
            'streams': [{'codec_type': 'video', 'index': 0}]})
        for profile, quality_flag in ((QSV_PROFILE, '-global_quality:v'), (AMF_PROFILE, '-qp_i')):
            with self.subTest(profile=profile.encoder):
                args = command('ffmpeg', media, 'output.mkv', profile, 25)
                self.assertIn(profile.encoder, args)
                self.assertEqual(args[args.index(quality_flag) + 1], '25')
                self.assertEqual(args[args.index('-pix_fmt') + 1], 'p010le')
                self.assertEqual(args[args.index('-profile:v') + 1], 'main10')
                self.assertNotIn('-crf', args)

    def test_qsv_quality_is_video_scoped_when_audio_uses_opus(self):
        media = SimpleNamespace(path=Path('input.mkv'), hdr=False, raw={
            'streams': [
                {'codec_type': 'video', 'index': 0},
                {'codec_type': 'audio', 'index': 1},
            ]})
        options = ProcessingOptions(audio_codec='opus')
        args = command('ffmpeg', media, 'output.mkv', QSV_PROFILE, 25, options=options)
        self.assertEqual(args[args.index('-global_quality:v') + 1], '25')
        self.assertNotIn('-global_quality', args)
        self.assertEqual(args[args.index('-c:a') + 1], 'libopus')
        self.assertEqual(args[args.index('-b:a') + 1], '96k')
        self.assertIn('-map', args)
        self.assertIn('0:1', args)

    @patch('video_rip_studio.encoders.subprocess.run')
    def test_each_gpu_requires_successful_encode(self, run):
        for encoder in GPU_ENCODERS:
            with self.subTest(encoder=encoder):
                run.return_value = SimpleNamespace(returncode=0, stderr='')
                self.assertTrue(check_gpu_encoder('ffmpeg', encoder).available)
                self.assertIn(encoder, run.call_args.args[0])
                run.return_value = SimpleNamespace(returncode=1, stderr='Driver unavailable')
                result = check_gpu_encoder('ffmpeg', encoder)
                self.assertFalse(result.available)
                self.assertIn('Driver unavailable', result.reason)

    @patch('video_rip_studio.encoders.subprocess.run', side_effect=subprocess.TimeoutExpired('ffmpeg', 20))
    def test_timeout_disables_unsupported_gpu(self, _run):
        self.assertFalse(check_gpu_encoder('ffmpeg', 'hevc_qsv').available)
        self.assertFalse(check_gpu_encoder('ffmpeg', 'hevc_amf').available)

    def test_invalid_encoder_and_quality_rejected(self):
        with self.assertRaises(ValueError):
            check_gpu_encoder('ffmpeg', 'not_encoder')
        for value in (0, 36, '25', True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    gpu_options('hevc_amf', value)

    def test_new_profiles_round_trip_through_saved_preset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preset.json'
            for profile in (QSV_PROFILE, AMF_PROFILE):
                save_preset(path, profile, 25, ProcessingOptions())
                loaded, quality, options, auto = load_preset(path)
                self.assertEqual(loaded, profile)
                self.assertEqual(quality, 25)
                self.assertEqual(options, ProcessingOptions())
                self.assertFalse(auto)


if __name__ == '__main__':
    unittest.main()
