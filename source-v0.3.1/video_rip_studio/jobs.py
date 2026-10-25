"""Sequential jobs, cooperative cancellation and comparison artifacts."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import html
import json
import threading
import time
import uuid
from .core import Encoder, Cancelled, probe
from .settings import ProcessingOptions
from .profiles import Profile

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
    def __init__(self,tuning):
        self.tuning=tuning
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
        folder=Path(jobs[0].output)
        folder.mkdir(parents=True,exist_ok=True)
        report=folder/('kuyruk-'+uuid.uuid4().hex[:12]+'.json')
        records=[{'id':j.id,'source':str(j.source),'status':'pending',
                  'encoder':j.profile.encoder,'preset':j.profile.preset,'quality':j.quality,
                  'processing':asdict(j.options),'start':j.start,'length':j.length} for j in jobs]
        def save():
            report.write_text(json.dumps({'schema_version':1,'jobs':records},ensure_ascii=False,indent=2),encoding='utf-8')
        save()
        for index,job in enumerate(jobs):
            if self.cancelled.is_set():
                break
            record=records[index]
            started=time.perf_counter()
            record['status']='running'
            save()
            try:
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
                self.cancelled.set()
            except Exception as exc:
                record.update(status='failed',error=str(exc))
                if stop_on_error:
                    break
            finally:
                record['elapsed_seconds']=round(time.perf_counter()-started,3)
                with self.lock:
                    self.current=None
                save()
        return {'records':records,'report':str(report),'cancelled':self.cancelled.is_set()}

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
