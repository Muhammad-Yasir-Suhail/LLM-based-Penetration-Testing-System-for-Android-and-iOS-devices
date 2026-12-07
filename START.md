# Start / Restart VulnScope — `make` commands

All commands run from the project folder in **PowerShell**.

## One-time: install `make`
```powershell
winget install ezwinports.make
```
Close and reopen PowerShell afterward so `make` is on PATH. (Alternatives: `choco install make` or `scoop install make`.)

---

## Which command, when

| Situation | Command |
|---|---|
| **First time**, or after `git pull` | `make setup` then `make run` |
| **Run it** (normal) | `make run` |
| **Restart** / an old server is stuck | `make run`  *(it stops the old one first)* |
| **Dev mode** (hot reload while coding) | `make dev` |
| **Stop** the running server | `make stop` |
| **Clean everything** (stop servers + delete build & logs) | `make clean` |
| **Static-analysis engine** (for `/static-analysis`, separate terminal) | `make engine` |
| See all commands | `make help` |

App opens at **http://localhost:3000**. Press **Ctrl+C** in the terminal to stop it.

---

## Security Copilot — the fine-tuned model

`make run` and `make dev` **automatically start Ollama and load the `pentest-qwen` model**, so the
Security Copilot answers from your fine-tuned model. You don't run anything extra — just `make run`.

How it stays set up between reboots:
- The `pentest-qwen` model is saved inside Ollama permanently (no retraining, no re-`create`).
- `.env.local` (points the app at `http://localhost:11434`) stays in the project.
- Ollama auto-starts on Windows login; `make run` also starts it if it isn't up.

If the Copilot ever shows **"Heuristic engine (fine-tuned model offline)"**, Ollama or the model isn't
loaded. Fix it with `make ollama` (or reinstall the model — see below).

**If the model is ever missing** (e.g. new machine): download the trained GGUF into
`%USERPROFILE%\ollama-models\` (keep the `Modelfile` there too), then run `make ollama` once — it
rebuilds `pentest-qwen` from the GGUF automatically.

| Copilot command | What it does |
|---|---|
| `make ollama` | Start Ollama + load the Copilot model (run by `make run` automatically) |

---

### Typical flows
- **Just run / restart:** `make run`  *(starts Ollama + model + app)*
- **Fresh start after pulling new code:** `make setup` then `make run`
- **Something is broken / stale page:** `make clean` then `make setup` then `make run`
- **Copilot says "offline":** `make ollama`

> No `make`? The same steps as plain commands are in [RUN-FAST.md](RUN-FAST.md); full explanations in [run.md](run.md).
