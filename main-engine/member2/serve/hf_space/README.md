---
title: VulnScope Pentest Model
emoji: 🛡️
colorFrom: red
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

# VulnScope — fine-tuned pentest model (serving Space)

This Hugging Face **Docker Space** serves the fine-tuned Qwen2.5-Coder GGUF over
**Ollama's HTTP API** at a permanent public URL. The VulnScope website calls it as
`OLLAMA_HOST`; nothing runs on your laptop.

**Files in this Space**
- `Dockerfile` — builds an Ollama image bound to port 7860.
- `start.sh` — starts Ollama and registers the model on boot.
- `Modelfile` — the `FROM` line must match your uploaded gguf's filename.
- `*.gguf` — **you upload this** (the model you trained in Colab, e.g. `unsloth.Q4_K_M.gguf`).

**Endpoints** (same as local Ollama, so the existing client works unchanged):
- `GET  /api/tags`  — lists the model (health check)
- `POST /api/chat`  — chat completion

Set the website / client env var to this Space's URL:
`OLLAMA_HOST=https://<your-username>-vulnscope-pentest-model.hf.space`

> Free CPU Space: sleeps after ~48h idle and cold-starts in ~30–90s. Open the URL
> once before a demo to wake it. 16 GB RAM is plenty for the 3B 4-bit model.
