# Run this once you are physically at the Windows PC to install Unity 6000.3.31f1 and open the project.
$ErrorActionPreference = 'Stop'

$freeGB = [math]::Round((Get-PSDrive C).Free / 1GB, 2)
Write-Host "Drive C: free space = $freeGB GB"
if ($freeGB -lt 22) {
    Write-Warning "Unity 6000.3.31f1 + WebGL + Android requires ~22 GB free (currently $freeGB GB free on C:)."
    Write-Warning "Free up disk space on C: first, then re-run this script!"
    exit 1
}

$unity = "$env:LOCALAPPDATA\Unity\bin\unity.exe"
if (-not (Test-Path $unity)) {
    throw "Unity CLI not found at $unity"
}

Write-Host "1/5 Signing in to Unity..."
& $unity auth login

Write-Host "2/5 Activating Unity Personal license (accepts Unity Personal EULA)..."
& $unity license activate --personal

Write-Host "3/5 Installing Unity 6000.3.31f1 (WebGL + Android modules)..."
& $unity install 6000.3.31f1 -m webgl android --set-default --accept-eula

Write-Host "4/5 Accepting Unity Editor Software Terms..."
& $unity terms accept 6000.3.31f1

Write-Host "5/5 Opening campbell-united-unity in Unity 6..."
& $unity open $PSScriptRoot
