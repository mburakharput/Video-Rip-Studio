"""Offline verification of a signed Video Rip Studio installer before publication."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from video_rip_studio.signed_release import verify_release, ReleaseSignatureError, TRUSTED_PUBLIC_KEY

def verify_package(installer, manifest, signature, public_key):
    setup=Path(installer)
    matched=re.fullmatch(r"VideoRipStudio-Setup-(\d+\.\d+\.\d+)\.exe",setup.name)
    if not matched or not setup.is_file():
        raise ReleaseSignatureError("Unexpected release installer")
    version=matched.group(1)
    size=setup.stat().st_size
    digest=hashlib.sha256()
    with setup.open("rb") as stream:
        while part:=stream.read(1024*1024):
            digest.update(part)
    raw=Path(manifest).read_bytes()
    record=json.loads(raw.decode("ascii"))
    if not isinstance(record,dict):
        raise ReleaseSignatureError("Invalid release manifest")
    return verify_release(public_key,raw,Path(signature).read_text(encoding="ascii"),
                          version=version,name=setup.name,size=size,sha256=digest.hexdigest())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--installer",required=True)
    p.add_argument("--manifest",required=True)
    p.add_argument("--signature",required=True)
    p.add_argument("--public-key",default=TRUSTED_PUBLIC_KEY)
    a=p.parse_args()
    verify_package(a.installer,a.manifest,a.signature,a.public_key)
    print("Signed installer verification: PASS")
