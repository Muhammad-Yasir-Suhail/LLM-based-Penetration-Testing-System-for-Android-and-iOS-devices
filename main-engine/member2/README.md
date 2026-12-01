# Member 2 — Fine-Tuning Pipeline, RAG Store, PTG Planner & Recon Evaluation

**FYP 1 module · Git branch `feature/finetune-ptg-eval`**
Part of the *Main Engine: Autonomous Mobile Application Penetration Testing System*.

Member 2 owns the core AI intelligence of the engine: it turns Member 1's static schema
into training data, a fine-tuned local model, a retrieval-augmented prompt pipeline, a
causal task-graph planner, and a reconnaissance evaluation harness.

## Interface contract (module independence)

| | Contract | File |
|---|---|---|
| **Consumes** | `app_schema.json` (Member 1, `feature/static-ast-engine`) | [`interfaces/app_schema.contract.json`](interfaces/app_schema.contract.json) |
| **Produces** | `ptg_graph.json` (to the FYP‑2 dynamic members) | [`interfaces/ptg_graph.contract.json`](interfaces/ptg_graph.contract.json) |

Everything here is developed and unit-tested against **mock/sample** `app_schema.json`
files ([`interfaces/samples/`](interfaces/samples)) and Colab notebooks, with **no**
dependency on the emulator, the proxy, or a running model — the module independence
guarantee from the project spec. The local modules need only **NetworkX**; retrieval,
prompt assembly, dataset generation, evaluation and the Ollama client use the standard
library alone.

## The five steps

### Step 1 — Fine-tuning dataset creation
[`dataset/build_dataset.py`](dataset/build_dataset.py) generates **300–500** instruction
Chain-of-Thought examples (`dataset_ast_hooks.jsonl`) mapping an AST finding to grounded
reasoning, a **Frida hook** and a **source-code remediation patch**, tagged with the OWASP
MASVS control. Each row carries a `messages` chat triple (for training) and structured
`input`/`cot`/`output` fields (reused as few-shot examples). Deterministic and balanced
across nine finding categories.

```bash
python -m member2.dataset.build_dataset -n 400   # writes dataset/dataset_ast_hooks.jsonl
```

### Step 2 — Model fine-tuning & deployment
[`finetune/Qwen_QLoRA_Unsloth_Colab.ipynb`](finetune/Qwen_QLoRA_Unsloth_Colab.ipynb)
fine-tunes **Qwen2.5-Coder (3B / 7B)** with **QLoRA + Unsloth** on a free Colab **T4**,
exports a **4-bit GGUF**, builds an Ollama model from [`finetune/Modelfile`](finetune/Modelfile),
and opens an **ngrok** API tunnel. The local client
[`serve/ollama_client.py`](serve/ollama_client.py) calls the served model with prompts from
Step 3 (and has a `--mock` mode for offline runs).

> Fine-tuning needs a GPU and runs on Colab, not locally; deps are in
> [`finetune/requirements-colab.txt`](finetune/requirements-colab.txt).

### Step 3 — RAG store & few-shot prompt engine
[`rag/store.py`](rag/store.py) loads **16 verified Frida hook templates**
([`rag/frida_templates/`](rag/frida_templates)) and **12 OWASP MASVS vectors**
([`rag/owasp_masvs.json`](rag/owasp_masvs.json)) into a dependency-free TF-IDF cosine
retriever. [`rag/prompt_builder.py`](rag/prompt_builder.py) maps a finding to retrieval
tags, pulls the most relevant templates and controls, injects few-shot CoT examples, and
assembles a grounded chat prompt for the fine-tuned model.

```bash
python -m member2.rag.store            # retrieval demo
python -m member2.rag.prompt_builder   # example assembled prompt
```

### Step 4 — PTG graph planner
[`ptg/planner.py`](ptg/planner.py) converts `app_schema.json` into a **Directed Acyclic
Graph** with **NetworkX**, enforcing the causal chain

```
Recon -> SSL Unhooking -> API Interception -> Business Logic Exploitation
```

