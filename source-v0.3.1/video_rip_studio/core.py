"""Arayüzden bağımsız analiz, komut üretimi ve güvenli kodlama."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from .hardware import fallback_hardware, recommend
from .settings import ProcessingOptions

FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0

def app_dir():
    return Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent.parent

def find_tools(folder=''):
    result = []
    for name in ('ffmpeg', 'ffprobe'):
        candidates = [Path(folder) / (name + '.exe')] if folder else [app_dir() / 'ffmpeg' / (name + '.exe')]
        found = next((str(p.absolute()) for p in candidates if p.is_file()), None)
        if not found and not folder:
            found = shutil.which(name)
        if not found:
            raise ValueError('FFmpeg / ffprobe bulunamadı. Araç klasörünü seçin veya Kurulum yardımını açın.')
        result.append(found)
    return tuple(result)

def capture(args, timeout=60):
    p = subprocess.run(args, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=timeout, creationflags=FLAGS)
    if p.returncode:
        raise ValueError(p.stderr[-2500:] or 'İşlem başarısız.')
    return p.stdout

@dataclass(frozen=True)
class Media:
    path: Path
    duration: float
    width: int
    height: int
    codec: str
    pixel_format: str
    fps: str
    audio_count: int
    subtitle_count: int
    hdr: bool
    raw: dict

def probe(path, ffprobe):
    path = Path(path).absolute()
    data = json.loads(capture([ffprobe, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]))
    videos = [s for s in data['streams'] if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')]
    if not videos:
        raise ValueError('Dosyada işlenebilir video yok.')
    v = videos[0]
    duration = float(data.get('format', {}).get('duration') or v.get('duration') or 0)
    if duration <= 0:
        raise ValueError('Video süresi belirlenemedi; bu kaynak v0.1 ile işlenemiyor.')
    return Media(path, duration, int(v['width']), int(v['height']), v.get('codec_name', '?'),
                 v.get('pix_fmt', '?'), v.get('avg_frame_rate', '?'),
                 sum(s.get('codec_type') == 'audio' for s in data['streams']),
                 sum(s.get('codec_type') == 'subtitle' for s in data['streams']),
                 v.get('color_transfer') in ('smpte2084', 'arib-std-b67'), data)

def command(ffmpeg, media, target, profile, crf, start=None, length=None, tuning=None, options=None):
    tuning = tuning or recommend(fallback_hardware())
    options = options or ProcessingOptions()
    args = [ffmpeg, '-hide_banner', '-nostdin', '-n']
    if start is not None:
        args += ['-ss', str(start)]
    args += ['-i', str(media.path)]
    if length is not None:
        args += ['-t', str(length)]
    video = next(s['index'] for s in media.raw['streams'] if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic'))
    args += ['-map', f'0:{video}', '-map', '0:t?']
    if options.audio_tracks != 'none':
        args += ['-map', '0:a?' if options.audio_tracks == 'all' else '0:a:0?']
    if options.subtitles:
        args += ['-map','0:s?']
    args += [
             '-map_metadata', '0', '-map_chapters', '-1' if start is not None else '0',
             '-vf', options.filters(),
             '-threads', str(tuning.threads), '-filter_threads', str(tuning.threads)]
    if profile.encoder == 'libx265':
        args += ['-c:v','libx265','-preset',profile.preset,'-crf',str(crf),
                 '-pix_fmt','yuv420p10le','-x265-params',f'pools={tuning.pools}:frame-threads={tuning.frame_threads}']
    elif profile.encoder == 'hevc_nvenc':
        from .encoders import nvenc_options
        args += nvenc_options(crf)
    else:
        raise ValueError('Desteklenmeyen kodlayıcı.')
    if options.audio_codec == 'copy':
        args += ['-c:a','copy']
    else:
        args += ['-c:a','aac' if options.audio_codec=='aac' else 'libopus',
                 '-b:a','128k' if options.audio_codec=='aac' else '96k','-ac','2']
    args += ['-c:s', 'copy', '-c:t', 'copy', '-max_muxing_queue_size', '4096',
             '-progress', 'pipe:1', '-nostats', '-f', 'matroska', str(target)]
    return args

class Cancelled(Exception):
    pass

class Encoder:
    def __init__(self, tuning=None, options=None):
        self.options = options or ProcessingOptions()
        self.tuning = tuning or recommend(fallback_hardware())
        self.cancelled = threading.Event()

    def cancel(self):
        self.cancelled.set()

    def encode(self, media, folder, ffmpeg, ffprobe, profile, crf, start=None, length=None, progress=lambda *a: None):
        if media.hdr:
            raise ValueError('HDR kaynak algılandı. v0.1 HDR / ton eşleme desteklemiyor; SDR kaynak kullanın.')
        if media.width <= 0 or media.height <= 0 or not 16 <= crf <= 35:
            raise ValueError('Geçersiz boyut veya CRF.')
        if start is not None and (start < 0 or start >= media.duration or length is None or length <= 0):
            raise ValueError('Test başlangıcı video içinde, kesit süresi sıfırdan büyük olmalı.')
        folder = Path(folder).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        duration = media.duration if start is None else min(length, media.duration - start)
        tag = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8]
        encoder_tag = 'x265' if profile.encoder == 'libx265' else 'nvenc'
        quality_tag = 'crf' if profile.encoder == 'libx265' else 'cq'
        stem = media.path.stem[:100] + f'.720p.{encoder_tag}.{profile.preset}.{quality_tag}{crf}.' + ('test.' if start is not None else '') + tag
        final = folder / (stem + '.mkv')
        partial = folder / (stem + '.partial.mkv')
        log = folder / (stem + '.log')
        if final == media.path or partial == media.path:
            raise ValueError('Kaynak dosyanın üzerine yazılamaz.')
        if shutil.disk_usage(folder).free < 100 * 1024 * 1024:
            raise ValueError('Çıktı diskinde 100 MB altında boş alan var.')
        args = command(ffmpeg, media, partial, profile, crf, start, length, self.tuning, self.options)
        started = time.monotonic()
        progress(0, 'Kodlama başlıyor…', str(log))
        try:
            with log.open('x', encoding='utf-8') as logfile:
                logfile.write('Video Rip Studio 0.3.1\n' + json.dumps(args, ensure_ascii=False) + '\n')
                logfile.flush()
                with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=logfile, text=True,
                                      encoding='utf-8', errors='replace', creationflags=FLAGS) as proc:
                    def read_progress():
                        for line in proc.stdout:
                            key, _, value = line.strip().partition('=')
                            if key == 'out_time_us':
                                try:
                                    seconds = max(0, int(value) / 1_000_000)
                                    elapsed = time.monotonic() - started
                                    eta = elapsed * (duration - seconds) / seconds if seconds > 0 else 0
                                    progress(min(99, int(seconds / duration * 100)), f'{seconds:.0f} / {duration:.0f} sn · kalan ≈ {max(0, eta)/60:.1f} dk', str(log))
                                except ValueError:
                                    pass
                    reader = threading.Thread(target=read_progress, daemon=True)
                    reader.start()
                    while proc.poll() is None:
                        if self.cancelled.wait(.15):
                            proc.terminate()
                            try:
                                proc.wait(timeout=5)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                            break
                    proc.wait()
                    reader.join(timeout=5)
                    if self.cancelled.is_set():
                        raise Cancelled('İşlem iptal edildi. Tamamlanmamış çıktı silindi.')
                    if proc.returncode:
                        raise ValueError(f'FFmpeg başarısız (kod {proc.returncode}). Günlük: {log}')
            encoded = probe(partial, ffprobe)
            if encoded.codec != 'hevc' or encoded.pixel_format != 'yuv420p10le' or abs(encoded.duration - duration) > max(2, duration * .02):
                raise ValueError(f'Çıktı doğrulaması başarısız. Günlük: {log}')
            if self.cancelled.is_set():
                raise Cancelled('İşlem iptal edildi. Tamamlanmamış çıktı silindi.')
            if final.exists():
                raise ValueError('Çıktı adı çakıştı; yeniden deneyin.')
            partial.rename(final)
            progress(100, 'Tamamlandı · çıktı doğrulandı', str(log))
            return final, log
        finally:
            if partial.exists():
                partial.unlink()

