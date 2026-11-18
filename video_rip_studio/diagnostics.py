"""Repeatable diagnostic exercised both from source and frozen EXE."""
import json
import os
import time
import traceback
from pathlib import Path
from dataclasses import asdict
from . import __version__
from .profiles import PROFILES


def check_comparison_results(jobs, cpu_expected=2):
    """Require CPU comparisons to pass; disclose optional GPU failures.

    A short GPU availability probe does not guarantee a real encode succeeds at
    the source resolution, with current filters and audio streams.
    """
    if len(jobs) < cpu_expected:
        raise RuntimeError(f'CPU karşılaştırması eksik: {len(jobs)}/{cpu_expected} kayıt.')
    failures = []
    for i, job in enumerate(jobs):
        if job.get('status') != 'completed':
            failures.append({
                'index': i + 1,
                'encoder': job.get('encoder', '?'),
                'status': job.get('status', '?'),
                'error': job.get('error') or 'Günlükte açıklama yok',
            })
    cpu_failures = [failure for failure in failures if failure['index'] <= cpu_expected]
    if cpu_failures:
        detail = '; '.join(
            f"{f['index']}. {f['encoder']}: {f['status']} — {f['error']}"
            for f in cpu_failures
        )
        raise RuntimeError('Zorunlu CPU karşılaştırması başarısız: ' + detail)
    return [f for f in failures if f['index'] > cpu_expected]

def self_test(folder):
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PySide6.QtWidgets import QApplication
    from .ui import Window, STYLE, load_fonts
    from .core import capture, find_tools, probe
    folder = Path(folder).absolute()
    folder.mkdir(parents=True,exist_ok=True)
    report = {'application': 'Video Rip Studio', 'version':__version__}
    stage = 'Başlangıç'
    try:
        stage = 'FFmpeg ve FFprobe bulunuyor'
        ffmpeg, ffprobe = find_tools()
        source = folder / 'Türkçe test kaynağı.mkv'
        if not source.exists():
            capture([ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=1280x720:rate=24:duration=3',
                '-f','lavfi','-i','sine=frequency=440:duration=3','-c:v','libx264','-c:a','aac','-shortest',str(source)])
        stage = 'Qt başlatılıyor'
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
        stage = 'Donanım profili ve arayüz kontrolleri'
        wait()
        assert window.auto_profile.isChecked(), 'Otomatik donanım profili açık değil.'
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
        stage = 'Kaynak video açılıyor'
        window.load_video(str(source))
        wait()
        assert window.media and window.test_button.isEnabled(), window.status.text()
        window.output.setText(str(folder))
        window.start.setValue(0)
        window.length.setValue(1)
        stage = 'CPU HEVC test kodlaması'
        window.encode(True)
        wait()
        assert window.bar.value()==100, window.status.text()
        assert window.test_button.isEnabled()
        assert window.log_path and Path(window.log_path).exists()
        outputs = sorted(folder.glob('*.test.*.mkv'), key=lambda p:p.stat().st_mtime)
        result = probe(outputs[-1],ffprobe)
        assert (result.width,result.height,result.codec,result.pixel_format,result.audio_count) == (1280,720,'hevc','yuv420p10le',1)
        gpu_result = {'available':window.gpu.available,'reason':window.gpu.reason}
        stage = 'GPU yetenek kontrolü ve isteğe bağlı kodlama'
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
        stage = 'Kayıtlı ayarlar ve filtreler'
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
        stage = 'İş kuyruğu testi'
        window.run_queue()
        wait()
        assert all(e['status']=='completed' for e in window.queued),window.status.text()
        queue_report=window.last_report
        stage = 'CPU/GPU karşılaştırma testi'
        window.compare_samples()
        wait()
        assert window.last_report.endswith('.html'),window.status.text()
        assert Path(window.last_report).is_file()
        comparison=window.last_report
        comparison_data=json.loads(Path(comparison).with_suffix('.json').read_text(encoding='utf-8'))
        # CPU kodlamaları zorunludur. GPU kısa yetenek testi geçse bile asıl
        # kaynak/filtre kombinasyonunda çalışmayabilir; gerçek hata raporlanır.
        expected_comparisons = 2 + sum(
            capability.available for capability in window.gpu_capabilities.values()
        )
        if len(comparison_data['jobs']) != expected_comparisons:
            raise RuntimeError(
                f'Karşılaştırma işi sayısı yanlış: beklenen {expected_comparisons}, '
                f'bulunan {len(comparison_data["jobs"])}'
            )
        report['comparison_jobs'] = comparison_data['jobs']
        gpu_warnings = check_comparison_results(comparison_data['jobs'])
        if gpu_warnings:
            report['gpu_warnings'] = gpu_warnings
            for failure in gpu_warnings:
                print('İsteğe bağlı GPU karşılaştırması başarısız: '
                      f"{failure['encoder']}: {failure['error']}", flush=True)
        stage = 'Arayüz ekran görüntüsü'
        window.advanced.setCurrentIndex(2)
        window.resize(1180,1040)
        app.processEvents()
        central = window.centralWidget()
        if central is None:
            raise RuntimeError('Arayüz ekran görüntüsü alınamadı: merkezi pencere yok.')
        screenshot = folder / 'Video-Rip-Studio.png'
        if not central.grab().save(str(screenshot), 'PNG'):
            raise RuntimeError(f'Arayüz ekran görüntüsü kaydedilemedi: {screenshot}')
        window.close()
        report.update(status='PASS', checks=['Qt launch','ffprobe analysis','720p x265 10-bit clip','audio retained','progress 100','controls restored','log exists','UI capture','automatic hardware profile','manual override and auto restore','preset load','AAC and filters','queue snapshot and execution','CPU/GPU comparison report'],
                      output=str(outputs[-1]), ffmpeg=ffmpeg,
                      hardware=asdict(window.hardware),
                      recommendation=asdict(window.tuning),gpu=gpu_result,
                      queue_report=queue_report,comparison_report=comparison)
        return 0
    except Exception as exc:
        details = traceback.format_exc()
        # CPU/GPU raporu mümkünse başarısızlık durumunda da korunur.
        report.update(status='FAIL', stage=stage, error=str(exc) or repr(exc),
                      error_type=type(exc).__name__, traceback=details)
        print(f'Sağlık testi başarısız [{stage}]: {type(exc).__name__}: '
              f'{str(exc) or repr(exc)}', flush=True)
        print(details, flush=True)
        return 1
    finally:
        (folder/'self-test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
