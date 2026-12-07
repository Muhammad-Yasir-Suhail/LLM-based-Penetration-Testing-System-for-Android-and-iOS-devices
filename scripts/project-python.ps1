$ProjectPython = Join-Path (Split-Path $PSScriptRoot -Parent) '.venv/Scripts/python.exe'
$PythonVersionCheck = 'import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) else 1)'

function Assert-ProjectPython {
    if (!(Test-Path -LiteralPath $ProjectPython -PathType Leaf)) {
        throw 'Project Python missing. Run .\scripts\setup.ps1. If .venv already exists, rename it first.'
    }
    & $ProjectPython -c $PythonVersionCheck
    if ($LASTEXITCODE -ne 0) {
        throw 'Incompatible .venv. Close VulnScope, rename .venv to .venv-old, and rerun .\scripts\setup.ps1 with Python 3.12 installed.'
    }
}
