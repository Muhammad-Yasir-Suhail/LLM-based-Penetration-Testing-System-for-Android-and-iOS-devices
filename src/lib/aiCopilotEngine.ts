import { reportGuidance } from './reportGuidance';
export interface ChatFinding {
  title: string;
  id?: string;
  severity?: string;
  applicationName?: string;
  technicalEvidence?: string;
  impact?: string;
  cwe?: string;
  owaspCategory?: string;
  remediation?: string;
}

export function relevantFindings(query: string, findings: ChatFinding[]) {
  const words = Array.from(new Set(query.toLowerCase().match(/[a-z0-9_-]{3,}/g) || []));
  const priority = ['critical', 'high', 'medium', 'low'];
  const ranked = findings.map(f => {
    const context = Object.values(f).join(' ').toLowerCase();
    const rank = priority.indexOf(f.severity?.toLowerCase() || '');
    return { f, score: words.filter(w => context.includes(w)).length * 5 + (rank < 0 ? 0 : 4 - rank) };
  }).sort((a, b) => b.score - a.score).map(x => x.f);
  // Preserve distinct controls and source files before filling the limited context with repeats.
  const selected = new Set<ChatFinding>();
  for (const key of [(f: ChatFinding) => [f.cwe, f.owaspCategory].filter(Boolean).join('/'),
    (f: ChatFinding) => f.technicalEvidence?.replace(/:\d+(?=,|$)/g, '')]) {
    const seen = new Set<string>();
    for (const f of ranked) {
      const value = key(f);
      if (value && !seen.has(value)) { selected.add(f); seen.add(value); }
      if (selected.size === 12) return Array.from(selected);
    }
  }
  for (const f of ranked) {
    selected.add(f);
    if (selected.size === 12) break;
  }
  return Array.from(selected);
}

export function renderEvidence(findings: ChatFinding[], query = '') {
  const records = findings.map(f => [
    '### ' + f.title, [f.applicationName, f.severity].filter(Boolean).join(' / '),
    f.impact && f.impact !== f.title ? f.impact : '',
    f.technicalEvidence, [f.cwe, f.owaspCategory].filter(Boolean).join(' / '),
    f.remediation
  ].filter(Boolean).join('\n\n')).join('\n\n');
  return [records, reportGuidance(query, findings)].filter(Boolean).join('\n\n');
}

export function generateCopilotResponse(query: string, findings: ChatFinding[]) {
  const message = renderEvidence(relevantFindings(query, findings), query);
  const tls = /checkServerTrusted|trustmanager|certificate/i.test(query)
    ? 'General TLS remediation: remove the permissive trust manager and use platform certificate and hostname validation. Verify that an untrusted certificate is rejected in an automated test.' : '';
  return { message: [tls, message].filter(Boolean).join('\n\n') || 'No workspace findings are available for offline review.' };
}
