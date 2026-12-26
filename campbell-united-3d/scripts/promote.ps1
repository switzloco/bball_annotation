<#
.SYNOPSIS
  Moves 100% of LIVE traffic on campbell-united-3d to the revision behind a preview tag.
  ONLY run this when Nick explicitly asks to promote in the current conversation.
.EXAMPLE
  powershell -File scripts/promote.ps1 -Tag dev -Yes
#>
param(
  [Parameter(Mandatory = $true)][string]$Tag,
  [switch]$Yes
)
$ErrorActionPreference = 'Stop'
if (-not $Yes) { Write-Error "Refusing to move live traffic without -Yes. Only promote when Nick asked for it." }

$svc = 'campbell-united-3d'
$common = @('--project', 'basketball-annotater', '--region', 'us-central1')
Write-Host "Promoting tag '$Tag' to 100% live traffic on $svc ..."
& gcloud run services update-traffic $svc --to-tags "$Tag=100" @common --quiet
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$live = 'https://campbell-united-3d-615717094211.us-central1.run.app'
Start-Sleep -Seconds 5
$html = curl.exe -sS -o NUL -w "%{http_code}" -A "WhatsApp/2.23" "$live/?match=park_run&to=11&venue=park"
$og = curl.exe -sS -o NUL -w "%{http_code}" -A "WhatsApp/2.23" "$live/og-campbell-park-3d.jpg?v=3"
Write-Host "Live HTML: $html  OG image: $og"
if ($html -ne '200' -or $og -ne '200') { Write-Error "Live checks failed after promote. Roll back with: gcloud run services update-traffic $svc --to-revisions <previous-revision>=100" }
Write-Host "Promoted. Now merge game-dev into main and push."
