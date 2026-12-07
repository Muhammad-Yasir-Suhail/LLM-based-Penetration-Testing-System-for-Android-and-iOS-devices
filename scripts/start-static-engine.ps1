$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
. "$PSScriptRoot/project-python.ps1"
Assert-ProjectPython
& $ProjectPython -m backend.static_engine.api
exit $LASTEXITCODE
