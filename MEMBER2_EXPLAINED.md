# Member 2 — Complete Explanation (Main Engine: Fine-Tuning, RAG, PTG Planner & Recon Evaluation)

This document explains **everything Member 2 built**, how the pieces fit together, and
**which external tool is used where and how**. It is the single reference for the Member 2
module (`main-engine/member2/`).

---

## 1. What Member 2 is (role in the overall system)

The project is an **autonomous mobile-application penetration-testing engine** split across
three members connected by JSON contracts:

```
Member 1 (static engine)        Member 2 (AI core)                 Member 3 (dynamic)
decompile APK                   turn findings into intelligence    drive the emulator
   │                                   │                                   │
   └──►  app_schema.json  ──────►  PTG planner + RAG + fine-tuned model ──►  ptg_graph.json  ──►  emulator/Frida
```

**Member 2 is the brain of the engine.** It consumes Member 1's `app_schema.json` (the static
findings) and produces:
- a **fine-tuned local LLM** that converts a finding into a **Frida hook + a code remediation**,
- a **RAG layer** that grounds that model in verified security knowledge,
- a **PTG (Penetration Task Graph) planner** that orders the attack steps safely,
- an **evaluation harness** that proves the detection and the model actually work.

### Interface contract (module independence)
| | Contract file | Meaning |
|---|---|---|
| **Consumes** | `interfaces/app_schema.contract.json` | the static findings from Member 1 |
| **Produces** | `interfaces/ptg_graph.contract.json` | the ordered task graph for the dynamic phase |

Everything is developed and unit-tested against **sample** `app_schema.json` files, with **no**
dependency on a running emulator, proxy, or model — this is the "module independence" guarantee.

---

## 2. The five steps (what each one does)

### Step 1 — Fine-tuning dataset creation
`dataset/build_dataset.py` generates **382** instruction **Chain-of-Thought (CoT)** examples
(`dataset_ast_hooks.jsonl`), each mapping **one AST finding → grounded reasoning → a Frida hook →
a source-code remediation patch**, tagged with its **OWASP MASVS** control.

- Covers **16 vulnerability categories** across **8 OWASP MASVS controls**, and exercises all
  **16 verified Frida hook templates**.
- Two **disjoint** files so evaluation measures *generalisation*, not memorisation:
  - `dataset_ast_hooks.jsonl` (**train**) — 6 apps + real InsecureBankv2 findings + secure/negative cases.
  - `dataset_ast_hooks.eval.jsonl` (**held-out**) — 2 unseen apps + real AndroGoat findings.
- Real, cited public sources (`dataset/sources/` + `CITATIONS.md`): the **Android violation→fix
  dataset** (Braconaro & Losiouk, CODASPY 2025) for real snippet→fix pairs, and the **OWApp
  Benchmark** (Ferrari et al., IEEE EuroS&PW 2025) for real OWASP-MASTG vulnerable apps.

### Step 2 — Model fine-tuning & deployment
`finetune/Qwen_QLoRA_Unsloth_Colab.ipynb` fine-tunes **Qwen2.5-Coder-3B-Instruct (4-bit)** with
**QLoRA via Unsloth** on a free Colab **T4 GPU**.

- Config: LoRA r=16, alpha=16, 2 epochs, effective batch 8, lr 2e-4, 96 steps.
- **Training converged** — loss fell to ~**0.04** by step 90/96.
- Exports a **4-bit GGUF** (`q4_k_m`), saved to **Google Drive** (train once, reuse forever).
- Served with **Ollama** (model name `pentest-qwen`) using `finetune/Modelfile`.

### Step 3 — RAG store & few-shot prompt engine
`rag/store.py` loads **16 verified Frida hook templates** (`rag/frida_templates/`) and
**12 OWASP MASVS vectors** (`rag/owasp_masvs.json`) into a **dependency-free TF-IDF cosine
retriever**. `rag/prompt_builder.py` then, for each finding:
1. maps the finding's category to **retrieval tags** (`CATEGORY_TAGS`),
2. pulls the most relevant **Frida templates** and **MASVS controls** from the store,
3. injects a few **verified few-shot CoT examples**,
4. assembles a grounded **chat prompt** (system + user) for the fine-tuned model.

The system prompt forces the model to **"never invent class, method, or URI names not present in
the finding"** — this is the anti-hallucination guardrail.

