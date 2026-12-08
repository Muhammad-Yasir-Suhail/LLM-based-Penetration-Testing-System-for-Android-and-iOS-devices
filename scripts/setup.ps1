$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
. "$PSScriptRoot/project-python.ps1"
if (-not (Test-Path -LiteralPath .venv)) {
    $launcher = Get-Command py -CommandType Application -ErrorAction SilentlyContinue
    if (!$launcher) { throw 'Install Python 3.12 with the Windows Python launcher (py), then rerun setup.' }
    & $launcher.Source -3.12 -c $PythonVersionCheck 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required for a fresh setup. Install it and rerun setup.' }
    & $launcher.Source -3.12 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Python environment creation failed.' }
}
Assert-ProjectPython
& ./.venv/Scripts/python.exe -m pip --version | Out-Null
if ($LASTEXITCODE -ne 0) {
    & ./.venv/Scripts/python.exe -m ensurepip
    if ($LASTEXITCODE -ne 0) { throw 'Could not install pip into the project environment.' }
}
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r member3/requirements.txt -r main-engine/member2/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
& npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'Node dependency installation failed.' }
& ./scripts/check-environment.ps1
