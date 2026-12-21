"""Regressions for capability registry, preflight, unified plan and presets."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
import json
import unittest

from video_rip_studio.media_tasks import (
    MediaTask, MediaPlan, discover_engines, preflight_media, make_command,
    evaluate_media_plan, EngineCapability, reserve_output,
)
from video_rip_studio.settings import save_media_preset, load_media_preset


class V31Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'input.mkv'
        self.source.write_bytes(b'source stays unchanged')
        self.snapshot = self.source.read_bytes()
        self.out = self.root / 'new.mp4'

    def media(self, kind='remux', **kwargs):
        return MediaTask(self.source, self.out, kind, container='mp4', **kwargs)

    def info(self):
        return {'streams': [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'h264'},
            {'index': 1, 'codec_type': 'audio', 'codec_name': 'aac'},
        ]}

    def test_safe_preflight(self):
        task = self.media()
        result = preflight_media(task, self.info())
        self.assertEqual(result.status, 'ready')
        self.assertEqual(result.plan.operations, ('remux',))
        self.assertEqual(result.source_size, len(self.snapshot))
        self.assertEqual(self.source.read_bytes(), self.snapshot)
        self.assertFalse(self.out.exists())

    def test_existing_target_not_overwritten(self):
        self.out.write_bytes(b'valuable')
        result = preflight_media(self.media(), self.info())
        self.assertEqual(result.status, 'blocked')
        self.assertIn('zaten mevcut', ' '.join(result.reasons))
        self.assertEqual(self.out.read_bytes(), b'valuable')

    def test_invalid_target_extension(self):
        result = preflight_media(MediaTask(self.source, self.root / 'out.avi', 'remux', container='mp4'), self.info())
        self.assertEqual(result.status, 'blocked')
        self.assertIn('.mp4', ' '.join(result.reasons))

    def test_same_source_rejected(self):
        result = preflight_media(MediaTask(self.source, self.source, 'remux', container='mkv'), self.info())
        self.assertEqual(result.status, 'blocked')
        self.assertEqual(self.source.read_bytes(), self.snapshot)

    def test_approval_never_auto_drops_subtitle(self):
        streams = self.info()['streams'] + [{'index': 2, 'codec_type': 'subtitle', 'codec_name': 'hdmv_pgs_subtitle'}]
        result = preflight_media(self.media(), {'streams':streams})
        self.assertEqual(result.status, 'approval_required')
        with self.assertRaises(ValueError):
            make_command(self.media(), streams, 'ffmpeg', self.root / 'part.mp4', plan=result.plan)

    def test_engine_verified_only_from_real_probe_result(self):
        fake_version = SimpleNamespace(stdout='ffmpeg version 9.0\n', returncode=0)
        with patch('video_rip_studio.media_tasks.shutil.which', return_value='/fake/ffmpeg'), \
             patch('video_rip_studio.media_tasks.subprocess.run', return_value=fake_version):
            engines = discover_engines(gpu_results={'hevc_qsv':SimpleNamespace(available=True, reason='passed')})
        self.assertTrue(engines['hevc_qsv'].installed)
        self.assertIn('hevc_10bit', engines['hevc_qsv'].verified)
        self.assertFalse(engines['hevc_nvenc'].installed)
        self.assertFalse(engines['hevc_amf'].installed)
        self.assertFalse(engines['whisper'].installed)

    def test_video_encoder_checked_by_preflight(self):
        task = self.media('convert_video', video_codec='hevc')
        with patch('video_rip_studio.media_tasks.subprocess.run', return_value=SimpleNamespace(stdout=' V..... libx264 Encoder', returncode=0)):
            result = preflight_media(task, self.info())
        self.assertEqual(result.status, 'blocked')
        self.assertIn('libx265', ' '.join(result.reasons))

    def test_video_encoder_present(self):
        task = self.media('convert_video', video_codec='hevc')
        with patch('video_rip_studio.media_tasks.subprocess.run', return_value=SimpleNamespace(stdout=' V..... libx265 HEVC encoder', returncode=0)):
            result = preflight_media(task, self.info())
        self.assertEqual(result.status, 'ready')

    def test_cover_image_cannot_be_lost_silently(self):
        streams = self.info()['streams'] + [{'index':2,'codec_type':'video','codec_name':'mjpeg','disposition':{'attached_pic':1}}]
        result = evaluate_media_plan(self.media('convert_video'), streams)
        self.assertEqual(result.status, 'approval_required')

    def test_media_profile_roundtrip_no_private_paths(self):
        task = self.media('convert_video', video_codec='hevc', compression='dengeli')
        path = self.root / 'profile.json'
        save_media_preset(path, 'Dengeli HEVC', task)
        contents = path.read_text(encoding='utf-8')
        self.assertNotIn(str(self.source), contents)
        self.assertNotIn(str(self.out), contents)
        name, values = load_media_preset(path)
        self.assertEqual(name, 'Dengeli HEVC')
        self.assertEqual(values['video_codec'], 'hevc')
        self.assertEqual(values['compression'], 'dengeli')
        with self.assertRaises(FileExistsError):
            save_media_preset(path, 'again', task)

    def test_invalid_media_profile_rejected(self):
        p = self.root / 'invalid.json'
        p.write_text(json.dumps({'schema_version':1,'type':'media_profile','name':'Bad', 'options': {'kind':'unknown'}}))
        with self.assertRaises(ValueError):
            load_media_preset(p)

    def test_legacy_preset_not_accepted_as_media(self):
        p = self.root / 'legacy.json'
        p.write_text(json.dumps({'schema_version':1,'quality':24,'encoder':'libx265'}))
        with self.assertRaises(ValueError):
            load_media_preset(p)


if __name__ == '__main__':
    unittest.main()

class AdditionalV31Tests(unittest.TestCase):
    def test_suggest_alternative_does_not_touch_files(self):
        from video_rip_studio.media_tasks import suggest_available_output
        with TemporaryDirectory() as tmp:
            existing = Path(tmp) / 'clip.mp4'
            existing.write_bytes(b'keep')
            proposed = suggest_available_output(existing)
            self.assertEqual(proposed.name, 'clip (2).mp4')
            self.assertFalse(proposed.exists())
            self.assertEqual(existing.read_bytes(), b'keep')

    def test_suggest_respects_queued_names_case_insensitive(self):
        from video_rip_studio.media_tasks import suggest_available_output
        with TemporaryDirectory() as tmp:
            a = Path(tmp) / 'Movie.MP4'
            other = Path(tmp) / 'movie.mp4'
            suggested = suggest_available_output(other, reserved=[a])
            self.assertEqual(suggested.name, 'movie (2).mp4')

    def test_classified_error_is_user_readable(self):
        from video_rip_studio.media_tasks import classify_media_error
        info = classify_media_error(FileExistsError('lock'), 'preflight')
        self.assertEqual(info['category'], 'output_conflict')
        self.assertFalse(info['retry_allowed'])
        self.assertEqual(info['stage'], 'preflight')
