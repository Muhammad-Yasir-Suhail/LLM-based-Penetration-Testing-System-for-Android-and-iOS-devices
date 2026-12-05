> Historical baseline results follow. Final corrected verification and limitations are recorded in PROGRESS.md and evaluation_results.json.

# Executed validation

Executed on the Windows development machine on 5 December 2026.

| Check | Result |
|---|---|
| pytest backend/tests | 24 passed |
| Existing test:security | 11 passed |
| TypeScript noEmit | Passed |
| JSON Schema validation of genuine example | Passed |
| Python HTTP upload | 202 |
| Python HTTP schema retrieval | Passed, 16056 methods |
| HTTP unauthorized request | 403 |
| HTTP invalid job path | 404 |
| Next.js progress bridge | HTTP 200 |
| Static analysis dashboard document | HTTP 200 |
| Production build | Passed, including 25 static pages |

| APK | Java | Smali | XML | Primary parsed | Skipped | Classes | Methods | Indicators |
|---|---|---|---|---|---|---|---|---|
| hello-world | 791 | 2119 | 294 | 791 | 0 | 1686 | 16056 | 5 |
| InsecureBankv2 | 2992 | 6529 | 239 | 2991 | 1 | 5352 | 33955 | 43 |

InsecureBankv2 JADX exited 0 in 109.219 seconds, sampled peak RSS 770826240 bytes. Apktool exited 0 in 96.172 seconds, peak RSS 414752768 bytes. One source exceeded 512 KB. Parsing coverage is 2991/2992, approximately 99.967 percent of generated Java files. Times cover decoder execution individually, excluding AST traversal. Sampled RSS covers the direct decoder process and excludes Python and dashboard memory.

The hello-world service run had JADX exit 1 with usable output in 145.890 seconds, peak RSS 558514176 bytes. Apktool exited 0 in 82.438 seconds, peak RSS 316755968 bytes. The engine preserves a partial status. A nonzero JADX exit is not equivalent to complete decompilation failure, and retained output may still be incomplete.

Both reports contain static indicators requiring source review, including third-party dependencies. These counts are extraction observations. Independent classification ground truth, precision, recall, F1 and Jaccard have not been measured. The unit suite checks synthetic positive/negative parser cases and fallback behavior. Both real APK runs used the primary parser for the files admitted by size limits.

Tool versions are Java 17.0.21, JADX 1.5.3 and Apktool 2.12.1. The first health implementation accidentally matched Apktool's warning about future version 3.0.0. Version extraction now prefers a standalone version line. The committed example contains the corrected version.

The initial build was blocked by sandbox Google Fonts networking. A network-enabled build compiled and type-checked, then collided with a development server sharing .next. The development server was stopped and an isolated build retried. Browser interaction and visual layout inspection remain manual.

Production-server verification returned the full schema through the Next.js bridge with HTTP 200, 1686 classes and 16056 methods. A corrupt upload passed transport with HTTP 202 and then correctly reached the failed pipeline stage.
