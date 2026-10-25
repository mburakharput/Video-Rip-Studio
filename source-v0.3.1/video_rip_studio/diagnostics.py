"""Repeatable diagnostic exercised both from source and frozen EXE."""
import json
import os
import time
from pathlib import Path
from dataclasses import asdict
from .profiles import PROFILES

def self_test(folder):
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PySide6.QtWidgets import QApplication
    from .ui import Window, STYLE, load_fonts
    from .core import capture, find_tools, probe
    folder = Path(folder).absolute()
    folder.mkdir(parents=True,exist_ok=True)
    report = {'application': 'Video Rip Studio', 'version':'0.3.1'}
    try:
        ffmpeg, ffprobe = find_tools()
        source = folder / 'Türkçe test kaynağı.mkv'
        if not source.exists():
            capture([ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=1280x720:rate=24:duration=3',
                '-f','lavfi','-i','sine=frequency=440:duration=3','-c:v','libx264','-c:a','aac','-shortest',str(source)])
        app = QApplication([])
        load_fonts()
        app.setStyle('Fusion')
        app.setStyleSheet(STYLE)
        window = Window(persist=False)
        window.show()
        def wait():
            end = time.monotonic()+120
            while window.hardware_worker.isRunning() or (window.worker and window.worker.isRunning()):
                app.processEvents()
                time.sleep(.02)
                if time.monotonic()>end:
                    raise RuntimeError('GUI test timeout')
            for _ in range(10):
                app.processEvents()
        wait()
        assert window.auto_profile.isChecked()
        assert window.profile.currentIndex() == window.tuning.profile_index
        original = window.profile.currentIndex()
        window.profile.setCurrentIndex((original + 1) % len(PROFILES))
        assert not window.auto_profile.isChecked()
        window.auto_profile.setChecked(True)
        assert window.profile.currentIndex() == original
        window.crf.setValue(24)
        assert not window.auto_profile.isChecked()
        window.auto_profile.setChecked(True)
        assert window.crf.value() == PROFILES[original].crf
        window.load_video(str(source))
        wait()
        assert window.media and window.test_button.isEnabled(), window.status.text()
        window.output.setText(str(folder))
        window.start.setValue(0)
        window.length.setValue(1)
        window.encode(True)
        wait()
        assert window.bar.value()==100, window.status.text()
        assert window.test_button.isEnabled()
        assert window.log_path and Path(window.log_path).exists()
        outputs = sorted(folder.glob('*.test.*.mkv'), key=lambda p:p.stat().st_mtime)
        result = probe(outputs[-1],ffprobe)
        assert (result.width,result.height,result.codec,result.pixel_format,result.audio_count) == (1280,720,'hevc','yuv420p10le',1)
        gpu_result = {'available':window.gpu.available,'reason':window.gpu.reason}
        if window.gpu.available:
            window.engine.setCurrentIndex(1)
            assert not window.profile.isEnabled()
            assert 'CQ' in window.quality_label.text()
            window.encode(True)
            wait()
            assert window.bar.value() == 100, window.status.text()
            gpu_outputs = sorted(folder.glob('*.nvenc.*.mkv'),key=lambda p:p.stat().st_mtime)
            gpu_media = probe(gpu_outputs[-1],ffprobe)
            assert (gpu_media.codec,gpu_media.pixel_format,gpu_media.width,gpu_media.height)==('hevc','yuv420p10le',1280,720)
            gpu_result['encoded_output']=str(gpu_outputs[-1])
            window.engine.setCurrentIndex(0)
        else:
            assert not window.engine.model().item(1).isEnabled()
        from .settings import ProcessingOptions,save_preset
        preset_path=folder/'workflow-preset.json'
        save_preset(preset_path,PROFILES[3],24,ProcessingOptions('first','aac',False,'light'))
        window.apply_preset(preset_path)
        assert window.current_profile().preset=='fast'
        assert window.audio_codec.currentData()=='aac'
        assert window.crf.value()==24
        window.enqueue_paths([source,source])
        window.audio_codec.setCurrentIndex(window.audio_codec.findData('opus'))
        assert all(e['job'].options.audio_codec=='aac' for e in window.queued)
        window.run_queue()
        wait()
        assert all(e['status']=='completed' for e in window.queued),window.status.text()
        queue_report=window.last_report
        window.compare_samples()
        wait()
        assert window.last_report.endswith('.html'),window.status.text()
        assert Path(window.last_report).is_file()
        comparison=window.last_report
        comparison_data=json.loads(Path(comparison).with_suffix('.json').read_text(encoding='utf-8'))
        assert all(j['status']=='completed' for j in comparison_data['jobs'])
        assert len(comparison_data['jobs'])==(3 if window.gpu.available else 2)
        window.advanced.setCurrentIndex(2)
        window.resize(1180,1040)
        app.processEvents()
        assert window.centralWidget().widget().grab().save(str(folder/'Video-Rip-Studio.png'))
        window.close()
        report.update(status='PASS', checks=['Qt launch','ffprobe analysis','720p x265 10-bit clip','audio retained','progress 100','controls restored','log exists','UI capture','automatic hardware profile','manual override and auto restore','preset load','AAC and filters','queue snapshot and execution','CPU/GPU comparison report'],
                      output=str(outputs[-1]), ffmpeg=ffmpeg,
                      hardware=asdict(window.hardware),
                      recommendation=asdict(window.tuning),gpu=gpu_result,
                      queue_report=queue_report,comparison_report=comparison)
        return 0
    except Exception as exc:
        report.update(status='FAIL',error=str(exc))
        return 1
    finally:
        (folder/'self-test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
