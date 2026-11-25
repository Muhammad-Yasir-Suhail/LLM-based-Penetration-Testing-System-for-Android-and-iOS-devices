# Main Engine — Autonomous Mobile Application Penetration Testing System

Privacy-preserving, air-gapped local pentest engine powered by a fine-tuned quantized
Small Language Model (Qwen2.5-Coder) and a classical Penetration Task Graph (PTG) planner.

The three team members work on isolated Git feature branches connected by JSON interface
contracts (`app_schema.json` → `ptg_graph.json` → `vulnerabilities.json`).

| FYP 1 module | Member | Branch | Status |
|---|---|---|---|
| Static Decompilation & AST Schema | Member 1 | `feature/static-ast-engine` | — |
| **Fine-Tuning, RAG, PTG Planner & Recon Eval** | **Member 2** | **`feature/finetune-ptg-eval`** | **implemented → [`member2/`](member2/README.md)** |
| ADB Emulator & UI Driver | Member 3 | `feature/emulator-adb-uidriver` | — |

This folder currently contains **Member 2's FYP‑1 module**. See
[`member2/README.md`](member2/README.md) for the five steps, how to run them, and the
benchmark results.
