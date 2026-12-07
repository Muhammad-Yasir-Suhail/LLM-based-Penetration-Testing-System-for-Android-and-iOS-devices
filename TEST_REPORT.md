# FYP-1 test report

Run on Windows on December 7, 2026. The existing Member 01 baseline was repeated against the merged team checkout. The fresh live workflow used the authorized local Hello World benchmark. Existing AndroGoat and InsecureBankv2 reports were reused for large report and validation checks.

| Check | Result |
| --- | --- |
| `python -m pytest backend/tests -q` | 94 passed before and after integration |
| `npm.cmd run test:security` | 11 passed before and after integration |
| `tsx scripts/test_static_ui.ts` | 12 passed |
| `tsx scripts/test_copilot_review.ts` | 7 passed, including duplicate and invented IDs and rejection of nonlocal endpoints |
| `python -m pytest main-engine/member2/tests/test_eval.py -q` | 6 passed against evaluation fixtures |
| Selected Member 03 XML parsing, fingerprint and scope tests | 8 passed, 31 deselected |
| Fresh Hello World APK upload and schema validation | Partial result and valid schema. 170.8 s pipeline, JADX peak 593.7 MiB and Apktool peak 323.4 MiB |
| InsecureBankv2 and AndroGoat saved schema validation | Both valid |
| Copilot HTTP checks | Invalid ID 400, missing report 404, foreign origin 403 |
| Dashboard HTTP smoke | Static Analysis, Copilot and Dynamic Recon returned 200 |
| Next.js production build and type checks | Passed. All 26 static pages generated. |
| Production static bridge and presentation | Seven bridge checks and four presentation checks passed. AndroGoat export SHA-256 matched the stored report. |
| Production Copilot with model offline | Returned four recorded indicators in static order. |
| Production Copilot with model ready | Returned four ranked Hello World indicators, all with evidence locations, in 30.1 s. |
| Actual Hello World Copilot review | `vulnscope-local` selected four of five indicators in 31.0 s. Ollama reported 241 prompt tokens and 5.44 generated tokens per second |
| Actual AndroGoat Copilot review | `vulnscope-local` selected four of 21 indicators in 36.3 s, with source references |

Ollama reported CPU inference with no GPU VRAM and 11.4 GiB total system RAM. During the production Hello World review the runner used 2,008.7 MiB working set and Windows reported 2,029.4 MiB peak at the sampling instant. Live emulator, live proxy, retraining, and offensive task execution were outside the executed checks.
