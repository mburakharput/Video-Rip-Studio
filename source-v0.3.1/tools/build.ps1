$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
python -m tools.bundle_ffmpeg
if ($LASTEXITCODE -ne 0) { throw 'Araçlar paketlenemedi.' }
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Testler başarısız.' }
python -m tools.smoke_ui
if ($LASTEXITCODE -ne 0) { throw 'Arayüz testi başarısız.' }
python -m PyInstaller --noconfirm --distpath delivery --workpath build VideoRipStudio.spec
if ($LASTEXITCODE -ne 0) { throw 'Paket oluşturulamadı.' }
python -m tools.bundle_ffmpeg delivery/VideoRipStudio/ffmpeg
if ($LASTEXITCODE -ne 0) { throw 'Araçlar teslim klasörüne kopyalanamadı.' }
$testFolder = Join-Path (Get-Location) 'delivery/packaged-test-final'
$testProcess = Start-Process -FilePath 'delivery/VideoRipStudio/VideoRipStudio.exe' -ArgumentList @('--self-test', ('"' + $testFolder + '"')) -WindowStyle Hidden -Wait -PassThru
if ($testProcess.ExitCode -ne 0) { throw 'Paket testi başarısız.' }
python -m tools.package
if ($LASTEXITCODE -ne 0) { throw 'Teslim arşivi oluşturulamadı.' }
