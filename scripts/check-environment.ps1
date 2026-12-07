param([string]$Sdk)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
foreach ($command in 'node','npm.cmd','python','ollama') {
    $available = [bool](Get-Command $command -ErrorAction SilentlyContinue)
    Write-Host "${command}: $available"
}
$sdkRoot = if ($Sdk) { $Sdk } elseif ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { $env:ANDROID_SDK_ROOT }
foreach ($tool in 'adb','emulator') {
    $directory = if ($tool -eq 'adb') { 'platform-tools' } else { 'emulator' }
    $candidate = if ($sdkRoot) { Join-Path (Join-Path $sdkRoot $directory) "$tool.exe" }
    $location = if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
        (Resolve-Path -LiteralPath $candidate).Path
    } else {
        (Get-Command "$tool.exe" -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    }
    if (!$location) { $location = 'not found' }
    Write-Host "${tool}: $location"
}
$listeners = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
foreach ($port in 3000,8765,8766,11434) {
    Write-Host "Port $port occupied: $($listeners.Port -contains $port)"
}
if (Test-Path .venv/Scripts/python.exe) {
    & ./.venv/Scripts/python.exe -c 'from backend.static_engine.config import Config; from backend.static_engine.toolchain import commands; print({key: bool(value) for key, value in commands(Config()).items()})'
}
try {
    $tags = Invoke-RestMethod http://127.0.0.1:11434/api/tags -TimeoutSec 3
    Write-Host "Ollama models: $($tags.models.name -join ', ')"
} catch { Write-Host 'Ollama API unavailable.' }
