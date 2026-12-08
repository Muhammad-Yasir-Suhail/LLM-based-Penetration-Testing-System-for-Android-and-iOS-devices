'use client';
import { useEffect, useState } from 'react';
import { generateCopilotResponse, relevantFindings, type ChatFinding } from '@/lib/aiCopilotEngine';
import type { AnalysisSession } from '@/types/agent';

type Turn = { question: string; answer: string; provider: string };
const prompts = ['Summarize the workspace findings', 'Prioritize developer remediations'];
const followups = ['Generate a Frida verification hook', 'Suggest a defensive regression test', 'Give the remediation patch', 'Map this to OWASP MASVS'];

function Markdown({ text }: { text: string }) {
  return <>{text.split(/^```[^\n]*$/gm).map((part, i) => i % 2
    ? <pre key={i} className="overflow-x-auto whitespace-pre-wrap"><code>{part.trim()}</code></pre>
    : part.split('\n').map((line, j) => {
      const body = line.replace(/^#{1,6} /, '').split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((span, k) =>
        span.startsWith('**') ? <strong key={k}>{span.slice(2,-2)}</strong> : span.startsWith('`') ? <code key={k}>{span.slice(1,-1)}</code> : span);
      return /^#{1,6} /.test(line) ? <h4 key={j}>{body}</h4> : <p key={j}>{body}</p>;
    }))}</>;
}

export function WorkspaceChat({job}: {job: string}) {
  const [turns,setTurns] = useState<Turn[]>([]);
  const [input,setInput] = useState('');
  const [busy,setBusy] = useState(false);
  const [findings,setFindings] = useState<ChatFinding[]>([]);
  const [status,setStatus] = useState('Loading workspace evidence…');
  useEffect(() => {
    let current = true;
    setStatus('Loading workspace evidence…');
    async function read(url: string) {
      const res = await fetch(url,{cache:'no-store'});
      if (!res.ok) throw new Error();
      return res.json();
    }
    async function load() {
      const [sessions, ast] = await Promise.allSettled([
        job ? Promise.resolve([]) : read('/api/analysis/sessions').then(data => (data.sessions as AnalysisSession[]).flatMap(s =>
          (s.findings || []).map(f => ({ id: s.sessionId + ':' + f.stableId, title: f.title, severity: f.severity,
            applicationName: s.targetApk.fileName, technicalEvidence: f.evidence, impact: f.description,
            cwe: f.cwe, owaspCategory: f.owaspCategory, remediation: f.remediation })))),
        job ? read('/api/copilot?context=' + job).then(data => data.findings as ChatFinding[]) : Promise.resolve([])
      ]);
      if (!current) return;
      const rows = job ? (ast.status === 'fulfilled' ? ast.value : []) : (sessions.status === 'fulfilled' ? sessions.value : []);
      setFindings(rows);
      setStatus(rows.length + (job ? ' selected report records in chat context.' : ' workspace evidence records loaded.') + (sessions.status === 'rejected' ? ' Session findings unavailable.' : '') + (ast.status === 'rejected' ? ' Static report unavailable.' : ''));
    }
    void load();
    return () => { current = false; };
  },[job]);

  async function send(question: string, previous = turns.at(-1)) {
    if (busy || !question.trim()) return;
    setBusy(true); setInput('');
    const query = previous ? 'Previous context:\n' + previous.question.slice(-700) + (findings.length ? '' : '\n' + previous.answer.slice(-1200)) + '\nCurrent question:\n' + question : question;
    const evidence = relevantFindings(query, findings);
    try {
      const res = await fetch('/api/copilot', { method: 'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({query, findings:evidence, reportId:job}) });
      const data = await res.json();
      if (!res.ok || !['model','metadata'].includes(data.source) || !data.message) throw new Error();
      setTurns(t => [...t,{ question, answer:data.message, provider:data.provider + (data.orderedEvidence === true ? ' · Model-ordered report evidence' : '') }]);
    } catch {
      setTurns(t => [...t,{question, answer:generateCopilotResponse(query,evidence).message, provider:evidence.length ? 'Recorded evidence (model response unavailable)' : 'Heuristic engine (fine-tuned model offline)'}]);
    } finally { setBusy(false); }
  }
  const buttons = (labels: string[], previous?: Turn) => <div className="sa-actions">{labels.map(label =>
    <button key={label} className="btn-app btn-app-secondary" disabled={busy} onClick={() => send(label,previous)}>{label}</button>)}</div>;
  return <section className="sa-surface co-actions"><div><h2>Ask Security Copilot</h2><p className="sa-muted">{status}</p></div>
    {buttons(prompts)}
    {job && <small className="sa-muted">Verification templates match recorded preferences, file, database, and WebView bridge calls. Each template logs the API name only.</small>}
    <div className="w-full space-y-4" aria-live="polite">{turns.map((turn,i) => <article key={i} className="sa-record"><h3>{turn.question}</h3>
      <small>{turn.provider}</small><Markdown text={turn.answer}/>{buttons(followups,turn)}</article>)}{busy && <p role="status">Preparing an answer…</p>}</div>
    <form className="w-full space-y-2" onSubmit={e=>{e.preventDefault(); void send(input);}}>
      <textarea aria-label="Copilot question" className="w-full bg-transparent p-2 border rounded" maxLength={4000} placeholder="Ask about evidence or a developer fix" value={input} onChange={e=>setInput(e.target.value)}/>
      <div className="sa-actions"><button className="btn-app btn-app-primary" disabled={busy || !input.trim()}>Send</button>
      <button type="button" className="btn-app btn-app-secondary" disabled={busy} onClick={()=>{setTurns([]);setInput('');}}>Reset Chat</button></div></form>
  </section>;
}
