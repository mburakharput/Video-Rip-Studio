"""Safety regressions for one decision model and cross-process output reservation."""
from dataclasses import asdict
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

from video_rip_studio.media_tasks import MediaTask, MediaTaskRunner, evaluate_media_plan, make_command, reserve_output
from video_rip_studio.jobs import QueueRunner


class PlanTests(unittest.TestCase):
    def test_safe_remux_stays_copy(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'remux', container='mp4')
        streams = [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'h264'},
            {'index': 1, 'codec_type': 'audio', 'codec_name': 'aac'},
        ]
        plan = evaluate_media_plan(task, streams)
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.operations, ('remux',))
        self.assertEqual(plan.copy_streams, (0, 1))
        args = make_command(task, streams, 'ffmpeg', Path('temp.mp4'))
        self.assertEqual(args[args.index('-c') + 1], 'copy')

    def test_incompatible_subtitles_require_decision_and_prevent_command(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'remux', container='mp4')
        streams = [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'hevc'},
            {'index': 1, 'codec_type': 'subtitle', 'codec_name': 'hdmv_pgs_subtitle'},
        ]
        plan = evaluate_media_plan(task, streams)
        self.assertEqual(plan.status, 'approval_required')
        self.assertIn('hdmv_pgs_subtitle', plan.reasons[0])
        with self.assertRaisesRegex(ValueError, 'hdmv_pgs_subtitle'):
            make_command(task, streams, 'ffmpeg', Path('temp.mp4'))

    def test_video_conversion_does_not_drop_incompatible_audio(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'convert_video', container='mp4')
        plan = evaluate_media_plan(task, [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'h264'},
            {'index': 1, 'codec_type': 'audio', 'codec_name': 'dts'},
        ])
        self.assertEqual(plan.status, 'approval_required')
        self.assertIn('dts', plan.reasons[0])

    def test_video_only_requires_video_encoding(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'convert_video', container='mp4')
        plan = evaluate_media_plan(task, [{'index': 0, 'codec_type': 'video', 'codec_name': 'mpeg4'}])
        self.assertEqual(plan.status, 'ready')
        self.assertEqual(plan.encode_streams, (0,))

    def test_hdr_is_blocked_not_implicitly_tonemapped(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'convert_video', container='mp4')
        plan = evaluate_media_plan(task, [{'index': 0, 'codec_type': 'video', 'codec_name': 'hevc', 'color_transfer': 'smpte2084'}])
        self.assertEqual(plan.status, 'blocked')

    def test_audio_stream_choice_is_not_silent(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp3'), 'extract_audio', audio_stream=4)
        plan = evaluate_media_plan(task, [{'index': 3, 'codec_type': 'audio', 'codec_name': 'aac'}])
        self.assertEqual(plan.status, 'blocked')

    def test_unclassified_data_stream_requires_decision(self):
        task = MediaTask(Path('source.mkv'), Path('dest.mp4'), 'remux', container='mp4')
        plan = evaluate_media_plan(task, [
            {'index': 0, 'codec_type': 'video', 'codec_name': 'h264'},
            {'index': 1, 'codec_type': 'data', 'codec_name': 'bin_data'},
        ])
        self.assertEqual(plan.status, 'approval_required')


class ReservationTests(unittest.TestCase):
    def test_second_reservation_refused_and_first_released(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'movie.mp4'
            with reserve_output(output, 'job1'):
                with self.assertRaises(FileExistsError):
                    with reserve_output(output, 'job2'):
                        pass
            with reserve_output(output, 'job2'):
                self.assertFalse(output.exists())

    def test_existing_output_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'movie.mp4'
            output.write_bytes(b'original')
            with self.assertRaises(FileExistsError):
                with reserve_output(output, 'job3'):
                    pass
            self.assertEqual(output.read_bytes(), b'original')
            self.assertEqual(list(Path(tmp).glob('*.lock')), [])

    def test_case_variant_names_conflict_even_on_case_sensitive_fs(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / 'Movie.MP4'
            b = Path(tmp) / 'movie.mp4'
            with reserve_output(a, 'job1'):
                with self.assertRaises(FileExistsError):
                    with reserve_output(b, 'job2'):
                        pass

    def test_cross_process_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'movie.mkv'
            with reserve_output(target, 'parent'):
                code = '''import sys
from pathlib import Path
from video_rip_studio.media_tasks import reserve_output
with reserve_output(Path(sys.argv[1]), 'child'):
    pass
'''
                completed = subprocess.run([sys.executable, '-c', code, str(target)],
                                           capture_output=True, text=True, timeout=15)
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn('FileExistsError', completed.stderr)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe gerekli')
class IntegratedPlanTests(unittest.TestCase):
    def test_real_audio_conversion_persists_plan_in_existing_v2_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'sample.wav'
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
                            '-f', 'lavfi', '-i', 'sine=frequency=480:duration=1',
                            str(source)], capture_output=True, check=True, timeout=30)
            job = MediaTask(source, root / 'audio.mp3', 'convert_audio', audio_format='mp3')
            data = QueueRunner(None).run([job])
            self.assertEqual(data['records'][0]['status'], 'completed')
            report = json.loads(Path(data['report']).read_text(encoding='utf8'))
            self.assertEqual(report['schema_version'], 2)
            self.assertEqual(report['jobs'][0]['plan']['operations'], ['encode_audio'])
            self.assertEqual(report['jobs'][0]['plan']['status'], 'ready')
            self.assertTrue(job.output.is_file())


if __name__ == '__main__':
    unittest.main()
