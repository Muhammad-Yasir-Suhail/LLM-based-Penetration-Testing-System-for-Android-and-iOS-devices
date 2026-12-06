# Building the Frida error-driven repair dataset

Supports the architecture's **Step 7 Intra-Reflection Repair Loop**: when `frida-server`
errors, the model is given the failing script + the error and must return a fixed script.

There is **no public `(broken Frida + error) → (fixed Frida)` dataset**, so this one is
constructed with a documented, defensible method (approved for this project):

- **Training core — Option A (fault injection over REAL scripts).** Start from real,
  correct scripts and apply documented Frida fault classes that produce the real
  `frida-server` error each one raises. The corrected target is the original real script.
  This is the standard mutation-based methodology from automated program-repair research.
- **Held-out gold — Option B (real mined fixes).** Real before→after fixes extracted from
  the git history of permissive Frida repos — used only for validation.

> **Pre-built and committed:** `dataset/dataset_frida_repair.jsonl` (87 pairs from the 16
> in-repo templates + the **real** 0xdea/frida-scripts corpus) and
> `dataset/dataset_frida_repair.gold.jsonl` (**8 real fixes mined from 0xdea's git
> history**) are already generated. Adding the `zengfr` corpus (706 scripts) scales the
> training file to ~1,634 pairs with all 5 fault classes — it is kept out of the committed
> copy only to keep the repo light; regenerate with the `--corpus-dir` command below.

## What builds immediately (no download)
The 16 **verified in-repo templates** (`rag/frida_templates/*.js`, grounded in OWASP MASTG /
Frida) are real correct scripts. From them:
```bash
# from main-engine/
python -m member2.dataset.build_frida_repair_dataset
# -> member2/dataset/dataset_frida_repair.jsonl  (fault-injected repair pairs)
```

## Add more real scripts (optional, licensed corpora you clone)
```bash
git clone https://github.com/0xdea/frida-scripts            ~/data/0xdea
git clone https://github.com/zengfr/frida-codeshare-scripts ~/data/zengfr

python -m member2.dataset.build_frida_repair_dataset \
  --corpus-dir "~/data/0xdea::0xdea/frida-scripts (MIT)" \
  --corpus-dir "~/data/zengfr::zengfr/frida-codeshare-scripts (Apache-2.0)"
```
(0xdea is MIT, zengfr is Apache-2.0 — both permissive. Keep each script's `__author`
attribution, which the loader preserves in the id.)

## Build the real-commit gold set (Option B)
```bash
# capture full-context history of js files from a cloned repo
git -C ~/data/0xdea log -p --unified=100000 --no-color -- '*.js' > hist.txt

python -m member2.dataset.build_frida_repair_dataset \
  --gold-log "hist.txt::0xdea/frida-scripts (MIT)"
# -> member2/dataset/dataset_frida_repair.gold.jsonl  (real before→after fixes)
```
Only commits whose message mentions fix/bug/error/etc and whose diff touches a `.js` file
are kept; each pair is tagged `method: mined_git_commit` with the commit sha.

## Fault classes (training core)
`sources/frida_faults.py` — each is grounded in a real Frida error class (exact wording can
vary by Frida version; the fault class is what the model learns):
- `missing_java_perform` — `Java.use` outside `Java.perform()`.
- `ambiguous_overload` — overloaded method hooked without `.overload(<sig>)`.
- `class_not_found` — `Java.use("…")` on a missing class → `ClassNotFoundException`.
- `removed_api_find_export` — `Module.findExportByName` (removed as a static API in Frida 17).
- `syntax_unbalanced_brace` — missing `}` → `SyntaxError`.

## For your thesis (say this)
> "No public dataset of broken→fixed Frida scripts exists. The repair training set was
> constructed by documented fault injection over real, licensed Frida scripts (OWASP MASTG
> templates, 0xdea MIT, zengfr Apache-2.0), each fault reproducing a real `frida-server`
> error class, and validated on a held-out set of real fix commits mined from those repos."
