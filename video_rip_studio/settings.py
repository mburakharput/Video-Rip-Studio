"""Validated, portable settings. Never accepts arbitrary FFmpeg expressions."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path
from .profiles import PROFILES, GPU_PROFILES

@dataclass(frozen=True)
class ProcessingOptions:
    audio_tracks: str = 'all'
    audio_codec: str = 'copy'
    subtitles: bool = True
    denoise: str = 'none'
    sharpen: bool = False
    deinterlace: bool = False
    resolution: str = '720p'
    audio_stream_indices: tuple[int, ...] | None = None
    subtitle_stream_indices: tuple[int, ...] | None = None
    hdr_mode: str = 'reject'  # opt-in conversion; old positional arguments preserved

    def __post_init__(self):
        if self.audio_tracks not in ('all','first','none'):
            raise ValueError('Geçersiz ses seçimi.')
        if self.audio_codec not in ('copy','aac','opus'):
            raise ValueError('Geçersiz ses kodlayıcı.')
        if self.resolution not in ('source', '1080p', '720p', '480p'):
            raise ValueError('Geçersiz hedef çözünürlük.')
        if self.hdr_mode not in ('reject', 'sdr'):
            raise ValueError('Geçersiz HDR işleme seçeneği.')
        for name in ('audio_stream_indices', 'subtitle_stream_indices'):
            indexes = getattr(self, name)
            if indexes is not None:
                if not isinstance(indexes, (tuple, list)) or any(type(i) is not int or i < 0 or i > 4095 for i in indexes) or len(set(indexes)) != len(indexes):
                    raise ValueError('Geçersiz veya yinelenen akış indeksi.')
                object.__setattr__(self, name, tuple(indexes))
        if self.denoise not in ('none','light','medium'):
            raise ValueError('Geçersiz gürültü filtresi.')
        if any(type(x) is not bool for x in (self.subtitles,self.sharpen,self.deinterlace)):
            raise ValueError('Geçersiz filtre / altyazı değeri.')

    def filters(self, hdr=False):
        before = ['bwdif=mode=send_frame:parity=auto:deint=interlaced'] if self.deinterlace else []
        if hdr:
            if self.hdr_mode != 'sdr':
                raise ValueError('HDR kaynak için açıkça SDR ton eşleme seçilmelidir.')
            # zscale linearizes the HDR transfer; tonemap runs in float RGB.
            # Output is explicitly Rec.709 SDR, never incorrectly HDR-tagged.
            before.extend(['zscale=t=linear:npl=100', 'format=gbrpf32le',
                           'tonemap=mobius:desat=0',
                           'zscale=t=bt709:m=bt709:p=bt709:r=tv',
                           'format=yuv420p10le'])
        base = ["scale=w='trunc(iw*sar/2)*2':h=ih", 'setsar=1']
        bounds = {'1080p': (1920, 1080), '720p': (1280, 720), '480p': (854, 480)}
        if self.resolution in bounds:
            max_width, max_height = bounds[self.resolution]
            base.extend([f"scale=w='min({max_width},iw)':h='min({max_height},ih)':"
                         'force_original_aspect_ratio=decrease:force_divisible_by=2', 'setsar=1'])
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
    profile=next((p for p in (*PROFILES,*GPU_PROFILES) if p.encoder==data.get('encoder') and p.preset==data.get('preset')),None)
    quality=data.get('quality')
    if profile is None or type(quality) is not int or not 16<=quality<=35:
        raise ValueError('Ayar dosyasındaki profil / kalite geçersiz.')
    if type(data.get('automatic_cpu',False)) is not bool:
        raise ValueError('Geçersiz otomatik profil değeri.')
    options=ProcessingOptions(**data.get('processing',{}))
    return profile,quality,options,data.get('automatic_cpu',False)


# The old v1 HEVC preset format remains untouched. These are separate *media*
# presets, validated using the same MediaTask constructor as queue entries.
MEDIA_PROFILE_FIELDS = (
    'kind', 'container', 'video_codec', 'audio_format', 'audio_stream',
    'audio_bitrate_kbps', 'audio_channels', 'audio_sample_rate', 'crf',
    'compression', 'target_mib', 'resolution', 'language', 'subtitle_format',
)


def save_media_preset(path, name: str, task):
    from .media_tasks import MediaTask
    if not isinstance(task, MediaTask):
        raise ValueError('Medya profili görevi bekleniyor.')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or any(ord(x) < 32 for x in name):
        raise ValueError('Geçersiz profil adı.')
    # Never store a source filename, output path, model path or private digest.
    data = {'schema_version': 1, 'type': 'media_profile', 'name': name.strip(),
            'options': {key: getattr(task, key) for key in MEDIA_PROFILE_FIELDS}}
    output = Path(path)
    if output.exists():
        raise FileExistsError('Profil dosyası zaten var; üzerine yazılmaz.')
    with output.open('x', encoding='utf-8') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
    return output


def load_media_preset(path, capabilities=None):
    from .media_tasks import MediaTask
    source = Path(path)
    if source.stat().st_size > 65536:
        raise ValueError('Profil dosyası çok büyük.')
    data = json.loads(source.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('schema_version') != 1 or data.get('type') != 'media_profile':
        raise ValueError('Desteklenmeyen medya profili.')
    name, options = data.get('name'), data.get('options')
    if (not isinstance(name, str) or not 1 <= len(name) <= 80 or
            not isinstance(options, dict) or set(options) != set(MEDIA_PROFILE_FIELDS)):
        raise ValueError('Geçersiz medya profili alanları.')
    # Local model is selected at use time, never persisted in a shared profile.
    if options['kind'] == 'transcribe':
        raise ValueError('Whisper modeli seçimi gerektiren görevler profil olarak kaydedilemez.')
    task = MediaTask(Path('source'), Path('dest'), **options)
    if capabilities and task.kind == 'convert_video':
        # A preset may never silently downgrade an unavailable encoder.
        codec = capabilities.get(task.video_codec)
        if codec is not None and not codec.available:
            raise ValueError('Bu profilin gerektirdiği kodlayıcı kullanılamıyor: ' + codec.reason)
    return name, {key: getattr(task, key) for key in MEDIA_PROFILE_FIELDS}
