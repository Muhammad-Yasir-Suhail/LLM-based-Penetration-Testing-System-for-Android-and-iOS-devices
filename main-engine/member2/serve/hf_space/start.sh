#!/usr/bin/env bash
# Start Ollama bound to the HF port, register the fine-tuned model, keep serving.
set -euo pipefail

PORT="${OLLAMA_PORT:-7860}"
MODEL="${OLLAMA_MODEL:-pentest-qwen}"

# 1) Serve, bound to the port Hugging Face exposes publicly.
OLLAMA_HOST="0.0.0.0:${PORT}" ollama serve &

# 2) Talk to it locally while it comes up.
export OLLAMA_HOST="127.0.0.1:${PORT}"
echo "Waiting for Ollama to start on ${PORT}..."
until ollama list >/dev/null 2>&1; do sleep 1; done

# 3) Register the model from the local gguf (idempotent across restarts).
if ! ollama list | grep -q "${MODEL}"; then
  echo "Creating model '${MODEL}' from Modelfile..."
  ollama create "${MODEL}" -f /app/Modelfile
fi
echo "VulnScope model '${MODEL}' ready on :${PORT}"

# 4) Hand control back to the server so the container stays alive.
wait
