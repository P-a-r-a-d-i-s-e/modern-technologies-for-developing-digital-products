$ErrorActionPreference = "Stop"

Write-Host "Creating Python virtual environment (.venv)..."
python -m venv .venv
& .\.venv\Scripts\Activate.ps1

Write-Host "Upgrading pip and installing incident-analyst..."
python -m pip install --upgrade pip
pip install -e ".[dev]"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Copied .env.example to .env"
}

Write-Host "Running environment check..."
incident-analyst doctor
