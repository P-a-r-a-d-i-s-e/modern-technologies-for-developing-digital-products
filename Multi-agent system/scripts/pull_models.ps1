$ErrorActionPreference = "Stop"

Write-Host "Checking Windows version compatibility (Ollama requires Windows 10 22H2 or newer)..."
$ver = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion")
Write-Host "Windows DisplayVersion: $($ver.DisplayVersion) | Build: $($ver.CurrentBuild)"

$models = @("qwen3:0.6b", "granite3.3:2b", "smollm2:1.7b")
foreach ($model in $models) {
    Write-Host "Pulling $model..."
    ollama pull $model
}

Write-Host "Done. Verify installed models with: incident-analyst models list"
