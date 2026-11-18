#requires -Version 5.1
# No install, no build, no changes to installed app. Test current source files.
[CmdletBinding()]
param([string]$PythonPath = '', [switch]$FullMedia)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$py = if ($PythonPath) { $PythonPath } else { Join-Path $root 'Test\.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $py)) {
  throw "Test Python bulunamadi: $py. Onceki Test sanal ortamindaki python.exe yolunu -PythonPath ile verin."
}
Push-Location $root
$old = $env:QT_QPA_PLATFORM
$oldPath = $env:PATH
try {
  $env:QT_QPA_PLATFORM = 'offscreen'
  # Reuse preinstalled FFmpeg from the user's Test folder if present.
  $ff = Get-ChildItem -Path (Join-Path $root 'Test') -Filter ffmpeg.exe -Recurse -File -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($ff) { $env:PATH = $ff.DirectoryName + ';' + $env:PATH }
  & $py -m unittest discover -s tests -v
  if ($LASTEXITCODE -ne 0) { throw "Birim/arayuz testleri basarisiz: $LASTEXITCODE" }
  & $py -m unittest discover -s tests -p test_ui_functionality.py -v
  if ($LASTEXITCODE -ne 0) { throw "UI regresyon testleri basarisiz: $LASTEXITCODE" }
  if ($FullMedia) {
    & $py -m tools.smoke_ui
    if ($LASTEXITCODE -ne 0) {
      $report = Join-Path $root 'delivery\test-artifacts\self-test.json'
      if (Test-Path -LiteralPath $report) {
        Get-Content -LiteralPath $report -Raw -Encoding UTF8 | Write-Host
      }
      throw "Tam FFmpeg/Qt saglik testi basarisiz: $LASTEXITCODE"
    }
  }
  Write-Host 'Kaynak testleri tamamlandi. EXE uretilmedi.' -ForegroundColor Green
}
finally {
  $env:QT_QPA_PLATFORM = $old
  $env:PATH = $oldPath
  Pop-Location
}