### Step 4 — PTG (Penetration Task Graph) planner
`ptg/planner.py` converts `app_schema.json` into a **Directed Acyclic Graph** using **NetworkX**,
enforcing the causal chain:

```
Recon → SSL Unhooking → API Interception → Business Logic Exploitation
```

so the downstream (Member 3) agent can never run a step before its precondition or loop forever.
Exported content providers branch off recon (adb-shell SQLi needs no SSL). Output conforms to the
`ptg_graph.json` contract.

### Step 5 — Phase-1 Reconnaissance evaluation
`eval/recon_eval.py` scores a generated schema against curated expert ground-truth keys for
**InsecureBankv2** and **AndroGoat**, reporting **Precision / Recall / F1 / Jaccard**.
`eval/model_eval.py` scores the model's actual answers (base vs fine-tuned) — see §5 for results.

---

## 3. Which tool is used where, and how (the tool map)

| Tool / model / template | Where it is used | How it is used |
|---|---|---|
| **Qwen2.5-Coder-3B-Instruct (4-bit)** | Step 2 — base model | The foundation model that gets fine-tuned; chosen because the 3B 4-bit size fits a free Colab T4. |
| **Unsloth (QLoRA)** | Step 2 — fine-tuning | Runs the low-VRAM QLoRA fine-tune loop and exports the GGUF. |
| **Hugging Face libs** (trl, peft, accelerate, bitsandbytes, datasets) | Step 2 — training infra | Provide the trainer, LoRA adapters, 4-bit quantisation and data loading under Unsloth. |
| **Google Colab (T4 GPU)** | Step 2 — compute | The free GPU runtime where training happens (notebook runs top-to-bottom). |
| **Google Drive** | Step 2 — storage | Stores the trained GGUF so you train once and reuse it in any later session. |
| **GGUF (Q4_K_M)** | Step 2 — packaging | The portable quantised model file format Ollama loads. |
| **Ollama** | Step 2/serving + inference | Loads the GGUF and exposes an HTTP API (`/api/chat`, `/api/tags`); `serve/ollama_client.py` calls it. |
| **Ollama Modelfile** (template) | Serving config | Sets the system prompt, stop token (`<|im_end|>`), `num_ctx 4096`, temperature 0.2. |
| **cloudflared** (Cloudflare quick tunnel) | Serving (Colab path) | Gives the Colab-hosted Ollama a temporary public `*.trycloudflare.com` URL — no account/token. |
| **Hugging Face Spaces (Docker)** | Serving (hosted path) | *Alternative* permanent hosting of the same Ollama API (`serve/hf_space/`), via a Docker image. |
| **NetworkX** | Step 4 — PTG planner | Builds and validates the DAG of attack tasks (acyclic, dependency-ordered). |
| **Python standard library** (TF-IDF, urllib) | Steps 1/3/5 + client | Implements the RAG retriever, prompt builder, evaluation scorers and the Ollama client — no heavy deps. |
| **pytest** | All steps — testing | 52 unit tests across dataset, RAG, PTG, eval and serving. |
| **16 Frida hook templates** | Step 3 — RAG grounding | Verified JS hooks retrieved and injected as context so the model adapts real hooks, not invented ones. |
| **12 OWASP MASVS vectors** | Step 3 — RAG grounding | Map each finding to the correct security control for grounded citations. |
| **Android violation→fix dataset** (CODASPY 2025) | Step 1 — data source | Real `vulnerable_snippet → fix` pairs converted into CoT training rows. |
| **OWApp Benchmark** (EuroS&PW 2025) | Step 1 — data source | Real OWASP-MASTG vulnerable apps used to build training/eval data. |
| **InsecureBankv2 / AndroGoat** | Step 5 — benchmarks | Apps with expert ground-truth keys used to measure detection P/R/F1/Jaccard. |

> **Serving: Cloudflare vs Hugging Face are alternatives, not both at once.**
> - **Cloudflare tunnel** = quick/temporary URL while the model runs inside a Colab session (dies when the session ends).
> - **Hugging Face Space** = permanent hosted URL (sleeps after ~48h idle, cold-starts in ~30–90s).
> Either way the web app just points its `OLLAMA_HOST` at the chosen URL.

---

## 4. How the model is actually served and consumed

