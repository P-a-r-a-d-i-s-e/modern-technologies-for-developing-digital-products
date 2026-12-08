$ErrorActionPreference = "Stop"

$projectPath = (Get-Location).Path
$wsbTemplate = Get-Content ".\sandbox\incident_analyst_offline.wsb" -Raw
$wsbTemp = Join-Path $env:TEMP "incident_analyst_offline_resolved.wsb"
$wsbTemplate.Replace("C:\path\to\incident-analyst", $projectPath) | Set-Content -Path $wsbTemp -Encoding UTF8

Write-Host "Generated resolved .wsb at: $wsbTemp"
Write-Host "Checking Windows Sandbox feature availability..."
$feat = Get-WindowsOptionalFeature -Online -FeatureName "Containers-DisposableClientVM" -ErrorAction SilentlyContinue
if ($null -eq $feat -or $feat.State -ne "Enabled") {
    Write-Warning "Windows Sandbox (Containers-DisposableClientVM) is not enabled or not supported on this OS edition."
    exit 1
}

Write-Host "Launching Windows Sandbox (offline demo only; do not run parallel LLM inference on 8 GB host)..."
Start-Process "WindowsSandbox.exe" -ArgumentList $wsbTemp
