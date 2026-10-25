"""Read-only public GitHub update checks. No credentials or auto execution."""
import json
import re
from urllib.request import Request,urlopen
from . import __version__

REPOSITORY='mburakharput/video-rip-studio'
RELEASES_URL='https://github.com/'+REPOSITORY+'/releases'
API_URL='https://api.github.com/repos/'+REPOSITORY+'/releases/latest'

def version_tuple(value):
    if not isinstance(value,str) or not re.fullmatch(r'v?\d+\.\d+\.\d+',value):
        raise ValueError('Geçersiz kararlı sürüm etiketi.')
    return tuple(map(int,value.lstrip('v').split('.')))

def parse_release(data,current=__version__):
    tag=data.get('tag_name','')
    version=version_tuple(tag)
    if data.get('draft') or data.get('prerelease'):
        raise ValueError('Kararlı olmayan sürüm.')
    url=data.get('html_url','')
    if not url.startswith(RELEASES_URL+'/tag/') or any(c in url for c in '\r\n'):
        raise ValueError('Beklenmeyen güncelleme bağlantısı.')
    expected=f"VideoRipStudio-Setup-{tag.lstrip('v')}.exe"
    if not any(a.get('name')==expected for a in data.get('assets',[])):
        raise ValueError('Bu sürümde kurulum dosyası yok.')
    return {'version':tag.lstrip('v'),'url':url,'newer':version>version_tuple(current)}

def check_latest():
    request=Request(API_URL,headers={'User-Agent':'VideoRipStudio/'+__version__,'Accept':'application/vnd.github+json'})
    with urlopen(request,timeout=10) as response:
        body=response.read(1024*1024+1)
    if len(body)>1024*1024:
        raise ValueError('Güncelleme yanıtı çok büyük.')
    return parse_release(json.loads(body))
