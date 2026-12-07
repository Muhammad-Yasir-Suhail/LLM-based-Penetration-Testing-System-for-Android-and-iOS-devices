# Local Ollama model

The supplied `Qwen2.5-Coder-3B-Instruct.Q4_K_M.gguf` is 1,929,903,040 bytes. Ollama 0.40.17 reports `gguf`, architecture `qwen2`, 3,085,938,688 parameters, `Q4_K_M`, and `general.type=model`. The embedded tokenizer reports `gpt2` with `qwen2` pre-tokenization. The file loaded directly with no separate tokenizer, config, base weights, or adapter. Ollama reported an advertised context of 32,768 tokens. The file metadata and successful inference establish compatibility. They do not link this file to the training notebooks or prove fine-tuning.

In one PowerShell window run `./scripts/start.ps1 ollama`. From another, run `./scripts/import-model.ps1 -ModelPath 'C:/path/to/Qwen2.5-Coder-3B-Instruct.Q4_K_M.gguf'` once. Import copies the file into the ignored `.vulnscope/ollama-models` store. Start the dashboard and use Security Copilot's **Check connection** button.

The server permits one inference request at a time, uses a 2,048-token context and 256-token output budget, and releases the model after each review. Configure a loopback endpoint and registered model through `OLLAMA_HOST` and `OLLAMA_MODEL`. SHA-256 of the imported GGUF layer: `edb77b8c8617fd51a91923cdd09cdcba02dc5427aeb29c4210622773711e67f8`.
