<#
.SYNOPSIS
  Runs Campbell Park 3D CI in Cloud Build: tests, build, tagged preview deploy (0% traffic),
  headless scenario capture and Gemini critique. Never touches live traffic.
.EXAMPLE
  powershell -File scripts/ci.ps1 -Tag dev
  powershell -File scripts/ci.ps1 -Tag t-0101 -Scenarios "drive_right_layup,hesi_blowby"
#>
param(
  [Parameter(Mandatory = $true)][string]$Tag,
  [string]$Scenarios = 'all',
  [switch]$Async
)
$ErrorActionPreference = 'Stop'
if ($Tag -notmatch '^[a-z][a-z0-9-]{0,40}$') {
  Write-Error "Tag '$Tag' must be lowercase letters/digits/hyphens, start with a letter (e.g. dev, t-0101)."
}
if ($Tag -eq 'live' -or $Tag -eq 'prod') { Write-Error "Reserved tag '$Tag'." }

$gameDir = Split-Path -Parent $PSScriptRoot
$ErrorActionPreference = 'Continue'
$commit = (git -C $gameDir rev-parse --short HEAD 2>$null)
$ErrorActionPreference = 'Stop'
Write-Host "Submitting CI for tag '$Tag' (commit $commit, scenarios: $Scenarios) from $gameDir"

$subs = "^;^_TAG=$Tag;_QA_SCENARIOS=$Scenarios;_COMMIT=$commit"
$argsList = @('builds', 'submit', $gameDir,
  '--config', (Join-Path $gameDir 'cloudbuild.ci.yaml'),
  '--project', 'basketball-annotater',
  '--region', 'us-central1',
  "--substitutions=$subs")
if ($Async) { $argsList += '--async' }

$ErrorActionPreference = 'Continue'
& gcloud @argsList
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { Write-Host "CI FAILED (exit $code). See the build log link above."; exit $code }
Write-Host "CI finished. Read results with: powershell -File scripts/qa-report.ps1 -Tag $Tag"
