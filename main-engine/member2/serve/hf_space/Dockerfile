# Hugging Face Space (Docker SDK) that serves the fine-tuned GGUF over Ollama's
# HTTP API, so the VulnScope website can call it at a permanent URL — no notebook,
# no laptop, no GPU (CPU inference is fine for the 3B 4-bit model).
#
# Put your trained model (e.g. unsloth.Q4_K_M.gguf) in this Space's Files, next to
# this Dockerfile, then the Space builds and serves it automatically.

FROM ollama/ollama:latest

# HF Spaces run the container as a non-root user; give it a writable HOME + model dir.
ENV HOME=/app \
    OLLAMA_MODELS=/app/.ollama/models \
    OLLAMA_MODEL=pentest-qwen \
    OLLAMA_PORT=7860

WORKDIR /app
COPY --chown=1000:1000 Modelfile /app/Modelfile
COPY --chown=1000:1000 start.sh  /app/start.sh
COPY --chown=1000:1000 *.gguf    /app/
RUN chmod +x /app/start.sh && mkdir -p /app/.ollama/models && chmod -R 777 /app

# HF routes the public https URL to this port.
EXPOSE 7860
ENTRYPOINT ["/app/start.sh"]
