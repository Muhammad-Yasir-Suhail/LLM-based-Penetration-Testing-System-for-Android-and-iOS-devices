# Member 2 — Step 2 (fine-tune) + Step 5 (evaluation) results

Captured from the actual Colab run on 2026-12-06 and local evaluation.

## Step 2 — Fine-tuning (Google Colab, T4 GPU) — DONE
- Base model: `unsloth/Qwen2.5-Coder-3B-Instruct-bnb-4bit` (4-bit), QLoRA via Unsloth.
- Data: `dataset_ast_hooks.jsonl` — **382** real/synthetic AST-finding → Frida-hook + remediation
  examples (pulled into Colab from the public repo).
- Config: LoRA r=16, alpha=16, 2 epochs, batch 2 × grad-accum 4 (eff. 8), lr 2e-4, 96 steps.
- **Training converged**: loss fell to ~**0.04** by step 90/96.
- **Smoke test (unseen finding)** — for an unseen `ssl_trustmanagers` finding
  (`com.example.app.LoginActivity.checkServerTrusted`), the fine-tuned model produced a
  correct **Frida SSL-pinning-bypass hook** (registers a permissive `X509TrustManager` and
  hooks `SSLContext.init`) **+ cited `MASVS-NETWORK-1`** + a structured finding. The model
  learned the finding → hook + MASVS mapping.
- 4-bit GGUF exported (`qwen_ast_pentest_lora/*.gguf`, q4_k_m).

## Step 5 — Phase-1 Recon Evaluation (local, `member2.eval.recon_eval`) — DONE
Precision / Recall / F1 / Jaccard vs expert ground-truth keys:

| Benchmark | Precision | Recall | F1 | Jaccard | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| InsecureBankv2 | 0.929 | 0.929 | 0.929 | 0.867 | 13 | 1 | 1 |
| AndroGoat | 0.909 | 0.909 | 0.909 | 0.833 | 10 | 1 | 1 |
| **Macro avg** | **0.919** | **0.919** | **0.919** | **0.850** | | | |

(Expected FP/FN by design: InsecureBankv2 `superAdminPin` UI-constant FP + `PostLogin:File`
logging FN; AndroGoat duplicate `WebViewActivity` FP + `InsecureDataStorage3Activity:File` FN.)

## Step 5b — Model-answer scorer (local, `member2.eval.model_eval --gold`) — DONE
Scoring the held-out set's gold reference answers validates the harness:
`owasp_ok 1.000 · frida_ok 1.000 · remediation_ok 1.000 · grounded_ok 1.000 · overall 1.000` (n=107).

## PENDING — live base-vs-fine-tuned comparison
`model_eval --model pentest-qwen --base-model qwen2.5-coder:3b --host <OLLAMA_HOST>` needs the
served model. In the autonomous run the **free Cloudflare quick tunnel did not register a public
URL** (rate-limited), so the live table could not be produced. To complete it, serve the model
(stable tunnel, a persistent host, or Kaggle) and run the command above; the fine-tuned model is
already trained and its GGUF exported.
