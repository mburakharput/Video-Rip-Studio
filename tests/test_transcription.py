"""Offline Whisper contract tests; no network or model downloads."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from video_rip_studio.core import Cancelled
from video_rip_studio.media_tasks import MediaTask, MediaTaskRunner
from video_rip_studio.jobs import recover_queue_report
from video_rip_studio.transcription import (format_segments, timestamp,
    verify_local_model, TranscriptionRunner)


class FakeModel:
    def __init__(self, segments=None):
        self.segments = segments or [SimpleNamespace(start=0, end=1.25, text=' Merhaba dünya ')]

    def transcribe(self, source, **kwargs):
        return iter(self.segments), SimpleNamespace(duration=1.25)


class TranscriptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.model = self.root/'local-model'
        self.model.mkdir()
        (self.model/'model.bin').write_bytes(b'local sample only')
        (self.model/'config.json').write_text('{}', encoding='utf8')
        (self.model/'tokenizer.json').write_text('{}', encoding='utf8')
        self.source = self.root/'sample.wav'
        self.source.write_bytes(b'stub - backend mocked')

    def task(self, **kwargs):
        return MediaTask(self.source, self.root/'test.srt', 'transcribe',
                         model_dir=str(self.model), **kwargs)

    def test_model_digest_and_invalid_digest(self):
        expected = hashlib.sha256((self.model/'model.bin').read_bytes()).hexdigest()
        self.assertEqual(verify_local_model(self.model, expected), self.model)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            verify_local_model(self.model, '0' * 64)
        with self.assertRaises(ValueError):
            verify_local_model(self.root)

    def test_formats(self):
        one = FakeModel().segments
        self.assertIn('00:00:00,000 --> 00:00:01,250', format_segments(one, 'srt'))
        self.assertIn('WEBVTT\n\n00:00:00.000 --> 00:00:01.250', format_segments(one, 'vtt'))
        self.assertEqual(format_segments(one, 'txt'), 'Merhaba dünya\n')
        self.assertEqual(timestamp(3661.010), '01:01:01,010')

    def test_local_transcribe_no_download_and_output(self):
        loaded = []
        def loader(path):
            loaded.append(path)
            return FakeModel()
        task = self.task()
        events = []
        result, log = TranscriptionRunner(loader).run(task, lambda *x: events.append(x))
        self.assertEqual(result.read_text('utf-8'),
                         '1\n00:00:00,000 --> 00:00:01,250\nMerhaba dünya\n\n')
        self.assertEqual(loaded, [self.model])
        self.assertTrue(log.exists())
        self.assertEqual(events[-1][0], 100)

    def test_no_overwrite_and_cleanup_on_cancel(self):
        task = self.task()
        task.output.write_text('old')
        with self.assertRaises(FileExistsError):
            TranscriptionRunner(lambda path: FakeModel()).run(task)
        self.assertEqual(task.output.read_text(), 'old')
        task.output.unlink()
        engine = TranscriptionRunner(lambda path: FakeModel())
        engine.cancel()
        with self.assertRaises(Cancelled):
            engine.run(task)
        self.assertFalse(task.output.exists())

    def test_reject_missing_folder_and_invalid_format(self):
        with self.assertRaises(ValueError):
            MediaTask(self.source, self.root/'a.srt', 'transcribe', model_dir=None)
        with self.assertRaises(ValueError):
            self.task(subtitle_format='html')
        with self.assertRaises(ValueError):
            self.task(language='xx')

    def test_recovery_does_not_start_model(self):
        task = self.task()
        record = {'id':task.id,'kind':task.kind,'source':str(self.source),
                  'output':str(task.output),'model_dir':str(self.model),
                  'subtitle_format':'srt','language':'tr',
                  'status':'running','source_size':self.source.stat().st_size,
                  'source_mtime_ns':self.source.stat().st_mtime_ns}
        path = self.root/'queue.json'
        path.write_text(json.dumps({'schema_version':2, 'jobs':[record]}))
        restored = recover_queue_report(path, 'ffmpeg', 'ffprobe')
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0].kind, 'transcribe')
        self.assertFalse(task.output.exists())

    def test_atomic_queue_transcription_and_recovery(self):
        from unittest.mock import patch
        from video_rip_studio.jobs import QueueRunner
        task = self.task()
        runner_class = TranscriptionRunner
        with patch('video_rip_studio.transcription.TranscriptionRunner', side_effect=lambda: runner_class(lambda folder: FakeModel())):
            results = QueueRunner(None).run([task])
        self.assertEqual(results['records'][0]['status'], 'completed')
        self.assertTrue(task.output.exists())
        data = json.loads(Path(results['report']).read_text(encoding='utf8'))
        self.assertEqual(data['schema_version'], 2)
        self.assertEqual(data['jobs'][0]['kind'], 'transcribe')
        self.assertEqual(recover_queue_report(results['report'], 'ffmpeg', 'ffprobe'), [])

    def test_media_runner_dispatches_transcription(self):
        from unittest.mock import patch
        with patch('video_rip_studio.transcription.TranscriptionRunner') as cls:
            cls.return_value.run.return_value = self.root/'test.srt', self.root/'test.log'
            result = MediaTaskRunner().run(self.task())
            self.assertEqual(result[0].suffix, '.srt')
            cls.return_value.run.assert_called_once()


if __name__ == '__main__':
    unittest.main()
