"""Offline preflight for a Video Rip Studio release bundle.

This tool never signs a manifest. The signing key lives in the authorized
publisher's separate secret store. It verifies with the product's pinned key.
"""
from __future__ import annotations
import argparse
import hashlib
from pathlib import Path
import sys

from video_rip_studio.secure_update import (REPOSITORY, TAG_PREFIX, MANIFEST_NAME,
                                            SIGNATURE_NAME, verify_manifest)
from video_rip_studio.updater import trusted_public_key


def validate_local_release(installer: Path, manifest: Path, signature: Path, version: str,
                           trusted_key: bytes):
    installer, manifest, signature = map(Path, (installer, manifest, signature))
    if manifest.name != MANIFEST_NAME or signature.name != SIGNATURE_NAME:
        raise ValueError('Yayın manifesti veya imza dosyası beklenen adda değil.')
    if not installer.is_file() or not manifest.is_file() or not signature.is_file():
        raise ValueError('Yayın dosyaları eksik.')
    if installer.is_symlink() or manifest.is_symlink() or signature.is_symlink():
        raise ValueError('Yayın dosyaları simgesel bağlantı olamaz.')
    tag = TAG_PREFIX + version
    names = (installer.name, MANIFEST_NAME, SIGNATURE_NAME)
    assets = [{'name':name,
               'browser_download_url':f'https://github.com/{REPOSITORY}/releases/download/{tag}/{name}'}
              for name in names]
    details = verify_manifest({'tag_name':tag,'assets':assets},
                              manifest.read_bytes(),signature.read_bytes(),trusted_key)
    if details['version'] != version or details['name'] != installer.name:
        raise ValueError('Kurulum dosyası veya sürüm imzalı manifestle uyuşmuyor.')
    actual_size = installer.stat().st_size
    if actual_size != details['size']:
        raise ValueError('Kurulum dosyasının boyutu imzalı manifestle uyuşmuyor.')
    digest = hashlib.sha256()
    with installer.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != details['sha256']:
        raise ValueError('Kurulum dosyasının SHA-256 değeri imzalı manifestle uyuşmuyor.')
    return details


def main():
    parser = argparse.ArgumentParser(description='Verify offline Video Rip Studio release inputs')
    parser.add_argument('--installer',required=True,type=Path)
    parser.add_argument('--manifest',required=True,type=Path)
    parser.add_argument('--signature',required=True,type=Path)
    parser.add_argument('--version',required=True)
    args = parser.parse_args()
    try:
        details = validate_local_release(args.installer,args.manifest,args.signature,
                                         args.version,trusted_public_key())
        print('Verified signed release:',details['tag'],details['name'])
        return 0
    except (ValueError,OSError) as exc:
        print('REJECTED:',str(exc),file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
