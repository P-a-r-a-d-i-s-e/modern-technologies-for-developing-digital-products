$ErrorActionPreference = "Stop"

if (Test-Path ".\.venv\Scripts\Activate.ps1") {
    & .\.venv\Scripts\Activate.ps1
}

Write-Host "Running offline mock workflow demo..."
incident-analyst demo --offline

Write-Host "Rendering observability charts..."
incident-analyst observability report
