# DeskSticky launcher (PowerShell fallback if run.bat misbehaves).
# ASCII only. Usage: powershell -ExecutionPolicy Bypass -File .\run.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
Write-Host "[DeskSticky] folder: $PWD"
try {
    if (-not (Test-Path 'main.pyw')) {
        throw 'main.pyw not found. Extract the whole zip first.'
    }
    if (-not (Test-Path '.venv\Scripts\python.exe')) {
        Write-Host '[DeskSticky] first run: creating virtual environment...'
        if (Get-Command py -ErrorAction SilentlyContinue) {
            py -3 -m venv .venv
        } else {
            python -m venv .venv
        }
    }
    if (-not (Test-Path '.venv\Scripts\python.exe')) {
        throw 'Failed to create .venv. Is Python 3.11+ installed? Check: py -V'
    }
    & '.venv\Scripts\python.exe' -c 'import PySide6' 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host '[DeskSticky] installing dependencies, only needed once...'
        & '.venv\Scripts\python.exe' -m pip install --upgrade pip
        & '.venv\Scripts\python.exe' -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Dependency install failed. Check network.' }
    }
    Write-Host '[DeskSticky] starting app...'
    Start-Process '.venv\Scripts\pythonw.exe' -ArgumentList 'main.pyw'
} catch {
    Write-Host "[ERROR] $_" -ForegroundColor Red
    Read-Host 'Press Enter to close'
    exit 1
}
