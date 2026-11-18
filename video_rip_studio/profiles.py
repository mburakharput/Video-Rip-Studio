from dataclasses import dataclass

@dataclass(frozen=True)
class Profile:
    label: str
    preset: str
    crf: int
    encoder: str = 'libx265'

PROFILES = (
    Profile('720p · Dengeli / Medium · CRF 25', 'medium', 25),
    Profile('720p · Sıkıştırma / Slow · CRF 25', 'slow', 25),
    Profile('720p · Kalite / Slow · CRF 23', 'slow', 23),
    Profile('720p · Hafif / Fast · CRF 25', 'fast', 25),
)

GPU_PROFILE = Profile('720p · GPU hız / NVENC P5 · CQ 25', 'p5', 25, 'hevc_nvenc')

QSV_PROFILE = Profile('GPU hız / Intel QSV · kalite 25', 'qsv', 25, 'hevc_qsv')
AMF_PROFILE = Profile('GPU hız / AMD AMF · CQP 25', 'amf', 25, 'hevc_amf')
GPU_PROFILES = (GPU_PROFILE, QSV_PROFILE, AMF_PROFILE)