```
  TRAIN ONCE (Colab T4)                 SERVE (one of two)                CONSUME
  train → model.gguf → Google Drive     A) Colab + Ollama + cloudflared   OLLAMA_HOST = that URL
                                         B) Hugging Face Docker Space      → ollama_client.py  (CLI)
                                                                           → /api/copilot      (web app)
```

- **`serve/ollama_client.py`** — stdlib client; `analyse_finding()` sends a `prompt_builder`
  prompt to Ollama and returns the model's answer. Has a `--mock` mode so the pipeline runs with
  no model present.
- **Web app Security Copilot** — `/api/copilot` (added in the website) calls the same Ollama
  `OLLAMA_HOST`/`pentest-qwen`; if the model is offline it falls back to the heuristic engine.

Serving fixes learned during the live run (documented so it reproduces):
- Unsloth writes the GGUF to a `*_gguf` sibling of `OUTPUT_DIR` → the Ollama cell globs recursively.
- The Ollama install script needs `zstd` (`apt-get install -y zstd`).
- Ollama rejects non-local `Host` headers behind a tunnel → run cloudflared with
  `--http-host-header localhost:11434`.

---

## 5. Results (evidence it works)

### Detection (Step 5 — recon eval, local)
| Benchmark | Precision | Recall | F1 | Jaccard |
|---|---|---|---|---|
| InsecureBankv2 | 0.929 | 0.929 | 0.929 | 0.867 |
| AndroGoat | 0.909 | 0.909 | 0.909 | 0.833 |
| **Macro avg** | **0.919** | **0.919** | **0.919** | **0.850** |

### Model quality (Step 5c — live base vs fine-tuned, 107 held-out findings)
| Metric | Base `qwen2.5-coder:3b` | Fine-tuned `pentest-qwen` |
|---|---|---|
| **Overall** | **0.215** | **0.766** |
| OWASP control cited correctly | 0.598 | 0.822 |
| Grounded (no hallucinated class/method/URI) | 0.467 | 0.935 |
| Produces a Frida hook | 1.000 | 0.972 |
| Produces a remediation patch | 1.000 | 1.000 |

**Takeaway:** fine-tuning raises overall answer quality **~3.5×** (0.215 → 0.766). The decisive
gains are **grounding** (0.467 → 0.935) and **OWASP citation** (0.598 → 0.822) — the base model
invents identifiers, the fine-tuned one stays faithful to the finding.

---

## 6. How to run (summary)

```bash
# from main-engine/
python -m venv .venv && . .venv/Scripts/activate
pip install -r member2/requirements.txt          # only networkx + pytest

python -m pytest member2/tests -q                 # 52 tests
python -m member2.dataset.build_dataset           # Step 1: build train + held-out
python -m member2.rag.prompt_builder              # Step 3: example assembled prompt
python -m member2.ptg.planner interfaces/samples/insecurebankv2.app_schema.json -o ptg_graph.json  # Step 4
python -m member2.eval.recon_eval                 # Step 5: detection P/R/F1/Jaccard

# Step 2 fine-tuning runs on Colab (finetune/HOW_TO_RUN.md), then serve + compare:
python -m member2.eval.model_eval --model pentest-qwen --base-model qwen2.5-coder:3b --host "$OLLAMA_HOST"
```

---

## 7. File layout

```
main-engine/member2/
  interfaces/   app_schema + ptg_graph JSON contracts, sample schemas
  dataset/      Step 1: CoT dataset builder + dataset_ast_hooks.jsonl (+ cited real sources)
  finetune/     Step 2: QLoRA/Unsloth Colab notebook, Modelfile, HOW_TO_RUN.md, Colab deps
  rag/          Step 3: RAG store, 16 Frida templates, 12 OWASP MASVS vectors, prompt builder
  serve/        Ollama inference client (stdlib, --mock); hf_space/ = Hugging Face Docker serving
  ptg/          Step 4: NetworkX PTG planner
  eval/         Step 5: recon P/R/Jaccard + model_eval (base vs fine-tuned) + results/
  tests/        pytest suite (52 tests)
```

---

### One-line summary
Member 2 takes Member 1's static findings and turns them into an **ordered, safe attack plan
(NetworkX PTG)** and **grounded, model-generated Frida hooks + remediations** from a **QLoRA
fine-tuned Qwen2.5-Coder** served via **Ollama** (publicly reachable through **Cloudflare** *or* a
**Hugging Face Space**), with detection and model quality both proven by a reproducible evaluation
harness.
