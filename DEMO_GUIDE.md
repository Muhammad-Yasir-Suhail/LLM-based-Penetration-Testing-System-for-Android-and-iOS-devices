# Windows demonstration

From the repo root, install dependencies once with `./scripts/setup.ps1`, configure Java/JADX/Apktool using `docs/member01/LOCAL_QUICKSTART.md`, and run `npm.cmd run build`. Run `./scripts/check-environment.ps1` before the demo.

Start each command in its own PowerShell window:

```powershell
./scripts/start.ps1 static
./scripts/start.ps1 ollama
./scripts/start.ps1 dashboard
```

If Ollama lists no `vulnscope-local` model, follow [Model setup](MODEL_SETUP.md). Each process stops with Ctrl+C in its own terminal. A port conflict is reported before startup so you can identify the owner.

1. Open `http://127.0.0.1:3000/static-analysis`. Upload an authorized benchmark APK, or load an existing job to save time. Show the Manifest, AST Explorer, evidence and schema export for Member 01.
2. Select **Security Indicators**, then **Review with Copilot**. Check the model connection and request a review. Show the selected indicators and their source references. Explain that Member 02's local model prioritizes evidence from the static report.
3. Open `/dynamic-recon` and show the recorded screens and scope summary for Member 03. Describe this as recorded output. A live run needs Android SDK and an available emulator.
4. If Ollama is unavailable, the Copilot shows a static ordering. The static engine and schema export remain available independently. If an APK scan is partial, use Diagnostics to explain the extraction limits.
