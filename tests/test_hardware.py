import unittest
from unittest.mock import patch
from dataclasses import replace
from video_rip_studio.hardware import Hardware, recommend, detect_hardware, fallback_hardware, parse_inventory
from video_rip_studio.core import command
from video_rip_studio.profiles import PROFILES
from pathlib import Path

class HardwareTests(unittest.TestCase):
    def test_i7_laptop(self):
        r = recommend(Hardware('i7-9750H',6,12,64,('GTX 1650',),True))
        self.assertEqual((r.profile_index,r.pools,r.frame_threads,r.threads),(0,6,2,8))

    def test_powerful_desktop(self):
        r = recommend(Hardware('Ryzen 9',16,32,64,('RTX',)))
        self.assertEqual(PROFILES[r.profile_index].preset,'slow')
        self.assertGreater(r.pools,6)
        self.assertLessEqual(r.threads,32)

    def test_weak_computer(self):
        r = recommend(Hardware('Low power',2,4,8))
        self.assertEqual(PROFILES[r.profile_index].preset,'fast')

    def test_ram_constraint(self):
        r = recommend(Hardware('Many core',16,32,4))
        self.assertEqual(PROFILES[r.profile_index].preset,'fast')
        self.assertLessEqual(r.pools,2)

    def test_unknown_is_conservative(self):
        r = recommend(Hardware('Unknown',0,32,0,reliable=False))
        self.assertEqual(r.profile_index,0)
        self.assertLessEqual(r.pools,4)
        for logical in (0,1,2):
            r = recommend(Hardware('Minimal',0,logical,0,reliable=False))
            self.assertGreaterEqual(r.threads,1)

    def test_laptop_reserves_capacity(self):
        desktop = Hardware('CPU',16,32,32)
        self.assertLess(recommend(replace(desktop,mobile=True)).pools,recommend(desktop).pools)

    def test_inventory_multiple_cpu_and_affinity(self):
        fallback=Hardware('Fallback',0,8,16,reliable=False)
        data={'cpu':[{'Name':'CPU A','NumberOfCores':8,'NumberOfLogicalProcessors':16},
                     {'Name':'CPU B','NumberOfCores':8,'NumberOfLogicalProcessors':16}],
              'ram':32*1024**3,'gpu':['GPU A','GPU B'],'pcType':2}
        with patch('video_rip_studio.hardware.os.process_cpu_count', return_value=24, create=True):
            h=parse_inventory(data,fallback)
        self.assertEqual((h.physical_cores,h.logical_cores,h.ram_gb),(16,24,32))
        self.assertEqual(h.gpus,('GPU A','GPU B'))
        self.assertTrue(h.mobile)
        with self.assertRaises(ValueError):
            parse_inventory({},fallback)

    def test_live_detection(self):
        h=detect_hardware()
        self.assertTrue(h.cpu)
        self.assertGreaterEqual(h.logical_cores,1)
        r=recommend(h)
        self.assertIn(r.profile_index,range(len(PROFILES)))

    def test_command_uses_recommended_capacity(self):
        from types import SimpleNamespace
        media=SimpleNamespace(path=Path('in.mkv'),raw={'streams':[{'codec_type':'video','index':0}]})
        weak=recommend(Hardware('Small',2,4,8))
        strong=recommend(Hardware('Big',16,32,64))
        for tuning in (weak,strong):
            args=command('ffmpeg',media,'out.mkv',PROFILES[tuning.profile_index],25,tuning=tuning)
            self.assertEqual(args[args.index('-threads')+1],str(tuning.threads))
            self.assertEqual(args[args.index('-x265-params')+1],f'pools={tuning.pools}:frame-threads={tuning.frame_threads}')
