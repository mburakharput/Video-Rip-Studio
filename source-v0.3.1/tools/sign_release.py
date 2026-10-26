"""Sign a reviewed Video Rip Studio Windows installer locally.

The private key must never be committed or uploaded.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nacl.signing import SigningKey
from video_rip_studio.signed_release import verify_release, TRUSTED_PUBLIC_KEY

def sign(installer, key_file, public_key_hex):
    setup = Path(installer).resolve(strict=True)
    match = re.fullmatch(r"VideoRipStudio-Setup-(\d+\.\d+\.\d+)\.exe",setup.name)
    if not match:
        raise ValueError("Unexpected installer name")
    version=match.group(1)
    if not re.fullmatch(r"[0-9a-f]{64}",public_key_hex):
        raise ValueError("Invalid publisher key")
    seed=Path(key_file).read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}",seed):
        raise ValueError("Invalid signing seed")
    signer=SigningKey(bytes.fromhex(seed))
    if signer.verify_key.encode().hex()!=public_key_hex:
        raise ValueError("Signing key does not match trusted public key")
    sha=hashlib.sha256()
    size=0
    with setup.open("rb") as src:
        while part:=src.read(1024*1024):
            size+=len(part)
            if size>2*1024**3:
                raise ValueError("Installer too large")
            sha.update(part)
    if not size:
        raise ValueError("Empty installer")
    record=dict(schema=1,app="VideoRipStudio",version=version,tag="v"+version,
                name=setup.name,sha256=sha.hexdigest(),size=size)
    manifest=json.dumps(record,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    signature=signer.sign(manifest).signature.hex()
    verify_release(public_key_hex,manifest,signature,version=version,name=setup.name,
                   sha256=sha.hexdigest(),size=size)
    m=setup.with_name(f"VideoRipStudio-{version}-manifest.json")
    sig=setup.with_name(m.name+".sig")
    with m.open("xb") as dest:
        dest.write(manifest)
    try:
        with sig.open("x",encoding="ascii") as dest:
            dest.write(signature+"\n")
    except BaseException:
        m.unlink(missing_ok=True)
        raise
    return m,sig

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--installer",required=True)
    parser.add_argument("--key-file",required=True)
    parser.add_argument("--public-key",default=TRUSTED_PUBLIC_KEY)
    a=parser.parse_args()
    for path in sign(a.installer,a.key_file,a.public_key):
        print(path)
