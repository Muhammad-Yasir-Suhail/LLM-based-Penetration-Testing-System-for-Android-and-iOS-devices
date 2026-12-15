import type { ChatFinding } from './aiCopilotEngine';
import { patchAdvice, verificationTemplates } from './reportGuidance';

/** One static or dynamic finding as the chat shows it. */
export interface EvidenceRecord extends ChatFinding {
  type?: string;
  confidence?: string;
  origin?: string;
  owner?: string;
}

export interface ReportMeta {
  packageName?: string;
  analysisStatus?: string;
  reportId?: string;
  fileName?: string;
  /** Static report vs. dynamic session findings. */
  kind: 'static' | 'workspace';
}

export type Intent = 'inventory' | 'topic' | 'general';

export interface ReportAnswer {
  intent: Intent;
  /** Deterministic Markdown built only from recorded evidence. */
  message: string;
  /** Every record in scope, never truncated. */
  evidence: EvidenceRecord[];
  total: number;
  topics: string[];
  /** Plain "where to start" sentence; the fine-tuned model may replace it. */
  start: string;
}

const TOPICS: { name: string; question: RegExp; finding: RegExp }[] = [
  { name: 'data storage', question: /storage|shared ?pref|database|sqlite|\bfiles?\b|data at rest|stor(?:e|es|ing)\b/i,
    finding: /storage|SharedPreferences|Database|openFileOutput|getPreferences|MASVS-STORAGE/i },
  { name: 'WebView', question: /web ?view|javascript ?interface|\bjs bridge/i, finding: /WebView|JavascriptInterface/i },
  { name: 'backup', question: /backup/i, finding: /allowBackup|backup/i },
  { name: 'exported components', question: /export|\bcomponents?\b|activit|receiver|content provider|\bservices?\b|intent|deep ?link/i,
    finding: /export|activity|receiver|provider|service|intent|deep.?link/i },
  { name: 'network/TLS', question: /network|\btls\b|\bssl\b|https?\b|cleartext|certificate|pinning|trust ?manager|checkServerTrusted/i,
    finding: /network|cleartext|TrustManager|checkServerTrusted|\bSSL|\bTLS|certificate|hostname|MASVS-NETWORK/i },
  { name: 'cryptography', question: /crypt|cipher|\baes\b|\bdes\b|\bmd5\b|sha-?1\b|random|\bkeys?\b|keystore/i,
    finding: /crypt|Cipher|\bAES|\bDES|MD5|SHA-?1|Random|KeyStore|MASVS-CRYPTO/i },
  { name: 'hard-coded secrets', question: /secret|credential|hard-?coded|password|\btokens?\b|api ?key/i,
    finding: /credential|secret|password|token|CWE-798/i },
  { name: 'debuggable builds', question: /debug/i, finding: /debuggable|debug/i },
  { name: 'permissions', question: /permission/i, finding: /permission/i },
  { name: 'logging', question: /\blog(?:s|ging)?\b/i, finding: /\bLog\b|logging|MASVS-STORAGE-2/i },
  { name: 'SQL', question: /\bsql\b|rawquery|execsql|injection/i, finding: /rawQuery|execSQL|\bSQL/i },
];

const STOP = new Set(('about above after again against all also and any are because been before being below between both ' +
  'but can could did does doing down during each few for from further give had has have having here how into its itself just ' +
  'more most other our out over own same should show some such tell than that the their them then there these they this those ' +
  'through too under until very was were what when where which while who whom why will with would your you list find found ' +
  'explain describe please report reported findings finding vulnerability vulnerabilities issues issue risks risk security app apk ' +
  'application uploaded selected analysis static detail details does have mean means indicator indicators code remediation ' +
  'patch generate suggest prioritize prioritise developer verification hook test regression owasp masvs map frida summarize ' +
  'summary workspace exploitable critical high medium low info severity confidence many much only every each which ' +
  'data sensitivity protection reference references unresolved android java make need want know able using used best ' +
  'first steps step ways write simple words thing things like look main most worst top dangerous important type types').split(' '));

