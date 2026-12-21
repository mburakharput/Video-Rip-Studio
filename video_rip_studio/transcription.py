"""Opt-in, offline Whisper transcription for existing media-task queue.

This module never downloads models. User selects an existing CTranslate2 model
folder; loading happens only inside the explicitly started queue worker.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import threading
import uuid

from .core import Cancelled

FORMATS = frozenset({'srt', 'vtt', 'txt'})
LANGUAGES = frozenset({'auto', 'tr', 'en', 'de', 'fr', 'es', 'it', 'ar', 'ru', 'ja', 'ko'})


def verify_local_model(directory: Path, expected_sha256: str | None = None) -> Path:
    """Pre-existing local CTranslate2 model only; never pass remote model IDs."""
    folder = Path(directory).expanduser().resolve(strict=True)
    if not folder.is_dir() or not (folder / 'model.bin').is_file() or not (folder / 'config.json').is_file() or not (folder / 'tokenizer.json').is_file():
        raise ValueError('Yerel Whisper modeli bulunamadı (model.bin, config.json ve tokenizer.json gerekli).')
    if expected_sha256 is not None:
        if not re.fullmatch(r'[a-fA-F0-9]{64}', expected_sha256):
            raise ValueError('Model SHA-256 değeri geçersiz.')
        digest = hashlib.sha256()
        with (folder / 'model.bin').open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest().lower() != expected_sha256.lower():
            raise ValueError('Whisper model bütünlük denetimi başarısız (SHA-256).')
    return folder


def timestamp(seconds: float, *, vtt: bool = False) -> str:
    if not isinstance(seconds, (int, float)) or not 0 <= seconds < 3600000:
        raise ValueError('Geçersiz altyazı zaman damgası.')
    millis = round(seconds * 1000)
    hours, rem = divmod(millis, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f'{hours:02}:{minutes:02}:{secs:02}{"." if vtt else ","}{ms:03}'


def format_segments(segments, output_format: str) -> str:
    if output_format not in FORMATS:
        raise ValueError('Desteklenmeyen altyazı biçimi.')
    parts = ['WEBVTT\n\n'] if output_format == 'vtt' else []
    previous = 0.0
    for index, segment in enumerate(segments, 1):
        start = float(segment.start)
        end = float(segment.end)
        text = str(segment.text).strip().replace('\x00', '')
        if start < previous or end <= start or not text:
            raise ValueError('Geçersiz, boş veya sıralanmamış konuşma bölümü.')
        previous = end
        if output_format == 'txt':
            parts.append(text + '\n')
        elif output_format == 'srt':
            parts.append(f'{index}\n{timestamp(start)} --> {timestamp(end)}\n{text}\n\n')
        else:
            parts.append(f'{timestamp(start, vtt=True)} --> {timestamp(end, vtt=True)}\n{text}\n\n')
    return ''.join(parts)


class TranscriptionRunner:
    def __init__(self, model_loader=None):
        self.cancelled = threading.Event()
        self.model_loader = model_loader

    def cancel(self):
        self.cancelled.set()

    def run(self, task, progress=lambda value, message, log: None):
        """Run in QueueRunner background thread. Publish output atomically, no overwrite."""
        if self.cancelled.is_set():
            raise Cancelled('Altyazı üretimi iptal edildi.')
        model_dir = verify_local_model(task.model_dir, task.model_sha256)
        source = Path(task.source).resolve(strict=True)
        output = Path(task.output).resolve()
        if output == source:
            raise ValueError('Kaynak dosyanın üzerine yazılamaz.')
        if output.suffix.lower() != '.' + task.subtitle_format:
            raise ValueError('Altyazı çıktı uzantısı uyuşmuyor.')
        if output.exists():
            raise FileExistsError('Çıktı dosyası zaten mevcut.')
        output.parent.mkdir(parents=True, exist_ok=True)
        partial = output.with_name(output.name + '.' + uuid.uuid4().hex[:12] + '.partial')
        log = output.with_name(output.stem + '.' + uuid.uuid4().hex[:8] + '.log')
        segments_list = []
        try:
            progress(0, 'Yerel model doğrulandı', str(log))
            if self.model_loader is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise RuntimeError('faster-whisper kurulu değil; isteğe bağlı bağımlılığı kurun.') from exc
                # Absolute local folder and local_files_only prohibit model downloads.
                model = WhisperModel(str(model_dir), device='cpu', compute_type='int8', local_files_only=True)
            else:
                model = self.model_loader(model_dir)
            if self.cancelled.is_set():
                raise Cancelled('Altyazı üretimi iptal edildi.')
            language = None if task.language == 'auto' else task.language
            segments, info = model.transcribe(str(source), language=language,
                                             vad_filter=True, beam_size=5,
                                             condition_on_previous_text=False)
            duration = float(getattr(info, 'duration', 0) or 0)
            for segment in segments:
                if self.cancelled.is_set():
                    raise Cancelled('Altyazı üretimi iptal edildi.')
                segments_list.append(segment)
                if duration > 0:
                    progress(min(99, int(float(segment.end) / duration * 100)), 'Konuşma çözümleniyor', str(log))
            if self.cancelled.is_set():
                raise Cancelled('Altyazı üretimi iptal edildi.')
            if not segments_list:
                raise ValueError('Konuşma algılanamadı; boş altyazı üretilmedi.')
            data = format_segments(segments_list, task.subtitle_format)
            with partial.open('x', encoding='utf-8', newline='\n') as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if output.exists():
                raise FileExistsError('Çıktı dosyası işlem sırasında oluşturuldu.')
            os.link(partial, output)
            partial.unlink()
            log.write_text('Yerel model kullanıldı; model indirilmedi.\n'
                           f'Kaynak: {source.name}\nÇıktı: {output.name}\n'
                           f'Bölüm sayısı: {len(segments_list)}\n', encoding='utf-8')
            progress(100, 'Tamamlandı', str(log))
            return output, log
        finally:
            partial.unlink(missing_ok=True)
