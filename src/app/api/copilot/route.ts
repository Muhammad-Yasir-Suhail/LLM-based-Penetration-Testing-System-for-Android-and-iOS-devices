import { NextRequest, NextResponse } from 'next/server';
import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import type { AppSchema } from '@/components/static-analysis/model';
import { answerQuestion, modelHealth, reviewWithOllama } from '@/lib/security/copilotModel';
import { relevantFindings } from '@/lib/aiCopilotEngine';
import { knowledgeKey, retrieveKnowledge } from '@/lib/security/copilotKnowledge';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

let active = false;

function readShortlist(report: AppSchema, chat: boolean) {
  const confidence = ['high', 'medium', 'low'];
  const shortlist = report.security_indicators.filter(item => item.evidence_refs.length > 0).sort((left, right) =>
    Number(right.category === 'suspicious_configuration') - Number(left.category === 'suspicious_configuration') ||
    confidence.indexOf(left.confidence) - confidence.indexOf(right.confidence));
  if (!chat) shortlist.splice(8);
  const refs = new Set(shortlist.flatMap(item => item.evidence_refs));
  const locations = new Map(report.evidence.filter(item => refs.has(item.id)).map(({ id, source, line }) => [id, { id, source, line }]));
  return { shortlist, locations, packageName: report.application.package_name, analysisStatus: report.analysis_status, total: report.security_indicators.length };
}

async function loadReview(file: string, chat = false) {
  const report: AppSchema = JSON.parse(await readFile(file, 'utf8'));
  if (report.schema_version !== '1.1.0' || !['completed', 'partial'].includes(report.analysis_status)) {
    throw new Error('This report cannot be reviewed.');
  }
  return readShortlist(report, chat);
}

export async function GET(request: NextRequest) {
  const job = request.nextUrl.searchParams.get('context');
  if (job !== null) {
    if (!/^[a-f0-9]{32}$/.test(job) || process.env.VERCEL) return NextResponse.json({ error: 'Invalid report' }, { status: 400 });
    try {
      const file = path.join(process.env.VULNSCOPE_JOBS || path.join(process.cwd(), '.vulnscope/jobs'), job, 'app_schema.json');
      if ((await stat(file)).size > 100 * 1024 * 1024) return NextResponse.json({ error: 'Report size limit' }, { status: 413 });
      const { shortlist, locations, packageName } = await loadReview(file, true);
      return NextResponse.json({ total: shortlist.length, findings: relevantFindings('', shortlist.map(item => ({
        id: item.id, title: item.description, applicationName: packageName, severity: item.severity,
        technicalEvidence: item.evidence_refs.map(id => locations.get(id)).filter(Boolean)
          .map(e => e!.source + (e!.line == null ? '' : ':' + e!.line)).join(', '),
        cwe: item.standards.filter(s => s.startsWith('CWE')).join(', '),
        owaspCategory: item.standards.filter(s => !s.startsWith('CWE')).join(', '), remediation: item.remediation
      }))) });
    } catch { return NextResponse.json({ error: 'Report unavailable' }, { status: 404 }); }
  }
  return NextResponse.json(process.env.VERCEL ? { state: 'offline' } : await modelHealth());
}

