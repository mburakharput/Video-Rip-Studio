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


# Actual test encoding is required: listing FFmpeg encoders is insufficient.
GPU_ENCODERS = ('hevc_nvenc', 'hevc_qsv', 'hevc_amf')

def qsv_options(quality):
    return ['-c:v', 'hevc_qsv', '-global_quality:v', str(quality),
            '-pix_fmt', 'p010le', '-profile:v', 'main10']

def amf_options(quality):
    return ['-c:v', 'hevc_amf', '-usage', 'transcoding', '-quality', 'quality',
            '-rc', 'cqp', '-qp_i', str(quality), '-qp_p', str(quality),
            '-pix_fmt', 'p010le', '-profile:v', 'main10']

def gpu_options(encoder, quality):
    if type(quality) is not int or not 16 <= quality <= 35:
        raise ValueError('Geçersiz GPU kalite değeri.')
    if encoder == 'hevc_nvenc':
        return nvenc_options(quality)
    if encoder == 'hevc_qsv':
        return qsv_options(quality)
    if encoder == 'hevc_amf':
        return amf_options(quality)
    raise ValueError('Desteklenmeyen GPU kodlayıcı.')

def check_gpu_encoder(ffmpeg, encoder):
    if encoder not in GPU_ENCODERS:
        raise ValueError('Desteklenmeyen GPU kodlayıcı.')
    labels = {'hevc_nvenc': 'NVIDIA NVENC', 'hevc_qsv': 'Intel QSV', 'hevc_amf': 'AMD AMF'}
    try:
        args = [ffmpeg, '-hide_banner', '-v', 'error', '-f', 'lavfi', '-i',
                'testsrc2=size=320x180:rate=24', '-frames:v', '4', '-an']
        args += gpu_options(encoder, 25) + ['-f', 'null', '-']
        result = subprocess.run(args, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=20,
                                creationflags=FLAGS)
        if result.returncode == 0:
            return GPUCapability(True, labels[encoder] + ' HEVC 10-bit kodlama testi başarılı.')
        return GPUCapability(False, labels[encoder] + ' kullanılamıyor: ' +
                             (result.stderr.strip()[-700:] or 'Kodlama testi başarısız.'))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return GPUCapability(False, labels[encoder] + ' testi tamamlanamadı: ' + str(exc))
