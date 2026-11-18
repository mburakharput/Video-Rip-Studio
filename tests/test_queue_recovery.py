"""Queue recovery must never auto-run, trust arbitrary parameters or repeat completed work."""
import json
import tempfile
import unittest
from pathlib import Path
from video_rip_studio.jobs import recover_queue_report


class QueueRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.video = self.root / 'source.mkv'
        self.video.write_bytes(b'fixture')
        self.report = self.root / 'kuyruk-test.json'

    def record(self, status='running', **overrides):
        data = {'id': 'abc123', 'source': str(self.video), 'status': status,
                'encoder': 'libx265', 'preset': 'medium', 'quality': 25,
                'processing': {'audio_tracks':'all','audio_codec':'copy',
                               'subtitles':True,'denoise':'none',
                               'sharpen':False,'deinterlace':False},
                'start': None, 'length': None}
        data.update(overrides)
        return data

    def write(self, rows):
        self.report.write_text(json.dumps({'schema_version': 1, 'jobs': rows}),encoding='utf-8')

    def test_restores_only_unfinished_and_requires_explicit_run(self):
        self.write([self.record('completed', id='done'), self.record('running')])
        jobs = recover_queue_report(self.report, 'ffmpeg', 'ffprobe')
        self.assertEqual([job.id for job in jobs], ['abc123'])
        self.assertEqual(jobs[0].source, self.video)
        self.assertEqual(jobs[0].output, self.root)

    def test_rejects_missing_source_and_unknown_profile(self):
        for row in (self.record(source=str(self.root/'missing.mkv')),
                    self.record(encoder='arbitrary'), self.record(quality=True)):
            self.write([row])
            with self.assertRaises(ValueError):
                recover_queue_report(self.report, 'ffmpeg','ffprobe')

    def test_rejects_invalid_filters_duplicate_ids_and_unknown_status(self):
        invalid_options = self.record()
        invalid_options['processing']['denoise'] = 'movie=bad'
        for rows in ([invalid_options], [self.record(), self.record()],
                     [self.record(status='executing')],
                     [self.record(start=0,length=None)]):
            self.write(rows)
            with self.assertRaises((ValueError, TypeError)):
                recover_queue_report(self.report,'ffmpeg','ffprobe')

    def test_rejects_oversized_report(self):
        self.report.write_bytes(b'x'*(2*1024*1024+1))
        with self.assertRaises(ValueError):
            recover_queue_report(self.report,'ffmpeg','ffprobe')


if __name__ == '__main__':
    unittest.main()
