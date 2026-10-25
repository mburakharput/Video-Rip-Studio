"""Validated, portable settings. Never accepts arbitrary FFmpeg expressions."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path
from .profiles import PROFILES, GPU_PROFILE

@dataclass(frozen=True)
class ProcessingOptions:
    audio_tracks: str = 'all'
    audio_codec: str = 'copy'
    subtitles: bool = True
    denoise: str = 'none'
    sharpen: bool = False
    deinterlace: bool = False

    def __post_init__(self):
        if self.audio_tracks not in ('all','first','none'):
            raise ValueError('Geçersiz ses seçimi.')
        if self.audio_codec not in ('copy','aac','opus'):
            raise ValueError('Geçersiz ses kodlayıcı.')
        if self.denoise not in ('none','light','medium'):
            raise ValueError('Geçersiz gürültü filtresi.')
        if any(type(x) is not bool for x in (self.subtitles,self.sharpen,self.deinterlace)):
            raise ValueError('Geçersiz filtre / altyazı değeri.')

    def filters(self):
        before = ['bwdif=mode=send_frame:parity=auto:deint=interlaced'] if self.deinterlace else []
        base = ["scale=w='trunc(iw*sar/2)*2':h=ih", 'setsar=1',
                "scale=w='min(1280,iw)':h='min(720,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",'setsar=1']
        after = []
        if self.denoise != 'none':
            after.append('hqdn3d=1.5:1.5:3:3' if self.denoise == 'light' else 'hqdn3d=3:3:4.5:4.5')
        if self.sharpen:
            after.append('unsharp=5:5:0.4:5:5:0')
        return ','.join(before+base+after)

def save_preset(path, profile, quality, options, automatic=False):
    if type(quality) is not int or not 16 <= quality <= 35:
        raise ValueError('Kalite aralık dışında.')
    data={'schema_version':1,'encoder':profile.encoder,'preset':profile.preset,
          'quality':quality,'automatic_cpu':bool(automatic),'processing':asdict(options)}
    Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def load_preset(path):
    path=Path(path)
    if path.stat().st_size>65536:
        raise ValueError('Ayar dosyası çok büyük.')
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data,dict):
        raise ValueError('Ayar dosyası bir JSON nesnesi olmalı.')
    if data.get('schema_version')!=1:
        raise ValueError('Desteklenmeyen ayar sürümü.')
    profile=next((p for p in (*PROFILES,GPU_PROFILE) if p.encoder==data.get('encoder') and p.preset==data.get('preset')),None)
    quality=data.get('quality')
    if profile is None or type(quality) is not int or not 16<=quality<=35:
        raise ValueError('Ayar dosyasındaki profil / kalite geçersiz.')
    if type(data.get('automatic_cpu',False)) is not bool:
        raise ValueError('Geçersiz otomatik profil değeri.')
    options=ProcessingOptions(**data.get('processing',{}))
    return profile,quality,options,data.get('automatic_cpu',False)
