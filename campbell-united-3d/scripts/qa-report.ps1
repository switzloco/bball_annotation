<#
.SYNOPSIS
  Prints the latest QA report for a preview tag: preview URL, critique scores/defects, capture summary.
.EXAMPLE
  powershell -File scripts/qa-report.ps1 -Tag dev
#>
param([Parameter(Mandatory = $true)][string]$Tag)
$ErrorActionPreference = 'Stop'
$bucket = 'gs://basketball-highlights-store/hoops-qa'

$latestRaw = gcloud storage cat "$bucket/$Tag/latest.json" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $latestRaw) { Write-Host "No QA report found for tag '$Tag'. Run scripts/ci.ps1 -Tag $Tag first."; exit 1 }
$latest = ($latestRaw -join "`n") | ConvertFrom-Json

Write-Host "Tag:         $($latest.tag)"
Write-Host "Build:       $($latest.build_id)  (commit $($latest.commit), $($latest.created_utc))"
Write-Host "Preview URL: $($latest.preview_url)/?match=park_run&to=11&venue=park"
Write-Host "Artifacts:   $($latest.gcs_prefix)/  (<scenario>.mp4, <scenario>_strip.jpg, <scenario>_telemetry.json)"
Write-Host ""

$summaryRaw = gcloud storage cat "$($latest.gcs_prefix)/summary.json" 2>$null
if ($LASTEXITCODE -eq 0 -and $summaryRaw) {
  $summary = ($summaryRaw -join "`n") | ConvertFrom-Json
  Write-Host "Capture gates OK: $($summary.gatesOk)"
  foreach ($s in $summary.scenarios) {
    $dc = if ($s.perf) { $s.perf.drawCalls } else { '?' }
    Write-Host ("  {0,-20} ok={1,-5} frames={2,-4} errors={3} drawCalls(CI)={4} minPlayerDist={5}" -f $s.id, $s.ok, $s.frames, $s.errors.Count, $dc, $s.minPlayerDistanceFt)
    foreach ($e in ($s.errors | Select-Object -First 3)) { Write-Host "      ! $e" }
  }
  Write-Host ""
}

$critique = gcloud storage cat "$($latest.gcs_prefix)/critique.md" 2>$null
if ($LASTEXITCODE -eq 0 -and $critique) { $critique } else { Write-Host "(No critique.md: the critique step failed or was skipped. Check the Cloud Build log.)" }
