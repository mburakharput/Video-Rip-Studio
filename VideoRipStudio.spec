# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['run_studio.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/app.ico','assets'),('assets/app-icon.png','assets'),('assets/logo.png','assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# Qt6Core in this runtime uses the Windows system ICU API (icuuc.dll).
# A different ICU on PATH may be collected under the same name and lacks
# those exports. Keep Windows' own implementation instead of shadowing it.
def required_runtime(entry):
    name = entry[0].replace('\\', '/')
    leaf = name.split('/')[-1].lower()
    if leaf in ('icuuc.dll','icudt78.dll'):
        return False
    if leaf.startswith('qt6') and leaf.endswith('.dll'):
        return leaf in ('qt6core.dll','qt6gui.dll','qt6widgets.dll','qt6network.dll')
    if '/plugins/' in name.lower():
        return leaf in ('qwindows.dll','qoffscreen.dll','qminimal.dll','qmodernwindowsstyle.dll',
                        'qjpeg.dll','qgif.dll','qico.dll')
    return True
a.binaries = [entry for entry in a.binaries if required_runtime(entry)]
a.datas = [entry for entry in a.datas if '/qml/' not in entry[0].replace('\\','/').lower()]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='VideoRipStudio',
    version='build/version_info.txt',
    icon='assets/app.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='VideoRipStudio',
)

