# FYP-1 integration

Local `main` at `a56df80` was clean and retained as the checkpoint. The integration branch starts at fetched `origin/main` (`fbb981d`). It already includes Member 01 via PR #1, Member 02 via `e371405`, Member 03 via PRs #2 and #3, and the original Copilot bridge via `fbb981d`. No additional branch merges were needed.

Member 01's private job storage and report contract are the source for defensive Copilot review. The old chat accepted client findings and could show canned output. The new route accepts only a job ID, constructs a bounded shortlist of actual indicators, requests a structured ranking from local Ollama, and checks every returned ID before displaying the original evidence and remediation. Static ordering handles model failures. Source code, evidence text and APK contents stay out of the model prompt.

PowerShell scripts check local prerequisites and start each service in the foreground. Each service can be stopped with Ctrl+C in its own terminal. This avoids terminating whatever process happens to own a port. System font fallbacks remove Google Fonts requests during production builds.

```mermaid
flowchart LR
  APK[Authorized APK] --> UI[Next.js Static Analysis]
  UI --> Python[Loopback Python static engine]
  Python --> Report[(Private validated job report)]
  Report --> UI
  Report --> Review[Copilot evidence shortlist]
  Review --> Ollama[Loopback Ollama]
  Ollama --> Review
  Review --> Cards[Ranked indicators and source references]
  Samples[Recorded screen graphs] --> Recon[Dynamic Recon viewer]
```
