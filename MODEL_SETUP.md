# Local Ollama model

The supplied `Qwen2.5-Coder-3B-Instruct.Q4_K_M.gguf` is 1,929,903,040 bytes. Ollama 0.40.17 reports `gguf`, architecture `qwen2`, 3,085,938,688 parameters, `Q4_K_M`, and `general.type=model`. The embedded tokenizer reports `gpt2` with `qwen2` pre-tokenization. The file loaded directly with no separate tokenizer, config, base weights, or adapter. Ollama reported an advertised context of 32,768 tokens. The file metadata and successful inference establish compatibility. They do not link this file to the training notebooks or prove fine-tuning.

In one PowerShell window run `./scripts/start.ps1 ollama`. From another, run `./scripts/import-model.ps1 -ModelPath 'C:/path/to/Qwen2.5-Coder-3B-Instruct.Q4_K_M.gguf'` once. Import copies the file into the ignored `.vulnscope/ollama-models` store. Start the dashboard and use Security Copilot's **Check connection** button.

The static ranking request uses a 2,048-token context and 256-token output budget, and releases the model after each review. Configure a loopback endpoint and registered model through `OLLAMA_HOST` and `OLLAMA_MODEL`. SHA-256 of the imported GGUF layer: `edb77b8c8617fd51a91923cdd09cdcba02dc5427aeb29c4210622773711e67f8`.

## Member 02 chat verification

Use the team-verified Ollama registration named `pentest-qwen`. Confirm its identity with `ollama show pentest-qwen` and compare the model digest to the training/export record. The older GGUF demonstration above has independent provenance. In the repository root, put `OLLAMA_MODEL=pentest-qwen` in `.env.local` if overriding an earlier configuration. Chat defaults to a 45-second timeout; set `OLLAMA_TIMEOUT_MS` in milliseconds for slower hardware.

Build with `npm.cmd run build` and launch with `make run`. Start the static service with `.\scripts\start.ps1 -Service static` when generating a new report. On the Copilot page, check the connection, select a saved analysis and ask for remediation. The model badge checks the installed tag; the provider on each answer records the inference outcome. Stop your own Ollama service and repeat to verify the labeled offline fallback. Chat uses the selected report’s evidence shortlist and the Findings page’s real analysis sessions.
