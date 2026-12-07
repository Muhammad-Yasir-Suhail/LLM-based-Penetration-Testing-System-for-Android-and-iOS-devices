# FYP-1 verification matrix

Requirement groups follow the original architecture and allocation DOCX, cross-checked with each member's README. No dedicated `requirements/` directory was present in the checkout.

| ID | Owner | Requirement and implementation | Verification and status |
| --- | --- | --- | --- |
| M1-01 | Member 01 | APK intake, JADX and Apktool in `backend/static_engine/` | Verified with fresh Hello World upload and actual tool output. |
| M1-02 | Member 01 | Manifest, Java AST and static indicators in `manifest_parser.py`, `ast_parser.py`, `detectors.py` | 94 backend tests passed. Partial extraction remains visible on the demo APKs. |
| M1-03 | Member 01 | Validated `app_schema.json` and dashboard bridge | Fresh Hello World schema validated. See test report for bridge coverage. |
| M2-01 | Member 02 | Dataset, RAG and model training code under `main-engine/member2` | Existing code and notebooks present. The supplied GGUF ran locally. Weight provenance and training were not independently verified. |
| M2-02 | Member 02 | PTG and recon evaluation under `main-engine/member2/ptg` and `eval` | Six recon evaluator fixture tests passed. Existing PTG code is outside this integration. No new PTG or benchmark accuracy result claimed. |
| M2-03 | Member 02 | Local model availability and evidence review in `/copilot` | Executed on Hello World and AndroGoat reports, with validated returned IDs. |
| M3-01 | Member 03 | Emulator lifecycle and UI driver under `member3/emulator_driver/` | Recorded graph viewer and selected parser tests verified. Live emulator blocked by unavailable `adb` and `emulator` commands. |
| M3-02 | Member 03 | Target scoping in `member3/emulator_driver/scope.py` | Selected scope tests passed. Live proxy workflow was not exercised. |
| FYP2 | Team | Runtime hooks, active probing and automated repairs | Scheduled for FYP-2 in the allocation document and outside this integration. |
