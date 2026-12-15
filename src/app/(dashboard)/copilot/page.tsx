'use client';

import { WorkspaceChat } from './WorkspaceChat';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Activity, ArrowUpRight, BookOpen, ChevronRight, Clock3, FileCode2, ListChecks, Loader2, Radio, ShieldCheck } from 'lucide-react';
import { title } from '@/components/static-analysis/model';
import type { Knowledge } from '@/lib/security/copilotKnowledge';
import '@/components/static-analysis/static-analysis.css';
import './copilot.css';

interface Review {
  packageName: string;
  analysisStatus: string;
  total: number;
  source: 'model' | 'static' | 'none';
  model?: string;
  elapsedMs?: number;
  knowledgeAvailable?: boolean;
  items: { id: string; type: string; description: string; confidence: string; category: string;
    remediation: string; standards: string[]; knowledge?: Knowledge | null;
    locations: { id: string; source: string; line: number | null }[] }[];
}

const healthLabels = { checking: 'Checking', ready: 'Online', model_missing: 'Model missing', offline: 'Offline' } as const;
type HealthState = keyof typeof healthLabels;

function EvidenceCard({ item, index, knowledgeAvailable }: {
  item: Review['items'][number]; index: number; knowledgeAvailable?: boolean;
}) {
  const confidence = item.confidence.toLowerCase();
  const tone = ['high', 'medium', 'low'].includes(confidence) ? confidence : 'unknown';
  const controls = Array.from(new Set([...item.standards, ...(item.knowledge ? [item.knowledge.control] : [])]));
  return <li className="sa-surface co-evidence">
    <header className="co-card-header">
      <span className="co-rank" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
      <div className="co-card-title">
        <h3>{title(item.type)}</h3>
        <p className="sa-muted">{title(item.category)}</p>
      </div>
      <span className={`sa-badge co-confidence co-confidence-${tone}`}>{title(confidence)} confidence</span>
    </header>
    <div className="co-card-grid">
      <section><h4>Static evidence</h4><p>{item.description}</p></section>
      <section><h4>Developer recommendation</h4><p>{item.remediation}</p></section>
    </div>
    <div className="co-card-grid">
      <section>
        <h4><BookOpen size={14} aria-hidden="true"/>Retrieved guidance</h4>
        {item.knowledge ? <>
          <p className="co-knowledge-title">{item.knowledge.title}</p>
          <p>{item.knowledge.summary}</p>
          <p>{item.knowledge.remediation}</p>
        </> : <p>{knowledgeAvailable === false ? 'Local retrieval is unavailable.' : 'No curated guidance for this indicator.'}</p>}
      </section>
      <section>
        <h4>OWASP and related references</h4>
        {controls.length ? <ul className="co-references">{controls.map(control => <li key={control}>
          {/^(MASVS-[A-Z]+-\d+)$/.test(control)
            ? <a href={`https://mas.owasp.org/MASVS/controls/${control}/`} target="_blank" rel="noreferrer">
              OWASP {control} <ArrowUpRight size={12} aria-hidden="true"/>
            </a>
            : <span>{control}</span>}
        </li>)}</ul> : <p>No reference recorded.</p>}
      </section>
    </div>
    <details className="co-details">
      <summary><ChevronRight size={14} aria-hidden="true"/>Evidence details <span className="sa-muted">({item.locations.length})</span></summary>
      <p>Indicator ID: <code>{item.id}</code></p>
      {item.locations.length ? <ul>{item.locations.map(location => <li key={location.id}>
        <FileCode2 size={15} aria-hidden="true"/>
        <div><code>{location.source}</code>
          <p>{location.line === null ? 'Line not recorded' : `Line ${location.line}`} / Evidence ID: <code>{location.id}</code></p>
        </div>
      </li>)}</ul> : <p>No source locations were recorded.</p>}
    </details>
  </li>;
}

