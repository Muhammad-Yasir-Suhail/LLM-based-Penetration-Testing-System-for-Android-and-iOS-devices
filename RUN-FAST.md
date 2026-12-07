# RUN-FAST — copy a block, paste into PowerShell, done

Open **PowerShell** (or Windows Terminal) **inside the project folder** first — the folder that
contains `package.json`. Then copy ONE whole block below and paste it. Each block first frees
port 3000 (so you never get `EADDRINUSE: address already in use :::3000` again), then runs.

> App opens at **http://localhost:3000**. To stop the server, press **Ctrl+C** in that terminal.

---

## A. Production — first time or after pulling new code  (recommended for the demo)

Installs, builds, and starts the optimized server. Use this once; after that use block **B**.

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen -EA SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
npm install
npm run fixtures
npm run build
npm start
```

---

## B. Production — quick restart (already built once)

Skips install/build. Frees the port and starts instantly.

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen -EA SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
npm start
```

---

## C. Development — hot reload (while coding)

```powershell
Get-NetTCPConnection -LocalPort 3000 -State Listen -EA SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
npm install
npm run fixtures
npm run dev
```

---

## D. Python static engine — only for the `/static-analysis` page  (separate terminal)

Open a **second** PowerShell in the project folder, paste this, and leave it running next to
block A/B. Frees port 8765 first.

```powershell
Get-NetTCPConnection -LocalPort 8765 -State Listen -EA SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -EA SilentlyContinue }
if (-not (Test-Path .venv)) { py -3 -m venv .venv; .\.venv\Scripts\python -m pip install -r backend\requirements.txt }
.\.venv\Scripts\python -m backend.static_engine.api
```

---

### Notes
- "Stuck/old page" or *"missing required error components, refreshing…"* = an old server is still
  on port 3000. The first line of every block kills it, so just re-run the block.
- Full explanation of each engine, Vercel, the model, and the demo-laptop setup is in
  [run.md](run.md).
