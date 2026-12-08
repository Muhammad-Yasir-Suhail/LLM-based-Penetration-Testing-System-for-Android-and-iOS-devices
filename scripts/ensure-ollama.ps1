# Make sure Ollama is running and the fine-tuned Copilot model is loaded.
# Called by `make run` / `make dev` so the Security Copilot uses the real model.
# Never fails the build: if the model is missing it prints how to fix it and exits 0
# (the Copilot still works with its heuristic fallback).

$ErrorActionPreference = 'SilentlyContinue'

$model = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { 'pentest-qwen' }
$endpoint = if ($env:OLLAMA_HOST) { $env:OLLAMA_HOST.TrimEnd('/') } else { 'http://127.0.0.1:11434' }
if ($endpoint -notmatch '^http://(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?$') {
  Write-Host '[ollama] Configure a loopback HTTP endpoint for local inference.'
  exit 0
}
$env:OLLAMA_HOST = $endpoint
# 1. Find ollama.exe (PATH, then the default Windows install location).
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) {
  $cand = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
  if (Test-Path $cand) { $ollama = $cand }
}
if (-not $ollama) {
  Write-Host "[ollama] not installed. Copilot will use its heuristic fallback."
  Write-Host "[ollama] install it with:  winget install Ollama.Ollama"
  exit 0
}

# 2. Make sure the server is up (start it if not).
function Test-Ollama { try { Invoke-WebRequest "$endpoint/api/version" -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false } }
if (Test-Ollama) {
  Write-Host "[ollama] server already running at $endpoint"
} else {
  Write-Host "[ollama] starting server..."
  Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden
  for ($i = 0; $i -lt 15; $i++) { Start-Sleep -Seconds 1; if (Test-Ollama) { break } }
  if (Test-Ollama) { Write-Host "[ollama] server is up" } else { Write-Host "[ollama] WARNING: server did not start; Copilot will use fallback"; exit 0 }
}

# Preload only the named model already installed by its owner.
try {
  $names = (Invoke-RestMethod "$endpoint/api/tags" -TimeoutSec 3 -ErrorAction Stop).models.name
  $tag = if ($model.Contains(':')) { $model } else { "${model}:latest" }
  if ($names -notcontains $tag) {
    Write-Host "[ollama] Model $model is missing. Register the team model to enable inference."
  } else {
    Invoke-RestMethod "$endpoint/api/generate" -Method Post -ContentType 'application/json' -TimeoutSec 45 -ErrorAction Stop -Body (@{model=$model;stream=$false} | ConvertTo-Json) | Out-Null
    Write-Host "[ollama] Preloaded $model."
  }
} catch { Write-Host '[ollama] Preload unavailable. Dashboard startup will continue.' }
exit 0
