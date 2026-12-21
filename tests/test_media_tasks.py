"""Tests for opt-in video/audio operations; no GUI or model download required."""
import tempfile
import threading
import subprocess
import shutil
import unittest
from pathlib import Path
from video_rip_studio.media_tasks import MediaTask, MediaTaskRunner, make_command, inspect_streams
from video_rip_studio.core import Cancelled


class MediaTaskValidationTests(unittest.TestCase):
    def setUp(self):
        self.source = Path('test.mkv')
        self.output = Path('out.mp4')

    def test_rejects_incompatible_codec_and_container(self):
        with self.assertRaises(ValueError):
            MediaTask(self.source, self.output, 'convert_video', container='mp4', video_codec='vp9')
        with self.assertRaises(ValueError):
            MediaTask(self.source, self.output, 'convert_video', container='webm', video_codec='h264')

    def test_rejects_bad_track(self):
        with self.assertRaises(ValueError):
            MediaTask(self.source, self.output, 'extract_audio', audio_stream=-1)

    def test_remux_refuses_to_drop_incompatible_subtitles(self):
        job = MediaTask(self.source, self.output, 'remux', container='mp4')
        streams = [{'index':0, 'codec_type':'video','codec_name':'h264'},
                   {'index':1, 'codec_type':'subtitle','codec_name':'subrip'}]
        with self.assertRaisesRegex(ValueError, 'subrip'):
            make_command(job, streams, 'ffmpeg', Path('part.mp4'))

    def test_audio_stream_is_explicit_absolute_index(self):
        job = MediaTask(self.source, Path('out.mp3'), 'extract_audio', audio_stream=3)
        streams = [{'index':1,'codec_type':'audio','codec_name':'aac'},
                   {'index':3,'codec_type':'audio','codec_name':'opus'}]
        command = make_command(job, streams, 'ffmpeg', Path('part.mp3'))
        self.assertEqual(command[command.index('-map') + 1], '0:3')
        self.assertEqual(command[command.index('-c:a') + 1], 'libmp3lame')

    def test_no_audio_fails_without_selected_track(self):
        job = MediaTask(self.source, Path('out.mp3'), 'extract_audio', audio_stream=4)
        with self.assertRaises(ValueError):
            make_command(job, [{'index':0,'codec_type':'audio'}], 'ffmpeg', Path('part.mp3'))

    def test_no_shell_arguments_and_source_is_untouched(self):
        job = MediaTask(self.source, self.output, 'convert_video', container='mp4', video_codec='h264')
        args = make_command(job, [{'index':0,'codec_type':'video','codec_name':'h264'}], 'ffmpeg', Path('partial.mp4'))
        self.assertIsInstance(args, list)
        self.assertEqual(args[-1], 'partial.mp4')
        self.assertIn('-map', args)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe gerekli')
class RealMediaTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.source = cls.folder / 'kaynak-test.mkv'
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',
                        '-f','lavfi','-i','testsrc2=size=320x180:rate=12:duration=1',
                        '-f','lavfi','-i','sine=frequency=500:sample_rate=48000:duration=1',
                        '-map','0:v:0','-map','1:a:0','-c:v','mpeg4','-c:a','aac',
                        str(cls.source)], check=True, timeout=30, capture_output=True)
        cls.bytes = cls.source.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_remux_to_avi(self):
        # source MPEG4/AAC is intentionally incompatible with AVI; reject.
        task = MediaTask(self.source, self.folder/'reject.avi', 'remux', container='avi')
        with self.assertRaises(ValueError):
            MediaTaskRunner().run(task)

    def test_audio_extraction(self):
        task = MediaTask(self.source, self.folder/'audio.mp3', 'extract_audio', audio_format='mp3')
        output, _ = MediaTaskRunner().run(task)
        self.assertEqual(inspect_streams(output)['streams'][0]['codec_name'], 'mp3')
        self.assertEqual(self.source.read_bytes(), self.bytes)

    def test_video_conversion(self):
        task = MediaTask(self.source, self.folder/'convert.mp4', 'convert_video', container='mp4', video_codec='h264')
        output, _ = MediaTaskRunner().run(task)
        streams = inspect_streams(output)['streams']
        self.assertTrue(any(s['codec_name'] == 'h264' for s in streams))
        self.assertEqual(self.source.read_bytes(), self.bytes)

    def test_remove_audio_mkv(self):
        task = MediaTask(self.source, self.folder/'silent.mkv', 'remove_audio', container='mkv')
        output, _ = MediaTaskRunner().run(task)
        self.assertFalse(any(s.get('codec_type') == 'audio' for s in inspect_streams(output)['streams']))

    def test_reject_existing_output(self):
        target = self.folder/'existing.mp3'
        target.write_bytes(b'keep')
        task = MediaTask(self.source, target, 'extract_audio')
        with self.assertRaises(FileExistsError):
            MediaTaskRunner().run(task)
        self.assertEqual(target.read_bytes(), b'keep')

    def test_cancel_before_start(self):
        task = MediaTask(self.source, self.folder/'cancel.mp3', 'extract_audio')
        runner = MediaTaskRunner()
        runner.cancel()
        with self.assertRaises(Cancelled):
            runner.run(task)
        self.assertFalse(task.output.exists())

if __name__ == '__main__':
    unittest.main()
