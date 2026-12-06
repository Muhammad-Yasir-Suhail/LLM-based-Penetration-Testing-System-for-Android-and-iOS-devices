"""Adapters that turn **real, cited public datasets** into Member 2 training examples.

Sources
-------
- ``violations_adapter``  : the Android security-best-practice violation->fix dataset
  (Braconaro & Losiouk, CODASPY 2025; github.com/elis-git/llm_evaluation_on_android_violations).
  Real ``vulnerable_snippet -> ground_truths`` repair pairs.
- ``owapp_adapter``       : the OWApp Benchmark of OWASP-MASTG vulnerable Android apps
  (Ferrari et al., IEEE EuroS&PW 2025; github.com/Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite).
  Real apps; findings are produced by running the project's static analyser over them.

See ``BUILD_REAL_DATASET.md`` for how to fetch the sources and build, and ``CITATIONS.md``
for how to cite them.
"""
