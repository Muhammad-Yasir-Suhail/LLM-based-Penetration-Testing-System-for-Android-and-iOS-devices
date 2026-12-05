# Final verified Member 01 state

Branch feature/static-ast-engine. Existing work preserved. No commits, pushes or deployment performed.

## Verification

- 94 Python tests passed after the final error-recovery correction.
- 11 existing prototype acceptance tests passed. The tested prototype core is unchanged by the final parser correction.
- Standalone TypeScript check passed previously. The final production build also completed type checking and all 25 static pages.
- Final production build passed, exit code 0.
- Seven production bridge checks passed.
- AndroGoat schema downloaded through the production bridge, 79020179 bytes, SHA-256 identical to the validated local file.
- All three final app_schema.json reports pass structural and Python semantic validation.
- Genuine generated example refreshed to schema 1.1.0 at examples/app_schema.json. Earlier example preserved in private storage.
- Completed browser verification was retained without rerunning it. It covered real stages/results, class/method selection, anonymous ownership, origin filtering, persisted reload, download, backend loss and recovery.
- Production dashboard runs at http://127.0.0.1:3000/static-analysis. Backend binds to 127.0.0.1:8765.

## Original four requirements

| Member 01 responsibility | Verified implementation |
|---|---|
| Automated JADX and Apktool decompilation | toolchain.py and pipeline.py execute the real tools against educational APKs, retaining Java, Smali and XML artifacts and actual exit codes. |
| Custom Manifest parser | manifest_parser.py merges XML and bounded scalar-only apktool.yml metadata with provenance, conflicts and platform-dependent interpretations. InsecureBank SDK 15/22 and version 1/1.0 verified. |
| Custom Java AST parser | ast_parser.py uses javalang and Tree-sitter syntax trees. Both paths have consistency and context-rule tests. AndroGoat exercised 26 actual fallback parses. |
| Standardized schema generation | schema_exporter.py and app_schema.schema.json implement version 1.1.0, structural constraints and ownership/reference/identifier/statistics/completion checks. All final benchmark schemas validated. |

The original detailed allocation assigns these four independent static responsibilities to Member 01 in FYP-1. Broader device, planning and dynamic responsibilities remain outside this implementation.

## Final benchmark artifacts

| APK | Job | Java / Smali / XML | Primary / fallback / incomplete / skipped | Classes / methods | Status |
|---|---|---|---|---|---|
| Hello World | 2b0a276515e64b30b3325d4523451569 | 791 / 2119 / 294 | 791 / 0 / 0 / 0 | 2111 / 16056 | partial |
| InsecureBankv2 | 3ce9b7e75314483ba16150710b537753 | 2992 / 6529 / 239 | 2992 / 0 / 0 / 0 | 6413 / 33982 | partial |
| AndroGoat | c118cf397d5d43beb1869cf1178ba7b8 | 3303 / 7448 / 917 | 2973 / 26 / 23 / 304 | 6749 / 43511 | partial |

Incomplete files are a subset of fallback files. Complete syntax coverage is 100%, 100% and 90.10%. AndroGoat parsed-file coverage including recovery is 90.80%. Its 304 skipped files reflect the configured source-count and byte limits. Application-package code is prioritized before dependencies.

Measured JADX / Apktool durations were 33.516 / 28.828 seconds, 70.437 / 53.015 seconds, and 149.344 / 121.000 seconds respectively. Sampled direct-decoder peak RSS is preserved in evaluation_results.json. AndroGoat's corrected source-only extraction took 172.875 seconds. Decoder and extraction measurements come from separate real stages, with no reconstructed total duration asserted.

Hello World records two JADX errors and 14 reconstruction stubs. InsecureBank's two decoders exited zero, while 49 reconstructed stubs and nonstandard namespaced permission declarations retain partial status. AndroGoat records 20 JADX errors and 293 stubs.

The AndroGoat correction reused its completed decoder artifacts. Windows extended-path access fixed eight overlong source paths. Tree-sitter recovery of a malformed decompiled interface produced an unnamed field that strict validation correctly rejected. The parser now omits unnameable records, retains unresolved types explicitly and marks extraction incomplete. Orphan methods cannot receive fabricated class ownership.

## Provisional reference evaluation

Annotations were prepared from reviewed source/XML/YAML and controlled inputs before scoring. Independent human review is pending. Scope is category presence per selected file and explicit declaration/metadata targets.

| Evaluation set | TP / FP / FN / TN | Precision / recall / F1 / Jaccard |
|---|---|---|
| Components | 13 / 0 / 0 / 0 | 1.0 / 1.0 / 1.0 / 1.0 |
| Requested permission metadata | 12 / 0 / 0 / 0 | 1.0 / 1.0 / 1.0 / 1.0 |
| Controlled javalang predicates | 6 / 0 / 0 / 44 | 1.0 / 1.0 / 1.0 / 1.0 |
| Controlled Tree-sitter predicates | 6 / 0 / 0 / 44 | 1.0 / 1.0 / 1.0 / 1.0 |
| Selected actual-source indicator predicates | 1 / 0 / 0 / 5 | 1.0 / 1.0 / 1.0 / 1.0 |

