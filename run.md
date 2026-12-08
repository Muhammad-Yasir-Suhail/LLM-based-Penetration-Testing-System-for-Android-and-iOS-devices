# VulnScope — How to Run

Evidence-grounded agentic mobile application security testing framework.

This guide covers running the platform **locally (dev and production)** and **on Vercel**, plus the
Member 2 fine-tuned model and advice for running a **live demo on another laptop**.

- **Live Vercel deployment:** https://vulnscope-liard.vercel.app/
- **Default local URL:** http://localhost:3000

---

## 1. What's in the system (two independent engines)

VulnScope has **two separate analysis engines**. You do **not** need both to demo the product.

| Engine | Powers | Runtime | Needed for |
|---|---|---|---|
| **TS Agent Core** (in-process, no Python) | `/analysis/run`, dashboard, findings, applications, reports | Node/Next.js — runs locally **and on Vercel** | The main agentic demo |
| **Python Static Engine** (`backend.static_engine`) | `/static-analysis` (JADX/Apktool decompilation + `app_schema.json`) | Local Python service on `127.0.0.1:8765` — **local only, not on Vercel** | Decompilation / schema export demo |

> The **fine-tuned Qwen model** (Member 2) is a **separate research artifact** (Frida-hook + remediation
> generation) that is trained and evaluated offline. It is **not wired into the live web app** — see §6.

---

## 2. Prerequisites

- **Node.js 18+** (tested on Node 24) and npm
- **Python 3.12** with the Windows `py` launcher for fresh integrated setup. The launcher accepts existing Python 3.11–3.14 environments with the pinned dependencies installed. Fresh setup still selects 3.12 for Windows wheel availability.
- **Java 17 + JADX + Apktool** — only for `/static-analysis` decompilation (see §4.1)
- Git

---

## 3. Run locally — the web app (TS Agent Core)

This is all you need for the main agentic demo (upload APK → agent run → dashboard).

### 3a. Development server (hot reload)

```powershell
npm install
npm run fixtures      # generates the built-in benchmark APK fixtures (one-time)
npm run dev
```

Open http://localhost:3000 → go to **Analysis → New Analysis Run**, pick the **Insecure Bank Benchmark**
(or upload your own `.apk`), and click **Execute**. The dashboard, Findings, Applications, Activity and
Reports pages then fill with the **real** results of that run.

### 3b. Production server (optimized build)

```powershell
npm install
npm run fixtures
npm run build
npm start
```

Open http://localhost:3000 (production build, same features, faster).

> After a real run the dashboard state is saved in the browser (localStorage), so it survives reloads.
> To start clean, the app's **Settings → reset** (or clearing site data) restores the empty state.

---

## 4. Run locally — the Python Static Engine (`/static-analysis`)

The `/static-analysis` page needs a local Python service. Run it **alongside** `npm run dev`/`npm start`.

```powershell
# one-time: create venv and install deps
./scripts/setup.ps1
# Setup installs both requirement sets using the selected virtual environment:
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r member3/requirements.txt -r main-engine/member2/requirements.txt

# start the loopback analysis service (keep this terminal open)
./scripts/start.ps1 static
```

The service listens on `127.0.0.1:8765`; the Next.js app proxies to it via `/api/static-engine`.
When it is up, `/static-analysis` shows the engine as **online**.

### 4.1 Decompilation toolchain (Java + JADX + Apktool)

The core AST/manifest analysis runs on Python alone, but **decompilation + `app_schema.json` export**
require an external toolchain. Place them under `.vulnscope/tools/` (auto-discovered) **or** point to them
with env vars:

- **Java 17** → `.vulnscope/tools/<jdk-dir>/bin/java.exe`, or set `VULNSCOPE_JAVA=C:\path\to\java.exe`
- **JADX** → `.vulnscope/tools/lib/jadx-*-all.jar`, or set `VULNSCOPE_JADX_JAR=...`
- **Apktool** → `.vulnscope/tools/apktool.jar`, or set `VULNSCOPE_APKTOOL_JAR=...`

Downloads: Temurin JDK 17 (adoptium.net), JADX (github.com/skylot/jadx/releases),
Apktool (github.com/iBotPeaches/Apktool/releases). Restart the Python service after installing them.

---

## 5. Run on Vercel (including large APK uploads up to 2 GB)

The app already runs on Vercel. **One thing must be configured to accept APKs larger than ~4.5 MB.**

### Why the 4.5 MB limit happens
Vercel serverless functions reject request bodies above ~4.5 MB. The code already supports a bypass:
when a **Vercel Blob store** is connected, the browser uploads the APK **straight to Blob storage**
(multipart, resumable), and the server reads it from there — up to the `MAX_APK_SIZE_BYTES` cap (4 GB default).
Until a Blob store is connected, the app falls back to direct upload and is capped at ~4.5 MB.

### Enable large uploads (one-time, in the Vercel dashboard)
1. Open the project on vercel.com → **Storage → Create Database → Blob → Connect** to this project.
   Vercel then sets `BLOB_READ_WRITE_TOKEN` automatically (keep the store **private**).
