"""Video Rip Studio update discovery with signed-manifest verification.

The release repository is shared; never use /releases/latest. A release is
installable only after its Ed25519 signed manifest is verified using the
application's independently trusted public key. No installer filename is
computed from the version.
"""
import json
import re
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from . import __version__
from .secure_update import (REPOSITORY, TAG_PREFIX, MANIFEST_NAME,
                            SIGNATURE_NAME, UpdateSecurityError,
                            verify_release_assets, download_verified_installer)

RELEASES_URL = 'https://github.com/' + REPOSITORY + '/releases'
API_URL = 'https://api.github.com/repos/' + REPOSITORY + '/releases?per_page=100'
MAX_PAGES = 5
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
# Provision the application's already-trusted Ed25519 PUBLIC key as 64 hex digits.
# Empty deliberately fails closed; no signing keys are generated or downloaded.
TRUSTED_ED25519_PUBLIC_KEY_HEX = ''


def trusted_public_key():
    try:
        key = bytes.fromhex(TRUSTED_ED25519_PUBLIC_KEY_HEX)
    except ValueError as exc:
        raise UpdateSecurityError('Güvenilir güncelleme açık anahtarı geçersiz.') from exc
    if len(key) != 32:
        raise UpdateSecurityError('Güvenilir güncelleme açık anahtarı tanımlanmamış.')
    return key


def version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(r'v?\d+\.\d+\.\d+',value):
        raise ValueError('Geçersiz kararlı sürüm etiketi.')
    return tuple(map(int,value.lstrip('v').split('.')))


def parse_release(data,current=__version__):
    if not isinstance(data,dict):
        raise ValueError('Geçersiz sürüm verisi.')
    tag = data.get('tag_name','')
    if not isinstance(tag,str) or not tag.startswith(TAG_PREFIX):
        raise ValueError('Video Rip Studio dışındaki sürüm atlandı.')
    raw_version = tag[len(TAG_PREFIX):]
    version = version_tuple(raw_version)
    if data.get('draft') or data.get('prerelease'):
        raise ValueError('Kararlı olmayan sürüm.')
    url = data.get('html_url','')
    if url != RELEASES_URL+'/tag/'+tag:
        raise ValueError('Beklenmeyen güncelleme bağlantısı.')
    assets=data.get('assets',[])
    if not isinstance(assets,list):
        raise ValueError('Geçersiz varlık listesi.')
    for required in (MANIFEST_NAME,SIGNATURE_NAME):
        if sum(isinstance(a,dict) and a.get('name')==required for a in assets)!=1:
            raise ValueError('İmzalı manifest varlıkları eksik veya birden fazla.')
    return {'version':raw_version,'url':url,'newer':version>version_tuple(current),'release':data}


def latest_from_releases(releases,current=__version__):
    if not isinstance(releases,list):
        raise ValueError('GitHub sürüm listesi geçersiz.')
    candidates=[]
    for data in releases:
        try:
            candidates.append(parse_release(data,current))
        except (ValueError,TypeError,AttributeError):
            continue
    if not candidates:
        raise ValueError('Video Rip Studio için imzalı kararlı yayın bulunamadı.')
    return max(candidates,key=lambda item:version_tuple(item['version']))


def check_latest():
    # Enforce trust before interacting with a remote release.
    key=trusted_public_key()
    matches=[]
    for page in range(1,MAX_PAGES+1):
        request=Request(API_URL+'&page='+str(page),headers={
            'User-Agent':'VideoRipStudio/'+__version__,
            'Accept':'application/vnd.github+json'})
        with urlopen(request,timeout=10) as response:
            final=getattr(response,'geturl',lambda:API_URL)()
            parsed=urlparse(final)
            if parsed.scheme!='https' or parsed.hostname!='api.github.com':
                raise UpdateSecurityError('Beklenmeyen GitHub API yönlendirmesi.')
            body=response.read(MAX_RESPONSE_BYTES+1)
        if len(body)>MAX_RESPONSE_BYTES:
            raise ValueError('Güncelleme yanıtı çok büyük.')
        data=json.loads(body)
        if not isinstance(data,list):
            raise ValueError('GitHub sürüm listesi geçersiz.')
        matches.extend(data)
        if len(data)<100:
            break
    # Do not trust a higher version's metadata until its signed manifest is valid.
    candidates=[]
    for release in matches:
        try:
            item=parse_release(release)
            if item['newer']:
                details=verify_release_assets(release,key)
                if details['version'] != item['version']:
                    raise UpdateSecurityError('Yayın sürümü ve manifest uyuşmuyor.')
                item['installer']=details
            candidates.append(item)
        except (ValueError,TypeError,AttributeError,KeyError):
            continue
    if not candidates:
        raise UpdateSecurityError('Doğrulanmış Video Rip Studio yayını bulunamadı.')
    result=max(candidates,key=lambda item:version_tuple(item['version']))
    return result