export async function POST(request: NextRequest) {
  if (process.env.VERCEL) return NextResponse.json({ error: 'Run the local dashboard to review an APK.' }, { status: 503 });
  const origin = request.headers.get('origin');
  if (origin && origin !== `${request.nextUrl.protocol}//${request.headers.get('host')}`) {
    return NextResponse.json({ error: 'Invalid request origin.' }, { status: 403 });
  }
  const job = request.nextUrl.searchParams.get('id') || '';
  if (!request.nextUrl.searchParams.has('id')) {
    const body = await request.json().catch(() => null);
    if (typeof body?.query !== 'string' || !body.query.trim() || body.query.length > 8000 ||
        !Array.isArray(body.findings) || body.findings.length > 100 ||
        body.findings.some((f: unknown) => !f || typeof f !== 'object' || !('title' in f) || typeof f.title !== 'string')) {
      return NextResponse.json({ error: 'Invalid chat query or findings.' }, { status: 400 });
    }
    const question = body.query.split('\nCurrent question:\n').pop()?.trim() || '';
    const artifact = /\b(apk|application|app|package|file)\b/i;
    const identityQuestion = artifact.test(question) &&
      (/\b(uploaded|selected|analysed|analyzed|filename|sha-?256)\b/i.test(question) ||
       /\b(which|identify) (?:android )?(apk|app|package|file)\b|\b(package|apk|app|file) name\b/i.test(question)) &&
      !/vulnerabilit|findings?|remediat|\bfix\b|permissions?|backup|storage|exported|activities|methods?/i.test(question);
    if (identityQuestion) {
      if (!/^[a-f0-9]{32}$/.test(body.reportId || '')) {
        return NextResponse.json({ source: 'metadata', provider: 'Workspace metadata', message: 'No static analysis report is selected.' });
      }
      const dir = path.join(process.env.VULNSCOPE_JOBS || path.join(process.cwd(), '.vulnscope/jobs'), body.reportId);
      const label = await readFile(path.join(dir,'input-label.json'),'utf8').then(JSON.parse).catch(() => null);
      // Read identity from a completed report even when it contains zero indicators.
      try {
        const file = path.join(dir,'app_schema.json');
        if ((await stat(file)).size > 100 * 1024 * 1024) throw new Error('Report size limit');
        const report: AppSchema = JSON.parse(await readFile(file,'utf8'));
        const details = [label?.filename ? 'APK filename: ' + label.filename : 'Original APK filename was not recorded.',
          'Package: ' + (report.application.package_name || 'unknown'), 'SHA-256: ' + report.artifact_hashes.apk_sha256];
        return NextResponse.json({ source:'metadata', provider:'Static report metadata', message:details.join('\n') });
      } catch { return NextResponse.json({source:'metadata',provider:'Static report metadata',message:'The selected report identity is unavailable.'}); }
    }
    const fields = ['id','title','severity','applicationName','technicalEvidence','impact','cwe','owaspCategory','remediation'];
    const findings = body.findings.map((f: Record<string, unknown>) => Object.fromEntries(
      fields.filter(k => typeof f[k] === 'string').map(k => [k, (f[k] as string).slice(0, 500)])));
    if (active) return NextResponse.json({ source: 'unavailable', reason: 'Model is busy.' });
    active = true;
    try { return NextResponse.json(await answerQuestion(body.query, findings)); }
    catch { return NextResponse.json({ source: 'unavailable', reason: 'The local model did not return an answer.' }); }
    finally { active = false; }
  }
  if (!/^[a-f0-9]{32}$/.test(job)) return NextResponse.json({ error: 'Select a static analysis job.' }, { status: 400 });
  if (active) return NextResponse.json({ error: 'A review is already in progress.' }, { status: 409 });
  active = true;
  try {
    const root = process.env.VULNSCOPE_JOBS || path.join(process.cwd(), '.vulnscope/jobs');
    const file = path.join(root, job, 'app_schema.json');
    const info = await stat(file).catch(() => null);
    if (!info?.isFile()) return NextResponse.json({ error: 'Analysis report unavailable.' }, { status: 404 });
    if (info.size > 100 * 1024 * 1024) return NextResponse.json({ error: 'Report exceeds the review size limit.' }, { status: 413 });
    const { shortlist, locations, ...source } = await loadReview(file);
    if (!shortlist.length) return NextResponse.json({ ...source, source: 'none', items: [] });
    const keys = shortlist.map(item => knowledgeKey(item.type, item.description));
    const retrieval = await retrieveKnowledge(keys.filter((key): key is string => !!key))
      .then(knowledge => ({ knowledge, available: true }))
      .catch(() => ({ knowledge: {} as Awaited<ReturnType<typeof retrieveKnowledge>>, available: false }));
    const candidates = shortlist.map(({ id, type, confidence, category }, index) => {
      const reference = retrieval.knowledge[keys[index] ?? ''];
      return { id, type, confidence, category, ...(reference && { reference: reference.control }) };
    });
    let review;
    try {
      review = await reviewWithOllama(candidates);
    } catch {
      // Static review remains available when the local model is unavailable.
    }
    const selected = review ? review.ids.map(id => shortlist.find(item => item.id === id)!) : shortlist.slice(0, 4);
    return NextResponse.json({
      ...source, source: review ? 'model' : 'static', model: review?.model, elapsedMs: review?.elapsedMs,
      knowledgeAvailable: retrieval.available,
      items: selected.map(({ id, type, description, confidence, category, evidence_refs, remediation, standards }) => ({
        id, type, description, confidence, category, remediation, standards,
        knowledge: retrieval.knowledge[knowledgeKey(type, description) ?? ''] ?? null,
        locations: evidence_refs.map(ref => locations.get(ref)).filter(Boolean),
      })),
    });
  } catch {
    return NextResponse.json({ error: 'Could not read the static analysis report.' }, { status: 422 });
  } finally {
    active = false;
  }
}
