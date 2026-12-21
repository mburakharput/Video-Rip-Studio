"""New media tasks share the existing atomic queue, preserving legacy v1 reports."""
import json
import tempfile
import unittest
import shutil
import subprocess
from pathlib import Path
from video_rip_studio.jobs import QueueRunner, recover_queue_report
from video_rip_studio.media_tasks import MediaTask
from video_rip_studio.history import list_history


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe gerekli')
class MediaQueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.source = cls.root/'origin.mkv'
        subprocess.run(['ffmpeg','-loglevel','error','-y', '-f','lavfi','-i',
                        'testsrc2=size=176x144:rate=8:duration=1', '-f','lavfi','-i',
                        'sine=frequency=600:duration=1', '-map','0:v:0','-map','1:a:0',
                        '-c:v','mpeg4','-c:a','aac',str(cls.source)], check=True,
                        capture_output=True, timeout=30)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_tasks_share_atomic_queue_and_history(self):
        job = MediaTask(self.source, self.root/'sound.mp3', 'extract_audio', audio_format='mp3')
        result = QueueRunner(None).run([job])
        self.assertEqual(result['records'][0]['status'], 'completed')
        saved = json.loads(Path(result['report']).read_text(encoding='utf8'))
        self.assertEqual(saved['schema_version'], 2)
        self.assertTrue(any(e.path == Path(result['report']) for e in list_history(self.root)))
        self.assertEqual(recover_queue_report(result['report'], 'ffmpeg', 'ffprobe'), [])

    def test_recovery_checks_identity_never_executes(self):
        source = self.source
        task = MediaTask(source, self.root/'not-created.mkv', 'remove_audio')
        record = {'id':task.id, 'source':str(source),'output':str(task.output),
                  'kind':task.kind,'container':task.container,'video_codec':task.video_codec,
                  'audio_format':task.audio_format,'audio_stream':None,'crf':task.crf,
                  'status':'running', 'source_size':source.stat().st_size,
                  'source_mtime_ns':source.stat().st_mtime_ns}
        report = self.root/'kuyruk-recover-media.json'
        report.write_text(json.dumps({'schema_version':2,'jobs':[record]}),encoding='utf8')
        tasks = recover_queue_report(report, 'ffmpeg', 'ffprobe')
        self.assertEqual(len(tasks), 1)
        self.assertFalse(task.output.exists())
        record['source_size'] += 1
        report.write_text(json.dumps({'schema_version':2,'jobs':[record]}),encoding='utf8')
        with self.assertRaises(ValueError):
            recover_queue_report(report, 'ffmpeg','ffprobe')

if __name__ == '__main__':
    unittest.main()
