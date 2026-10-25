import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from video_rip_studio.encoders import check_nvenc
from video_rip_studio.profiles import GPU_PROFILE
from video_rip_studio.core import find_tools, capture, probe, command, Encoder

class GPUEncoderTests(unittest.TestCase):
    def test_gpu_command_is_cq_not_crf(self):
        media=SimpleNamespace(path=Path('in.mkv'),raw={'streams':[{'codec_type':'video','index':0}]})
        args=command('ffmpeg',media,'out.mkv',GPU_PROFILE,25)
        self.assertIn('hevc_nvenc',args)
        self.assertIn('-cq',args)
        self.assertNotIn('-crf',args)
        self.assertNotIn('-x265-params',args)
        self.assertEqual(args[args.index('-pix_fmt')+1],'p010le')
        self.assertIn('main10',args)

    @patch('video_rip_studio.encoders.subprocess.run')
    def test_gpu_capability_success(self,run):
        run.return_value=SimpleNamespace(returncode=0,stderr='')
        self.assertTrue(check_nvenc('ffmpeg').available)
        args=run.call_args.args[0]
        self.assertIn('hevc_nvenc',args)
        self.assertIn('p010le',args)

    @patch('video_rip_studio.encoders.subprocess.run')
    def test_gpu_driver_failure_is_disabled(self,run):
        run.return_value=SimpleNamespace(returncode=1,stderr='Driver does not support NVENC API')
        result=check_nvenc('ffmpeg')
        self.assertFalse(result.available)
        self.assertIn('Driver',result.reason)

    @patch('video_rip_studio.encoders.subprocess.run')
    def test_gpu_timeout_is_disabled(self,run):
        run.side_effect=subprocess.TimeoutExpired('ffmpeg',20)
        self.assertFalse(check_nvenc('ffmpeg').available)

    @patch('video_rip_studio.encoders.subprocess.run')
    def test_missing_executable_is_disabled(self,run):
        run.side_effect=FileNotFoundError('missing')
        self.assertFalse(check_nvenc('ffmpeg').available)

    def test_real_gpu_encode(self):
        ffmpeg,ffprobe=find_tools()
        capability=check_nvenc(ffmpeg)
        if not capability.available:
            self.skipTest(capability.reason)
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root=Path(folder)
            source=root/'gpu-input.mkv'
            capture([ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=1',
                     '-c:v','libx264',str(source)])
            target,log=Encoder().encode(probe(source,ffprobe),root,ffmpeg,ffprobe,GPU_PROFILE,25)
            encoded=probe(target,ffprobe)
            self.assertEqual((encoded.codec,encoded.pixel_format),('hevc','yuv420p10le'))
            self.assertIn('.nvenc.p5.cq25.',target.name)
            self.assertTrue(log.is_file())
            self.assertTrue(source.is_file())
