#requires -Version 5.1
<#
Video Rip Studio-only, manual publisher. Uses existing independently signed
manifest+signature, never signs or generates signing keys itself.
Preflight is read-only. Publishing requires explicit -Publish approval.
#>
[CmdletBinding()]
param(
 [Parameter(Mandatory)][long]$BuildRunId,
 [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{40}$')][string]$SourceCommit,
 [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$InstallerSha256,
 [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version,
 [Parameter(Mandatory)][string]$InstallerPath,
 [Parameter(Mandatory)][string]$ManifestPath,
 [Parameter(Mandatory)][string]$SignaturePath,
 [switch]$Publish
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$source = 'mburakharput/Video-Rip-Studio'
$target = 'mburakharput/uygulama-guncellemeleri'
$tag = "VideoRipStudio-v$Version"
$installer = (Resolve-Path -LiteralPath $InstallerPath -ErrorAction Stop).Path
$manifest = (Resolve-Path -LiteralPath $ManifestPath -ErrorAction Stop).Path
$signature = (Resolve-Path -LiteralPath $SignaturePath -ErrorAction Stop).Path
if ([System.IO.Path]::GetFileName($manifest) -ne 'release-manifest.json' -or
    [System.IO.Path]::GetFileName($signature) -ne 'release-manifest.json.sig') {
    throw 'Manifest and signature file names must match the updater contract.'
}
if (!(Get-Command gh -ErrorAction SilentlyContinue)) { throw 'GitHub CLI (gh) not found.' }
if (!(Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python is required for Ed25519 manifest verification.' }
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { throw 'Authenticate GitHub CLI without placing tokens in files or chat.' }
$runRaw = gh api "repos/$source/actions/runs/$BuildRunId"
if ($LASTEXITCODE -ne 0) { throw 'Cannot fetch build run.' }
$run = $runRaw | ConvertFrom-Json
if ($run.repository.full_name -ne $source -or $run.event -ne 'workflow_dispatch' -or
    $run.status -ne 'completed' -or $run.conclusion -ne 'success' -or
    $run.head_sha.ToLowerInvariant() -ne $SourceCommit.ToLowerInvariant() -or
    $run.head_branch -ne 'main') {
    throw 'Build run was not successful, manual, from main, or from the specified commit.'
}
# The independent packaging stage produces Setup from the verified dist output.
# The GitHub Actions artifact contains an application EXE, NOT the Setup EXE.
# Never confuse them or publish the raw application EXE as an installer.
$exe = Get-Item -LiteralPath $installer
if ($exe.PSIsContainer -or $exe.Extension.ToLowerInvariant() -ne '.exe') {
    throw 'InstallerPath must point to a Setup EXE file.'
}
$actual = (Get-FileHash -LiteralPath $exe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $InstallerSha256.ToLowerInvariant()) { throw 'Installer SHA256 mismatch.' }
Push-Location $root
try {
  python -m tools.verify_release_inputs --installer $exe.FullName --manifest $manifest --signature $signature --version $Version
  if ($LASTEXITCODE -ne 0) { throw 'Ed25519 or manifest verification failed.' }
} finally { Pop-Location }
gh release view $tag --repo $target *> $null
if ($LASTEXITCODE -eq 0) { throw "Release already exists, refusing overwrite: $tag" }
Write-Host "Verified: $tag / build $BuildRunId / $SourceCommit / $actual" -ForegroundColor Green
if (-not $Publish) { Write-Host 'DRY RUN. Nothing published. Windows installer must be tested before -Publish.'; return }
gh release create $tag $exe.FullName $manifest $signature --repo $target --title "Video Rip Studio $Version - Windows" --notes "Windows installer. BuildRunId: $BuildRunId. SourceCommit: $SourceCommit. SHA256: $actual. Private source not published."
if ($LASTEXITCODE -ne 0) { throw 'Release publishing failed.' }
