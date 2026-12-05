# Local execution

Run commands from the repository root with Python 3.11 and Node 20 or newer.

```powershell
python -m venv .venv
python -m pip --python .venv/Scripts/python.exe install -r backend/requirements.txt
npm.cmd ci
.venv/Scripts/python -m backend.static_engine.cli health
.venv/Scripts/python -m backend.static_engine.cli analyze .vulnscope/benchmarks/hello.apk
.venv/Scripts/python -m backend.static_engine.cli validate PATH_TO_APP_SCHEMA
.venv/Scripts/python -m pytest backend/tests -q
npm.cmd run fixtures
npm.cmd run test:security
npm.cmd run build
```

Set VULNSCOPE_JAVA to java.exe, VULNSCOPE_JADX_JAR to the official JADX all JAR, and VULNSCOPE_APKTOOL_JAR to the official Apktool JAR when using other locations. Automatic discovery uses .vulnscope/tools. Download dependencies once from official upstream releases.

Start the service in one terminal and the dashboard in another.

```powershell
.venv/Scripts/python -m backend.static_engine.api
npm.cmd run dev:webpack -- --hostname 127.0.0.1
```

Open http://127.0.0.1:3000/static-analysis. The local panel accepts an authorized APK and displays polled pipeline stages, report metadata, redacted indicators and schema download. Private reconstructed sources remain inside .vulnscope/jobs. The service binds only to 127.0.0.1:8765 and uses a local generated token. The Next.js bridge is disabled on Vercel. One service analysis runs at a time. Delete private jobs manually after review.

Default budgets are a 64 MB upload, 384 MB expanded archive, 512 MB artifacts, 768 MB JVM heap, two workers and 180 seconds per decoder. See config.py for operator environment overrides. OS memory and disk limits use monitoring and JVM heap limits. Short sampling intervals can temporarily overshoot the disk budget. This process boundary does not provide an OS sandbox for untrusted decoder vulnerabilities.
