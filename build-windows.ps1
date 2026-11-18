#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Version
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$matchVersion = [regex]::Match($Version, '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
if (-not $matchVersion.Success) {
    throw 'Eksik veya geçersiz sürüm. Örnek: .\build-windows.ps1 -Version 1.0.0'
}
$versionParts = @($matchVersion.Groups[1].Value, $matchVersion.Groups[2].Value, $matchVersion.Groups[3].Value)
foreach ($part in $versionParts) {
    if ([long]$part -gt 65535) { throw 'Windows EXE sürüm parçaları 65535 değerini aşamaz.' }
}
$sourceVersion = Join-Path $root 'video_rip_studio\_build_version.py'
$build = Join-Path $root 'build'
$dist = Join-Path $root 'dist'
$previousVersion = if (Test-Path $sourceVersion) { [System.IO.File]::ReadAllText($sourceVersion) } else { $null }
$hadVersion = Test-Path $sourceVersion
$success = $false
Push-Location $root
try {
    if (Test-Path $dist) { Remove-Item -LiteralPath $dist -Force -Recurse }
    if (Test-Path $build) { Remove-Item -LiteralPath $build -Force -Recurse }
    New-Item -ItemType Directory -Path $build -Force | Out-Null
    [System.IO.File]::WriteAllText($sourceVersion, "VERSION = '$Version'`n", [System.Text.UTF8Encoding]::new($false))
    $a = [int]$versionParts[0]; $b = [int]$versionParts[1]; $c = [int]$versionParts[2]
    $metadata = @"
VSVersionInfo(
    ffi=FixedFileInfo(filevers=($a,$b,$c,0),prodvers=($a,$b,$c,0),mask=0x3f,flags=0x0,OS=0x40004,fileType=0x1,subtype=0x0,date=(0,0)),
    kids=[StringFileInfo([StringTable('040904B0',[
        StringStruct('CompanyName','mburakharput'),
        StringStruct('FileDescription','Video Rip Studio'),
        StringStruct('FileVersion','$Version'),
        StringStruct('ProductName','Video Rip Studio'),
        StringStruct('ProductVersion','$Version')
    ])]),VarFileInfo([VarStruct('Translation',[1033,1200])])]
)
"@
    [System.IO.File]::WriteAllText((Join-Path $build 'version_info.txt'), $metadata)
    function Invoke-Checked([string]$Name, [string[]]$Arguments) {
        & $Name @Arguments
        if ($LASTEXITCODE -ne 0) { throw "Komut başarısız (kod $LASTEXITCODE): $Name $($Arguments -join ' ')" }
    }
    Invoke-Checked 'python' @('-m','pip','install','-r','requirements.txt')
    Invoke-Checked 'python' @('-m','unittest','discover','-s','tests','-v')
    Invoke-Checked 'python' @('-m','tools.bundle_ffmpeg')
    Invoke-Checked 'python' @('-m','tools.smoke_ui')
    Invoke-Checked 'python' @('-m','PyInstaller','--noconfirm','--distpath', $dist,'--workpath',$build,'VideoRipStudio.spec')
    $bundle = Join-Path $dist 'VideoRipStudio'
    if (-not (Test-Path (Join-Path $bundle 'VideoRipStudio.exe'))) { throw 'Derleme ana EXE dosyasını oluşturamadı.' }
    Invoke-Checked 'python' @('-m','tools.bundle_ffmpeg',(Join-Path $bundle 'ffmpeg'))
    # Deliver a flat dist root so independent packaging systems can discover the executable.
    Get-ChildItem -LiteralPath $bundle -Force | ForEach-Object {
        Move-Item -LiteralPath $_.FullName -Destination $dist -Force
    }
    Remove-Item -LiteralPath $bundle -Force
    $exe = Join-Path $dist 'VideoRipStudio.exe'
    if (-not (Test-Path $exe)) { throw 'dist kökünde VideoRipStudio.exe yok.' }
    $selfTest = Join-Path $build 'dist-self-test'
    $proc = Start-Process -FilePath $exe -ArgumentList @('--self-test', ('"' + $selfTest + '"')) -Wait -PassThru -WindowStyle Hidden
    if ($proc.ExitCode -ne 0) { throw 'Paketlenmiş EXE sağlık kontrolünden geçemedi.' }
    $report = Get-Content (Join-Path $selfTest 'self-test.json') -Raw | ConvertFrom-Json
    if ($report.status -ne 'PASS' -or $report.version -ne $Version) { throw 'Sağlık kontrolü sürümü/durumu yanlış.' }
    Write-Host "Windows derlemesi başarılı: $exe (v$Version)" -ForegroundColor Green
    $success = $true
}
finally {
    if ($hadVersion) { [System.IO.File]::WriteAllText($sourceVersion,$previousVersion) }
    elseif (Test-Path $sourceVersion) { Remove-Item -LiteralPath $sourceVersion -Force }
    Pop-Location
}
