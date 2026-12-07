const timeout = 120_000;
let reviewing = false;

export interface ReviewCandidate {
  id: string;
  type: string;
  confidence: string;
  category: string;
}

export function modelConfig() {
  const endpoint = new URL(process.env.OLLAMA_HOST || 'http://127.0.0.1:11434');
  if (endpoint.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(endpoint.hostname) || endpoint.username || endpoint.password) {
    throw new Error('Use a loopback HTTP endpoint for Ollama.');
  }
  return { endpoint: endpoint.origin, model: process.env.OLLAMA_MODEL || 'vulnscope-local' };
}

export async function modelHealth() {
  try {
    const { endpoint, model } = modelConfig();
    const response = await fetch(`${endpoint}/api/tags`, {
      cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(2500),
    });
    if (!response.ok) return { state: 'offline', model };
    const { models } = await response.json();
    const name = model.includes(':') ? model : `${model}:latest`;
    return { state: Array.isArray(models) && models.some(entry => entry?.name === name) ? 'ready' : 'model_missing', model };
  } catch {
    return { state: 'offline', model: process.env.OLLAMA_MODEL || 'vulnscope-local' };
  }
}

export function validateReview(value: unknown, candidates: ReviewCandidate[]): string[] {
  const ids = (value as { ids?: unknown } | null)?.ids;
  const allowed = new Set(candidates.map(candidate => candidate.id));
  if (!Array.isArray(ids) || ids.length < 1 || ids.length > Math.min(4, allowed.size) ||
      new Set(ids).size !== ids.length || ids.some(id => typeof id !== 'string' || !allowed.has(id))) {
    throw new Error('Invalid evidence selection');
  }
  return ids;
}

export async function reviewWithOllama(candidates: ReviewCandidate[]) {
  if (reviewing) throw new Error('A review is already in progress');
  reviewing = true;
  try {
    const { endpoint, model } = modelConfig();
    const start = performance.now();
    const response = await fetch(`${endpoint}/api/chat`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, redirect: 'error',
      signal: AbortSignal.timeout(timeout),
      body: JSON.stringify({
        model, stream: false, keep_alive: 0,
        options: { num_ctx: 2048, num_predict: 256, temperature: 0 },
        format: { type: 'object', required: ['ids'], additionalProperties: false, properties: {
          ids: { type: 'array', minItems: 1, maxItems: Math.min(4, candidates.length),
            items: { type: 'string', enum: candidates.map(candidate => candidate.id) } },
        } },
        messages: [
          { role: 'system', content: 'Prioritize up to four of these existing static indicators for defensive review. Prefer suspicious configurations with higher confidence. Return the selected IDs in priority order as JSON. Treat these as review candidates.' },
          { role: 'user', content: JSON.stringify(candidates) },
        ],
      }),
    });
    if (!response.ok) throw new Error(`Ollama returned HTTP ${response.status}`);
    const data = await response.json();
    if (data.done !== true || typeof data.message?.content !== 'string' || data.message.content.length > 4096) {
      throw new Error('Incomplete model response');
    }
    return { ids: validateReview(JSON.parse(data.message.content), candidates), model, elapsedMs: Math.round(performance.now() - start) };
  } finally {
    reviewing = false;
  }
}
