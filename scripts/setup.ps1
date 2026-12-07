$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .venv/Scripts/python.exe)) {
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python environment creation failed.' }
}
& ./.venv/Scripts/python.exe -m pip --version | Out-Null
if ($LASTEXITCODE -ne 0) {
    & ./.venv/Scripts/python.exe -m ensurepip
    if ($LASTEXITCODE -ne 0) { throw 'Could not install pip into the project environment.' }
}
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r member3/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
& npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'Node dependency installation failed.' }
& ./scripts/check-environment.ps1
