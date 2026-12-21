"""Opt-in, UI-independent FFmpeg media operations.

An additive engine for safe format conversion, remux and audio tasks. Existing HEVC
Encoder / JSON queue reports remain unchanged until these jobs are wired into
an explicitly versioned common queue. Never auto-starts a task.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from contextlib import contextmanager
import hashlib
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid

from .core import Cancelled, FLAGS

VIDEO_CONTAINERS = {'mkv': 'matroska', 'mp4': 'mp4', 'mov': 'mov', 'webm': 'webm', 'avi': 'avi'}
VIDEO_ENCODERS = {'h264': 'libx264', 'hevc': 'libx265', 'av1': 'libsvtav1', 'vp9': 'libvpx-vp9'}
# Deliberately conservative: if a combination is not known safe, reject before starting.
VIDEO_MATRIX = {
    'mkv': {'h264', 'hevc', 'av1', 'vp9'},
    'mp4': {'h264', 'hevc', 'av1'},
    'mov': {'h264', 'hevc'},
    'webm': {'av1', 'vp9'},
    'avi': {'h264'},
}
COMPRESSION_PROFILES = {'hafif': 20, 'dengeli': 24, 'guclu': 28, 'maksimum': 32}
RESOLUTIONS = {'source': None, '1080p': (1920, 1080), '720p': (1280, 720), '480p': (854, 480)}
AUDIO_ENCODERS = {
    'mp3': ('libmp3lame', 'mp3'),
    'aac': ('aac', 'adts'),
    'm4a': ('aac', 'ipod'),
    'flac': ('flac', 'flac'),
    'wav': ('pcm_s16le', 'wav'),
    'opus': ('libopus', 'opus'),
    'ogg': ('libvorbis', 'ogg'),
}
# No forced stream dropping: remux refuses an unsupported stream instead.
COPY_MATRIX = {
    'mkv': {'video': None, 'audio': None, 'subtitle': None},
    'mp4': {'video': {'h264', 'hevc', 'av1', 'mpeg4'},
            'audio': {'aac', 'mp3', 'alac'}, 'subtitle': {'mov_text'}},
    'mov': {'video': {'h264', 'hevc', 'mpeg4'},
            'audio': {'aac', 'alac', 'pcm_s16le', 'pcm_s24le'}, 'subtitle': {'mov_text'}},
    'webm': {'video': {'vp8', 'vp9', 'av1'},
             'audio': {'opus', 'vorbis'}, 'subtitle': {'webvtt'}},
    'avi': {'video': {'h264', 'mpeg4', 'mjpeg'},
            'audio': {'mp3', 'pcm_s16le'}, 'subtitle': set()},
}


@dataclass(frozen=True)
class MediaPlan:
    """One read-only decision for the FFmpeg command and the UI preview.

    The conservative planner never drops streams without an explicit operation
    requesting it. Re-encoding incompatible tracks requires user decision.
    """
    status: str  # ready / approval_required / blocked
    operations: tuple[str, ...]
    copy_streams: tuple[int, ...] = ()
    encode_streams: tuple[int, ...] = ()
    reasons: tuple[str, ...] = ()
    engine: str = 'ffmpeg'
    verify: tuple[str, ...] = ('streams', 'nonempty', 'no_overwrite')


def evaluate_media_plan(task, streams: list[dict]) -> MediaPlan:
    """Central codec/container/stream decision for v2 media operations.

    This does not claim to validate the older specialized HDR encoder: it retains
    that engine's existing hardware and color-space checks.
    """
    if not isinstance(streams, list) or not streams:
        return MediaPlan('blocked', (), reasons=('Kaynak akış bilgileri bulunamadı.',))
    video = [s for s in streams if s.get('codec_type') == 'video'
             and not s.get('disposition', {}).get('attached_pic')]
    audio = [s for s in streams if s.get('codec_type') == 'audio']
    if task.kind == 'transcribe':
        return MediaPlan('ready', ('transcribe',))
    if task.kind in ('extract_audio', 'convert_audio'):
        selected = next((s for s in audio if s.get('index') == task.audio_stream), None) if task.audio_stream is not None else (audio[0] if audio else None)
        if selected is None:
            return MediaPlan('blocked', (), reasons=('Seçilen ses akışı bulunamadı.',))
        return MediaPlan('ready', ('encode_audio',), encode_streams=(selected['index'],))
    if not video:
        return MediaPlan('blocked', (), reasons=('Video akışı bulunamadı.',))
    if task.kind == 'convert_video' and any(s.get('codec_type') == 'video' and s.get('disposition', {}).get('attached_pic') for s in streams):
        return MediaPlan('approval_required', (), reasons=('Kapak görseli gibi ek video akışı bu işlemde açık onay olmadan kaldırılamaz.',))
    if task.kind == 'convert_video' and len(video) != 1:
        return MediaPlan('blocked', (), reasons=('Çoklu video akışları bu dönüştürme kipinde desteklenmiyor.',))
    if task.kind == 'convert_video' and video[0].get('color_transfer') in ('smpte2084', 'arib-std-b67'):
        return MediaPlan('blocked', (), reasons=('HDR kaynağı bu basit dönüştürme akışında işlenmez; mevcut SDR ton eşlemeli HEVC ekranını kullanın.',))
    retained = [s for s in streams if not (task.kind == 'remove_audio' and s.get('codec_type') == 'audio')
                and not (task.kind == 'convert_video' and s.get('codec_type') == 'video')]
    problems = _copy_incompatibilities(task.container, retained)
    if problems:
        # No track is quietly stripped or transcoded. This status can be shown
        # by UI and also prevents command construction without explicit choice.
        return MediaPlan('approval_required', (), reasons=tuple(problems))
    copied = tuple(s['index'] for s in retained)
    if task.kind == 'convert_video':
        return MediaPlan('ready', ('encode_video', 'copy_compatible_streams'),
                         copy_streams=copied, encode_streams=(video[0]['index'],))
    return MediaPlan('ready', ('remove_audio', 'copy_compatible_streams') if task.kind == 'remove_audio' else ('remux',),
                     copy_streams=copied)


def _copy_incompatibilities(container: str, streams: list[dict]) -> list[str]:
    matrix = COPY_MATRIX[container]
    reasons = []
    for stream in streams:
        kind = stream.get('codec_type')
        if kind not in ('video', 'audio', 'subtitle'):
            reasons.append(f'Kapsayıcıda desteklenmeyen ek akış: {kind}.')
            continue
        allowed = matrix[kind]
        if allowed is not None and stream.get('codec_name') not in allowed:
            reasons.append(f"{container.upper()} kapsayıcısında {stream.get('codec_name')} ({kind}) doğrudan kopyalanamıyor.")
    return reasons



@dataclass(frozen=True)
class EngineCapability:
    name: str
    installed: bool
    path: str = ''
    version: str = ''
    advertised: tuple[str, ...] = ()
    verified: tuple[str, ...] = ()
    reason: str = ''


def discover_engines(ffmpeg: str = 'ffmpeg', ffprobe: str = 'ffprobe', gpu_results=None):
    """One read-only registry; GPU is marked verified ONLY from actual probe results.

    The caller can pass existing check_gpu_encoder() results. This function never
    runs background benchmarks or auto-enables a GPU based on '-encoders'.
    """
    gpu_results = gpu_results or {}
    found = {}
    for label, binary in (('ffmpeg', ffmpeg), ('ffprobe', ffprobe)):
        resolved = shutil.which(str(binary))
        if resolved is None and Path(binary).is_file():
            resolved = str(Path(binary).resolve())
        if resolved is None:
            found[label] = EngineCapability(label, False, reason='Çalıştırılabilir dosya bulunamadı.')
            continue
        try:
            result = subprocess.run([resolved, '-version'], capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', timeout=8,
                                    creationflags=FLAGS)
            version = (result.stdout.splitlines() or [''])[0][:200]
            found[label] = EngineCapability(label, result.returncode == 0, resolved, version,
                                              reason='' if result.returncode == 0 else 'Sürüm sorgusu başarısız.')
        except (OSError, subprocess.TimeoutExpired) as exc:
            found[label] = EngineCapability(label, False, resolved, reason=str(exc))
    for name in ('hevc_nvenc', 'hevc_qsv', 'hevc_amf'):
        result = gpu_results.get(name)
        supported = bool(result is not None and result.available)
        found[name] = EngineCapability(name, supported, found['ffmpeg'].path,
                                       verified=('hevc_10bit',) if supported else (),
                                       reason='' if supported else (getattr(result, 'reason', '') or 'Gerçek kısa GPU testi henüz doğrulanmadı.'))
    found['whisper'] = EngineCapability('whisper', False,
                    reason='Yerel model ve isteğe bağlı motor görev başında doğrulanır.')
    return found



@dataclass(frozen=True)
class OperationEvent:
    """Shared queue event contract; no changes to old callback signature."""
    stage: str
    engine: str
    percent: int | None = None
    message: str = ''


def classify_media_error(exc: Exception, stage: str = 'processing') -> dict:
    """Central human-facing error category, without leaking hidden internals."""
    if isinstance(exc, Cancelled):
        code, explanation, retry = 'cancelled', 'İşlem kullanıcı tarafından iptal edildi.', True
    elif isinstance(exc, FileExistsError):
        code, explanation, retry = 'output_conflict', 'Hedef dosya başka bir işlem tarafından kullanılıyor veya mevcut.', False
    elif isinstance(exc, (FileNotFoundError, NotADirectoryError)):
        code, explanation, retry = 'missing_file', 'Gerekli dosya veya yardımcı araç bulunamadı.', False
    elif isinstance(exc, (subprocess.TimeoutExpired,)):
        code, explanation, retry = 'timeout', 'Medya motoru yanıt vermedi.', True
    elif isinstance(exc, ValueError):
        code, explanation, retry = 'invalid_media', 'İşlem veya kaynak özellikleri uygun değil.', False
    else:
        code, explanation, retry = 'execution_failed', 'İşlem tamamlanamadı; günlük kaydını inceleyin.', True
    return {'category': code, 'stage': stage, 'engine': 'ffmpeg',
            'user_message': explanation, 'technical': str(exc)[:700],
            'retry_allowed': retry}

@dataclass(frozen=True)
class PreflightResult:
    status: str  # ready / approval_required / blocked
    plan: MediaPlan
    reasons: tuple[str, ...] = ()
    source_size: int = 0


def preflight_media(task, info: dict, ffmpeg: str = 'ffmpeg', check_storage: bool = True):
    """Central source/target/stream check, without starting a conversion.

    A reservation is still mandatory during execution; preflight alone cannot
    prevent races. No directory or source file is changed here.
    """
    plan = evaluate_media_plan(task, info.get('streams', []))
    reasons = list(plan.reasons)
    if plan.status != 'ready':
        return PreflightResult(plan.status, plan, tuple(reasons))
    try:
        source = task.source.resolve(strict=True)
        if not source.is_file():
            raise ValueError('Kaynak normal bir dosya değil.')
        size = source.stat().st_size
        target = task.output.resolve()
        if source == target:
            reasons.append('Kaynak dosyanın üzerine yazılamaz.')
        if target.exists():
            reasons.append('Hedef dosya zaten mevcut.')
        suffix = '.' + (task.audio_format if task.kind in ('convert_audio','extract_audio') else
                        task.subtitle_format if task.kind == 'transcribe' else task.container)
        if target.suffix.lower() != suffix:
            reasons.append('Hedef uzantısı ' + suffix + ' olmalı.')
        if not target.parent.is_dir():
            reasons.append('Hedef klasör mevcut değil.')
        elif check_storage:
            free = shutil.disk_usage(target.parent).free
            # Soft lower bound; no exact-size promise for re-encoding.
            if free < max(2 * 1024 * 1024, min(size, 64 * 1024 * 1024)):
                reasons.append('Hedef diskte işlem için yeterli boş alan yok.')
    except (OSError, ValueError) as exc:
        reasons.append('Kaynak veya çıktı yolu doğrulanamadı: ' + str(exc))
        size = 0
    if task.kind == 'convert_video' and not reasons:
        # Valid codec+container was already checked by MediaTask; verify actual
        # encoder presence only when requested, never infer GPU from listing.
        encoder = VIDEO_ENCODERS[task.video_codec]
        try:
            result = subprocess.run([str(ffmpeg), '-hide_banner', '-encoders'],
                                    capture_output=True, text=True, encoding='utf-8',
                                    errors='replace', timeout=10, creationflags=FLAGS)
            if result.returncode != 0 or not re.search(r'\b' + re.escape(encoder) + r'\b', result.stdout):
                reasons.append(encoder + ' FFmpeg kodlayıcısı bulunamadı.')
        except (OSError, subprocess.TimeoutExpired) as exc:
            reasons.append('Kodlayıcı yetenek denetimi başarısız: ' + str(exc))
    return PreflightResult('blocked' if reasons else 'ready', plan, tuple(reasons), size)


def suggest_available_output(candidate: Path, reserved=()) -> Path:
    """Suggest a filename; execution still requires exclusive reserve_output()."""
    candidate = Path(candidate)
    taken = {str(Path(p).resolve()).casefold() for p in reserved}
    for n in range(1, 102):
        path = candidate if n == 1 else candidate.with_name(f'{candidate.stem} ({n}){candidate.suffix}')
        resolved = path.resolve()
        digest = hashlib.sha256(os.path.normcase(str(resolved)).casefold().encode('utf-8')).hexdigest()[:24]
        lock = path.parent / ('.vrs-output-' + digest + '.lock')
        if not path.exists() and not lock.exists() and str(resolved).casefold() not in taken:
            return path
    raise FileExistsError('Kullanılabilir alternatif çıktı adı bulunamadı.')

@contextmanager
def reserve_output(output: Path, task_id: str):
    """Fail-closed cross-process reservation for concurrent output producers.

    A crashed process can leave a reservation. Never auto-delete unknown locks:
    the operator must first verify that no owner is still running.
    """
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(os.path.normcase(str(output)).casefold().encode('utf-8')).hexdigest()[:24]
    lock = output.parent / ('.vrs-output-' + digest + '.lock')
    fd = None
    try:
        fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise FileExistsError('Hedef başka bir işleme ayrılmış; güvenli kontrol için rezervasyon dosyasını inceleyin: ' + str(lock)) from exc
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as stream:
            fd = None
            stream.write(f'task={task_id}\npid={os.getpid()}\n')
            stream.flush()
            os.fsync(stream.fileno())
        if output.exists():
            raise FileExistsError('Hedef dosya zaten mevcut; üzerine yazılmaz.')
        yield
    finally:
        if fd is not None:
            os.close(fd)
        lock.unlink(missing_ok=True)


@dataclass(frozen=True)
class MediaTask:
    source: Path
    output: Path
    kind: str  # remux, convert_video, convert_audio, extract_audio, remove_audio
    container: str = 'mkv'
    video_codec: str = 'h264'
    audio_format: str = 'mp3'
    audio_stream: int | None = None  # ffprobe absolute stream index
    audio_bitrate_kbps: int | None = None
    audio_channels: int | None = None
    audio_sample_rate: int | None = None
    crf: int = 23
    compression: str | None = None
    target_mib: int | None = None
    resolution: str = 'source'
    model_dir: str | None = None
    model_sha256: str | None = None
    language: str = 'auto'
    subtitle_format: str = 'srt'
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self):
        if self.kind not in ('remux', 'convert_video', 'convert_audio', 'extract_audio', 'remove_audio', 'transcribe'):
            raise ValueError('Desteklenmeyen işlem türü.')
        if self.kind in ('remux', 'convert_video', 'remove_audio') and self.container not in VIDEO_CONTAINERS:
            raise ValueError('Desteklenmeyen video kapsayıcısı.')
        if self.kind in ('convert_audio', 'extract_audio') and self.audio_format not in AUDIO_ENCODERS:
            raise ValueError('Desteklenmeyen ses biçimi.')
        if self.kind == 'convert_video' and (self.video_codec not in VIDEO_ENCODERS or
                                              self.video_codec not in VIDEO_MATRIX[self.container]):
            raise ValueError('Video codec ve kapsayıcı uyumsuz.')
        if self.kind == 'transcribe':
            from .transcription import FORMATS, LANGUAGES
            if not self.model_dir or not isinstance(self.model_dir, str):
                raise ValueError('Altyazı için yerel model klasörü seçilmeli.')
            if self.subtitle_format not in FORMATS or self.language not in LANGUAGES:
                raise ValueError('Desteklenmeyen altyazı biçimi veya dil.')
            if self.model_sha256 is not None and (not isinstance(self.model_sha256, str) or len(self.model_sha256) != 64):
                raise ValueError('Geçersiz model SHA-256.')
        elif any(v is not None for v in (self.model_dir, self.model_sha256)):
            raise ValueError('Model ayarları yalnız altyazı görevlerinde kullanılabilir.')
        if type(self.crf) is not int or not 0 <= self.crf <= 51:
            raise ValueError('Geçersiz kalite değeri.')
        if self.resolution not in RESOLUTIONS:
            raise ValueError('Geçersiz çözünürlük.')
        if self.compression is not None and self.compression not in COMPRESSION_PROFILES:
            raise ValueError('Bilinmeyen sıkıştırma profili.')
        if self.target_mib is not None and (type(self.target_mib) is not int or not 1 <= self.target_mib <= 1048576):
            raise ValueError('Geçersiz hedef boyut.')
        if self.kind != 'convert_video' and (self.target_mib is not None or self.compression is not None or self.resolution != 'source'):
            raise ValueError('Sıkıştırma ve çözünürlük yalnız video dönüştürme için geçerli.')
        if self.audio_bitrate_kbps is not None and (type(self.audio_bitrate_kbps) is not int or self.audio_bitrate_kbps not in (96, 128, 192, 256, 320)):
            raise ValueError('Desteklenmeyen ses bit hızı.')
        if self.audio_channels is not None and self.audio_channels not in (1, 2):
            raise ValueError('Ses kanalı mono veya stereo olmalı.')
        if self.audio_sample_rate is not None and self.audio_sample_rate not in (44100, 48000):
            raise ValueError('Desteklenmeyen örnekleme hızı.')
        if self.kind not in ('convert_audio', 'extract_audio') and any(
                value is not None for value in (self.audio_bitrate_kbps, self.audio_channels, self.audio_sample_rate)):
            raise ValueError('Ses yeniden kodlama seçenekleri yalnız ses işlemlerinde geçerlidir.')
        if self.audio_stream is not None and (type(self.audio_stream) is not int or not 0 <= self.audio_stream <= 4095):
            raise ValueError('Geçersiz ses akışı indeksi.')
        if not isinstance(self.id, str) or not self.id.isascii() or not self.id.isalnum() or len(self.id) > 64:
            raise ValueError('Geçersiz görev kimliği.')
        object.__setattr__(self, 'source', Path(self.source))
        object.__setattr__(self, 'output', Path(self.output))


def inspect_streams(source: Path, ffprobe: str = 'ffprobe') -> dict:
    """Read actual stream information. Does not require a video stream."""
    source = Path(source).resolve(strict=True)
    result = subprocess.run(
        [str(ffprobe), '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(source)],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        timeout=35, creationflags=FLAGS, check=True,
    )
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict) or not isinstance(payload.get('streams'), list):
        raise ValueError('Kaynak akış bilgileri okunamadı.')
    return payload


def make_command(task: MediaTask, streams: list[dict], ffmpeg: str, partial: Path, target_bitrate: int | None = None, plan: MediaPlan | None = None) -> list[str]:
    """Construct argv only; never use a shell or accept free-form FFmpeg expressions."""
    plan = plan or evaluate_media_plan(task, streams)
    if plan.status != 'ready':
        raise ValueError(' '.join(plan.reasons))
    args = [str(ffmpeg), '-hide_banner', '-nostdin', '-n', '-i', str(task.source),
            '-map_metadata', '0', '-map_chapters', '0']
    v = [s for s in streams if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')]
    a = [s for s in streams if s.get('codec_type') == 'audio']
    if task.kind in ('convert_audio', 'extract_audio'):
        chosen = next((s for s in a if s.get('index') == task.audio_stream), None) if task.audio_stream is not None else (a[0] if a else None)
        if chosen is None:
            raise ValueError('Seçilen ses akışı bulunamadı.')
        codec, _ = AUDIO_ENCODERS[task.audio_format]
        args += ['-map', f"0:{chosen['index']}", '-vn', '-sn', '-dn', '-c:a', codec]
        if codec in ('libmp3lame', 'aac', 'libopus'):
            args += ['-b:a', str(task.audio_bitrate_kbps or (192 if codec == 'libmp3lame' else 128)) + 'k']
        if task.audio_channels is not None:
            args += ['-ac', str(task.audio_channels)]
        if task.audio_sample_rate is not None:
            args += ['-ar', str(task.audio_sample_rate)]
    elif task.kind == 'remove_audio':
        if not v:
            raise ValueError('Kaynakta video akışı yok.')
        args += ['-map', '0', '-map', '-0:a', '-c', 'copy']
    elif task.kind == 'remux':
        if not v:
            raise ValueError('Remux için video akışı gerekli.')
        args += ['-map', '0', '-c', 'copy']
    else:
        if not v:
            raise ValueError('Video akışı bulunamadı.')
        # Re-encode only the selected video, keep other compatible streams.
        # Explicitly reject incompatible secondary streams rather than silently discarding.
        others = [s for s in streams if s.get('codec_type') != 'video']
        args += ['-map', f"0:{plan.encode_streams[0]}"]
        for index in plan.copy_streams:
            args += ['-map', f'0:{index}']
        args += ['-c:v', VIDEO_ENCODERS[task.video_codec]]
        bounds = RESOLUTIONS[task.resolution]
        if bounds:
            width, height = bounds
            args += ['-vf', f"scale=w='min({width},iw)':h='min({height},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"]
        if target_bitrate is not None:
            args += ['-b:v', str(target_bitrate)]
        else:
            crf = COMPRESSION_PROFILES.get(task.compression, task.crf)
            args += ['-crf', str(crf)]
            if task.video_codec == 'vp9':
                args += ['-b:v', '0']
        args += ['-c:a', 'copy', '-c:s', 'copy', '-c:t', 'copy']
    if task.kind in ('extract_audio', 'convert_audio'):
        muxer = AUDIO_ENCODERS[task.audio_format][1]
    else:
        muxer = VIDEO_CONTAINERS[task.container]
    args += ['-progress', 'pipe:1', '-nostats', '-f', muxer, str(partial)]
    return args


def estimate_target_bitrate(duration: float, target_mib: int, audio_bitrate: int = 192000) -> int:
    """Conservative first-pass target, never a guaranteed final byte size."""
    if duration <= 0 or not 1 <= target_mib <= 1048576 or audio_bitrate < 0:
        raise ValueError('Hedef boyut hesabı için geçersiz parametre.')
    total_bits_per_second = target_mib * 1024 * 1024 * 8 / duration
    video_bitrate = int(total_bits_per_second * 0.97 - audio_bitrate)
    if video_bitrate < 100000:
        raise ValueError('Hedef boyut mevcut süre ve ses için çok küçük.')
    return video_bitrate


def _assert_copy_compatible(container: str, streams: list[dict], remove_audio: bool = False):
    retained = [s for s in streams if not (remove_audio and s.get('codec_type') == 'audio')]
    reasons = _copy_incompatibilities(container, retained)
    if reasons:
        raise ValueError(' '.join(reasons))


class MediaTaskRunner:
    """Cancelable worker to invoke from the existing background queue, never UI main thread."""
    def __init__(self, ffmpeg: str = 'ffmpeg', ffprobe: str = 'ffprobe'):
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self.cancelled = threading.Event()
        self.current = None

    def cancel(self):
        self.cancelled.set()
        if self.current is not None:
            if hasattr(self.current, 'cancel'):
                self.current.cancel()
            elif self.current.poll() is None:
                self.current.terminate()

    def run(self, task: MediaTask, progress=lambda value, message, log: None, on_plan=None):
        if self.cancelled.is_set():
            raise Cancelled('İşlem başlatılmadan iptal edildi.')
        # Serialize even separate processes on the same intended output.
        with reserve_output(task.output, task.id):
            return self._run_reserved(task, progress, on_plan)

    def _run_reserved(self, task: MediaTask, progress, on_plan):
        if task.kind == 'transcribe':
            if on_plan is not None:
                on_plan(MediaPlan('ready', ('transcribe',)))
            from .transcription import TranscriptionRunner
            runner = TranscriptionRunner()
            self.current = runner
            if self.cancelled.is_set():
                runner.cancel()
            try:
                return runner.run(task, progress)
            finally:
                self.current = None
        if self.cancelled.is_set():
            raise Cancelled('İşlem başlatılmadan iptal edildi.')
        info = inspect_streams(task.source, self.ffprobe)
        plan = evaluate_media_plan(task, info['streams'])
        if on_plan is not None:
            on_plan(plan)
        if plan.status != 'ready':
            raise ValueError(' '.join(plan.reasons))
        source = task.source.resolve(strict=True)
        output = task.output.resolve()
        if output == source:
            raise ValueError('Kaynak dosyanın üzerine yazılamaz.')
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.exists():
            raise FileExistsError('Hedef dosya zaten mevcut; üzerine yazılmaz.')
        if task.kind in ('convert_audio', 'extract_audio'):
            suffix = '.' + task.audio_format
        else:
            suffix = '.' + task.container
        if output.suffix.lower() != suffix:
            raise ValueError(f'Hedef uzantısı {suffix} olmalı.')
        partial = output.with_name(output.stem + '.' + uuid.uuid4().hex[:12] + '.partial' + suffix)
        log = output.with_name(output.stem + '.' + uuid.uuid4().hex[:8] + '.log')
        duration = float(info.get('format', {}).get('duration') or 0)
        video_bitrate = None
        if task.kind == 'convert_video' and task.target_mib is not None:
            audio_bitrate = sum(int(s.get('bit_rate') or 192000) for s in info['streams'] if s.get('codec_type') == 'audio')
            video_bitrate = estimate_target_bitrate(duration, task.target_mib, audio_bitrate)
        cmd = make_command(task, info['streams'], self.ffmpeg, partial, video_bitrate, plan=plan)
        progress(0, 'Hazırlanıyor', str(log))
        try:
            with log.open('x', encoding='utf-8') as stream:
                stream.write(json.dumps(cmd, ensure_ascii=False) + '\n')
                stream.flush()
                with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=stream,
                                      text=True, encoding='utf-8', errors='replace',
                                      creationflags=FLAGS) as proc:
                    self.current = proc
                    def read_progress():
                        for line in proc.stdout:
                            key, _, value = line.partition('=')
                            if key == 'out_time_us' and duration > 0:
                                try:
                                    percent = min(99, max(0, int(int(value) / 1e6 / duration * 100)))
                                    progress(percent, 'İşleniyor', str(log))
                                except ValueError:
                                    pass
                    reader = threading.Thread(target=read_progress, daemon=True)
                    reader.start()
                    while proc.poll() is None:
                        if self.cancelled.wait(.1):
                            proc.terminate()
                            try:
                                proc.wait(timeout=3)
                            except subprocess.TimeoutExpired:
                                proc.kill()
                            break
                    proc.wait()
                    reader.join(timeout=3)
                    if self.cancelled.is_set():
                        raise Cancelled('İşlem iptal edildi.')
                    if proc.returncode != 0:
                        raise ValueError(f'FFmpeg başarısız ({proc.returncode}); günlük: {log}')
            progress(99, 'Doğrulanıyor', str(log))
            verified = inspect_streams(partial, self.ffprobe)
            result_streams = verified['streams']
            if not result_streams or partial.stat().st_size == 0:
                raise ValueError('İşlem geçerli çıktı üretmedi.')
            if task.kind in ('convert_audio', 'extract_audio') and not any(s.get('codec_type') == 'audio' for s in result_streams):
                raise ValueError('Çıktıda ses bulunamadı.')
            if task.kind == 'remove_audio' and any(s.get('codec_type') == 'audio' for s in result_streams):
                raise ValueError('Ses çıkarılmadan korunmuş.')
            if task.kind in ('remux', 'convert_video', 'remove_audio') and not any(s.get('codec_type') == 'video' for s in result_streams):
                raise ValueError('Çıktıda video bulunamadı.')
            if task.kind == 'convert_video' and not any(s.get('codec_name') == task.video_codec for s in result_streams if s.get('codec_type') == 'video'):
                raise ValueError('Çıktı video codec doğrulaması başarısız.')
            if task.kind == 'remux':
                original = [(s.get('codec_type'), s.get('codec_name')) for s in info['streams']]
                encoded = [(s.get('codec_type'), s.get('codec_name')) for s in result_streams]
                if original != encoded:
                    raise ValueError('Remux sırasında akışlar değişti.')
            if output.exists():
                raise FileExistsError('Çıktı adı işlem sırasında başka bir dosya tarafından kullanıldı.')
            # Atomic no-overwrite publication on same filesystem; protects existing files.
            os.link(partial, output)
            partial.unlink()
            progress(100, 'Tamamlandı', str(log))
            return output, log
        finally:
            self.current = None
            partial.unlink(missing_ok=True)
