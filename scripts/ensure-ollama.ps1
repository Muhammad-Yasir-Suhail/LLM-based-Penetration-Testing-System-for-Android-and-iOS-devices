# Make sure Ollama is running and the fine-tuned Copilot model is loaded.
# Called by `make run` / `make dev` so the Security Copilot uses the real model.
# Never fails the build: if the model is missing it prints how to fix it and exits 0
# (the Copilot still works with its heuristic fallback).

$ErrorActionPreference = 'SilentlyContinue'

$model = if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { 'pentest-qwen' }
$port  = 11434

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
function Test-Ollama { try { Invoke-WebRequest "http://localhost:$port/api/version" -UseBasicParsing -TimeoutSec 3 | Out-Null; return $true } catch { return $false } }
if (Test-Ollama) {
  Write-Host "[ollama] server already running on :$port"
} else {
  Write-Host "[ollama] starting server..."
  Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden
  for ($i = 0; $i -lt 15; $i++) { Start-Sleep -Seconds 1; if (Test-Ollama) { break } }
  if (Test-Ollama) { Write-Host "[ollama] server is up" } else { Write-Host "[ollama] WARNING: server did not start; Copilot will use fallback"; exit 0 }
}

# 3. Make sure the model exists; rebuild from the saved GGUF if it doesn't.
$have = (& $ollama list) -match $model
if ($have) {
  Write-Host "[ollama] model '$model' is loaded. Copilot ready."
  exit 0
}

Write-Host "[ollama] model '$model' not found; looking for a GGUF to build it..."
$gguf = Get-ChildItem "$env:USERPROFILE\ollama-models\*.gguf" -ErrorAction SilentlyContinue | Select-Object -First 1
$modelfile = "$env:USERPROFILE\ollama-models\Modelfile"
if ($gguf -and (Test-Path $modelfile)) {
  Push-Location "$env:USERPROFILE\ollama-models"
  & $ollama create $model -f Modelfile
  Pop-Location
  Write-Host "[ollama] built '$model' from $($gguf.Name)."
} else {
  Write-Host "[ollama] No GGUF in $env:USERPROFILE\ollama-models\ - download the trained model there"
  Write-Host "[ollama] and run:  ollama create $model -f Modelfile"
  Write-Host "[ollama] Until then the Copilot uses its heuristic fallback."
}
exit 0