export default function SecurityCopilotPage() {
  const [job, setJob] = useState('');
  const [health, setHealth] = useState<{ state: HealthState; model?: string }>({ state: 'checking' });
  const [review, setReview] = useState<Review>();
  const [busy, setBusy] = useState(false);
  const [processingMs, setProcessingMs] = useState(0);
  const [error, setError] = useState('');
  const active = useRef(false);

  async function checkHealth() {
    setHealth({ state: 'checking' });
    try {
      const response = await fetch('/api/copilot/health', { cache: 'no-store', signal: AbortSignal.timeout(4000) });
      const data = await response.json();
      setHealth({ state: response.ok && data.online === true ? 'ready' : 'offline',
        model: response.ok && typeof data.model === 'string' ? data.model : undefined });
    } catch { setHealth({ state: 'offline' }); }
  }

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('analysis') || localStorage.getItem('vulnscope-static-job') || '';
    if (/^[a-f0-9]{32}$/.test(id)) setJob(id);
    void checkHealth();
  }, []);

  async function runReview() {
    if (active.current || !job) return;
    active.current = true;
    setProcessingMs(0);
    setBusy(true);
    setReview(undefined);
    setError('');
    const started = performance.now();
    const timer = window.setInterval(() => setProcessingMs(performance.now() - started), 250);
    try {
      const response = await fetch(`/api/copilot?id=${job}`, { method: 'POST' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Review unavailable');
      setReview(data);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Review unavailable');
    } finally {
      window.clearInterval(timer);
      active.current = false;
      setBusy(false);
    }
  }

  const inference = review?.source === 'model' && typeof review.elapsedMs === 'number'
    ? `${(review.elapsedMs / 1000).toFixed(1)} s` : null;

  return <div className="co-page max-w-5xl mx-auto space-y-6">
    <WorkspaceChat key={job} job={job} health={health.state} model={health.model}/>
    <div className="sa-workspace co-workspace">
    <header className="sa-page-heading">
      <div>
        <span className="sa-eyebrow"><ShieldCheck size={15} aria-hidden="true"/>VULNSCOPE / EVIDENCE REVIEW</span>
        <h2 className="text-xl">Static indicator review</h2>
        <p>Let the fine-tuned model prioritize the selected report&apos;s indicators, with source evidence and OWASP references.</p>
      </div>
    </header>
    <section className="co-metrics" aria-label="Review summary">
      <div className="sa-metric"><span><ListChecks size={15} aria-hidden="true"/>Total indicators</span><strong>{review?.total.toLocaleString() ?? '—'}</strong><small>Recorded in the static report</small></div>
      <div className="sa-metric"><span><Activity size={15} aria-hidden="true"/>AI-prioritized indicators</span><strong>{review ? (review.source === 'model' ? review.items.length : 0) : '—'}</strong><small>{review?.source === 'static' ? 'Static ordering used' : 'Selected by the local model'}</small></div>
      <div className="sa-metric"><span><Clock3 size={15} aria-hidden="true"/>Inference duration</span><strong>{inference ?? '—'}</strong><small>{inference ? 'Reported by the review API' : 'No model timing available'}</small></div>
      <div className="sa-metric" role="status"><span><Radio size={15} aria-hidden="true"/>Model connection</span>
        <strong className={`co-connection co-${health.state}`}>{healthLabels[health.state]}</strong><small>{health.model || 'Local Ollama'}</small>
      </div>
    </section>
    <section className="sa-surface co-actions" aria-label="Review controls">
      <div><h2>Review a static report</h2><p className="sa-muted">{job ? 'A static report is selected. You can review it even when Ollama is offline.' : 'Run or open an APK analysis to select a report.'}</p></div>
      <div className="sa-actions">
        <button className="btn-app btn-app-primary" disabled={!job || busy} onClick={runReview}>{busy ? 'Reviewing…' : 'Review static indicators'}</button>
        <button className="btn-app btn-app-secondary" disabled={busy || health.state === 'checking'} onClick={checkHealth}>Check connection</button>
        <Link className="btn-app btn-app-secondary" href={job ? `/static-analysis?analysis=${job}` : '/static-analysis'}>Static Analysis <ArrowUpRight size={14} aria-hidden="true"/></Link>
      </div>
      {error && <p role="alert" className="sa-error">{error}</p>}
    </section>
    {busy && <div className="sa-loading co-loading">
      <Loader2 size={24} className="co-spinner motion-safe:animate-spin" aria-hidden="true"/>
      <div><strong role="status">Reviewing static indicators</strong><p>Reading evidence, retrieving references, and requesting local ranking.</p></div>
      <span className="co-time">{(processingMs / 1000).toFixed(1)} s elapsed</span>
    </div>}
    {review && <section className="co-results" aria-labelledby="co-results-title">
      <div className="sa-surface co-result-heading">
        <div>
          <h2 id="co-results-title">{review.packageName}</h2>
          <p className="sa-muted">{title(review.analysisStatus)} analysis / {review.items.length} of {review.total} indicators shown</p>
        </div>
        <span className="sa-badge">{review.source === 'model' ? `Ordered by ${review.model || 'local model'}` : review.source === 'static' ? 'Static ordering' : 'No indicators recorded'}</span>
      </div>
      <div className="co-notice"><ShieldCheck size={17} aria-hidden="true"/><p><strong>Static indicators for developer review.</strong> These results do not confirm vulnerabilities. Confidence describes the static observation, not severity.</p></div>
      {review.items.length > 0 && <ol className="co-evidence-list">{review.items.map((item, index) =>
        <EvidenceCard key={item.id} item={item} index={index} knowledgeAvailable={review.knowledgeAvailable}/>
      )}</ol>}
    </section>}
    </div>
  </div>;
}
