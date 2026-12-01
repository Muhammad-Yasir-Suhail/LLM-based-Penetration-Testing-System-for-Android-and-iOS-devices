# Dataset citations

Cite these sources for the data used to train/evaluate the Member 2 model.

## Android security-best-practice violation → fix dataset
Real `vulnerable_snippet → ground_truths` repair pairs (272 violations; 176 Java, 96 XML).

```bibtex
@inproceedings{braconaro2025dataset,
  author    = {Braconaro, Elisa and Losiouk, Eleonora},
  title     = {A Dataset for Evaluating {LLMs} Vulnerability Repair Performance in {Android} Applications},
  booktitle = {Proceedings of the ACM Conference on Data and Application Security and Privacy (CODASPY)},
  year      = {2025},
  doi       = {10.1145/3714393.3726486}
}
```
Artifact: https://github.com/elis-git/llm_evaluation_on_android_violations
(No licence stated in the repository; used here for academic evaluation with attribution.
Confirm reuse terms with the authors if you later redistribute.)

## OWApp Benchmark (OWASP-MASTG vulnerable Android apps)
Real vulnerable apps across 7 MASTG categories (Storage, Crypto, Authentication, Network,
Platform, Code, Resilience).

```bibtex
@inproceedings{ferrari2025owapp,
  author    = {Ferrari, Luca and Pagano, Francesco and Verderame, Luca and Merlo, Alessio},
  title     = {The {OWApp} Benchmark: An {OWASP}-Compliant Vulnerable {Android} App Dataset},
  booktitle = {IEEE European Symposium on Security and Privacy Workshops (EuroS\&PW)},
  pages     = {569--580},
  year      = {2025},
  doi       = {10.1109/EuroSPW67616.2025.00072}
}
```
Artifact: https://github.com/Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite (MIT licence)

## Benchmark apps used for evaluation ground truth
- InsecureBankv2 — https://github.com/dineshshetty/Android-InsecureBankv2
- AndroGoat — https://github.com/satishpatnayak/AndroGoat

## Frida script corpora (for the Frida repair dataset)
Real, permissively-licensed Frida scripts used as the correct-script corpus for the
error-driven repair dataset (see `BUILD_FRIDA_DATASET.md`).

- 0xdea/frida-scripts — MIT — https://github.com/0xdea/frida-scripts
- zengfr/frida-codeshare-scripts — Apache-2.0 — https://github.com/zengfr/frida-codeshare-scripts
- Frida CodeShare (per-script authors) — https://codeshare.frida.re/

The repair pairs themselves are constructed by documented **fault injection** over these
real scripts (standard mutation-based program-repair methodology), validated on a held-out
set of **real fix commits** mined from the repos above. No public broken→fixed Frida
dataset exists.

## Supporting standards / techniques (for the Frida-hook layer)
- OWASP Mobile Application Security (MASVS / MASTG) — https://mas.owasp.org/
- Frida dynamic instrumentation — https://frida.re/  (community scripts: https://codeshare.frida.re/)

> Note on provenance: vulnerable code and fixes come from the cited datasets; the Frida
> hooks are an original contribution built from the standard techniques above (no public
> dataset provides finding→hook pairs). The synthetic generator is a labelled augmentation.
