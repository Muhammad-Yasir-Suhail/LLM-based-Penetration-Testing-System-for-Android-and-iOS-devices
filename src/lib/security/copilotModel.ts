/**
 * Security Copilot — fine-tuned model bridge (server-side only).
 *
 * Connects the Copilot chat to Member 2's fine-tuned Qwen2.5-Coder model served
 * through Ollama (locally, or via an ngrok/cloudflared tunnel). If the model is
 * not reachable, callers fall back to the deterministic heuristic engine so the
 * Copilot keeps working offline / on Vercel.
 *
 * Config (env):
 *   OLLAMA_HOST   default http://localhost:11434
 *   OLLAMA_MODEL  default pentest-qwen
 */

import { Finding } from "@/types";

const DEFAULT_HOST = process.env.OLLAMA_HOST || "http://localhost:11434";
const DEFAULT_MODEL = process.env.OLLAMA_MODEL || "pentest-qwen";

export interface CopilotModelResult {
  ok: boolean;
  message: string;
  provider: string;
  error?: string;
}

function buildFindingsContext(findings: Finding[]): string {
  if (!findings || findings.length === 0) {
    return "No analysed findings are currently loaded in the workspace.";
  }
  const top = findings.slice(0, 12).map((f, i) => {
    const parts = [
      `${i + 1}. [${f.severity}] ${f.title}`,
      f.cwe ? `CWE: ${f.cwe}` : null,
      f.owaspCategory ? `OWASP: ${f.owaspCategory}` : null,
      f.applicationName ? `App: ${f.applicationName}` : null,
      f.impact ? `Impact: ${f.impact}` : null,
      f.technicalEvidence ? `Evidence: ${String(f.technicalEvidence).slice(0, 240)}` : null,
    ].filter(Boolean);
    return parts.join(" | ");
  });
  return top.join("\n");
}

const SYSTEM_PROMPT = `You are VulnScope's Security Copilot, backed by a fine-tuned mobile-application
security model. You help triage and remediate Android/iOS vulnerabilities grounded in the
workspace findings provided. Map issues to OWASP MASVS and CWE where relevant, explain the
exploitation mechanism briefly, and give concrete, actionable developer remediation
(code or config). Be precise and evidence-grounded; do not invent findings that are not
in the provided context. Answer in clear Markdown.`;

/**
 * Is an Ollama server reachable at host? Short timeout so the UI stays responsive.
 */
export async function isModelAvailable(host: string = DEFAULT_HOST): Promise<boolean> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 2500);
  try {
    const res = await fetch(`${host.replace(/\/$/, "")}/api/tags`, {
      signal: controller.signal,
    });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Query the fine-tuned model with the user's question plus findings context.
 * Throws on network/timeout/non-200 so the API route can fall back cleanly.
 */
export async function callFineTunedCopilot(
  query: string,
  findings: Finding[]
): Promise<CopilotModelResult> {
  const host = DEFAULT_HOST.replace(/\/$/, "");
  const model = DEFAULT_MODEL;

  const userMessage = `Workspace findings context:\n${buildFindingsContext(findings)}\n\nUser question:\n${query}`;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45000);

  try {
    const res = await fetch(`${host}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model,
        stream: false,
        options: { temperature: 0.2 },
        messages: [
          { role: "system", content: SYSTEM_PROMPT },
          { role: "user", content: userMessage },
        ],
      }),
      signal: controller.signal,
    });

    if (!res.ok) {
      throw new Error(`Ollama returned status ${res.status}`);
    }

    const data = await res.json();
    const message: string = data?.message?.content?.trim() || "";
    if (!message) {
      throw new Error("Model returned an empty response");
    }

    return { ok: true, message, provider: `Fine-tuned model (${model})` };
  } finally {
    clearTimeout(timer);
  }
}
