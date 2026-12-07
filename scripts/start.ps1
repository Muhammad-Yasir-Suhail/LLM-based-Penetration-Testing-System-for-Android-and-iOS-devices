param([Parameter(Mandatory)][ValidateSet('dashboard','static','ollama')][string]$Service)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$port = @{ dashboard = 3000; static = 8765; ollama = 11434 }[$Service]
$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
if ($listeners.Port -contains $port) { throw "Port $port is in use. Check the running service." }

switch ($Service) {
    'static' { & ./scripts/start-static-engine.ps1 }
    'dashboard' {
        if (-not (Test-Path .next/BUILD_ID)) { throw 'Run npm.cmd run build first.' }
        & npm.cmd start -- --hostname 127.0.0.1
    }
    'ollama' {
        $env:OLLAMA_HOST = '127.0.0.1:11434'
        $env:OLLAMA_MODELS = Join-Path (Get-Location) '.vulnscope/ollama-models'
        $env:OLLAMA_NUM_PARALLEL = '1'
        $env:OLLAMA_MAX_LOADED_MODELS = '1'
        $env:OLLAMA_NO_CLOUD = '1'
        & ollama serve
    }
}
exit $LASTEXITCODE
