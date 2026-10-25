"""Local hardware inventory and conservative, deterministic CPU encoding policy."""
from dataclasses import dataclass, asdict
import ctypes
import json
import os
import platform
import subprocess

@dataclass(frozen=True)
class Hardware:
    cpu: str
    physical_cores: int
    logical_cores: int
    ram_gb: float
    gpus: tuple = ()
    mobile: bool = False
    reliable: bool = True
    warning: str = ''

@dataclass(frozen=True)
class Recommendation:
    profile_index: int
    threads: int
    pools: int
    frame_threads: int
    reason: str

def fallback_hardware():
    count = max(1, (getattr(os, 'process_cpu_count', os.cpu_count)() or 1))
    name = platform.processor() or 'İşlemci'
    ram = 0.
    physical, gpus, mobile = 0, (), False
    if os.name == 'nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                name = winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
        except OSError:
            pass
        class Memory(ctypes.Structure):
            _fields_ = [('length',ctypes.c_ulong),('load',ctypes.c_ulong)] + [(n,ctypes.c_ulonglong) for n in ('total','avail','page','availpage','virtual','availvirtual','extended')]
        mem = Memory()
        mem.length = ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            ram = mem.total / 1024**3

        try:
            from ctypes import wintypes
            size = wintypes.DWORD()
            get_info = ctypes.windll.kernel32.GetLogicalProcessorInformation
            get_info(None, ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value)
            if get_info(buffer, ctypes.byref(size)):
                class Entry(ctypes.Structure):
                    _fields_ = [('mask',ctypes.c_size_t),('relationship',wintypes.DWORD),('data',ctypes.c_ulonglong*2)]
                physical = sum(Entry.from_buffer_copy(buffer, i).relationship == 0
                               for i in range(0,size.value,ctypes.sizeof(Entry)))
                physical = min(physical,count)
            class Display(ctypes.Structure):
                _fields_ = [('size',wintypes.DWORD),('name',wintypes.WCHAR*32),
                            ('description',wintypes.WCHAR*128),('flags',wintypes.DWORD),
                            ('id',wintypes.WCHAR*128),('key',wintypes.WCHAR*128)]
            adapters = []
            for index in range(32):
                display = Display()
                display.size = ctypes.sizeof(display)
                if not ctypes.windll.user32.EnumDisplayDevicesW(None,index,ctypes.byref(display),0):
                    break
                if display.description and not display.flags & 8:
                    adapters.append(display.description)
            gpus = tuple(dict.fromkeys(adapters))
            class Power(ctypes.Structure):
                _fields_ = [('ac',ctypes.c_ubyte),('battery',ctypes.c_ubyte),('percent',ctypes.c_ubyte),
                            ('reserved',ctypes.c_ubyte),('life',wintypes.DWORD),('full',wintypes.DWORD)]
            power = Power()
            if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
                mobile = power.battery != 255 and not bool(power.battery & 128)
        except (OSError, ValueError):
            pass
    return Hardware(name, physical, count, ram, gpus, mobile, reliable=physical > 0,
                    warning='' if physical > 0 else 'Ayrıntılı donanım bilgisi alınamadı; temkinli profil kullanılıyor.')

def parse_inventory(data, fallback):
    cpus = data.get('cpu') or []
    if isinstance(cpus, dict):
        cpus = [cpus]
    logical = sum(int(c.get('NumberOfLogicalProcessors') or 0) for c in cpus)
    physical = sum(int(c.get('NumberOfCores') or 0) for c in cpus)
    if logical < 1 or physical < 1:
        raise ValueError('Eksik işlemci bilgisi')
    available = max(1, (getattr(os, 'process_cpu_count', os.cpu_count)() or logical))
    logical = min(logical, available)
    physical = min(physical, logical)
    gpus = data.get('gpu') or []
    if isinstance(gpus, str):
        gpus = [gpus]
    return Hardware(' + '.join(str(c.get('Name') or 'İşlemci').strip() for c in cpus),
                    physical, logical, float(data.get('ram') or fallback.ram_gb * 1024**3) / 1024**3,
                    tuple(str(g) for g in gpus if g), int(data.get('pcType') or 0) == 2)

def detect_hardware():
    fallback = fallback_hardware()
    if os.name != 'nt' or (fallback.reliable and fallback.gpus):
        return fallback
    script = """
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$c = @(Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors)
$s = Get-CimInstance Win32_ComputerSystem
$g = @()
try { $g = @(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name) } catch {}
@{cpu=$c;ram=$s.TotalPhysicalMemory;pcType=$s.PCSystemType;gpu=$g} | ConvertTo-Json -Depth 4 -Compress
"""
    try:
        powershell = os.path.join(os.environ.get('SystemRoot','C:/Windows'), 'System32','WindowsPowerShell','v1.0','powershell.exe')
        result = subprocess.run([powershell,'-NoProfile','-NonInteractive','-Command',script],
            capture_output=True, text=True, encoding='utf-8-sig', errors='replace', timeout=12,
            creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            return fallback
        return parse_inventory(json.loads(result.stdout), fallback)
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return fallback

def recommend(hardware):
    logical = max(1, hardware.logical_cores)
    # Laptop policy leaves more headroom. These are worker counts, not a CPU usage cap.
    pools = max(1, min(32, int(logical * (.5 if hardware.mobile else .75))))
    if not hardware.reliable:
        pools = min(4, pools)
    if 0 < hardware.ram_gb < 8:
        pools = min(2, pools)
    elif 0 < hardware.ram_gb < 12:
        pools = min(4, pools)
    frames = 1 if pools < 4 else 2 if pools < 12 else 3
    threads = min(logical, pools + frames)
    if not hardware.reliable:
        index, reason = 0, 'Ayrıntılı algılama sınırlı: Medium ve temkinli iş parçacığı sayısı.'
    elif logical <= 4 or (0 < hardware.ram_gb < 8):
        index, reason = 3, 'Sınırlı CPU / bellek: bekleme süresini azaltmak için Fast.'
    elif (hardware.physical_cores >= (12 if hardware.mobile else 10)
          and logical >= 20 and hardware.ram_gb >= 16):
        index, reason = 1, 'Yüksek çekirdek ve bellek kapasitesi: sıkıştırma için Slow.'
    else:
        index, reason = 0, 'Dengeli CPU kapasitesi: hız ve sıkıştırma için Medium.'
    return Recommendation(index, threads, pools, frames, reason)

def inventory_dict(hardware, recommendation):
    return {'hardware': asdict(hardware), 'recommendation': asdict(recommendation)}
