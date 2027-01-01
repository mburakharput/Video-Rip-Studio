"""Read-only component inventory and explicitly approved maintenance commands.

No component is downloaded or installed by a scan. Package changes are limited to
fixed winget IDs or fixed PyPI packages and run without a shell.
"""
from __future__ import annotations

import importlib.metadata
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from .core import find_tools

WINGET_PACKAGES = {
    'ffmpeg': 'Gyan.FFmpeg',
    'python': 'Python.Python.3.12',
}
PYPI_PACKAGES = {'pyside6': 'PySide6', 'whisper': 'faster-whisper', 'cryptography': 'cryptography'}


def _approved_requirement(component):
    """Use the project's tested dependency constraints, not an unbounded upgrade."""
    package = PYPI_PACKAGES[component]
    requirements = ('requirements-whisper.txt' if component == 'whisper' else 'requirements.txt')
    path = Path(__file__).resolve().parent.parent / requirements
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except OSError as exc:
        raise RuntimeError(f'Onaylı bağımlılık listesi bulunamadı: {path}') from exc
    for raw in lines:
        line = raw.split('#', 1)[0].strip()
        if re.match(r'^' + re.escape(package) + r'(?=[<=>!~]|$)', line, re.I):
            return line
    raise RuntimeError(f'{package} için proje bağımlılık sınırı tanımlanmamış; güvenli güncelleme durduruldu.')



def _run(argv, timeout=20):
    process = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace',
                             timeout=timeout,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    output = ((process.stdout or '') + '\n' + (process.stderr or '')).strip()
    return process.returncode, output[-8000:]


def _version(executable):
    try:
        code, output = _run([executable, '-version'], 12)
        return output.splitlines()[0].strip()[:180] if code == 0 and output else 'Sürüm okunamadı'
    except (OSError, subprocess.TimeoutExpired):
        return 'Sürüm okunamadı'


def _package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return 'Kurulu değil'


def inventory(folder=''):
    """Read-only scan. Return text lines, with exact executable paths visible."""
    frozen = bool(getattr(sys, 'frozen', False))
    lines = [f'Çalışma kipi: {"Paketlenmiş uygulama" if frozen else "Python kaynağı"}',
             f'Python: {sys.version.split()[0]} · {sys.executable}',
             f'PySide6: {_package_version("PySide6")}',
             f'Kriptografi (imza denetimi): {_package_version("cryptography")}',
             f'faster-whisper (isteğe bağlı): {_package_version("faster-whisper")}']
    try:
        ffmpeg, ffprobe = find_tools(folder)
        for tool in (ffmpeg, ffprobe):
            lines.append(f'{Path(tool).name}: {_version(tool)}')
            lines.append(f'  Konum: {tool}')
    except (ValueError, OSError) as exc:
        lines.append('FFmpeg / FFprobe: EKSİK — ' + str(exc))
    lines.append('Windows paket yöneticisi (winget): ' + ('Var' if shutil.which('winget') else 'Bulunamadı'))
    lines.append('GPU kodlayıcıları: mevcut uygulama içindeki gerçek kısa kodlama testine göre değerlendirilir.')
    return '\n'.join(lines)


def check_available_updates():
    """Check external catalogs; never downloads or installs packages."""
    reports = []
    winget = shutil.which('winget') if os.name == 'nt' else None
    for label, package in WINGET_PACKAGES.items():
        if not winget:
            reports.append(f'{label}: winget bulunamadı.')
            continue
        try:
            code, output = _run([winget, 'upgrade', '--id', package, '--exact',
                                 '--source', 'winget', '--disable-interactivity'], 45)
            reports.append(f'{label} / {package} (kod {code}):\n{output[:900] or "Sonuç dönmedi"}')
        except (OSError, subprocess.TimeoutExpired) as exc:
            reports.append(f'{label}: sorgu başarısız: {exc}')
    if not getattr(sys, 'frozen', False):
        for label, package in PYPI_PACKAGES.items():
            try:
                code, output = _run([sys.executable, '-m', 'pip', 'index', 'versions', package,
                                     '--index-url', 'https://pypi.org/simple',
                                     '--disable-pip-version-check', '--retries', '1', '--timeout', '8'], 50)
                first = next((line.strip() for line in output.splitlines()
                              if 'LATEST:' in line.upper() or 'INSTALLED:' in line.upper()), '')
                reports.append(f'{label} / {package}: {first or output[:350] or "Bilgi alınamadı"} (kod {code})')
            except (OSError, subprocess.TimeoutExpired) as exc:
                reports.append(f'{label}: sorgu başarısız: {exc}')
    else:
        reports.append('Paketlenmiş sürümde Python kütüphaneleri PackPilot ile güncellenmelidir.')
    return '\n\n'.join(reports)


def install_component(component):
    """Called only after the UI obtains explicit confirmation."""
    if component in WINGET_PACKAGES:
        if os.name != 'nt':
            raise RuntimeError('winget kurulumu yalnız Windows üzerinde desteklenir.')
        winget = shutil.which('winget')
        if not winget:
            raise RuntimeError('winget bulunamadı. Windows App Installer bileşenini denetleyin.')
        package = WINGET_PACKAGES[component]
        # First update an installed package; otherwise install it.
        list_code, listing = _run([winget, 'list', '--id', package, '--exact',
                                   '--source', 'winget', '--disable-interactivity'], 30)
        already_installed = list_code == 0 and package.casefold() in listing.casefold()
        command = 'upgrade' if already_installed else 'install'
        args = [winget, command, '--id', package, '--exact', '--source', 'winget',
                '--accept-package-agreements', '--accept-source-agreements',
                '--disable-interactivity']
        code, output = _run(args, 900)
        if code != 0:
            raise RuntimeError(f'winget {command} işlemi başarısız (kod {code}):\n{output[-2000:]}')
        return f'{package}: {command} başarılı.\n{output[-1000:]}\nUygulama içindeki paketli FFmpeg otomatik değiştirilmedi.'
    if component in PYPI_PACKAGES:
        if getattr(sys, 'frozen', False):
            raise RuntimeError('Paketlenmiş uygulama içindeki kütüphaneler PackPilot ile güncellenmelidir.')
        if sys.prefix == sys.base_prefix:
            raise RuntimeError('Kaynak ortamı sanal ortam (venv) değil; sistem Pythonuna paket yüklenmedi.')
        package = _approved_requirement(component)
        cmd = [sys.executable, '-m', 'pip', 'install', '--upgrade', '--only-binary=:all:',
               '--index-url', 'https://pypi.org/simple', package]
        code, output = _run(cmd, 900)
        if code != 0:
            raise RuntimeError(f'{package} yüklenemedi (kod {code}):\n{output[-2000:]}')
        return f'{package}: kurulum/güncelleme tamamlandı.\n{output[-1400:]}\nDeğişikliklerin etkinleşmesi için uygulamayı yeniden başlatın.'
    raise ValueError('Desteklenmeyen bileşen kimliği.')
