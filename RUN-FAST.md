# RUN-FAST — copy a block, paste into PowerShell, done

Open **PowerShell** (or Windows Terminal) **inside the project folder** first — the folder that
contains `package.json`. Install Python 3.12 with the Windows `py` launcher before setup.

> App opens at **http://localhost:3000**. To stop the server, press **Ctrl+C** in that terminal.

---

## A. Production — first time or after pulling new code  (recommended for the demo)

Installs, builds, and starts the optimized server. Use this once; after that use block **B**.

```powershell
./scripts/setup.ps1
npm run fixtures
npm run build
./scripts/start.ps1
```

---

## B. Production — quick restart (already built once)

Starts the existing production build and local services.

```powershell
./scripts/start.ps1
```

---

## C. Development — hot reload (while coding)

```powershell
./scripts/setup.ps1
npm run fixtures
npm run dev
```

---

## D. Python static engine — only for the `/static-analysis` page  (separate terminal)

Open a **second** PowerShell in the project folder, paste this, and leave it running next to
the development dashboard when starting the static engine separately.

```powershell
./scripts/start.ps1 static
```

---

### Notes
- Setup installs the backend, Member 02 and Member 03 requirements into `.venv`:
  `./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r member3/requirements.txt -r main-engine/member2/requirements.txt`.
- If a port is occupied, check the reported owner and stop only your own service from its terminal.
- Ollama is optional. For live Dynamic Recon on an SDK-equipped machine use
  `./scripts/start.ps1 -Avd YOUR_AVD -Sdk 'C:/Path To/Android/Sdk'`.
- Full explanation of each engine, Vercel, the model, and the demo-laptop setup is in
  [run.md](run.md).
