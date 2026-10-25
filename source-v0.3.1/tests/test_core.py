import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from dataclasses import replace
from video_rip_studio.core import find_tools, capture, probe, command, Encoder, Cancelled
from video_rip_studio.profiles import PROFILES

class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg, cls.ffprobe = find_tools()
        cls.temp = tempfile.TemporaryDirectory(prefix='vrs-', dir=Path(__file__).resolve().parent)
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / 'Türkçe örnek & test.mkv'
        capture([cls.ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24:duration=4',
                 '-f', 'lavfi', '-i', 'sine=frequency=440:duration=4',
                 '-c:v', 'libx264', '-c:a', 'aac', '-shortest', str(cls.source)])
        cls.media = probe(cls.source, cls.ffprobe)
        cls.digest = hashlib.sha256(cls.source.read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_analysis(self):
        self.assertEqual(self.media.width, 320)
        self.assertEqual(self.media.audio_count, 1)
        self.assertGreater(self.media.duration, 3.9)

    def test_real_medium_and_slow(self):
        for profile in PROFILES[:2]:
            events = []
            target, log = Encoder().encode(self.media, self.root, self.ffmpeg, self.ffprobe,
                profile, 25, start=.5, length=1, progress=lambda *a: events.append(a))
            output = probe(target, self.ffprobe)
            self.assertEqual(output.codec, 'hevc')
            self.assertEqual(output.pixel_format, 'yuv420p10le')
            self.assertEqual((output.width, output.height), (320, 180))
            self.assertEqual(output.audio_count, 1)
            self.assertEqual(events[-1][0],100)
            self.assertTrue(log.stat().st_size > 0)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), self.digest)

    def test_full_encode_and_unique_names(self):
        outputs = [Encoder().encode(self.media, self.root, self.ffmpeg, self.ffprobe, PROFILES[0],25)[0] for _ in range(2)]
        self.assertNotEqual(*outputs)
        self.assertGreater(probe(outputs[0],self.ffprobe).duration,3.9)

    def test_running_cancel_cleanup(self):
        encoder = Encoder()
        timer = threading.Timer(.1, encoder.cancel)
        timer.start()
        try:
            with self.assertRaises(Cancelled):
                encoder.encode(self.media, self.root, self.ffmpeg, self.ffprobe, PROFILES[1],16)
        finally:
            timer.join()
        self.assertFalse(list(self.root.glob('*.partial.mkv')))

    def test_failure_cleanup(self):
        with self.assertRaises(ValueError):
            Encoder().encode(self.media,self.root,self.ffprobe,self.ffprobe,PROFILES[0],25)
        self.assertFalse(list(self.root.glob('*.partial.mkv')))

    def test_invalid_inputs(self):
        for start, length in [(-1,1),(100,1),(0,0)]:
            with self.assertRaises(ValueError):
                Encoder().encode(self.media,self.root,self.ffmpeg,self.ffprobe,PROFILES[0],25,start,length)
        with self.assertRaises(ValueError):
            Encoder().encode(replace(self.media,hdr=True),self.root,self.ffmpeg,self.ffprobe,PROFILES[0],25)
        with self.assertRaises(ValueError):
            probe(__file__,self.ffprobe)
        with self.assertRaises(ValueError):
            find_tools(str(self.root))


    def test_resize_and_subtitles(self):
        subtitle = self.root / 'caption.srt'
        subtitle.write_text('1\n00:00:00,000 --> 00:00:00,700\nMerhaba dünya\n',encoding='utf-8')
        source = self.root / 'large.mkv'
        capture([self.ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=1920x1080:rate=24:duration=1',
                 '-i',str(subtitle),'-c:v','libx264','-c:s','srt',str(source)])
        output, _ = Encoder().encode(probe(source,self.ffprobe),self.root,self.ffmpeg,self.ffprobe,PROFILES[0],25)
        m = probe(output,self.ffprobe)
        self.assertEqual((m.width,m.height),(1280,720))
        self.assertEqual(m.subtitle_count,1)

    def test_anamorphic_aspect(self):
        source = self.root / 'anamorphic.mkv'
        capture([self.ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=720x576:rate=24:duration=1',
                 '-vf','setsar=16/15','-c:v','libx264',str(source)])
        output, _ = Encoder().encode(probe(source,self.ffprobe),self.root,self.ffmpeg,self.ffprobe,PROFILES[0],25)
        m = probe(output,self.ffprobe)
        self.assertAlmostEqual(m.width/m.height,4/3,delta=.01)

    def test_command_safety(self):
        args = command(self.ffmpeg,self.media,self.root/'output.mkv',PROFILES[0],25)
        self.assertIn('-n',args)
        self.assertIn('yuv420p10le',args)
        self.assertIn(str(self.source),args)
        self.assertNotEqual(args[-1], str(self.source))

if __name__ == '__main__':
    unittest.main(verbosity=2)