so the downstream agent cannot run a step before its precondition or loop. Exported content
providers branch off recon (adb-shell SQLi needs no SSL). Output conforms to the
`ptg_graph.json` contract.

```bash
python -m member2.ptg.planner interfaces/samples/insecurebankv2.app_schema.json -o ptg_graph.json
```

### Step 5 — Phase 1 Recon evaluation
[`eval/recon_eval.py`](eval/recon_eval.py) scores a generated schema against curated
ground-truth answer keys ([`eval/ground_truth/`](eval/ground_truth)) for **InsecureBankv2**
and **AndroGoat**, reporting **Precision, Recall, F1 and Jaccard** overall and per category,
with the false positives/negatives listed.

```bash
python -m member2.eval.recon_eval              # runs both benchmarks
```

Current benchmark result (`examples/recon_report.json`):

| Benchmark | Precision | Recall | F1 | Jaccard |
|---|---|---|---|---|
| InsecureBankv2 | 0.929 | 0.929 | 0.929 | 0.867 |
| AndroGoat | 0.909 | 0.909 | 0.909 | 0.833 |
| **Macro average** | **0.919** | **0.919** | **0.919** | **0.850** |

## Layout

```
member2/
  interfaces/       app_schema + ptg_graph contracts, sample schemas
  dataset/          Step 1: CoT dataset builder + dataset_ast_hooks.jsonl
  finetune/         Step 2: QLoRA/Unsloth Colab notebook, Modelfile, Colab deps
  rag/              Step 3: RAG store, 16 Frida templates, OWASP vectors, prompt builder
  serve/            Ollama inference client (stdlib only, --mock offline)
  ptg/              Step 4: NetworkX PTG planner
  eval/             Step 5: recon P/R/Jaccard + model_eval (base vs fine-tuned)
  examples/         generated ptg_graph.json and recon_report.json
  tests/            pytest suite (45 tests)
```

## Dataset: train / held-out eval, real apps, and negatives

`build_dataset.py` covers **16 vulnerability categories** across **8 OWASP MASVS controls**, exercising **all 16 verified Frida hook templates**, and writes two files with **disjoint apps** so evaluation measures generalisation, not memorisation:

- `dataset_ast_hooks.jsonl` (**train**) - synthetic examples from 6 apps + real
  **InsecureBankv2** findings + **secure/negative** cases (teach restraint, fewer
  false positives).
- `dataset_ast_hooks.eval.jsonl` (**held-out**) - synthetic examples from 2 unseen
  apps + real **AndroGoat** findings (a real app the model never trained on).

Real findings use the authentic class names from `eval/ground_truth/*.truth.json`.

**Real, cited public sources** (see `dataset/sources/` + `CITATIONS.md`): the Android violation→fix dataset (Braconaro & Losiouk, CODASPY 2025) supplies real `vulnerable_snippet→fix` repair pairs, and the OWApp Benchmark (Ferrari et al., IEEE EuroS&PW 2025, MIT) supplies real OWASP-MASTG vulnerable apps. Build the sourced core with `python -m member2.dataset.build_real_dataset` (see `sources/BUILD_REAL_DATASET.md`); the synthetic generator is a labelled augmentation on top.

## Run it

```bash
python -m venv .venv && . .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r member2/requirements.txt

# from the main-engine/ directory:
python -m pytest member2/tests -q                  # 45 tests
python -m member2.dataset.build_dataset            # writes train + held-out eval
python -m member2.eval.recon_eval                  # detection P/R/F1/Jaccard
python -m member2.eval.model_eval --gold           # scorer sanity on the held-out set
# after deploying the model, compare base vs fine-tuned on unseen apps:
python -m member2.eval.model_eval --model pentest-qwen --base-model qwen2.5-coder:3b \
    --host "$OLLAMA_HOST"
```

All steps run and are tested offline; only Step 2's fine-tuning uses the Colab GPU, and
`model_eval` needs a served model (Ollama) for the real base-vs-fine-tuned comparison.
