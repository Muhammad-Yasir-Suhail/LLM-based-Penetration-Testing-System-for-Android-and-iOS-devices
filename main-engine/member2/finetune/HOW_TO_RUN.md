# Step 2 — How to run the fine-tune (Google Colab)

This runs the notebook already in this folder:
`Qwen_QLoRA_Unsloth_Colab.ipynb`. It trains Qwen2.5-Coder on the Step 1
dataset with QLoRA, exports a 4-bit GGUF, and serves it over Ollama + ngrok.
You only **run** it — there is no new code to write.

Time: ~20–40 min on a free T4. Cost: free (Colab free tier is enough for the 3B model).

---

## What you need before you start
1. A Google account (for Colab).
2. The dataset file: `main-engine/member2/dataset/dataset_ast_hooks.jsonl`
   (already in the repo; this is the 400-example training set from Step 1).
3. A free **ngrok** account + authtoken — only needed for the last part
   (serving the model to the Main Engine). Sign up at https://dashboard.ngrok.com,
   then copy your authtoken from **Your Authtoken** in the sidebar.

---

## Procedure

### 1. Open the notebook in Colab
- Go to https://colab.research.google.com → **File → Upload notebook** →
  upload `finetune/Qwen_QLoRA_Unsloth_Colab.ipynb`.
- (Alternative: **File → Open notebook → GitHub tab**, paste the repo URL, pick the
  notebook. Works because the branch is on GitHub.)

### 2. Turn on the GPU
- **Runtime → Change runtime type → Hardware accelerator: T4 GPU → Save.**
- This is required — the training stack needs a CUDA GPU.

### 3. Run the cells top to bottom
Use **Shift+Enter** on each cell, or **Runtime → Run all** and watch each step.
What each section does, in order:

| Cell | What it does | What to watch for |
|------|--------------|-------------------|
| `!nvidia-smi` | Confirms the GPU | Should print a Tesla **T4** table. If it errors, the GPU isn't on — redo step 2. |
| Install Unsloth | Installs the training stack (~2–3 min) | Ends quietly (output is captured). |
| Configuration | Sets `BASE_MODEL`, epochs, LoRA rank, etc. | Leave defaults for a T4. Only switch `BASE_MODEL` to the 7B line if you have A100/L4. |
| Load base model | Downloads Qwen2.5-Coder-3B 4-bit | First run downloads a few GB. |
| Attach QLoRA adapters | Adds the trainable LoRA layers | Prints the % of params being trained (small). |
| **Upload dataset** | `files.upload()` pops a file picker | **Choose `dataset_ast_hooks.jsonl`** from your PC. |
| Load dataset | Renders rows with the Qwen chat template | Prints the row count (`400`) and a sample. |
| **Train** | The actual fine-tune (SFT) | This is the long one. A loss column prints every 10 steps and should trend **down**. |
| Smoke test | Feeds one unseen finding | Should print reasoning + a Frida hook + a patch. This is your "it learned" check. |
| Export GGUF | Merges LoRA + quantises to 4-bit | Produces `qwen_ast_pentest_lora/unsloth.Q4_K_M.gguf`. |

### 4. Serve it (Ollama + ngrok)
- In the **ngrok cell**, replace `PASTE_YOUR_NGROK_AUTHTOKEN` with your real
  authtoken, then run the Ollama-build cell and the ngrok cell.
- The ngrok cell prints a public URL like `https://xxxx.ngrok-free.app`.
  **That URL is `OLLAMA_HOST`** — the endpoint the Main Engine calls.

### 5. Download the model (optional but recommended)
- Run the last `files.download(gguf)` cell to save
  `unsloth.Q4_K_M.gguf` to your PC. Keep it — it's the portable, offline model
  for air-gapped local deployment, and so you don't have to retrain.

---

## Verifying it worked (what to show as evidence)
- **Training loss** went down across steps (screenshot the log).
- **Smoke-test output** shows step-by-step reasoning + a Frida hook + a remediation
  patch for an unseen finding (screenshot it).
- **`curl .../api/tags`** at the end lists `pentest-qwen` (model is being served).

## Connecting it back to this repo (local inference client)
Once ngrok prints the URL, the existing client talks to it with no code changes:

```powershell
# from main-engine/
$env:OLLAMA_HOST = "https://xxxx.ngrok-free.app"   # the ngrok URL
python -m member2.serve.ollama_client --model pentest-qwen
```

`member2/serve/ollama_client.py` sends prompts built by
`member2/rag/prompt_builder.py` to that endpoint. (It also has a `--mock` flag so
the rest of the pipeline runs without the GPU model.)

---

## Common snags
- **`nvidia-smi` not found / CUDA errors:** the GPU runtime isn't on → step 2, then
  **Runtime → Restart and run all**.
- **Colab disconnects mid-train:** free tier has idle limits. Keep the tab active;
  if it drops, re-run from the top (training must restart).
- **Out of memory on the 7B model:** stay on the default **3B** base for a T4.
- **ngrok "authentication failed":** the authtoken line still has the placeholder —
  paste your real token.
- **ngrok URL changes every run:** that's normal on the free tier; re-copy it into
  `OLLAMA_HOST` each session.
