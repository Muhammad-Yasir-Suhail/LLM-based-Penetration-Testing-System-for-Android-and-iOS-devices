# Building the real, sourced dataset

> **Pre-built and committed:** `dataset/dataset_real.jsonl` is already generated from the
> real sources below — **272 real `vulnerable_snippet → ground_truths` repair pairs** from
> the violation→fix dataset + **40 real OWApp apps** (7 MASTG categories) as findings.
> Re-generate it any time with the steps below. OWApp *findings* are app-level placeholders
> until Member 1's static analyser is wired in (`findings_from_owapp(root, analyzer=...)`).


This turns two **real, published datasets** into Member 2 training data with full
provenance. You download the sources yourself (nothing here downloads them). Both are
used for academic FYP evaluation and are cited in `CITATIONS.md`.

## Sources
| Dataset | Gives us | Licence | Get it |
|---|---|---|---|
| **Android violation→fix** (Braconaro & Losiouk, CODASPY 2025) | 272 real `vulnerable_snippet → ground_truths` **repair pairs** (176 Java, 96 XML) | none stated — academic use + citation | `git clone https://github.com/elis-git/llm_evaluation_on_android_violations` |
| **OWApp Benchmark** (Ferrari et al., IEEE EuroS&PW 2025) | Real OWASP-**MASTG** vulnerable Android apps in 7 categories (source + buildable APKs) | **MIT** | `git clone https://github.com/Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite` |

> Safety: OWApp apps are **deliberately vulnerable**. Build/run them only in an emulator or
> throwaway VM — never install on a personal device.

## Step 1 — Clone the sources (anywhere outside this repo)
```bash
git clone https://github.com/elis-git/llm_evaluation_on_android_violations ~/data/violations
git clone https://github.com/Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite ~/data/owapp
```

## Step 2 — Build the repair pairs (works immediately, no analyser needed)
```bash
# from main-engine/
python -m member2.dataset.build_real_dataset \
    --violations-csv ~/data/violations/dataset.csv \
    -o member2/dataset/dataset_real.jsonl
```
This parses the real `dataset.csv` (columns `_id,rule,language,vulnerable_snippet,ground_truths`)
into repair examples, each tagged with `source`, `source_id` and the original `rule`.

## Step 3 — Add OWApp findings (needs the static analyser)
OWApp gives *apps*; real findings come from **Member 1's static analyser**. Two ways:

- Quick (traceable placeholders, no analyser): add `--owapp-root ~/data/owapp` to Step 2.
  Each app yields one category-level record marking where findings attach.
- Real findings: wire the analyser into `owapp_adapter.findings_from_owapp(root, analyzer=...)`,
  where `analyzer(app_path)` returns finding dicts (same shape the planner/prompt_builder use).
  Then those become `finding` examples that the verified Frida-template library turns into
  hooks.

## What comes from where (be able to say this in your defence)
- **Vulnerable code + fixes** → real, from the violation→fix dataset (cited).
- **Vulnerable apps / findings** → real, from OWApp via your static analyser (cited).
- **Frida hooks** → your own contribution, built from standard published techniques
  (OWASP MASTG, Frida CodeShare); **no public dataset provides these**, so this is the
  novel layer, not something claimed from a dataset.
- **Synthetic set** (`build_dataset.py`) → clearly-labelled **augmentation**, not the core.

## Rule → MASVS mapping
`violations_adapter.RULE_MAP` maps the dataset's Android best-practice `rule` ids to MASVS
controls. Only a few rules are named in the source README and the id range exceeds 18, so
unmapped rules fall back to `MASVS-CODE-1`. Refine the map from the Android "Security best
practices" page for your report; the original `rule` id is always preserved for traceability.
