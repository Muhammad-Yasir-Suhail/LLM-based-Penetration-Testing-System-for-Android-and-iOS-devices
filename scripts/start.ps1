param(
    [ValidateSet('all','dashboard','static','ollama')][string]$Service = 'all',
    [string]$Avd,
    [string]$Sdk,
    [ValidateRange(1,65535)][int]$ReconPort = 8766
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($Service -eq 'all') {
    . "$PSScriptRoot/project-python.ps1"
    Assert-ProjectPython
    $launchArgs = @()
    if ($Avd) { $launchArgs += @('--avd', $Avd, '--recon-port', "$ReconPort") }
    if ($Sdk) { $launchArgs += @('--sdk', $Sdk) }
    & $ProjectPython scripts/start-local.py @launchArgs
    exit $LASTEXITCODE
}
$port = @{ dashboard = 3000; static = 8765; ollama = 11434 }[$Service]
$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
if ($listeners.Port -contains $port) {
    $owners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object {
            $process = Get-Process -Id $_ -ErrorAction SilentlyContinue
            "PID $_ ($($process.ProcessName))"
        })
    $detail = if ($owners.Count) { $owners -join ', ' } else { 'owner unavailable' }
    throw "Port $port is in use: $detail. Check the running service."
}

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
