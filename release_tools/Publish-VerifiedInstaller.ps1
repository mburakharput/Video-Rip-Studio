#requires -Version 5.1
<#
Verified publisher for applications with GitHub Actions build artifacts.
Example: ./release_tools/Publish-VerifiedInstaller.ps1 -BuildRunId 123 -SourceCommit '<40hex>' -InstallerSha256 '<64hex>' -App RunDows -Version 0.9.28
Publishes ONLY an EXE and SHA256SUMS.txt; never source archives.
#>
[CmdletBinding()]
param(
 [Parameter(Mandatory)][ValidateSet('RunDows','VideoRipStudio')][string]$App,
 [Parameter(Mandatory)][long]$BuildRunId,
 [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{40}$')][string]$SourceCommit,
 [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$InstallerSha256,
 [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+(?:\.\d+)?$')][string]$Version,
 [switch]$Publish
)
$ErrorActionPreference = 'Stop'
$configs = @{
 RunDows = @{ Source = 'mburakharput/RunDows'; Prefix='RunDows'; ExpectedFile="RunDows-$Version-Setup-x64.exe" }
 VideoRipStudio = @{ Source = 'mburakharput/Video-Rip-Studio'; Prefix='VideoRipStudio'; ExpectedFile="VideoRipStudio-Setup-$Version.exe" }
}
$cfg = $configs[$App]
$target = 'mburakharput/uygulama-guncellemeleri'
$tag = "$($cfg.Prefix)-v$Version"
if (!(Get-Command gh -ErrorAction SilentlyContinue)) { throw 'GitHub CLI (gh) not found.' }
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { throw 'Run gh auth login first; do not paste tokens in chat.' }
$runRaw = gh api "repos/$($cfg.Source)/actions/runs/$BuildRunId"
if ($LASTEXITCODE -ne 0) { throw 'Failed to read build run.' }
$run = $runRaw | ConvertFrom-Json
if ($run.repository.full_name -ne $cfg.Source -or $run.event -ne 'workflow_dispatch') { throw 'Wrong repository or non-manual workflow run.' }
if ($run.status -ne 'completed' -or $run.conclusion -ne 'success') { throw 'Build run did not complete successfully.' }
if ($run.head_sha.ToLowerInvariant() -ne $SourceCommit.ToLowerInvariant()) { throw 'Source commit does not match build run.' }
if ($run.head_branch -ne 'main') { throw 'Only builds from main can be published.' }
$work = Join-Path ([System.IO.Path]::GetTempPath()) ("verified-release-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
try {
  gh run download $BuildRunId --repo $cfg.Source --dir $work
  if ($LASTEXITCODE -ne 0) { throw 'Artifact download failed.' }
  $exes = @(Get-ChildItem $work -Recurse -File -Filter '*.exe')
  if ($exes.Count -ne 1) { throw "Expected one installer EXE, got $($exes.Count)." }
  $exe = $exes[0]
  if ($exe.Name -ne $cfg.ExpectedFile) { throw "Unexpected installer name: $($exe.Name)" }
  $actual = (Get-FileHash $exe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actual -ne $InstallerSha256.ToLowerInvariant()) { throw 'Installer SHA256 mismatch.' }
  $sums = @(Get-ChildItem $work -Recurse -File -Filter 'SHA256SUMS.txt')
  if ($sums.Count -ne 1) { throw 'Expected one SHA256SUMS.txt in build artifact.' }
  $sumLine = (Get-Content $sums[0].FullName -Raw).Trim()
  if ($sumLine -ne "$actual  $($exe.Name)") { throw 'SHA256SUMS.txt does not match EXE.' }
  gh release view $tag --repo $target *> $null
  if ($LASTEXITCODE -eq 0) { throw "Release already exists; refusing overwrite: $tag" }
  Write-Host "Verified: $App / $tag / $BuildRunId / $SourceCommit / $actual" -ForegroundColor Green
  if (-not $Publish) { Write-Host 'DRY RUN. Nothing published. Add -Publish only after Windows install testing.'; return }
  gh release create $tag $exe.FullName $sums[0].FullName --repo $target --title "$App $Version - Windows" --notes "Windows x64 installer. BuildRunId: $BuildRunId. SourceCommit: $SourceCommit. Installer SHA256: $actual. Source code is private."
  if ($LASTEXITCODE -ne 0) { throw 'Publish failed.' }
}
finally { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
