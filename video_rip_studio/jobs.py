"""Sequential jobs, cooperative cancellation and comparison artifacts."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import html
import json
import math
import threading
import time
import uuid
from .core import Encoder, Cancelled, probe
from .media_tasks import MediaTask, MediaTaskRunner, classify_media_error
from .settings import ProcessingOptions
from .profiles import Profile, PROFILES, GPU_PROFILE

@dataclass(frozen=True)
class Job:
    source: Path
    output: Path
    ffmpeg: str
    ffprobe: str
    profile: Profile
    quality: int
    options: ProcessingOptions = field(default_factory=ProcessingOptions)
    start: float | None = None
    length: float | None = None
    id: str = field(default_factory=lambda:uuid.uuid4().hex)

class QueueRunner:
    def __init__(self,tuning,ffmpeg='ffmpeg',ffprobe='ffprobe'):
        self.tuning=tuning
        self.ffmpeg=ffmpeg
        self.ffprobe=ffprobe
        self.cancelled=threading.Event()
        self.lock=threading.Lock()
        self.current=None

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            if self.current:
                self.current.cancel()

    def run(self,jobs,progress=lambda *a:None,stop_on_error=False):
        if not jobs:
            raise ValueError('Kuyruk boş.')
        if not all(isinstance(j, (Job, MediaTask)) for j in jobs):
            raise ValueError('Bilinmeyen görev türü.')
        media_mode = any(isinstance(j, MediaTask) for j in jobs)
        folder=Path(jobs[0].output).parent if isinstance(jobs[0], MediaTask) else Path(jobs[0].output)
        folder.mkdir(parents=True,exist_ok=True)
        report=folder/('kuyruk-'+uuid.uuid4().hex[:12]+'.json')
        records = []
        for j in jobs:
            if isinstance(j, MediaTask):
                records.append(dict(id=j.id, source=str(j.source), output=str(j.output),
                                    kind=j.kind, container=j.container,
                                    video_codec=j.video_codec, audio_format=j.audio_format,
                                    audio_stream=j.audio_stream, crf=j.crf,
                                    audio_bitrate_kbps=j.audio_bitrate_kbps,
                                    audio_channels=j.audio_channels, audio_sample_rate=j.audio_sample_rate,
                                    compression=j.compression, target_mib=j.target_mib,
                                    resolution=j.resolution,
                                    model_dir=j.model_dir, model_sha256=j.model_sha256,
                                    language=j.language, subtitle_format=j.subtitle_format,
                                    status='pending', source_size=j.source.stat().st_size,
                                    source_mtime_ns=j.source.stat().st_mtime_ns))
            else:
                records.append({'id':j.id,'source':str(j.source),'status':'pending',
                                'encoder':j.profile.encoder,'preset':j.profile.preset,'quality':j.quality,
                                'output_dir':str(j.output),
                                'processing':asdict(j.options),'start':j.start,'length':j.length})
        def save():
            # Atomic replacement prevents a power loss leaving a truncated queue record.
            temporary = report.with_suffix('.json.tmp')
            try:
                with temporary.open('x', encoding='utf-8') as stream:
                    json.dump({'schema_version':2 if media_mode else 1,'jobs':records},stream,ensure_ascii=False,indent=2)
                    stream.flush()
                    import os
                    os.fsync(stream.fileno())
                temporary.replace(report)
            finally:
                temporary.unlink(missing_ok=True)
        save()
        for index,job in enumerate(jobs):
            if self.cancelled.is_set():
                break
            record=records[index]
            started=time.perf_counter()
            record['status']='running'
            record['started_at'] = time.time()
            save()
            try:
                if isinstance(job, MediaTask):
                    if (job.source.stat().st_size != record['source_size'] or
                            job.source.stat().st_mtime_ns != record['source_mtime_ns']):
                        raise ValueError('Kaynak dosya kuyruğa eklenmesinden beri değişti.')
                    executor = MediaTaskRunner(self.ffmpeg, self.ffprobe)
                    with self.lock:
                        self.current = executor
                        if self.cancelled.is_set():
                            executor.cancel()
                    def notify(value, message, log):
                        stage = {'Hazırlanıyor':'preparing', 'İşleniyor':'processing', 'Doğrulanıyor':'verifying', 'Tamamlandı':'completed'}.get(message, 'processing')
                        record['stage'] = stage
                        record['percent'] = value
                        progress(value, f'İş {index+1}/{len(jobs)} • {message}', log)
                    def record_plan(plan):
                        record['plan'] = asdict(plan)
                        save()
                    target, log = executor.run(job, notify, on_plan=record_plan)
                    record.update(status='completed', stage='completed', percent=100, output=str(target), log=str(log), bytes=target.stat().st_size)
                    continue
                media=probe(job.source,job.ffprobe)
                encoder=Encoder(self.tuning,job.options)
                with self.lock:
                    self.current=encoder
                    if self.cancelled.is_set():
                        encoder.cancel()
                def notify(value,text,log):
                    progress(value,f'İş {index+1}/{len(jobs)} • {text}',log)
                target,log=encoder.encode(media,job.output,job.ffmpeg,job.ffprobe,job.profile,
                    job.quality,job.start,job.length,notify)
                record.update(status='completed',output=str(target),log=str(log),bytes=target.stat().st_size,
                              encoded_seconds=media.duration if job.start is None else min(job.length,media.duration-job.start))
            except Cancelled as exc:
                record.update(status='cancelled',error=str(exc))
                if isinstance(job, MediaTask):
                    record['error_info'] = classify_media_error(exc, record.get('stage', 'preparing'))
                self.cancelled.set()
            except Exception as exc:
                record.update(status='failed',error=str(exc))
                if isinstance(job, MediaTask):
                    record['error_info'] = classify_media_error(exc, record.get('stage', 'preparing'))
                if stop_on_error:
                    break
            finally:
                record['elapsed_seconds']=round(time.perf_counter()-started,3)
                record['finished_at']=time.time()
                with self.lock:
                    self.current=None
                save()
        return {'records':records,'report':str(report),'cancelled':self.cancelled.is_set()}

def recover_queue_report(path, ffmpeg, ffprobe):
    """Recover unfinished jobs from a local queue report, without executing them.

    Completed jobs are never queued again. Jobs interrupted during encoding are
    restored as *pending* and require a fresh, explicit Start click in the UI.
    """
    path = Path(path)
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Kuyruk raporu çok büyük.')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('schema_version') not in (1, 2):
        raise ValueError('Desteklenmeyen kuyruk raporu.')
    media_mode = data['schema_version'] == 2
    records = data.get('jobs')
    if not isinstance(records, list) or len(records) > 1000:
        raise ValueError('Geçersiz kuyruk listesi.')
    recovered = []
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError('Geçersiz kuyruk kaydı.')
        status = record.get('status')
        if status not in ('completed','pending','running','failed','cancelled'):
            raise ValueError('Bilinmeyen kuyruk durumu.')
        if status == 'completed':
            continue
        identifier = record.get('id')
        if (not isinstance(identifier, str) or not identifier.isascii()
                or not 1 <= len(identifier) <= 64 or not identifier.isalnum()
                or identifier in seen):
            raise ValueError('Geçersiz veya yinelenmiş iş kimliği.')
        seen.add(identifier)
        source = record.get('source')
        if not isinstance(source, str) or not source or not Path(source).is_file():
            raise ValueError('Kaynak video bulunamadı: ' + str(source))
        if media_mode and 'kind' in record:
            if (type(record.get('source_size')) is not int or
                    type(record.get('source_mtime_ns')) is not int or
                    Path(source).stat().st_size != record['source_size'] or
                    Path(source).stat().st_mtime_ns != record['source_mtime_ns']):
                raise ValueError('Kurtarılacak kaynak dosya değişmiş.')
            output = record.get('output')
            if not isinstance(output, str) or not output:
                raise ValueError('Geçersiz çıktı yolu.')
            recovered.append(MediaTask(
                source=Path(source), output=Path(output), kind=record.get('kind'),
                container=record.get('container'), video_codec=record.get('video_codec'),
                audio_format=record.get('audio_format'), audio_stream=record.get('audio_stream'),
                audio_bitrate_kbps=record.get('audio_bitrate_kbps'),
                audio_channels=record.get('audio_channels'),
                audio_sample_rate=record.get('audio_sample_rate'),
                crf=record.get('crf', 23), compression=record.get('compression'),
                target_mib=record.get('target_mib'), resolution=record.get('resolution', 'source'),
                model_dir=record.get('model_dir'), model_sha256=record.get('model_sha256'),
                language=record.get('language', 'auto'), subtitle_format=record.get('subtitle_format', 'srt'),
                id=identifier))
            continue
        profile = next((p for p in (*PROFILES, GPU_PROFILE)
                        if p.encoder == record.get('encoder') and p.preset == record.get('preset')),None)
        quality = record.get('quality')
        if profile is None or type(quality) is not int or not 16 <= quality <= 35:
            raise ValueError('Kuyruk profili veya kalite değeri geçersiz.')
        options = record.get('processing')
        if not isinstance(options, dict):
            raise ValueError('Kuyruk ayarları geçersiz.')
        settings = ProcessingOptions(**options)
        output_dir = record.get('output_dir', str(path.parent))
        if not isinstance(output_dir, str) or not output_dir:
            raise ValueError('Kuyruk çıktı klasörü geçersiz.')
        start, length = record.get('start'), record.get('length')
        if start is not None and (type(start) not in (int,float) or start < 0
                                  or not math.isfinite(start) or type(length) not in (int,float)
                                  or not math.isfinite(length) or length <= 0):
            raise ValueError('Kuyruk kesit süresi geçersiz.')
        if start is None and length is not None:
            raise ValueError('Kesit uzunluğu başlangıç olmadan kullanılamaz.')
        recovered.append(Job(source=Path(source),output=Path(output_dir),
                             ffmpeg=ffmpeg,ffprobe=ffprobe,profile=profile,
                             quality=quality,options=settings,start=start,
                             length=length,id=identifier))
    return recovered


def comparison_report(result):
    """Size/speed comparison only: no unmeasured visual-quality claims."""
    report=Path(result['report']).with_suffix('.html')
    rows=[]
    for r in result['records']:
        quality=('CRF' if r['encoder']=='libx265' else 'CQ')+' '+str(r['quality'])
        link=('<a href="'+html.escape(Path(r['output']).absolute().as_uri(),quote=True)+'">Videoyu aç</a>') if r.get('output') else html.escape(r.get('error','Bekliyor'))
        size=f"{r['bytes']/1024**2:.2f} MiB" if 'bytes' in r else '—'
        speed=f"{r['encoded_seconds']/max(.001,r['elapsed_seconds']):.2f}×" if 'encoded_seconds' in r else '—'
        rows.append('<tr>'+''.join('<td>'+x+'</td>' for x in (
            html.escape(r['encoder']+' / '+r['preset']),quality,html.escape(r['status']),
            size,str(r.get('elapsed_seconds','—'))+' sn',speed,link))+'</tr>')
    first=result['records'][0]
    text='''<!doctype html><html lang="tr"><meta charset="utf-8"><title>Video Rip Studio karşılaştırması</title>
<style>body{font:16px Segoe UI,sans-serif;background:#101721;color:#e6edf7;padding:32px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #405068;padding:12px;text-align:left}a{color:#69d6bd}p{max-width:1000px;line-height:1.6}</style>
<h1>Video Rip Studio • Kesit karşılaştırması</h1>
<p>Aynı kaynak, aynı başlangıç ve süre, aynı ses / filtre ayarları kullanıldı.
CRF ve CQ aynı ölçek değildir. Bu rapor dosya boyutunu ve toplam işlem süresini ölçer;
görsel kalite puanı hesaplamaz. Videoları izleyerek karar verin.
Kısa kesit hızı uzun video hızının garantisi değildir. İptal / hatalı işler sonuç tablosunda gösterilir.</p>'''
    text+='<p>Kaynak: '+html.escape(first['source'])+'<br>Başlangıç: '+str(first['start'])+' sn • süre: '+str(first['length'])+' sn</p>'
    text+='<table><tr><th>Kodlayıcı / profil</th><th>Kalite ayarı</th><th>Durum</th><th>Boyut</th><th>İşlem süresi</th><th>Gerçek zaman oranı</th><th>Çıktı</th></tr>'+''.join(rows)+'</table></html>'
    report.write_text(text,encoding='utf-8')
    return str(report)
