'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { title } from '@/components/static-analysis/model';
import type { Knowledge } from '@/lib/security/copilotKnowledge';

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

export default function SecurityCopilotPage() {
  const [job, setJob] = useState('');
  const [health, setHealth] = useState('Checking');
  const [review, setReview] = useState<Review>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const active = useRef(false);

  async function checkHealth() {
    setHealth('Checking');
    try {
      const response = await fetch('/api/copilot', { cache: 'no-store', signal: AbortSignal.timeout(4000) });
      const data = await response.json();
      setHealth(data.state === 'ready' ? `Ready: ${data.model}` : data.state === 'model_missing' ? `Model missing: ${data.model}` : 'Offline');
    } catch { setHealth('Offline'); }
  }

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get('analysis') || localStorage.getItem('vulnscope-static-job') || '';
    if (/^[a-f0-9]{32}$/.test(id)) setJob(id);
    void checkHealth();
  }, []);

  async function runReview() {
    if (active.current || !job) return;
    active.current = true;
    setBusy(true);
    setReview(undefined);
    setError('');
    try {
      const response = await fetch(`/api/copilot?id=${job}`, { method: 'POST' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Review unavailable');
      setReview(data);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Review unavailable');
    } finally {
      active.current = false;
      setBusy(false);
    }
  }

  return <div className="mx-auto max-w-5xl space-y-4">
    <section className="card space-y-3 p-5">
      <h1 className="text-lg font-semibold">Security Copilot</h1>
      <p className="text-sm text-slate-400">Prioritize recorded APK indicators for developer review. Each result links to static evidence.</p>
      <p role="status" className="text-sm">Ollama Â· {health}</p>
      <div className="flex flex-wrap gap-2">
        <button className="btn-app btn-app-primary" disabled={!job || busy} onClick={runReview}>{busy ? 'Reviewingâ€¦' : 'Review static indicators'}</button>
        <button className="btn-app btn-app-secondary" disabled={busy} onClick={checkHealth}>Check connection</button>
        <Link className="btn-app btn-app-secondary" href={job ? `/static-analysis?analysis=${job}` : '/static-analysis'}>Static Analysis</Link>
      </div>
      {!job && <p className="text-sm text-slate-400">Run an APK analysis to select a report.</p>}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    </section>
    {review && <section className="space-y-3">
      <div className="card p-4">
        <h2 className="font-medium">{review.packageName} Â· {title(review.analysisStatus)} analysis</h2>
        <p className="text-sm text-slate-400">{review.source === 'model' ? `Ordered by ${review.model} in ${((review.elapsedMs ?? 0)/1000).toFixed(1)} s` : review.source === 'static' ? 'Static ordering Â· Local model review unavailable' : 'No indicators recorded'} Â· {review.items.length} of {review.total} indicators</p>
      </div>
      {review.items.map(item => <article key={item.id} className="card space-y-2 p-4 text-sm">
        <h3 className="font-medium">{title(item.type)} Â· {title(item.confidence)} confidence</h3>
        <p className="text-slate-300">{item.description}</p>
        <p><strong>Developer review</strong> {item.remediation}</p>
        {item.knowledge ? <aside className="space-y-1 rounded border border-slate-700 p-3">
          <h4 className="font-medium">Retrieved guidance: {item.knowledge.title}</h4>
          <p>{item.knowledge.summary}</p>
          <p>{item.knowledge.remediation}</p>
          <a className="underline" href={`https://mas.owasp.org/MASVS/controls/${item.knowledge.control}/`}
            target="_blank" rel="noreferrer">OWASP {item.knowledge.control}</a>
          <p className="text-xs text-slate-400">Reference guidance for review; it does not confirm a vulnerability.</p>
        </aside> : <p className="text-xs text-slate-400">{review.knowledgeAvailable === false ? 'Local reference retrieval unavailable.' : 'No curated reference for this indicator.'}</p>}
        <p className="text-slate-400">{item.standards.join(' Â· ')}</p>
        {item.locations.map(location => <p key={location.id} className="break-all font-mono text-xs text-slate-400">{location.source}{location.line === null ? '' : `:${location.line}`} Â· {location.id}</p>)}
      </article>)}
    </section>}
  </div>;
}
