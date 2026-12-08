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
  return findings.map(f => {
    const context = Object.values(f).join(' ').toLowerCase();
    const rank = priority.indexOf(f.severity?.toLowerCase() || '');
    return { f, score: words.filter(w => context.includes(w)).length * 5 + (rank < 0 ? 0 : 4 - rank) };
  }).sort((a, b) => b.score - a.score).slice(0, 12).map(x => x.f);
}

export function generateCopilotResponse(query: string, findings: ChatFinding[]) {
  const selected = relevantFindings(query, findings).slice(0, 3);
  const message = selected.map(f => [
    '### ' + f.title, f.applicationName, f.technicalEvidence, f.remediation,
    [f.cwe, f.owaspCategory].filter(Boolean).join(' / ')
  ].filter(Boolean).join('\n\n')).join('\n\n');
  const tls = /checkServerTrusted|trustmanager|certificate/i.test(query)
    ? 'General TLS remediation: remove the permissive trust manager and use platform certificate and hostname validation. Verify that an untrusted certificate is rejected in an automated test.' : '';
  return { message: [tls, message].filter(Boolean).join('\n\n') || 'No workspace findings are available for offline review.' };
}
