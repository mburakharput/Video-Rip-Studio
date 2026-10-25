"""Runtime encoder checks. Advertising an encoder is not proof it works."""
from dataclasses import dataclass
import subprocess
from .core import FLAGS

@dataclass(frozen=True)
class GPUCapability:
    available: bool
    reason: str

def nvenc_options(quality):
    return ['-c:v','hevc_nvenc','-preset','p5','-tune','hq','-rc','vbr',
            '-cq',str(quality),'-b:v','0','-pix_fmt','p010le','-profile:v','main10']

def check_nvenc(ffmpeg):
    try:
        result = subprocess.run([ffmpeg,'-hide_banner','-v','error','-f','lavfi','-i',
            'testsrc2=size=320x180:rate=24','-frames:v','4','-an'] + nvenc_options(25) +
            ['-f','null','-'],capture_output=True,text=True,encoding='utf-8',errors='replace',
            timeout=20,creationflags=FLAGS)
        if result.returncode == 0:
            return GPUCapability(True,'NVIDIA HEVC 10-bit kısa kodlama testi başarılı.')
        return GPUCapability(False,'NVENC kullanılamıyor: ' + (result.stderr.strip()[-700:] or 'Kodlama testi başarısız.'))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return GPUCapability(False,'NVENC testi tamamlanamadı: ' + str(exc))
