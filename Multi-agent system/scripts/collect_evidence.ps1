$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"

if (Test-Path ".\.venv\Scripts\Activate.ps1") {
    & .\.venv\Scripts\Activate.ps1
} else {
    Write-Warning ".venv not found in current directory. Activate your virtual environment first if needed."
}

$captureDir = Join-Path (Get-Location).Path "local_capture"
New-Item -ItemType Directory -Force -Path $captureDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $captureDir "charts") | Out-Null

Write-Host "1/8 Capturing system info..."
@(
    "=== WINVER / OS ==="
    (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion" | Select-Object ProductName, DisplayVersion, CurrentBuild, UBR | Out-String)
    "=== CPU / RAM ==="
    (Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | Out-String)
    (Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory | Out-String)
    "=== PYTHON ==="
    (python --version 2>&1 | Out-String)
    "=== OLLAMA ==="
    (ollama --version 2>&1 | Out-String)
    (ollama list 2>&1 | Out-String)
) | Out-File (Join-Path $captureDir "01_system_info.txt") -Encoding UTF8

Write-Host "2/8 Running incident-analyst doctor..."
incident-analyst doctor 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "02_doctor.txt")

Write-Host "3/8 Running incident-analyst models list..."
incident-analyst models list 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "03_models_list.txt")

Write-Host "4/8 Running incident-analyst models benchmark (sequential 3 models)..."
incident-analyst models benchmark 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "04_models_benchmark.txt")
if (Test-Path ".\data\eval\results\latest_benchmark.json") {
    Copy-Item ".\data\eval\results\latest_benchmark.json" (Join-Path $captureDir "latest_benchmark.json") -Force
}

Write-Host "5/8 Running live incident-analyst analyze on incident-001 (--save-memory)..."
incident-analyst analyze .\data\samples\incident-001 --save-memory 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "05_analyze_incident_001.txt")
if (Test-Path ".\reports\incident-001") {
    Copy-Item ".\reports\incident-001" (Join-Path $captureDir "incident-001_report") -Recurse -Force
}

Write-Host "6/8 Running incident-analyst observability report..."
incident-analyst observability report --assets-dir (Join-Path $captureDir "charts") 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "06_observability.txt")
foreach ($obsFile in @("alerts.jsonl", "spans.jsonl", "events.jsonl", "metrics.db")) {
    $srcObs = Join-Path ".\var\observability" $obsFile
    if (Test-Path $srcObs) {
        Copy-Item $srcObs (Join-Path $captureDir $obsFile) -Force
    }
}

Write-Host "7/8 Running incident-analyst eval (10 synthetic cases)..."
incident-analyst eval 2>&1 | Tee-Object -FilePath (Join-Path $captureDir "07_eval.txt")
if (Test-Path ".\data\eval\results\latest_eval.json") {
    Copy-Item ".\data\eval\results\latest_eval.json" (Join-Path $captureDir "latest_eval.json") -Force
}

Write-Host "8/8 Running memory list/search and pytest..."
@(
    "=== MEMORY LIST ==="
    (incident-analyst memory list 2>&1 | Out-String)
    "=== MEMORY SEARCH ==="
    (incident-analyst memory search "PoolExhaustedError" 2>&1 | Out-String)
    "=== PYTEST ==="
    (pytest -v 2>&1 | Out-String)
) | Out-File (Join-Path $captureDir "08_memory_and_pytest.txt") -Encoding UTF8

$zipOut = Join-Path (Get-Location).Path "local_capture.zip"
if (Test-Path $zipOut) { Remove-Item $zipOut -Force }
Compress-Archive -Path (Join-Path $captureDir "*") -DestinationPath $zipOut
Write-Host "Done! Collected all outputs into: $zipOut"
