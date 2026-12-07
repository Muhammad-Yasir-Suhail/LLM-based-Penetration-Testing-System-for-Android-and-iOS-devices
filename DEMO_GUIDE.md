# Windows demonstration

See the [final integration audit](docs/FYP1_FINAL_AUDIT.md) for split member startup, configurable Dynamic Recon connectivity, and verification limits.

From the repo root, install dependencies once with `./scripts/setup.ps1`, configure Java/JADX/Apktool using `docs/member01/LOCAL_QUICKSTART.md`, and run `npm.cmd run build`. Run `./scripts/check-environment.ps1` before the demo.

Start each command in its own PowerShell window:

```powershell
./scripts/start.ps1 static
./scripts/start.ps1 ollama
./scripts/start.ps1 dashboard
```

If Ollama lists no `vulnscope-local` model, follow [Model setup](MODEL_SETUP.md). Each process stops with Ctrl+C in its own terminal. A port conflict is reported before startup so you can identify the owner.

1. Open `http://127.0.0.1:3000/static-analysis`. Upload an authorized benchmark APK, or load an existing job to save time. Show the Manifest, AST Explorer, evidence and schema export for Member 01.
2. Select **Security Indicators**, then **Review with Copilot**. Check the model connection and request a review. Show a selected indicator's evidence, retrieved MASVS guidance, and official reference link. Explain that retrieval works offline and the local model prioritizes existing evidence.
3. Open `/dynamic-recon` and show the recorded screens and scope summary for Member 03. Describe this as recorded output. A live run needs Android SDK and an available emulator.
4. If Ollama is unavailable, the Copilot shows a static ordering. The static engine and schema export remain available independently. If an APK scan is partial, use Diagnostics to explain the extraction limits.
