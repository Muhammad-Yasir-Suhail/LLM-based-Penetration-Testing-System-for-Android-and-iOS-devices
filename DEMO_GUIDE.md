# Windows demonstration

See the [final integration audit](docs/FYP1_FINAL_AUDIT.md) for split member startup, configurable Dynamic Recon connectivity, and verification limits.

## GitHub delivery and CI/CD

Create a member feature branch from current main, keep commits under each contributor's Git identity, and open a PR. Use the integration branch for coordinated changes. Review the PR and its Actions checks before merging; carry the same workflow forward for FYP-2. Keep original merge commits and contributor history.

The main CI workflow runs on main, feature and integration pushes and on PRs targeting main or integration branches. It checks the static Python engine, deterministic evaluation and corpus retrieval, prototype acceptance, presentation, Copilot, TypeScript, and the production build. The loopback smoke check generates a synthetic report with the real extractor, verifies the bridge and download hash, and verifies defensive retrieval with Ollama offline. Member 03's existing fake-device suite runs separately. CI does not require model weights or an Android SDK for these checks.

After verification, CI publishes a dashboard build artifact. It is not a full deployment. The existing Vercel deployment is the web prototype; the complete application needs the local Python service and Ollama, with an optional Android environment. Full hosted deployment would require a separately authorized environment or self-hosted runner with those dependencies and private service bindings. No such target is configured by this workflow.

Member 02 verifies actual inference with his registered local model, including model provenance if claiming fine-tuning; the original hook prompt and PTG remain disconnected. Member 03 verifies his live emulator on his configured laptop. The existing emulator workflow is separate and does not gate the standard hosted CI. Report unrun hardware checks as unverified.

From the repo root, install dependencies once with `./scripts/setup.ps1`, configure Java/JADX/Apktool using `docs/member01/LOCAL_QUICKSTART.md`, and run `npm.cmd run build`. Run `./scripts/check-environment.ps1` before the demo.

Start the local application with one command from PowerShell:

```powershell
./scripts/start.ps1
```

This starts the dashboard and static engine, plus Ollama when available. Ctrl+C stops only processes started by the launcher. Healthy services already running are reused. Copilot uses static ordering when Ollama or the configured model is unavailable.

On Member 03's laptop, include the existing live service in the same launch:

```powershell
./scripts/start.ps1 -Avd YOUR_AVD_NAME -Sdk 'C:/Path To/Android/Sdk'
```

The live service uses the project virtual environment and resolves its SDK from `-Sdk`, then `ANDROID_HOME`, then `ANDROID_SDK_ROOT`, then PATH. To inspect tool paths, run `./scripts/check-environment.ps1 -Sdk 'C:/Path To/Android/Sdk'`. If you set `-ReconPort`, set the same `NEXT_PUBLIC_DYNAMIC_RECON_PORT` before building. Without an AVD or Android tools, Dynamic Recon shows saved results.

1. Open `http://127.0.0.1:3000/static-analysis`. Upload an authorized benchmark APK, or load an existing job to save time. Show the Manifest, AST Explorer, evidence and schema export for Member 01.
2. Select **Security Indicators**, then **Review with Copilot**. Check the model connection and request a review. Show a selected indicator's evidence, retrieved MASVS guidance, and official reference link. Explain that retrieval works offline and the local model prioritizes existing evidence.
3. Open `/dynamic-recon` and show the recorded screens and scope summary for Member 03. Describe this as recorded output. A live run needs Android SDK and an available emulator.
4. If Ollama is unavailable, the Copilot shows a static ordering. The static engine and schema export remain available independently. If an APK scan is partial, use Diagnostics to explain the extraction limits.
