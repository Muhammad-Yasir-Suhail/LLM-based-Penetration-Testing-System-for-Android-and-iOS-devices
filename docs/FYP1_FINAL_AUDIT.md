# FYP-1 final integration audit

Compared upstream merge `fbb981d` with integration commit `8ad1c01`, and reviewed the follow-up connectivity changes. No tracked files were deleted. Member 01's `backend/`, Member 02's `main-engine/`, and Member 03's `member3/` are unchanged from the upstream merge. This preserves their original source, tests, recorded assets and module entry points. The application wiring did change:

| Area | Change from the upstream merge |
| --- | --- |
| Static Analysis | Added a Copilot link for the selected report. APK analysis, schema export and the static bridge were retained. |
| Copilot | Replaced free-form chat, client-supplied findings, heuristic chat fallback and the old `POST {query, findings}` API with job-based ranking and static fallback. Arbitrary chat clients must migrate; this is a behavior change, not a compatible API extension. The old heuristic implementation remains in `src/lib/aiCopilotEngine.ts` and is no longer called by Copilot. |
| Ollama | The dashboard now uses loopback, a configurable model tag, and evidence IDs as output instead of forwarding free-form responses. The old remote endpoint and default model tag are no longer dashboard defaults. |
| Local commands and styles | The Makefile no longer auto-kills listeners, automatically starts or imports Ollama with the dashboard, or deletes build output. Stop services separately with Ctrl+C and use the explicit import command. System font fallbacks replace build-time Google Fonts downloads. |
| Dynamic Recon | Existing UI and backend actions are retained. The browser now defaults to port 8766, separate from the static engine on 8765, and checks the expected service health response before showing it as connected. |

## Member 02 wiring

| Component | State |
| --- | --- |
| `rag/store.py` and `rag/owasp_masvs.json` | Connected through `scripts/retrieve_copilot_knowledge.py`. TF-IDF searches an allowlist of three controls indexed by corpus metadata. Curated, indicator-specific text is displayed with the official reference. The adapter does not load hook templates, test instructions, or example outputs. |
| `rag/prompt_builder.py` | Preserved and inspected. Its input extractor expects legacy `findings` and `content_providers`, whereas Member 01's live 1.1.0 reports use `security_indicators` and evidence IDs. The original builder also requests hook generation. The new adapter uses native 1.1.0 indicators and leaves the original builder disconnected. |
| `ptg/planner.py` and PTG contracts | Preserved. The independent planner translates its schema into a NetworkX dependency graph and exports a serialized PTG. Live 1.1.0 handoff, dashboard execution, and offensive task generation are outside the supported integration. |
| `serve/ollama_client.py`, training notebooks and model evaluator | Present. Copilot uses its own TypeScript Ollama client. The supplied GGUF ran successfully; training provenance and model evaluation were not independently verified. |
| `eval/recon_eval.py` | Present, with six previously passing fixture checks. Not a production request path. |
| `src/lib/security/copilotModel.ts` and `/api/copilot` | Connected to Member 01 job evidence and the defensive RAG adapter. Ollama receives fixed metadata and retrieved control IDs, and only selects existing indicator IDs. The prototype analysis controller and PTG remain separate. |

Retrieval needs no model or network connection. Copilot launches one bounded Python subprocess per review using the project virtual environment, or `VULNSCOPE_PYTHON` when set. Missing Python or retrieval errors leave evidence ranking and original remediation available. Unsupported indicators keep their original guidance without a curated reference.

## Member 03 wiring and portability

`/dynamic-recon` has two separate views. The **live** panel reads `GET /health` and `GET /apps`, uses the existing app management and run/stop routes, and subscribes to `GET /events` for the live graph. The app library can add and remove entries through the existing backend. “Server connected” means the live HTTP service answered; it does not mean an emulator has booted or a run has succeeded. The **recorded** graph and proxy scope summary read bundled JSON and work without the backend. There is no live proxy control or telemetry feed from this dashboard, and neither view is linked to the currently selected static job.

This audit checked TypeScript and used the real Python HTTP handler in idle mode to verify the health payload, app listing, and CORS for a loopback dashboard origin. No emulator actions, APK installs, proxy traffic or new Android dependencies were involved. Full browser-to-emulator execution remains unverified here. The existing backend CLI default remains 8765 for compatibility; use `--port 8766` alongside the static engine.

## Startup by member

- **Member 01:** From the repository root, start `./scripts/start.ps1 static` and open `/static-analysis` on the local dashboard. Set `VULNSCOPE_JAVA`, `VULNSCOPE_JADX_JAR`, and `VULNSCOPE_APKTOOL_JAR` in that terminal if the tools are not in the standard workspace location. See the [static quickstart](member01/LOCAL_QUICKSTART.md).
- **Member 02:** Start `./scripts/start.ps1 ollama` in its own terminal. If needed, register the approved local GGUF with `./scripts/import-model.ps1 -ModelPath '<path-to-gguf>'`. Set `OLLAMA_HOST` (loopback HTTP) and `OLLAMA_MODEL` in the dashboard environment or `.env.local` and restart the dashboard after changes. Open a static report and select **Review with Copilot**. See [model setup](../MODEL_SETUP.md).
- **Member 03:** On the laptop with the existing Android environment, use its existing Python environment and AVD. From the repository root run `python member3/live_server.py --avd YOUR_AVD_NAME --port 8766 --apps-dir .vulnscope/member3/apps --out .vulnscope/member3/screen_graph_live.json`. Open the local dashboard's **Dynamic Recon** page in a browser on the same laptop. If a different port is needed, match `NEXT_PUBLIC_DYNAMIC_RECON_PORT` in `.env.local` to `--port`; restart dev or rebuild production before launching the dashboard. No remote bind is needed.
- **Dashboard:** After dependencies are available, run `npm.cmd run build` and then `./scripts/start.ps1 dashboard`. Run `./scripts/check-environment.ps1` to see the default port status.

The supported integration scope is defensive APK inspection, local evidence ranking and reference retrieval, and connectivity to the existing Member 03 service for authorized UI observations. Frida hooks or bypasses, payload generation, automated offensive workflows, and active proxy manipulation were not integrated or exercised.

Final verification: TypeScript and the production build passed (26 static pages). Seven existing Copilot checks and the targeted Python bridge and allowlist check passed. On the production route, the genuine Hello World 1.1.0 report returned four evidence rows and three references with Ollama offline; AndroGoat returned four evidence rows and four references with real local inference. Both checks compared returned evidence IDs and original remediation against the stored reports. No APK was rescanned and no Android dependencies were installed.
