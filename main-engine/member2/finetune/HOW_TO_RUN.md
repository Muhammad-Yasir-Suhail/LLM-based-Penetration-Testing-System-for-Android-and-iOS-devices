# Step 2 — How to run the fine-tune (Google Colab, 100% free)

Runs the notebook in this folder (`Qwen_QLoRA_Unsloth_Colab.ipynb`). It trains
Qwen2.5-Coder on the Step 1 dataset with QLoRA, exports a **4-bit GGUF**, saves it to
**Google Drive** (train once), serves it with **Ollama**, and exposes it over a **free
Cloudflare Tunnel** so the Main Engine can call it. **No paid tools, no ngrok, no card.**

How the pieces fit:

```
  TRAIN ONCE (Colab T4)                 USE IT ANYTIME (any Colab session)
  train -> model.gguf -> Google Drive   reload gguf from Drive -> Ollama runs it
                                         -> cloudflared tunnel -> public URL
                                         -> Main Engine calls that URL
```

- The **GGUF is the model** — one file, yours forever, saved in Drive.
- **Ollama** runs the GGUF locally in the Colab VM (`localhost:11434`).
- **cloudflared** just gives that local port a public `*.trycloudflare.com` URL.
  It does not host anything; it's a free tunnel (ngrok's job, but free + no signup).

Time: ~20–40 min to train once. Reusing later: ~3–5 min (no training).

---

## What you need
1. A Google account (Colab + Drive).
2. The dataset: `main-engine/member2/dataset/dataset_ast_hooks.jsonl` (in the repo).

That's it. No ngrok account, no tokens, no payment.

---

## A) First time — train the model

1. **Open the notebook** — https://colab.research.google.com → *File → Upload notebook*
   → `finetune/Qwen_QLoRA_Unsloth_Colab.ipynb` (or *File → Open notebook → GitHub*).
2. **GPU on** — *Runtime → Change runtime type → T4 GPU → Save*.
3. **Leave the "Reuse" cell** near the top as-is — its `REUSE_FROM_DRIVE = False`
   default makes it a no-op on a first run (no Drive prompt, no error), so *Run all* works.
4. **Run top to bottom** (*Runtime → Run all*, or Shift+Enter each):
   - Reuse cell → prints "training from scratch" and does nothing (first run).
   - `!nvidia-smi` → should show a **T4**.
   - Install Unsloth (~2–3 min).
   - Config → leave defaults (3B model fits a T4). 
   - Load base model → downloads ~2 GB.
   - Attach QLoRA adapters.
   - **Dataset cell** → pulls `dataset_ast_hooks.jsonl` (public repo via `wget`, or a file
     picker if you kept the upload version).
   - **Train** → the long step; the loss should trend **down**.
   - Smoke test → prints reasoning + a Frida hook + a patch (your "it learned" proof).
   - **Export GGUF** → makes `qwen_ast_pentest_lora/unsloth.Q4_K_M.gguf`.
   - **8b. Save to Google Drive** → mounts Drive, copies the GGUF to
     `MyDrive/vulnscope_model/`. (Approve the Drive permission popup.)
5. **Serve it** (section 9):
   - Ollama install + `ollama create` cell → builds the `pentest-qwen` model.
   - **Cloudflare tunnel cell** → downloads `cloudflared`, starts the tunnel, and prints:
     `Main Engine should call OLLAMA_HOST = https://xxxx.trycloudflare.com`
   - It then `curl`s `/api/tags` and should list `pentest-qwen`.
6. Copy that `https://....trycloudflare.com` URL — that's your **`OLLAMA_HOST`**.

> Keep the Colab tab open while you use the model — the tunnel and the server live
> only as long as the session. Closing it (or a disconnect) ends the URL; just re-run
> section B to get a fresh one. **You never retrain** — the model is in Drive.

---

## B) Later — reuse the model (no training)

1. Open the same notebook, **GPU not even required** (Ollama can serve on CPU).
2. In the **"Reuse" cell** near the top, set `REUSE_FROM_DRIVE = True` and run it → it
   mounts Drive (approve the popup), copies the saved GGUF back, sets `OUTPUT_DIR`/`OLLAMA_MODEL`.
3. Jump to **section 9** and run the Ollama cell + the Cloudflare tunnel cell.
4. Copy the new `https://....trycloudflare.com` URL (it changes each session).

---

## Point the Main Engine at it
From `main-engine/`, give the client the tunnel URL and call it:

```powershell
$env:OLLAMA_HOST = "https://xxxx.trycloudflare.com"   # from the notebook
python -m member2.serve.ollama_client --model pentest-qwen
```

`serve/ollama_client.py` sends prompts from `rag/prompt_builder.py` to that URL.
(`--mock` still runs the pipeline with no model, for offline tests.)

---

## Proof it worked (for your evaluation)
- Training **loss trending down** (screenshot the log).
- **Smoke-test output**: reasoning + Frida hook + remediation patch for an unseen finding.
- The tunnel cell's **`/api/tags`** lists `pentest-qwen`.
- The Main Engine client returns a real answer (`used_model: True`).

---

## Common snags
- **`nvidia-smi` not found:** GPU runtime isn't on → step A2, then *Runtime → Restart and run all*.
- **Drive popup didn't appear / "mount failed":** re-run the Drive cell and approve access.
- **Tunnel URL not printed:** re-run the Cloudflare cell (it retries reading the log for ~80s).
- **Colab disconnects:** free-tier idle/again limits. Re-run section B; model stays in Drive.
- **Out of memory on 7B:** stay on the default **3B** base for a T4.
- **GPU usage limit hit:** that's Colab's rolling cap from heavy use — wait it out, or train on
  **Kaggle** (30 free GPU-hrs/week) with the same notebook.
