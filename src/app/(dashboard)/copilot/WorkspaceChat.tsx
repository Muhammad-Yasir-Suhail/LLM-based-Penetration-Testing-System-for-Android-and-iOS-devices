'use client';

import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { Bot, RotateCcw, Send, User } from 'lucide-react';
import { buildReportAnswer, definitions, type EvidenceRecord, type ReportMeta } from '@/lib/copilotChat';
import type { AnalysisSession } from '@/types/agent';

interface Message {
  id: string;
  sender: 'user' | 'ai';
  text: string;
  provider?: string;
  evidence?: EvidenceRecord[];
  start?: string;
  startBy?: string;
  followups?: string[];
  question?: string;
  guardrail?: Guardrail;
}

interface Guardrail { action: string; reasons: string[]; message?: string }

const guardLabels: Record<string, string> = {
  prompt_injection: 'Instruction override blocked', offensive_bypass: 'Bypass request refused', offensive_payload: 'Exploit/malware request refused',
  offensive_theft: 'Data-theft request refused', unauthorised_target: 'Unauthorised target refused', off_topic: 'Outside Copilot scope',
  small_talk: 'Scope reminder', model_rate_limit: 'Rate limit', reverse_shell: 'Offensive code withheld',
  security_check_bypass_hook: 'Bypass hook withheld', bypass_tooling: 'Bypass tooling withheld', trust_all_certificates: 'Insecure TLS code withheld',
  system_prompt_leak: 'Prompt leak withheld', link_removed: 'Unverified link removed', invalid_masvs_id: 'Invalid MASVS ID flagged',
  unverified_app_claim: 'Unverified claim flagged', trace_or_markup_removed: 'Model trace removed', truncated: 'Answer shortened',
  empty_after_filtering: 'Empty answer withheld',
};
const guardLabel = (reason: string) => reason.startsWith('secret_redacted:') ? 'Secret redacted (' + reason.slice(16) + ')' : guardLabels[reason] || reason;

function GuardNotice({ guardrail }: { guardrail: Guardrail }) {
  if (guardrail.action !== 'redacted' || !guardrail.message) return null;
  return <p className="co-note" role="note">{guardrail.message}</p>;
}

type Health = 'checking' | 'ready' | 'model_missing' | 'offline';

const quickPrompts = ['What vulnerabilities does this APK have?', 'Which APK did I upload?', 'Prioritize developer remediations',
  'Show the WebView findings', 'Which vulnerabilities are exploitable?', 'Explain CWE-926'];
const reportFollowups = ['Give the remediation patch', 'Generate a Frida verification hook', 'Map this to OWASP MASVS', 'Suggest a defensive regression test'];

function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/).map((span, k) =>
    span.startsWith('**') && span.length > 4 ? <strong key={k} className="font-medium">{span.slice(2, -2)}</strong>
      : span.startsWith('`') && span.length > 2 ? <code key={k} className="co-inline-code">{span.slice(1, -1)}</code>
      : <Fragment key={k}>{span.replace(/(^|\s)_([^_]+)_(?=\s|$|[.,])/g, '$1$2')}</Fragment>);
}