Export interpretations matched 13/13 references. Identity/version/SDK metadata matched 5/5. Selected class names and signatures matched 3/3 each. These small provisional results do not establish whole-application vulnerability accuracy. Permission metadata presence does not establish runtime grants.

The controlled DEX comparison produced a string indicator for the benign TrustAllCerts literal and missed the typed validator fixture. The AST rules gave the opposite classifications using syntax context. These are paired synthetic representations, without a claim of whole-tool superiority.

## Limitations and operational boundaries

- Decoder stubs and recovered syntax limit body-level conclusions even when declarations parse.
- Resource limits intentionally preserve partial results. Sources default to 1 MB per file and 3000 files, with configurable bounded increases.
- Unknown origin remains explicit. Namespace attribution does not resolve repackaged dependencies.
- Anonymous names are generated lexical labels with unresolved DEX identity.
- Rules use local syntax/type context. Reflection, native code, resource/constructed secrets and full interprocedural data flow remain outside coverage.
- References and remediations guide defensive review. Indicators carry no runtime verification claim.
- Legacy 1.0.0 reports require re-extraction for strict 1.1.0 validation.
- Normal static analysis operates locally without AI, a GPU, emulator or rooted device.

## Launch from repository root

Terminal 1

```powershell
.venv/Scripts/python -m backend.static_engine.api
```

Terminal 2

```powershell
npm.cmd start -- --hostname 127.0.0.1
```

The production build is already present. If source changes, stop the dashboard and run npm.cmd run build before starting it again.

```powershell
.venv/Scripts/python -m pytest backend/tests -q
npm.cmd run test:security
npx.cmd tsc --noEmit
.venv/Scripts/python -m backend.static_engine.cli analyze .vulnscope/benchmarks/androgoat.apk
.venv/Scripts/python -m backend.static_engine.cli validate .vulnscope/jobs/c118cf397d5d43beb1869cf1178ba7b8/app_schema.json
```


## Frontend refinement, 6 December 2026

Frontend scope uses the existing black/charcoal/red shell. Detection algorithms, Python schema validation and recorded benchmark evidence were preserved.

Implemented
- Static Analysis Engine identity, confirmed health states and recovery.
- Drag/drop intake, file selection/replacement/removal, actual size cap, authorization reminder and explicit Start Analysis.
- Hello World/InsecureBank selectors plus available local AndroGoat routed through the existing APK-upload API.
- Actual grouped pipeline stages, output-aware failure states, application overview, metric cards and coverage distinctions.
- Accessible shared result tabs, searchable Manifest views and paged package/class/method exploration.
- Application/dependency/unknown distribution, filtered redacted review cards and categorized diagnostics.
- Bounded JSON preview, pipeline validation metadata, real export size, sidecar telemetry and streamed download.
- Static workflow navigation. Global prototype scores and agent status are explicitly labeled on this route.
- Export controls disable during service disconnection while retained results remain visible.

Bridge changes are presentation-only. They read local export size/telemetry and adapt the existing AndroGoat file to the existing upload endpoint. The analysis service and report contract were preserved.

Verified
- 94 Python tests, 11 prototype acceptance tests, final TypeScript check.
- 12 presentation regression checks, including pipeline states and invocation receiver privacy.
- Seven production bridge checks and four read-only presentation-contract checks passed against the final production server.
- Browser-tested AndroGoat's 6749-class / 43511-method inventory with bounded rendering, Manifest/permission search, class/method selection, origin and indicator filters, diagnostics, empty states and JSON preview.
- Actual file chooser, invalid file type, invalid APK rejection, benchmark selection and one real Hello World file upload with actual pipeline stages.
- Reload persistence, mobile layout, SHA-256 copying, backend disconnection/recovery and export-disable behavior.
- Refined browser download of AndroGoat's 79020179-byte schema matched the existing file's SHA-256.
- OS-level file drag/drop is implemented through the shared intake validator. The OS drag gesture itself was not automated by the available browser interface.
- Final production build passed (25 pages); final invocation privacy helper confirmed in compiled static-analysis bundle. Production dashboard running at http://127.0.0.1:3000/static-analysis, local backend at http://127.0.0.1:8765.
- Final git diff --check passed. No push or deployment performed.
- AST parsing and security review share the actual backend AST stage; the UI does not simulate separate progress. Existing partial benchmark statuses remain visible.

Screenshots are in .vulnscope/frontend-ast.jpg and .vulnscope/frontend-mobile.jpg.
Frontend files are LocalStaticEngine.tsx, static-analysis/{model.ts,ui.tsx,AstExplorer.tsx,ResultViews.tsx,static-analysis.css}, static-analysis/page.tsx and TopNav.tsx. The bridge is api/static-engine/route.ts. Regression scripts are scripts/test_static_ui.ts and scripts/test_static_presentation.py.
