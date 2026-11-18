#requires -Version 5.1
<#
Runs the Video Rip Studio test/build pipeline in an isolated Test folder.
Usage: .\test-windows.ps1 -Version 0.3.1
Requires Python 3.12, PowerShell 5.1+, and internet for initial dependency setup.
No installer is built, installed, or published.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')]
    [string]$Version,
    [switch]$SkipBuild
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$testDir = Join-Path $root 'Test'
$venvDir = Join-Path $testDir '.venv'
$python = Join-Path $venvDir 'Scripts\python.exe'
$ffmpegDir = Join-Path $testDir 'ffmpeg'
$zipPath = Join-Path $testDir 'ffmpeg-essentials.zip'
$archiveUrl = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
$oldPath = $env:PATH
$oldQtPlatform = $env:QT_QPA_PLATFORM

function Assert-Exit([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step basarisiz (cikis kodu $LASTEXITCODE)." }
}

if (-not (Test-Path (Join-Path $root 'requirements.txt'))) {
    throw "requirements.txt bulunamadi: $root. ZIP dosyasini kaynak klasorune acin."
}
if (-not (Test-Path (Join-Path $root 'build-windows.ps1'))) {
    throw 'build-windows.ps1 bulunamadi; yanlis kaynak klasorundesiniz.'
}
New-Item -ItemType Directory -Force -Path $testDir | Out-Null

Push-Location $root
try {
    Write-Host '[1/5] Python 3.12 izole ortam...' -ForegroundColor Cyan
    if (-not (Test-Path $python)) {
        & py -3.12 -m venv $venvDir
        Assert-Exit 'Python 3.12 sanal ortam kurulumu'
    }
    & $python -m pip install --disable-pip-version-check -r (Join-Path $root 'requirements.txt')
    Assert-Exit 'Python bagimlilik kurulumu'
    $env:PATH = (Join-Path $venvDir 'Scripts') + ';' + $env:PATH

    Write-Host '[2/5] FFmpeg / FFprobe...' -ForegroundColor Cyan
    $ffmpeg = Get-ChildItem -LiteralPath $ffmpegDir -Filter 'ffmpeg.exe' -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $ffmpeg) {
        New-Item -ItemType Directory -Force -Path $ffmpegDir | Out-Null
        Write-Host 'FFmpeg resmi Gyan Windows dagitimindan indiriliyor...'
        Invoke-WebRequest -Uri $archiveUrl -OutFile $zipPath -UseBasicParsing
        Expand-Archive -LiteralPath $zipPath -DestinationPath $ffmpegDir -Force
        $ffmpeg = Get-ChildItem -LiteralPath $ffmpegDir -Filter 'ffmpeg.exe' -Recurse -File | Select-Object -First 1
    }
    if (-not $ffmpeg) { throw 'FFmpeg EXE bulunamadi.' }
    $ffbin = $ffmpeg.DirectoryName
    $ffroot = Split-Path $ffbin -Parent
    foreach ($required in @('ffprobe.exe')) {
        if (-not (Test-Path (Join-Path $ffbin $required))) { throw "Eksik FFmpeg araci: $required" }
    }
    foreach ($required in @('LICENSE','README.txt')) {
        if (-not (Test-Path (Join-Path $ffroot $required))) {
            throw "FFmpeg lisans/bilgi dosyasi eksik: $required. Paketleme icin tam Gyan dagitimi gerekli."
        }
    }
    $env:PATH = $ffbin + ';' + $env:PATH
    $env:QT_QPA_PLATFORM = 'offscreen'

    Write-Host '[3/5] Python birim testleri...' -ForegroundColor Cyan
    & $python -m unittest discover -s tests -v
    Assert-Exit 'Birim testleri'

    Write-Host '[4/5] FFmpeg ve Qt saglik testi...' -ForegroundColor Cyan
    & $python -m tools.smoke_ui
    if ($LASTEXITCODE -ne 0) {
        $reportFile = Join-Path $root 'delivery\test-artifacts\self-test.json'
        if (Test-Path -LiteralPath $reportFile) {
            Write-Host 'Saglik testi ayrintilari:' -ForegroundColor Red
            Get-Content -LiteralPath $reportFile -Raw -Encoding UTF8 | Write-Host
        }
        throw "Saglik testi basarisiz (cikis kodu $LASTEXITCODE)."
    }

    if (-not $SkipBuild) {
        Write-Host '[5/5] Windows uygulama derlemesi...' -ForegroundColor Cyan
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'build-windows.ps1') -Version $Version
        Assert-Exit 'Windows EXE derlemesi'
        Write-Host "TAMAMLANDI: $root\dist\VideoRipStudio.exe" -ForegroundColor Green
    } else {
        Write-Host '[5/5] Derleme -SkipBuild secenegiyle atlandi.' -ForegroundColor Yellow
    }
}
finally {
    $env:PATH = $oldPath
    $env:QT_QPA_PLATFORM = $oldQtPlatform
    Pop-Location
}