const INVENTORY = /vulnerab|finding|issue|risk|weakness|indicator|problem|flaw|\bbugs?\b|threat|insecure|security|summar|overview|\blist\b|\ball\b|how many|report|analy[sz]|\bscan|result|prioriti[sz]|posture|remediat|\bfix|patch|harden|masvs|owasp|\bcwe\b|frida|hook|regression|exploitable|triage|critical/i;
const GENERIC_FORM = /^(?:what(?:'s| is| are| does)|how (?:does|do|can|should)|explain|define|describe|why|tell me about)\b/i;
const APP_REFERENCE = /\b(?:this|the|my|our|its|uploaded|selected|scanned|analy[sz]ed|current)\s+(?:\w+\s+)?(?:app|apk|application|package|report|scan|build|results?)\b|\b(?:app|apk|report|it)\s+(?:has|have|contain|show|record)|\bfindings?\b|\bindicators?\b|\breported\b|\bworkspace\b|\bin (?:it|this)\b/i;
const FOLLOW_UP = /\b(?:fix|remediat|patch|harden|frida|hook|regression|test|masvs|owasp|map this|explain (?:this|these|them|it)|more detail|why)\b/i;

const text = (f: EvidenceRecord) => [f.title, f.type, f.owner, f.technicalEvidence, f.cwe, f.owaspCategory, f.impact]
  .filter(Boolean).join(' ');

function words(question: string) {
  return Array.from(new Set((question.match(/[A-Za-z_][A-Za-z0-9_.$-]{3,}/g) || [])
    .map(w => w.replace(/[.,]+$/, '')).filter(w => !STOP.has(w.toLowerCase()))));
}

/** Return every record matching the topics or literal terms of a question, or null when it names no topic. */
export function scopeFor(question: string, findings: EvidenceRecord[]) {
  const topics = TOPICS.filter(t => t.question.test(question));
  const severities = Array.from(question.matchAll(/\b(critical|high|medium|low|info)\b(?=[\s-]+(?:severity|risk|confidence|priority|ones?|findings?|issues?|vulnerab|indicators?))/gi), m => m[1].toLowerCase());
  const confidenceFilter = /\bconfidence\b/i.test(question);
  const origin = /\b(?:app|application|own|first[- ]party) code\b/i.test(question) ? 'app'
    : /\b(?:dependenc|librar|third[- ]party|sdk code)/i.test(question) ? 'dependency' : '';
  // Literal identifiers such as getSharedPreferences or DoLogin also scope the answer.
  // Only code-like identifiers count (camelCase, dotted, underscored or with digits), not plain English words.
  const literals = words(question).filter(w => /[a-z][A-Z]|^[A-Z][a-z]+[A-Z]|[._$]|\d/.test(w) &&
    findings.some(f => text(f).toLowerCase().includes(w.toLowerCase())));
  if (!topics.length && !literals.length && !severities.length && !origin) return null;
  let rows = findings;
  const has = (f: EvidenceRecord, w: string) => text(f).toLowerCase().includes(w.toLowerCase());
  if (literals.length) {
    // Named identifiers narrow the answer: records matching all of them, else any of them.
    const all = rows.filter(f => literals.every(w => has(f, w)));
    rows = all.length ? all : rows.filter(f => literals.some(w => has(f, w)));
  } else if (topics.length) rows = rows.filter(f => topics.some(t => t.finding.test(text(f))));
  if (severities.length) rows = rows.filter(f => severities.includes(((confidenceFilter ? f.confidence : f.severity) || '').toLowerCase()));
  if (origin) rows = rows.filter(f => origin === 'app' ? f.origin !== 'dependency' : f.origin === 'dependency');
  const labels = [...(literals.length ? literals : topics.map(t => t.name)), ...severities.map(s => s + (confidenceFilter ? ' confidence' : ' severity')),
    ...(origin ? [origin === 'app' ? 'app code' : 'dependency code'] : [])]
    .filter((l, i, all) => all.findIndex(x => x.toLowerCase() === l.toLowerCase()) === i);
  return { rows, labels };
}

export function classify(question: string, previous: string | undefined, findings: EvidenceRecord[]) {
  const current = question.trim();
  const generic = GENERIC_FORM.test(current) && !APP_REFERENCE.test(current);
  const scope = scopeFor(current, findings);
  if (generic && !(scope && scope.labels.some(l => !TOPICS.some(t => t.name === l)))) {
    return { intent: 'general' as Intent, scope: null };
  }
  if (scope) return { intent: 'topic' as Intent, scope };
  // A follow-up such as "Give the remediation patch" keeps the previous question's scope.
  if (previous && FOLLOW_UP.test(current)) {
    const earlier = scopeFor(previous, findings);
    if (earlier) return { intent: 'topic' as Intent, scope: earlier };
    if (INVENTORY.test(previous)) return { intent: 'inventory' as Intent, scope: null };
  }
  if (INVENTORY.test(current) || APP_REFERENCE.test(current)) return { intent: 'inventory' as Intent, scope: null };
  return { intent: 'general' as Intent, scope: null };
}

function regressionTest(value: string) {
  if (/SharedPreferences|getPreferences/i.test(value)) return 'Preferences: write a synthetic secret through the reviewed code path, then assert the stored XML value is not the plaintext secret (or that no secret is written).';
  if (/Database/i.test(value)) return 'Database: insert a synthetic record through the app\'s DAO and assert the database file cannot be opened without the Keystore-protected key, or that no confidential column is written.';
  if (/openFileOutput|file/i.test(value)) return 'Files: write through the reviewed path and assert the file is in app-private storage, uses MODE_PRIVATE and contains no plaintext secret.';
  if (/JavascriptInterface/i.test(value)) return 'WebView bridge: load an untrusted test origin and assert the JavaScript interface object is not reachable from it.';
  if (/WebView/i.test(value)) return 'WebView: assert JavaScript, file access and universal file access are disabled for untrusted content, and that only allow-listed origins load.';
  if (/allowBackup/i.test(value)) return 'Backup: assert the merged release manifest has the intended allowBackup / dataExtractionRules value.';
  if (/export|activity|receiver|provider|service/i.test(value)) return 'Components: send an intent from a separate test app and assert non-public components reject it (SecurityException or no effect).';
  if (/TrustManager|certificate|SSL|TLS/i.test(value)) return 'TLS: run against a test server with an untrusted certificate and assert the connection fails.';
  if (/CWE-798|credential|secret/i.test(value)) return 'Secrets: add a build check that fails when credential-like literals appear in release sources or resources.';
  return '';
}

function counts<T extends string>(values: T[]) {
  const map = new Map<T, number>();
  values.forEach(v => map.set(v, (map.get(v) || 0) + 1));
  return Array.from(map.entries()).sort((a, b) => b[1] - a[1]);
}

/* ------------------------------------------------ plain-language answers -- */

const NUMBER_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
const num = (n: number) => n <= 10 ? NUMBER_WORDS[n] : String(n);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const plural = (n: number, one: string, many: string) => `${num(n)} ${n === 1 ? one : many}`;

function joinList(items: string[]) {
  if (items.length <= 1) return items.join('');
  return items.slice(0, -1).join(', ') + ' and ' + items[items.length - 1];
}

/** Plural description of a finding type, e.g. "data storage calls". */
function typeNoun(type = '', n: number) {
  const nouns: Record<string, [string, string]> = {
    storage_reference: ['data storage call', 'data storage calls'],
    webview_configuration: ['WebView setting', 'WebView settings'],
    secret_literal: ['credential-like string in the code', 'credential-like strings in the code'],
    tls_validation: ['custom TLS certificate check', 'custom TLS certificate checks'],
    manifest_configuration: ['manifest setting', 'manifest settings'],
    exported_component: ['exported component', 'exported components'],
    crypto_usage: ['cryptography call', 'cryptography calls'],
    logging: ['logging call', 'logging calls'],
  };
  const [one, many] = nouns[type] || [type.replace(/_/g, ' ') || 'finding', (type.replace(/_/g, ' ') || 'finding') + 's'];
  return plural(n, one, many);
}

const typeOf = (f: EvidenceRecord) => f.type || f.owaspCategory || 'finding';

/** "XSSActivity" from "owasp.sat.agoat.XSSActivity.$anonymous1" or from a source path. */
function where(f: EvidenceRecord) {
  const owner = f.owner?.split('.').filter(p => p && !p.startsWith('$')).pop();
  if (owner) return owner;
  const file = f.technicalEvidence?.split(', ')[0]?.split(/[\\/]/).pop()?.replace(/\.(java|kt|smali|xml)(:\d+)?$/, '');
  return file || '';
}

/** One short phrase for a finding, e.g. "JavaScript enabled in a WebView in XSSActivity". */
export function describe(f: EvidenceRecord) {
  const t = f.title;
  const api = /^([A-Za-z]+)\b/.exec(t)?.[1] || '';
  const place = where(f);
  const inPlace = place ? ` in ${place}` : '';
  const setting = /^(\w+) (?:enabled|disabled)/.exec(t);
  if (f.type === 'manifest_configuration' && setting) return `${setting[1]} is ${/enabled/.test(t) ? 'enabled' : 'disabled'} in the manifest`;
  if (/setJavaScriptEnabled/.test(t)) return `JavaScript enabled in a WebView${inPlace}`;
  if (/addJavascriptInterface/.test(t)) return `a JavaScript bridge added to a WebView${inPlace}`;
  if (/JavascriptInterface/.test(t)) return `a method exposed to WebView JavaScript${inPlace}`;
  if (f.type === 'secret_literal') { const name = /initializer in (\w+)/.exec(t)?.[1]; return `a credential-like value${name ? ` named ${name}` : ''}${inPlace}`; }
  if (f.type === 'tls_validation') return `a custom TLS check${inPlace}`;
  if (f.type === 'storage_reference' && api) return `${/^[aeiou]/i.test(api) ? 'an' : 'a'} ${api} call${inPlace}`;
  return t.replace(/\.\s.*$/, '').replace(/\.$/, '') + inPlace;
}

/** Same phrases grouped, e.g. "three getSharedPreferences calls in AccessControlIssue1Activity". */
function describeAll(rows: EvidenceRecord[], max = 6) {
  const groups = counts(rows.map(describe));
  const phrases = groups.slice(0, max).map(([phrase, n]) => n === 1 ? phrase
    : phrase.replace(/^an? (\w+) call/, `${num(n)} $1 calls`).replace(/^an? /, `${num(n)} × `));
  const rest = groups.slice(max).reduce((sum, [, n]) => sum + n, 0);
  return joinList(rest ? [...phrases, plural(rest, 'other', 'others')] : phrases);
}

const SEV = ['critical', 'high', 'medium', 'low', 'info'];
function priority(f: EvidenceRecord) {
  const sev = SEV.indexOf((f.severity || '').toLowerCase());
  const conf = ['high', 'medium', 'low'].indexOf((f.confidence || '').toLowerCase());
  return (sev < 0 ? 0 : (5 - sev) * 3) + (conf < 0 ? 0 : 3 - conf) + (f.origin === 'dependency' ? 0 : 4) +
    (/debuggable|setJavaScriptEnabled|addJavascriptInterface|allowBackup|exported/.test(f.title) ? 3 : 0);
}

/** The default "where to start" sentence; the fine-tuned model may replace it. */
export function startSentence(selected: EvidenceRecord[], byModel = false) {
  if (!selected.length) return '';
  const phrases = Array.from(new Set(selected.map(describe)));
  return (byModel ? 'The fine-tuned model suggests starting with ' : 'A good place to start is ') + joinList(phrases) + '. ' +
    Array.from(new Set(selected.map(reviewGuidance))).slice(0, 2).join(' ');
}

export function defaultStart(rows: EvidenceRecord[]) {
  return [...rows].sort((a, b) => priority(b) - priority(a)).slice(0, 3);
}

function summaryOf(rows: EvidenceRecord[]) {
  const types = counts(rows.map(typeOf));
  const [first, ...others] = types;
  const parts: string[] = [];
  parts.push(types.length === 1
    ? `All of them are ${typeNoun(first[0], first[1])}.`
    : first[1] > rows.length / 2
      ? `Most of them, ${num(first[1])}, are ${typeNoun(first[0], first[1]).replace(/^\S+ /, '')}. The rest are ${joinList(others.map(([t, n]) => typeNoun(t, n)))}.`
      : `They are ${joinList(types.map(([t, n]) => typeNoun(t, n)))}.`);
  if (rows.some(f => f.origin)) {
    const libs = rows.filter(f => f.origin === 'dependency').length;
    const other = rows.filter(f => !f.origin || f.origin === 'unknown').length;
    const own = rows.length - libs - other;
    const bits = [own ? `${num(own)} ${own === 1 ? 'is' : 'are'} in the app's own code` : '',
      libs ? `${num(libs)} ${libs === 1 ? 'comes' : 'come'} from libraries` : '',
      other ? `${num(other)} ${other === 1 ? 'is a manifest or unattributed setting' : 'are manifest or unattributed settings'}` : ''].filter(Boolean);
    if (bits.length > 1 || !own) parts.push(cap(joinList(bits)) + '.');
  }
  const high = rows.filter(f => /^(critical|high)$/i.test(f.severity || '')).length;
  const medium = rows.filter(f => /^medium$/i.test(f.severity || '')).length;
  parts.push(high ? `${cap(num(high))} ${high === 1 ? 'is' : 'are'} rated high or critical severity.`
    : medium ? `None is rated high or critical; ${num(medium)} ${medium === 1 ? 'is' : 'are'} medium and the rest are low or informational.`
    : 'None is rated high or critical; they are low or informational.');
  return parts.join(' ');
}

export function buildReportAnswer(question: string, previous: string | undefined, findings: EvidenceRecord[], meta: ReportMeta,
  classified = classify(question, previous, findings)): ReportAnswer {
  const app = meta.packageName && meta.fileName ? `${meta.fileName.replace(/\.apk$/i, '')} (${meta.packageName})`
    : meta.packageName || meta.fileName || 'The selected app';
  const where = meta.kind === 'static' ? 'its static report' : 'your workspace analysis sessions';
  const paras: string[] = [];
  let evidence = findings;
  const total = findings.length;
  if (classified.intent === 'topic' && classified.scope) {
    evidence = classified.scope.rows;
    const topic = joinList(classified.scope.labels);
    if (!evidence.length) {
      paras.push(`I didn't find anything about ${topic} in ${where}.` +
        (total ? ` ${cap(app)} has ${plural(total, 'finding', 'findings')} in total. ${summaryOf(findings)}` : ''));
    } else {
      paras.push(`${evidence.length === total ? `All ${num(total)}` : `${cap(num(evidence.length))} of the ${num(total)}`} findings in ${where} ${evidence.length === 1 ? 'is' : 'are'} about ${topic}: ${describeAll(evidence)}.`);
      if (evidence.length > 3) paras.push(summaryOf(evidence));
    }
  } else if (total) {
    paras.push(`${cap(app)} has ${plural(total, 'security finding', 'security findings')} in ${where}` +
      (meta.kind === 'static' ? `, the same ${num(total)} you see in Static Analysis.` : '.'));
    paras.push(summaryOf(findings));
  } else {
    paras.push(`${cap(app)} has no security findings in ${where}.`);
  }

  const asks = (re: RegExp) => re.test(question);
  if (evidence.length && asks(/\b(?:fix|remediat\w*|patch(?:es)?|harden\w*|resolve|mitigat\w*)\b/i)) {
    const advice = new Map<string, string[]>();
    for (const f of evidence) {
      const fix = patchAdvice(f) || reviewGuidance(f);
      advice.set(fix, [...(advice.get(fix) || []), describe(f)]);
    }
    Array.from(advice.entries()).slice(0, 4).forEach(([text, items]) =>
      paras.push(`For ${joinList(Array.from(new Set(items)).slice(0, 3))}: ${text}`));
  }
  if (evidence.length && asks(/\bfrida\b|\bdynamic verification\b|\bverification hook\b|\bhook\b/i)) {
    const templates = verificationTemplates(evidence);
    if (!templates.length) paras.push('None of these findings involves an API with a safe observation hook, so there is nothing to verify with Frida here.');
    for (const t of templates.slice(0, 2)) {
      paras.push(`To check that ${t.method} actually runs (${describeAll(t.findings, 3)}), you can use this observation-only hook on your own debug build. It only logs that the call happened; it doesn't change anything.\n\n\`\`\`javascript\n${t.code}\n\`\`\``);
    }
  }
  if (evidence.length && asks(/\b(?:masvs|owasp|cwe|map(?:ping)?|standards?)\b/i)) {
    const mapped = counts(evidence.flatMap(f => [f.owaspCategory, f.cwe].join(',').split(/\s*,\s*/).filter(Boolean)));
    paras.push(mapped.length
      ? `In OWASP terms, these findings fall under ${joinList(mapped.map(([id, n]) => `${id}${GLOSSARY[id] ? ` ("${GLOSSARY[id].replace(/\.$/, '')}")` : ''}, ${plural(n, 'finding', 'findings')}`))}.`
      : 'No OWASP MASVS or CWE identifier was recorded for these findings.');
  }
  if (evidence.length && asks(/\b(?:regression|unit|instrumented|tests?|testing)\b/i)) {
    const tests = Array.from(new Set(evidence.map(f => regressionTest(text(f))).filter(Boolean)));
    paras.push(tests.length
      ? 'Tests that would catch these issues coming back:\n\n' + tests.map((t, i) => `${i + 1}. ${t}`).join('\n')
      : 'Add an instrumented test that exercises each recorded location with synthetic data and checks the intended behaviour.');
  }
  const glossary = definitions(question);
  if (glossary) paras.push(glossary.replace(/\*\*/g, ''));
  if (evidence.length) paras.push(asks(/exploit/i)
    ? 'Static analysis can only flag these as things to review; it can\'t tell whether any of them is actually exploitable. That needs testing on a running build, for example with Dynamic Recon.'
    : 'These are leads from static analysis, not confirmed vulnerabilities.');
  return { intent: classified.intent, message: paras.join('\n\n'), evidence, total,
    topics: classified.scope?.labels ?? [], start: evidence.length > 3 ? startSentence(defaultStart(evidence)) : '' };
}

/** Vetted, general review guidance per indicator kind. */
export function reviewGuidance(f: EvidenceRecord) {
  const value = text(f);
  if (/JavascriptInterface/i.test(value)) return 'Make sure the JavaScript bridge is only added for trusted, app-controlled pages.';
  if (/WebView/i.test(value)) return 'Check which pages the WebView loads and whether it really needs JavaScript.';
  if (/debuggable/i.test(value)) return 'Release builds should never be debuggable.';
  if (/allowBackup|backup/i.test(value)) return 'Decide whether app data should be included in device backups.';
  if (/SharedPreferences|getPreferences/i.test(value)) return 'Check what gets saved there; passwords or tokens need encryption.';
  if (/Database/i.test(value)) return 'Check what the database holds; confidential records need encryption.';
  if (/openFileOutput|\bfile\b/i.test(value)) return 'Check what is written to the file and that it stays private to the app.';
  if (/export|activity|receiver|provider|service/i.test(value)) return 'If other apps don\'t need this component, mark it as not exported.';
  if (/TrustManager|certificate|SSL|TLS|cleartext|hostname/i.test(value)) return 'Make sure certificate and hostname checks are not weakened.';
  if (/CWE-798|credential|secret|password|token/i.test(value)) return 'Check whether the value is a real secret; if it is, remove it from the app.';
  return 'Check that this behaviour is intended for release builds.';
}

/** Authoritative names for identifiers the local model tends to confuse. */
export const GLOSSARY: Record<string, string> = {
  'CWE-20': 'Improper Input Validation', 'CWE-22': 'Improper Limitation of a Pathname to a Restricted Directory (Path Traversal)',
  'CWE-79': 'Improper Neutralization of Input During Web Page Generation (Cross-site Scripting)', 'CWE-89': 'Improper Neutralization of Special Elements used in an SQL Command (SQL Injection)',
  'CWE-200': 'Exposure of Sensitive Information to an Unauthorized Actor', 'CWE-250': 'Execution with Unnecessary Privileges',
  'CWE-276': 'Incorrect Default Permissions', 'CWE-287': 'Improper Authentication', 'CWE-295': 'Improper Certificate Validation',
  'CWE-306': 'Missing Authentication for Critical Function', 'CWE-311': 'Missing Encryption of Sensitive Data',
  'CWE-312': 'Cleartext Storage of Sensitive Information', 'CWE-319': 'Cleartext Transmission of Sensitive Information',
  'CWE-321': 'Use of Hard-coded Cryptographic Key', 'CWE-326': 'Inadequate Encryption Strength',
  'CWE-327': 'Use of a Broken or Risky Cryptographic Algorithm', 'CWE-330': 'Use of Insufficiently Random Values',
  'CWE-359': 'Exposure of Private Personal Information to an Unauthorized Actor', 'CWE-489': 'Active Debug Code',
  'CWE-532': 'Insertion of Sensitive Information into Log File', 'CWE-601': 'URL Redirection to Untrusted Site (Open Redirect)',
  'CWE-749': 'Exposed Dangerous Method or Function', 'CWE-798': 'Use of Hard-coded Credentials',
  'CWE-921': 'Storage of Sensitive Data in a Mechanism without Access Control', 'CWE-922': 'Insecure Storage of Sensitive Information',
  'CWE-925': 'Improper Verification of Intent by Broadcast Receiver', 'CWE-926': 'Improper Export of Android Application Components',
  'CWE-927': 'Use of Implicit Intent for Sensitive Communication', 'CWE-939': 'Improper Authorization in Handler for Custom URL Scheme',
  'CWE-940': 'Improper Verification of Source of a Communication Channel',
  'MASVS-STORAGE-1': 'The app securely stores sensitive data.', 'MASVS-STORAGE-2': 'The app prevents leakage of sensitive data.',
  'MASVS-CRYPTO-1': 'The app employs current strong cryptography and uses it according to industry best practices.',
  'MASVS-CRYPTO-2': 'The app performs key management according to industry best practices.',
  'MASVS-AUTH-1': 'The app uses secure authentication and authorization protocols and follows the relevant best practices.',
  'MASVS-AUTH-2': 'The app performs local authentication securely according to the platform best practices.',
  'MASVS-AUTH-3': 'The app secures sensitive operations with additional authentication.',
  'MASVS-NETWORK-1': 'The app secures all network traffic according to the current best practices.',
  'MASVS-NETWORK-2': 'The app performs identity pinning for all remote endpoints under the developer\'s control.',
  'MASVS-PLATFORM-1': 'The app uses IPC mechanisms securely.', 'MASVS-PLATFORM-2': 'The app uses WebViews securely.',
  'MASVS-PLATFORM-3': 'The app uses the user interface securely.', 'MASVS-CODE-1': 'The app requires an up-to-date platform version.',
  'MASVS-CODE-2': 'The app has a mechanism for enforcing app updates.', 'MASVS-CODE-3': 'The app only uses software components without known vulnerabilities.',
  'MASVS-CODE-4': 'The app validates and sanitizes all untrusted inputs.', 'MASVS-RESILIENCE-1': 'The app validates the integrity of the platform.',
  'MASVS-RESILIENCE-2': 'The app implements anti-tampering mechanisms.', 'MASVS-RESILIENCE-3': 'The app implements anti-static analysis mechanisms.',
  'MASVS-RESILIENCE-4': 'The app implements anti-dynamic analysis techniques.', 'MASVS-PRIVACY-1': 'The app minimizes access to sensitive data and resources.',
  'MASVS-PRIVACY-2': 'The app prevents identification of the user.', 'MASVS-PRIVACY-3': 'The app is transparent about data collection and usage.',
  'MASVS-PRIVACY-4': 'The app offers user control over their data.',
};

/** Definition lines for CWE / MASVS identifiers named in a question. */
export function definitions(question: string) {
  const ids = Array.from(new Set((question.match(/\b(?:CWE[- ]?\d+|MASVS-[A-Za-z]+-\d)\b/gi) || [])
    .map(id => id.toUpperCase().replace(/^CWE[- ]?/, 'CWE-'))));
  return ids.filter(id => GLOSSARY[id]).map(id => `**${id}**: ${GLOSSARY[id]}`).join('\n');
}
