"""Fail-closed verification and download of a signed installer release.

Signing contract: UTF-8 JSON manifest bytes are signed directly with Ed25519;
`release-manifest.json.sig` contains base64-encoded detached signature.
The public key must come from an independently trusted application distribution,
never from the release that is being verified.
"""
from __future__ import annotations
import base64
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

REPOSITORY = 'mburakharput/uygulama-guncellemeleri'
TAG_PREFIX = 'VideoRipStudio-v'
APP_ID = 'VideoRipStudio'
MANIFEST_NAME = 'release-manifest.json'
SIGNATURE_NAME = MANIFEST_NAME + '.sig'
MAX_MANIFEST_BYTES = 64 * 1024
MAX_INSTALLER_BYTES = 4 * 1024 * 1024 * 1024

class UpdateSecurityError(ValueError):
    pass


def _safe_name(value):
    if (not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._ -]{0,190}\.exe', value, re.ASCII)
            or '..' in value or '/' in value or '\\' in value or ':' in value):
        raise UpdateSecurityError('Manifestteki kurulum dosyası adı güvenli değil.')
    return value


def _single_asset(release, name):
    assets = release.get('assets', ())
    if not isinstance(assets, list):
        raise UpdateSecurityError('GitHub yayın varlıkları geçersiz.')
    matches = [a for a in assets if isinstance(a, dict) and a.get('name') == name]
    if len(matches) != 1:
        raise UpdateSecurityError('Beklenen yayın varlığı tekil değil: ' + name)
    a = matches[0]
    url = a.get('browser_download_url')
    expected = f'https://github.com/{REPOSITORY}/releases/download/{release["tag_name"]}/{name}'
    if url != expected:
        raise UpdateSecurityError('Beklenmeyen GitHub indirme bağlantısı.')
    return url


def verify_manifest(release, raw_manifest: bytes, signature_b64: bytes, trusted_public_key: bytes):
    """Return verified installer details only after Ed25519 and metadata checks."""
    if not isinstance(raw_manifest, bytes) or len(raw_manifest) > MAX_MANIFEST_BYTES:
        raise UpdateSecurityError('Manifest boyutu geçersiz.')
    if not isinstance(trusted_public_key, bytes) or len(trusted_public_key) != 32:
        raise UpdateSecurityError('Uygulamada geçerli güvenilir Ed25519 açık anahtarı bulunmuyor.')
    try:
        signature = base64.b64decode(signature_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(trusted_public_key).verify(signature, raw_manifest)
    except Exception as exc:
        raise UpdateSecurityError('Yayın manifesti imzası geçersiz.') from exc
    try:
        data = json.loads(raw_manifest)
    except (UnicodeError, ValueError) as exc:
        raise UpdateSecurityError('Yayın manifesti JSON değil.') from exc
    if not isinstance(data, dict):
        raise UpdateSecurityError('Manifest nesne olmalı.')
    tag = release.get('tag_name')
    version = data.get('version')
    if not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+',version):
        raise UpdateSecurityError('Geçersiz sürüm.')
    if data.get('app_id') != APP_ID or data.get('tag') != TAG_PREFIX + version or tag != data['tag']:
        raise UpdateSecurityError('Uygulama kimliği, sürüm veya GitHub etiketi eşleşmiyor.')
    if release.get('draft') or release.get('prerelease'):
        raise UpdateSecurityError('Taslak / ön sürüm indirilemez.')
    name = _safe_name(data.get('name'))
    size = data.get('size')
    sha256 = data.get('sha256')
    if type(size) is not int or not 0 < size <= MAX_INSTALLER_BYTES:
        raise UpdateSecurityError('Manifest dosya boyutu geçersiz.')
    if not isinstance(sha256, str) or not re.fullmatch('[a-fA-F0-9]{64}', sha256):
        raise UpdateSecurityError('Manifest SHA-256 değeri geçersiz.')
    url = _single_asset(release, name)
    return {'version':version, 'tag':tag, 'name':name, 'size':size, 'sha256':sha256.lower(), 'url':url}


def _read_limited(url, max_bytes, opener=urlopen):
    with opener(Request(url,headers={'User-Agent':'VideoRipStudio-updater'}),timeout=30) as response:
        final = getattr(response, 'geturl', lambda: url)()
        if final and urlparse(final).scheme != 'https':
            raise UpdateSecurityError('Güvenli olmayan yönlendirme (HTTPS gerekli).')
        advertised = getattr(response, 'headers', {}).get('Content-Length') if getattr(response, 'headers', None) is not None else None
        if advertised is not None:
            try:
                expected_len = int(advertised)
            except (TypeError, ValueError) as exc:
                raise UpdateSecurityError('Geçersiz Content-Length başlığı.') from exc
            if expected_len < 0 or expected_len > max_bytes:
                raise UpdateSecurityError('İndirilen dosya izin verilen boyutu aşıyor.')
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise UpdateSecurityError('İndirilen dosya izin verilen boyutu aşıyor.')
    return data


def verify_release_assets(release, trusted_public_key: bytes, opener=urlopen):
    """Find the fixed manifest and its signature; no installer-name guessing."""
    manifest_url = _single_asset(release, MANIFEST_NAME)
    signature_url = _single_asset(release, SIGNATURE_NAME)
    raw = _read_limited(manifest_url, MAX_MANIFEST_BYTES, opener)
    sig = _read_limited(signature_url, 4096, opener)
    return verify_manifest(release,raw,sig,trusted_public_key)


def download_verified_installer(details, target_dir, opener=urlopen):
    """Download to a private .part file, validate exact size+SHA, then atomically rename.

    Must only be called with output from verify_manifest, after user approval.
    """
    name = _safe_name(details['name'])
    size = details['size']
    target = Path(target_dir).resolve()
    target.mkdir(parents=True,exist_ok=True)
    destination = target / name
    part = target / (name + '.part')
    if destination.exists() or part.exists():
        raise UpdateSecurityError('Dosya zaten mevcut; üzerine yazılmayacak.')
    hasher = hashlib.sha256()
    count = 0
    try:
        with opener(Request(details['url'],headers={'User-Agent':'VideoRipStudio-updater'}),timeout=60) as response, part.open('xb') as output:
            final = getattr(response, 'geturl', lambda: details['url'])()
            if final and urlparse(final).scheme != 'https':
                raise UpdateSecurityError('Güvenli olmayan kurulum yönlendirmesi (HTTPS gerekli).')
            advertised = getattr(response, 'headers', {}).get('Content-Length') if getattr(response, 'headers', None) is not None else None
            if advertised is not None:
                try:
                    expected_len = int(advertised)
                except (TypeError, ValueError) as exc:
                    raise UpdateSecurityError('Geçersiz Content-Length başlığı.') from exc
                if expected_len < 0 or expected_len > size:
                    raise UpdateSecurityError('Sunucu beklenenden büyük dosya bildiriyor.')
            while True:
                chunk = response.read(1024*1024)
                if not chunk:
                    break
                count += len(chunk)
                if count > size:
                    raise UpdateSecurityError('İndirilen dosya manifestten büyük.')
                hasher.update(chunk)
                output.write(chunk)
        if count != size or hasher.hexdigest().lower() != details['sha256'].lower():
            raise UpdateSecurityError('Kurulum EXE boyutu veya SHA-256 uyuşmuyor.')
        part.rename(destination)
        return destination
    finally:
        part.unlink(missing_ok=True)
