"""Copy unmodified installed tools and their notices into a portable folder."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys

def bundle(destination):
    target=Path(destination).absolute()
    target.mkdir(parents=True,exist_ok=True)
    manifest={'provider':'https://www.gyan.dev/ffmpeg/builds/','files':{}}
    source_root=None
    for name in ('ffmpeg','ffprobe'):
        found=shutil.which(name)
        if not found:
            raise RuntimeError(name+' PATH üzerinde bulunamadı.')
        source=Path(found).resolve()
        source_root=source.parent.parent
        output=target/(name+'.exe')
        if source.absolute() != output.absolute():
            shutil.copy2(source,output)
        manifest['files'][output.name]=hashlib.sha256(output.read_bytes()).hexdigest()
    for name in ('LICENSE','README.txt'):
        source=source_root/name
        if not source.is_file():
            raise RuntimeError('FFmpeg derleme lisansı / README bulunamadı: '+str(source))
        shutil.copy2(source,target/name)
    version=subprocess.run([str(target/'ffmpeg.exe'),'-version'],capture_output=True,
        text=True,encoding='utf-8',errors='replace',check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    (target/'BUILD.txt').write_text(version.stdout,encoding='utf-8')
    (target/'MANIFEST.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (target/'SOURCE-NOTICE.txt').write_text(
        'FFmpeg / ffprobe are separate, unmodified Gyan full-build executables.\n'
        'This build enables GPL version 3 components. See LICENSE and README.txt.\n'
        'Build provider, release archives and exact source references:\n'
        'https://www.gyan.dev/ffmpeg/builds/\n'
        'FFmpeg 9.0.2 source revision: https://github.com/FFmpeg/FFmpeg/commit/946fcce07b\n'
        'FFmpeg releases: https://ffmpeg.org/releases/\n'
        'Dependency source/build recipes: https://github.com/m-ab-s/media-autobuild_suite\n'
        'The Python application license does not replace third-party component licenses.\n',encoding='utf-8')
    print('Bundled tools:',target)

if __name__=='__main__':
    bundle(sys.argv[1] if len(sys.argv)>1 else Path(__file__).resolve().parent.parent/'ffmpeg')