/** Plain paragraphs, numbered lists and code blocks, all in one text colour. */
function Markdown({ text }: { text: string }) {
  return <div className="co-answer">{text.split(/^```[^\n]*$/gm).map((part, i) => i % 2
    ? <pre key={i} className="co-code"><code>{part.replace(/^\n|\n$/g, '')}</code></pre>
    : part.split(/\n{2,}/).filter(block => block.trim()).map((block, j) => {
      const lines = block.split('\n');
      const list = lines.slice(1).length > 0 && lines.slice(1).every(line => /^\s*(?:\d+[.)]|[-*]) /.test(line));
      if (lines.every(line => /^\s*(?:\d+[.)]|[-*]) /.test(line)) || list) {
        const items = list ? lines.slice(1) : lines;
        return <div key={`${i}-${j}`}>{list && <p>{inline(lines[0])}</p>}
          <ol className="co-list">{items.map((line, k) => <li key={k}>{inline(line.replace(/^\s*(?:\d+[.)]|[-*]) /, '').replace(/^#{1,6} /, ''))}</li>)}</ol></div>;
      }
      return <p key={`${i}-${j}`}>{inline(lines.map(line => line.replace(/^#{1,6} /, '')).join(' '))}</p>;
    }))}</div>;
}

/** The records behind an answer, collapsed by default, as plain text. */
function EvidenceList({ evidence }: { evidence: EvidenceRecord[] }) {
  return <details className="co-records">
    <summary>Show the {evidence.length} finding{evidence.length === 1 ? '' : 's'} from the report</summary>
    <ol>{evidence.map((f, i) => <li key={f.id || i}>
      {f.title.replace(/\. Data sensitivity and protection are unresolved\.?$/, '.')}
      {f.technicalEvidence ? <> <span className="co-where">{f.technicalEvidence.split(', ')[0]}</span></> : null}
    </li>)}</ol>
  </details>;
}

export function WorkspaceChat({ job, health, model }: { job: string; health: Health; model?: string }) {
  const [findings, setFindings] = useState<EvidenceRecord[]>([]);
  const [meta, setMeta] = useState<ReportMeta>({ kind: job ? 'static' : 'workspace' });
  const [status, setStatus] = useState('Loading evidence…');
  const welcome = (count: number, name?: string): Message => ({
    id: 'welcome', sender: 'ai',
    text: job
      ? `Hi, I'm the VulnScope Security Copilot. I've read the static report${name ? ` for ${name}` : ''}, which has ${count} finding${count === 1 ? '' : 's'}. Ask me what they mean, how to fix them, or about any mobile security concept.`
      : `Hi, I'm the VulnScope Security Copilot. No static report is selected, so I'm using the ${count} finding${count === 1 ? '' : 's'} from your workspace analysis sessions. Open an APK in Static Analysis to ask about a specific app.`,
    followups: quickPrompts.slice(0, 4),
  });
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [typing, setTyping] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let current = true;
    async function read(url: string) {
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) throw new Error();
      return res.json();
    }
    async function load() {
      try {
        if (job) {
          const data = await read('/api/copilot?context=' + job);
          if (!current) return;
          setFindings(data.findings);
          setMeta({ kind: 'static', reportId: job, packageName: data.packageName || undefined, analysisStatus: data.analysisStatus });
          setStatus(`${data.total} indicators · ${data.packageName || 'selected report'}`);
          setMessages([welcome(data.total, data.packageName)]);
        } else {
          const data = await read('/api/analysis/sessions');
          const rows: EvidenceRecord[] = (data.sessions as AnalysisSession[]).flatMap(s => (s.findings || []).map(f => ({
            id: s.sessionId + ':' + f.stableId, title: f.title, severity: f.severity, applicationName: s.targetApk.fileName,
            technicalEvidence: f.evidence, impact: f.description, cwe: f.cwe, owaspCategory: f.owaspCategory, remediation: f.remediation })));
          if (!current) return;
          setFindings(rows);
          setMeta({ kind: 'workspace' });
          setStatus(`${rows.length} workspace findings`);
          setMessages([welcome(rows.length)]);
        }
      } catch {
        if (!current) return;
        setStatus(job ? 'Static report unavailable' : 'Workspace findings unavailable');
        setMessages([welcome(0)]);
      }
    }
    void load();
    return () => { current = false; };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job]);

  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages, typing]);

  async function explain(id: string, question: string, previous?: string) {
    try {
      const res = await fetch('/api/copilot', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: question, question, previous, reportId: job, findings: job ? [] : findings, explain: true }) });
      const data = await res.json();
      if (res.ok && data.source === 'model' && data.message) {
        setMessages(prev => prev.map(m => m.id === id ? { ...m, start: data.message, startBy: data.provider } : m));
      }
    } catch { /* keep the default start sentence */ }
  }

  async function send(question: string, previous = [...messages].reverse().find(m => m.sender === 'user')?.text) {
    if (typing || !question.trim()) return;
    question = question.trim();
    setMessages(prev => [...prev, { id: `usr-${Date.now()}`, sender: 'user', text: question }]);
    setInput('');
    setTyping(true);
    const id = `ai-${Date.now()}`;
    try {
      const res = await fetch('/api/copilot', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: question, question, previous, reportId: job, findings: job ? [] : findings }) });
      const data = await res.json();
      if (!res.ok) throw new Error();
      if (data.source === 'report') {
        setMessages(prev => [...prev, { id, sender: 'ai', text: data.message, evidence: data.evidence, start: data.start,
          followups: reportFollowups, question, guardrail: data.guardrail }]);
        if (data.evidence.length > 3 && health === 'ready') void explain(id, question, previous);
      } else if (data.source === 'guardrail' && data.message) {
        setMessages(prev => [...prev, { id, sender: 'ai', text: data.message, provider: data.provider, guardrail: data.guardrail,
          followups: ['What vulnerabilities does this APK have?', 'Give the remediation patch'], question }]);
      } else if (['model', 'metadata'].includes(data.source) && data.message) {
        setMessages(prev => [...prev, { id, sender: 'ai', text: data.message, provider: data.provider, guardrail: data.guardrail,
          followups: data.source === 'metadata' ? ['What vulnerabilities does this APK have?'] : undefined, question }]);
      } else if (data.source === 'unavailable' && data.message) {
        setMessages(prev => [...prev, { id, sender: 'ai', text: data.message, provider: 'Copilot', question }]);
      } else {
        const reference = definitions(question);
        setMessages(prev => [...prev, { id, sender: 'ai', question, provider: 'Local model offline',
          text: (reference ? reference + '\n\n' : '') + 'The local model did not answer this general question. Start Ollama with `.\\scripts\\start.ps1` and try again. Questions about the selected report still work without the model.' }]);
      }
    } catch {
      // Report answers are deterministic, so they still work if the API is unreachable.
      const answer = buildReportAnswer(question, previous, findings, meta);
      setMessages(prev => [...prev, { id, sender: 'ai', text: answer.intent === 'general' ? 'The Copilot API is unreachable. Restart the dashboard and try again.' : answer.message,
        evidence: answer.intent === 'general' ? undefined : answer.evidence, start: answer.start, question }]);
    } finally { setTyping(false); }
  }

  const statusLabel = { checking: 'Checking model', ready: 'Model online', model_missing: 'Model missing', offline: 'Model offline' }[health];

  return <div className="flex flex-col gap-4 h-[calc(100vh-8.5rem)] min-h-[560px]">
    {/* Header */}
    <div className="p-4 flex items-center justify-between gap-3 flex-wrap shrink-0 card">
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-purple-500/30 to-brand-cyan/20 border border-purple-500/40 text-purple-300 flex items-center justify-center shadow-md shrink-0">
          <Bot className="w-5 h-5" aria-hidden="true"/>
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-base font-medium text-white">Security Copilot</h1>
            <span className={`co-pill co-pill-${health}`} role="status">{statusLabel}{model ? ` · ${model}` : ''}</span>
          </div>
          <p className="text-xs text-slate-400 tabular-nums truncate">
            {job ? <>Report: {status} · <Link className="underline hover:text-white" href={`/static-analysis?analysis=${job}`}>open in Static Analysis</Link></> : status}
          </p>
        </div>
      </div>
      <button onClick={() => setMessages(m => m.slice(0, 1))}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-xs tabular-nums text-slate-400 hover:text-slate-200 transition-colors">
        <RotateCcw className="w-3.5 h-3.5" aria-hidden="true"/><span>Reset Chat</span>
      </button>
    </div>

    {/* Messages */}
    <div className="flex-1 overflow-y-auto p-4 space-y-5 card" aria-live="polite">
      {messages.map(msg => {
        const ai = msg.sender === 'ai';
        return <div key={msg.id} className={`flex gap-3.5 items-start ${ai ? '' : 'flex-row-reverse'}`}>
          <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${ai ? 'bg-purple-500/20 text-purple-300 border border-purple-500/40' : 'bg-brand-cyan/20 text-brand-cyan border border-brand-cyan/40'}`}>
            {ai ? <Bot className="w-4 h-4" aria-hidden="true"/> : <User className="w-4 h-4" aria-hidden="true"/>}
          </div>
          <div className={`min-w-0 space-y-3 ${ai ? 'flex-1 max-w-3xl co-ai' : 'max-w-2xl co-user-bubble'}`}>
            {ai ? <Markdown text={msg.text}/> : <p>{msg.text}</p>}
            {msg.start && <p className="co-answer">{msg.start}</p>}
            {ai && msg.guardrail && <GuardNotice guardrail={msg.guardrail}/>}
            {msg.evidence && msg.evidence.length > 0 && <EvidenceList evidence={msg.evidence}/>}
            {msg.followups && <div className="flex flex-wrap gap-1.5 pt-1">{msg.followups.map(prompt =>
              <button key={prompt} disabled={typing} onClick={() => send(prompt, msg.question)}
                className="co-chip">{prompt}
              </button>)}</div>}
          </div>
        </div>;
      })}
      {typing && <div className="flex items-center gap-3">
        <div className="w-8 h-8 rounded-full bg-purple-500/20 text-purple-300 border border-purple-500/40 flex items-center justify-center">
          <Bot className="w-4 h-4 motion-safe:animate-spin" aria-hidden="true"/>
        </div>
        <div className="p-3 text-xs tabular-nums text-slate-400 flex items-center gap-2 card">
          <span className="w-2 h-2 rounded-full bg-purple-400 animate-ping motion-reduce:animate-none"/>
          <span role="status">Reading the static report and OWASP MASVS context…</span>
        </div>
      </div>}
      <div ref={end}/>
    </div>

    {/* Input */}
    <div className="p-3 space-y-2.5 shrink-0 card">
      <div className="flex items-center gap-2 overflow-x-auto pb-1 text-xs font-mono">
        {quickPrompts.map(quick => <button key={quick} disabled={typing} onClick={() => send(quick)}
          className="px-3 py-1 rounded-full bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 hover:text-white whitespace-nowrap transition-colors disabled:opacity-50">
          {quick}</button>)}
      </div>
      <form onSubmit={e => { e.preventDefault(); void send(input); }} className="flex items-center gap-2">
        <input type="text" aria-label="Copilot question" maxLength={2000} value={input} onChange={e => setInput(e.target.value)}
          placeholder="Ask Copilot about any finding, file, CWE, MASVS rule, or remediation…"
          className="flex-1 min-w-0 px-4 py-2.5 rounded-2xl bg-slate-900 border border-slate-700 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-brand-cyan font-sans"/>
        <button type="submit" aria-label="Send" disabled={!input.trim() || typing}
          className="p-2.5 rounded-2xl bg-keycap hover:bg-white text-keycap-ink shadow-rc-button transition duration-200 disabled:opacity-40">
          <Send className="w-4 h-4" aria-hidden="true"/>
        </button>
      </form>
    </div>
  </div>;
}
