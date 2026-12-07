param([Parameter(Mandatory)][string]$ModelPath)
$ErrorActionPreference = 'Stop'
$file = Get-Item -LiteralPath $ModelPath
if ($file.PSIsContainer -or $file.Extension -ne '.gguf' -or $file.FullName.Contains('"')) { throw 'Select one local GGUF file.' }
Set-Location (Split-Path $PSScriptRoot -Parent)
$env:OLLAMA_HOST = '127.0.0.1:11434'
Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3 | Out-Null
New-Item -ItemType Directory -Force .vulnscope | Out-Null
$modelfile = Join-Path (Get-Location) '.vulnscope/Modelfile'
[IO.File]::WriteAllLines($modelfile, @("FROM `"$($file.FullName)`"", 'PARAMETER num_ctx 2048'))
& ollama create vulnscope-local -f $modelfile
exit $LASTEXITCODE
