"""Explicit stream selections must be safe and preserve old preset behavior."""
import tempfile
import unittest
from pathlib import Path
from video_rip_studio.core import command, probe, Encoder, find_tools, capture
from video_rip_studio.profiles import PROFILES
from video_rip_studio.settings import ProcessingOptions, save_preset, load_preset

class StreamSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.tmp.name)
        cls.ffmpeg, cls.ffprobe = find_tools()
        sub = cls.folder / 'caption.srt'
        sub.write_text('1\n00:00:00,000 --> 00:00:00,800\nMerhaba\n', encoding='utf-8')
        cls.source = cls.folder / 'multi.mkv'
        capture([cls.ffmpeg, '-v','error','-f','lavfi','-i','testsrc2=size=160x90:rate=12:duration=1',
                 '-f','lavfi','-i','sine=frequency=500:duration=1',
                 '-f','lavfi','-i','sine=frequency=800:duration=1', '-i',str(sub),
                 '-map','0:v','-map','1:a','-map','2:a','-map','3:s',
                 '-c:v','libx264','-c:a','aac','-c:s','srt',str(cls.source)])
        cls.media = probe(cls.source, cls.ffprobe)
        cls.audio = [s['index'] for s in cls.media.raw['streams'] if s['codec_type']=='audio']
        cls.subtitles = [s['index'] for s in cls.media.raw['streams'] if s['codec_type']=='subtitle']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_select_second_audio_and_no_subtitles(self):
        opts = ProcessingOptions(audio_stream_indices=(self.audio[1],), subtitle_stream_indices=())
        args = command(self.ffmpeg, self.media, self.folder/'output.mkv', PROFILES[3],25,options=opts)
        self.assertIn(f'0:{self.audio[1]}', args)
        self.assertNotIn(f'0:{self.audio[0]}', args)
        self.assertNotIn(f'0:{self.subtitles[0]}', args)
        output, _ = Encoder(options=opts).encode(self.media,self.folder,self.ffmpeg,self.ffprobe,PROFILES[3],25)
        result = probe(output,self.ffprobe)
        self.assertEqual(result.audio_count,1)
        self.assertEqual(result.subtitle_count,0)

    def test_select_subtitle_only(self):
        opts=ProcessingOptions(audio_tracks='none',subtitle_stream_indices=(self.subtitles[0],))
        args=command(self.ffmpeg,self.media,self.folder/'out.mkv',PROFILES[3],25,options=opts)
        self.assertIn(f'0:{self.subtitles[0]}',args)
        self.assertNotIn(f'0:{self.audio[0]}',args)

    def test_reject_nonexistent_and_cross_type_indexes(self):
        for options in (ProcessingOptions(audio_stream_indices=(999,)),
                        ProcessingOptions(audio_stream_indices=(self.subtitles[0],)),
                        ProcessingOptions(subtitle_stream_indices=(self.audio[0],))):
            with self.assertRaises(ValueError):
                command(self.ffmpeg,self.media,self.folder/'x.mkv',PROFILES[3],25,options=options)

    def test_reject_injection_and_duplicates(self):
        for bad in (('0:1',),(1,1),(-1,),(True,),('1;rm -rf',)):
            with self.assertRaises(ValueError):
                ProcessingOptions(audio_stream_indices=bad)

    def test_preset_roundtrip_explicit_selection(self):
        opts=ProcessingOptions(audio_stream_indices=(self.audio[1],), subtitle_stream_indices=())
        path=self.folder/'preset.json'
        save_preset(path,PROFILES[3],25,opts)
        _,_,loaded,_=load_preset(path)
        self.assertEqual(opts,loaded)

    def test_old_preset_defaults(self):
        self.assertIsNone(ProcessingOptions().audio_stream_indices)
        self.assertIsNone(ProcessingOptions().subtitle_stream_indices)

if __name__=='__main__':
    unittest.main()
