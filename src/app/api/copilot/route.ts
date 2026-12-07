import { NextRequest, NextResponse } from "next/server";
import { Finding } from "@/types";
import { callFineTunedCopilot } from "@/lib/security/copilotModel";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/**
 * POST /api/copilot
 * Body: { query: string, findings?: Finding[] }
 *
 * Tries the fine-tuned model (Ollama). On any failure returns
 * { source: "unavailable" } so the client falls back to the deterministic
 * heuristic engine — the Copilot always answers either way.
 */
export async function POST(req: NextRequest) {
  let query = "";
  let findings: Finding[] = [];
  try {
    const body = await req.json();
    query = typeof body?.query === "string" ? body.query : "";
    findings = Array.isArray(body?.findings) ? body.findings : [];
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  if (!query.trim()) {
    return NextResponse.json({ error: "Empty query" }, { status: 400 });
  }

  try {
    const result = await callFineTunedCopilot(query, findings);
    return NextResponse.json({
      source: "model",
      provider: result.provider,
      message: result.message,
    });
  } catch (err) {
    // Model not served / unreachable / timeout — let the client fall back.
    return NextResponse.json({
      source: "unavailable",
      reason: err instanceof Error ? err.message : "model unreachable",
    });
  }
}
