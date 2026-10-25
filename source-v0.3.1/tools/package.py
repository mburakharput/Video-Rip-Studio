"""Package current build, source and installed runtime notices with separately bundled FFmpeg tools."""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import shutil
import sys
import zipfile

root = Path(__file__).resolve().parent.parent
delivery = root/'delivery'
app = delivery/'VideoRipStudio'
result = json.loads((delivery/'packaged-test-final'/'self-test.json').read_text(encoding='utf-8'))
if result.get('status') != 'PASS' or result.get('version') != '0.3.1':
    raise RuntimeError('Packaged EXE self-test must pass before delivery.')
if not (app/'ffmpeg'/'ffmpeg.exe').is_file() or not (app/'ffmpeg'/'LICENSE').is_file():
    raise RuntimeError('Bundled FFmpeg and license are required.')
if str(app/'ffmpeg') not in result.get('ffmpeg',''):
    raise RuntimeError('Self-test must use bundled FFmpeg.')
for name in ('KULLANIM.md','THIRD_PARTY.md','LICENSE','ROADMAP.md','TEST_SONUCLARI.md','YAKLASIMLAR.md'):
    shutil.copy2(root/name, app/name)
notices = app/'THIRD_PARTY_LICENSES'
notices.mkdir(exist_ok=True)
shutil.copy2(Path(sys.base_prefix)/'LICENSE.txt',notices/'Python-LICENSE.txt')
for name in ('PySide6','PySide6_Essentials','shiboken6','pyinstaller','PyNaCl','cffi','pycparser'):
    dist = importlib.metadata.distribution(name)
    target = notices/name
    target.mkdir(exist_ok=True)
    (target/'METADATA.txt').write_text(dist.read_text('METADATA') or '',encoding='utf-8')
    for item in dist.files or []:
        if 'licenses' in item.parts:
            src=Path(dist.locate_file(item))
            if src.is_file():
                shutil.copy2(src,target/src.name)

def archive(path, files, base):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for file in files:
            if file.is_file() and '__pycache__' not in file.parts:
                z.write(file,file.relative_to(base))
archive(delivery/'Video-Rip-Studio-v0.3.1-Windows.zip', app.rglob('*'), delivery)
sources=[]
for folder in ('video_rip_studio','tests','tools'):
    sources.extend((root/folder).rglob('*.py'))
sources += [root/name for name in ('run_studio.py','requirements.txt','KULLANIM.md','THIRD_PARTY.md','LICENSE','ROADMAP.md','.gitignore','tools/build.ps1','VideoRipStudio.spec','installer/VideoRipStudio.iss','release/README-public.md','TEST_SONUCLARI.md','YAKLASIMLAR.md','RELEASE_SIGNING.md')]
archive(delivery/'Video-Rip-Studio-v0.3.1-Kaynak.zip',sources,root)
checksums = []
for p in sorted(delivery.glob('*.zip')):
    checksums.append(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name)
(delivery/'SHA256SUMS.txt').write_text('\n'.join(checksums)+'\n',encoding='utf-8')
print('\n'.join(f'{p.name}: {p.stat().st_size/1024**2:.1f} MB' for p in delivery.glob('*.zip')))