2. (Optional) Add env vars to cap the size and set access:
   - `MAX_APK_SIZE_BYTES=2147483648`  (exactly 2 GB; default is 4 GB)
   - `BLOB_ACCESS=private`
3. **Redeploy** the project.

After redeploy, `GET /api/analysis/upload-config` returns `"blobEnabled": true`, and the Upload screen
accepts APKs up to the configured size. No code change is required — this is pure configuration, so the
locally-working system is unaffected.

> **Runtime note (be realistic for very large files):** uploading 2 GB to Blob works, but analyzing a
> genuinely multi-GB APK inside a serverless function is bounded by Vercel's execution time
> (`maxDuration` is set to 300 s — requires a Vercel **Pro** plan; Hobby caps at 60 s). Small-to-moderate
> real APKs and all benchmarks analyze fine; for routinely huge APKs, run the app locally (§3) or on a
> long-running host.

---

## 6. The Member 2 fine-tuned model (status + how to serve)

**Status: trained and evaluated — results are committed to the repo.**

- Base: `Qwen2.5-Coder-3B-Instruct` (4-bit), QLoRA via Unsloth, trained on Colab (T4).
- Task: AST finding → Frida hook + OWASP-MASVS-mapped remediation.
- Live base-vs-fine-tuned eval (n=107): overall **0.215 → 0.766** (~3.5×); grounding 0.467 → 0.935;
  OWASP citation 0.598 → 0.822. See `main-engine/member2/eval/results/step4_results.md`.

It is a **standalone artifact**, not embedded in the web dashboard (the web agent planner uses a
deterministic engine by default, or OpenAI/Gemini if you set `OPENAI_API_KEY`/`GEMINI_API_KEY`).

To demo **live** model inference, serve the GGUF with Ollama and query it
(see `main-engine/member2/finetune/HOW_TO_RUN.md`):

```powershell
ollama create pentest-qwen -f Modelfile   # from the exported GGUF
ollama run pentest-qwen "<an AST finding prompt>"
```

If you only need to show the **results**, the committed eval tables/JSON are sufficient — no serving needed.

---

## 7. Running the demo on a DIFFERENT laptop (this laptop powered off)

Because this laptop may be off during the demo, pick one of these:

### Option A — Use the Vercel URL (nothing to install, needs internet)
Open **https://vulnscope-liard.vercel.app/** on the demo laptop. Works independently of this laptop:
- ✅ Agentic analysis run (benchmarks + uploaded APKs), dashboard, findings, applications, reports, posture, copilot
- ⚠️ Large APK uploads need the Blob store connected first (§5)
- ❌ `/static-analysis` (Python decompilation) — **not available on Vercel**
- ❌ Live fine-tuned model inference — not hosted

### Option B — Run everything locally on the demo laptop (fully offline, recommended for a complete demo)
On the demo laptop: install Node + Python, then:
```powershell
git clone <repo-url>
cd LLM-based-Penetration-Testing-System-for-Android-and-iOS-devices
npm install; npm run fixtures; npm run build; npm start      # terminal 1 (web app)
.\.venv\Scripts\python -m backend.static_engine.api          # terminal 2 (static engine, after venv + deps)
```
Add the §4.1 toolchain for decompilation, and Ollama (§6) if you want live model inference. This gives
**every** feature without depending on this laptop or the internet.

> Tip: do a full dry-run on the demo laptop beforehand, and pre-warm `npm run build` + `ollama pull`/`create`.

---

## 8. What you can do in the app (functionalities)

- **New Analysis Run** (`/analysis/run`) — upload an APK or run a built-in benchmark; the agent executes a
  planner-ordered, allowlisted action trace (validate → manifest → network → exported components →
  permissions → bytecode secrets/crypto → …) and emits evidence-backed findings.
- **Security Overview** (`/dashboard`) — live posture score, severity breakdown, applications, activity.
- **Findings** (`/findings`) — unified view of real-run findings (OWASP MASVS + CWE), filter/search, status.
- **Applications** (`/applications`) — analyzed packages, versions, per-app scores.
- **Projects / Posture / Activity / Reports / Team / Settings** — management, analytics, audit trail, report generation.
- **Security Copilot** (`/copilot`) — assistant over findings (heuristic engine; optional LLM provider).
- **Static Analysis** (`/static-analysis`) — local JADX/Apktool decompilation, manifest intelligence,
  `app_schema.json` export (local Python engine; §4).
- **Attack Surface / Correlation** — populate once analysis data is available.

---

## 9. Troubleshooting

- **Upload fails above ~4.5 MB on Vercel** → connect a Vercel Blob store (§5).
- **`/static-analysis` shows "offline"** → start the Python service (§4); for decompilation install the
  Java/JADX/Apktool toolchain (§4.1).
- **Dashboard looks empty** → expected on a fresh start; run an analysis to populate it.
- **Benchmarks missing on the run page** → run `npm run fixtures` once.
