import json
import subprocess
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from video_rip_studio.core import find_tools,capture,probe,Encoder,command
from video_rip_studio.profiles import PROFILES,GPU_PROFILE
from video_rip_studio.hardware import fallback_hardware,recommend
from video_rip_studio.settings import ProcessingOptions,save_preset,load_preset
from video_rip_studio.jobs import Job,QueueRunner,comparison_report

class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        cls.root=Path(cls.temp.name).absolute()
        cls.ffmpeg,cls.ffprobe=find_tools()
        cls.source=cls.root/'two audio.mkv'
        cls.subtitle=cls.root/'test.srt'
        cls.subtitle.write_text('1\n00:00:00,000 --> 00:00:00,500\nTest\n',encoding='utf-8')
        capture([cls.ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=2',
            '-f','lavfi','-i','sine=frequency=400:duration=2','-f','lavfi','-i','sine=frequency=600:duration=2',
            '-i',str(cls.subtitle),'-map','0:v','-map','1:a','-map','2:a','-map','3:s',
            '-c:v','libx264','-c:a','aac','-c:s','srt',str(cls.source)])
        cls.media=probe(cls.source,cls.ffprobe)
        cls.tuning=recommend(fallback_hardware())

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def job(self,source=None,options=None):
        return Job(source or self.source,self.root,self.ffmpeg,self.ffprobe,PROFILES[3],25,
                   options or ProcessingOptions(),0,1)

    def test_preset_roundtrip_and_portability(self):
        path=self.root/'preset.json'
        options=ProcessingOptions('first','opus',False,'light',True,True)
        save_preset(path,PROFILES[1],23,options)
        profile,quality,loaded,automatic=load_preset(path)
        self.assertEqual((profile.preset,quality,loaded,automatic),('slow',23,options,False))
        self.assertNotIn(str(self.source),path.read_text(encoding='utf-8'))

    def test_reject_invalid_preset(self):
        path=self.root/'bad-preset.json'
        for data in ([],{'schema_version':999},
                     {'schema_version':1,'encoder':'evil','preset':'slow','quality':23},
                     {'schema_version':1,'encoder':'libx265','preset':'slow','quality':True},
                     {'schema_version':1,'encoder':'libx265','preset':'slow','quality':23,'processing':{'denoise':'movie=bad'}}):
            path.write_text(json.dumps(data),encoding='utf-8')
            with self.assertRaises((ValueError,TypeError)):
                load_preset(path)

    def test_filter_aac_first_audio_and_subtitle_removal(self):
        options=ProcessingOptions('first','aac',False,'light',True,True)
        target,_=Encoder(self.tuning,options).encode(self.media,self.root,self.ffmpeg,self.ffprobe,PROFILES[3],25)
        result=probe(target,self.ffprobe)
        self.assertEqual((result.audio_count,result.subtitle_count,result.pixel_format),(1,0,'yuv420p10le'))
        audio=next(s for s in result.raw['streams'] if s['codec_type']=='audio')
        self.assertEqual((audio['codec_name'],audio['channels']),('aac',2))

    def test_opus_and_mute_outputs(self):
        for mode,expected in [('first',1),('none',0)]:
            target,_=Encoder(self.tuning,ProcessingOptions(mode,'opus')).encode(
                self.media,self.root,self.ffmpeg,self.ffprobe,PROFILES[3],25)
            result=probe(target,self.ffprobe)
            self.assertEqual(result.audio_count,expected)
            if expected:
                self.assertEqual(next(s['codec_name'] for s in result.raw['streams'] if s['codec_type']=='audio'),'opus')

    def test_queue_continues_after_failure(self):
        runner=QueueRunner(self.tuning)
        result=runner.run([self.job(self.root/'missing.mkv'),self.job()])
        self.assertEqual([r['status'] for r in result['records']],['failed','completed'])
        self.assertTrue(Path(result['records'][1]['output']).is_file())
        self.assertTrue(Path(result['report']).is_file())

    def test_queue_stops_on_error(self):
        result=QueueRunner(self.tuning).run([self.job(self.root/'missing.mkv'),self.job()],stop_on_error=True)
        self.assertEqual([r['status'] for r in result['records']],['failed','pending'])

    def test_queue_cancel_preserves_pending(self):
        runner=QueueRunner(self.tuning)
        jobs=[replace(self.job(),profile=PROFILES[1],start=None,length=None),self.job()]
        timer=threading.Timer(.08,runner.cancel)
        timer.start()
        try:
            result=runner.run(jobs)
        finally:
            timer.join()
        self.assertTrue(result['cancelled'])
        self.assertEqual(result['records'][1]['status'],'pending')
        self.assertFalse(list(self.root.glob('*.partial.mkv')))

    def test_job_options_are_snapshot(self):
        options=ProcessingOptions('first','aac')
        job=self.job(options=options)
        new=replace(options,audio_codec='opus')
        self.assertEqual(job.options.audio_codec,'aac')
        self.assertNotEqual(job.options,new)

    def test_comparison_report_is_measured_and_escaped(self):
        jobs=[self.job(),replace(self.job(),profile=PROFILES[0])]
        result=QueueRunner(self.tuning).run(jobs)
        self.assertTrue(all(r['status']=='completed' for r in result['records']))
        self.assertTrue(all(r['bytes']>0 and r['elapsed_seconds']>0 for r in result['records']))
        result['records'][0]['source']='<script>alert(1)</script>'
        report=Path(comparison_report(result))
        content=report.read_text(encoding='utf-8')
        self.assertIn('&lt;script&gt;',content)
        self.assertNotIn('<script>',content)
        self.assertIn('görsel kalite puanı hesaplamaz',content)
