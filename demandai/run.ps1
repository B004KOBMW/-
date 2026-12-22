# DemandAI launcher for Windows PowerShell.
# If scripts are blocked, run once:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = ".venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
    Write-Host "[1/3] Creating virtual environment .venv ..."
    if (Test-Path ".venv") { Remove-Item ".venv" -Recurse -Force }
    try { py -3.12 -m venv .venv } catch { }
    if (-not (Test-Path $py)) { python -m venv .venv }
    if (-not (Test-Path $py)) { throw "Python not found. Install Python 3.12 from python.org (Add to PATH)." }

    Write-Host "[2/3] Installing packages, this takes 5-10 minutes the first time ..."
    & $py -m pip install --upgrade pip
    & $py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    & $py -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Package installation failed." }
}

Write-Host "[3/3] Starting server. Open http://localhost:8000 (first start 1-3 min). Stop: Ctrl+C"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
