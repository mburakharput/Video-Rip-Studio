#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    $version = (& python -c 'import video_rip_studio; print(video_rip_studio.__version__)')
    if ($LASTEXITCODE -ne 0 -or -not $version) { throw 'Uygulama surumu okunamadi.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'build-windows.ps1') -Version $version.Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Windows derlemesi basarisiz.' }
    # Legacy source-archive output remains available for existing release pipelines.
    $delivery = Join-Path $root 'delivery'
    $staged = Join-Path $delivery 'VideoRipStudio'
    if (Test-Path $staged) { Remove-Item -LiteralPath $staged -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $staged | Out-Null
    Copy-Item -Path (Join-Path $root 'dist\*') -Destination $staged -Recurse -Force
    $testFolder = Join-Path $delivery 'packaged-test-final'
    & (Join-Path $staged 'VideoRipStudio.exe') --self-test $testFolder
    if ($LASTEXITCODE -ne 0) { throw 'Paketlenmis EXE testi basarisiz.' }
    & python -m tools.package
    if ($LASTEXITCODE -ne 0) { throw 'Teslim arsivi olusturulamadi.' }
}
finally { Pop-Location }
