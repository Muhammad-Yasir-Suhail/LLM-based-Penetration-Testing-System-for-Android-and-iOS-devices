# Deploy the model as an always-on, free service (Hugging Face Space)

Goal: the website can call the model **anytime**, with **nothing running on your
laptop** — including during the FYP demo on another machine.

Order of operations: **train once (Colab) → upload the model → deploy this Space →
point the website at it.**

---

## Prerequisites
- A free Hugging Face account: https://huggingface.co/join
- Your trained GGUF from Colab (`unsloth.Q4_K_M.gguf`), saved to Google Drive by the
  notebook's "8b. Save to Drive" cell. Download it from Drive to your computer so you
  can upload it (one time).

---

## Step 1 — Create the Space
1. https://huggingface.co → **New** → **Space**.
2. Name it e.g. `vulnscope-pentest-model`.
3. **SDK: Docker** → **Blank**. Hardware: **CPU basic (free)**. Visibility: Public
   (or Private; Private needs a token on the caller).
4. Create.

## Step 2 — Add the Space files
Upload these four files from `main-engine/member2/serve/hf_space/` into the Space
(drag-and-drop in the Space's **Files → Add file → Upload files**):
- `Dockerfile`
- `start.sh`
- `Modelfile`
- `README.md`  (this sets the Space config header)

## Step 3 — Upload your model
- In the same **Files** tab, upload your `unsloth.Q4_K_M.gguf` (HF stores large files
  with Git LFS automatically; ~2 GB, one upload).
- If your file has a different name, open `Modelfile` in the Space and change the
  `FROM` line to match.

## Step 4 — Let it build
- The Space rebuilds on every file change. Watch the **Logs** tab until it shows
  `VulnScope model 'pentest-qwen' ready on :7860` and the status goes **Running**.
- First build takes a few minutes (pulls the Ollama image).

## Step 5 — Get the URL and test it
Your Space URL is:
```
https://<your-username>-vulnscope-pentest-model.hf.space
```
Health check (from any PC):
```powershell
curl https://<your-username>-vulnscope-pentest-model.hf.space/api/tags
```
It should list `pentest-qwen`.

## Step 6 — Point the Main Engine / website at it
- **Local client test:**
  ```powershell
  $env:OLLAMA_HOST = "https://<your-username>-vulnscope-pentest-model.hf.space"
  python -m member2.serve.ollama_client --model pentest-qwen
  ```
- **Deployed website (Vercel):** add an env var `OLLAMA_HOST` = the Space URL in the
  Vercel project settings, then redeploy. (The website→model wiring is the remaining
  integration step — see note below.)

---

## Demo-day checklist (laptop-free)
1. A few minutes before: open the Space URL once to **wake it** (free Spaces sleep).
2. Confirm `/api/tags` lists the model.
3. Open the website from any machine → it calls the Space → model answers.
4. Your laptop is not involved and can be off.

## Still to wire (be aware)
The Space makes the model **reachable**. The **Next.js website actually calling it**
(sending a finding, showing the hook + remediation) is a separate integration task —
the Python `serve/ollama_client.py` shows the exact request shape to port into the web
backend. Do this before relying on it live in the demo.

## Upgrades (optional)
- **Never sleeps:** a paid HF "CPU upgrade" or an **Oracle Cloud Always-Free VM**
  running the same Ollama + gguf gives true 24/7 with no cold start.
- **Faster:** an HF GPU Space (paid) cuts answers to well under a second.
